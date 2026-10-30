"""Extracción de inmobiliarias de la exportación SQLite a Bronze."""

from contextlib import closing
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import shutil
import sqlite3
import tempfile

from .integridad import ultima_version, verificar_conteo


ESQUEMA_INMOBILIARIAS = (
    ("id_inmobiliaria", "TEXT"), ("razon_social", "TEXT"), ("cuit", "TEXT"),
    ("provincia", "TEXT"), ("zona", "TEXT"), ("plan", "TEXT"),
    ("tarifa_mensual_ars", "INTEGER"), ("fecha_alta", "TEXT"), ("fecha_baja", "TEXT"),
)


def leer_inmobiliarias(ruta, directorio_temporal=None):
    """Leer una copia temporal sin modificar la base fuente.

    La fuente es una exportación cerrada sin archivos WAL externos. SQLite se
    abre en disco local del driver para evitar las limitaciones de /Volumes/.
    La tabla es pequeña y se extrae en memoria en el driver.
    """
    ruta = Path(ruta)
    if not ruta.is_file():
        raise FileNotFoundError(f"No se encuentra la base original: {ruta}")
    if ruta.stat().st_size == 0:
        raise ValueError("La base SQLite está vacía.")

    with tempfile.TemporaryDirectory(prefix="bronze_inmobiliarias_", dir=directorio_temporal) as temporal:
        copia = Path(temporal) / "crm_properati.sqlite"
        shutil.copyfile(ruta, copia)
        huella = hashlib.sha256()
        with copia.open("rb") as archivo:
            for bloque in iter(lambda: archivo.read(1024 * 1024), b""):
                huella.update(bloque)
        try:
            with closing(sqlite3.connect(
                copia.resolve().as_uri() + "?mode=ro&immutable=1", uri=True
            )) as conexion:
                estructura = conexion.execute('PRAGMA table_info("inmobiliarias")').fetchall()
                if not estructura:
                    raise ValueError("No se encuentra la tabla inmobiliarias en la base.")
                esquema = tuple((columna[1], columna[2].upper()) for columna in estructura)
                if esquema != ESQUEMA_INMOBILIARIAS:
                    raise ValueError("El esquema de inmobiliarias cambió; revisar antes de ingerir.")
                cantidad = conexion.execute('SELECT COUNT(*) FROM "inmobiliarias"').fetchone()[0]
                registros = conexion.execute('SELECT * FROM "inmobiliarias"').fetchall()
        except sqlite3.DatabaseError as error:
            raise ValueError("No se pudo leer la exportación SQLite; revisar el original.") from error

    if not registros:
        raise ValueError("La tabla inmobiliarias está vacía. No se reemplazará Bronze.")
    if len(registros) != cantidad:
        raise ValueError("El conteo de registros extraídos de SQLite no coincide.")
    return registros, huella.hexdigest()


def ingerir_inmobiliarias(spark, catalogo, raiz_fuentes=None):
    """Reconstruir exclusivamente <catalogo>.bronze.inmobiliarias en Delta."""
    from pyspark.sql import functions as F
    from pyspark.sql.types import LongType, StringType, StructField, StructType

    catalogo = catalogo.strip()
    if not catalogo or any(caracter in catalogo for caracter in ("/", "\\")):
        raise ValueError("El catálogo debe ser un nombre válido, sin separadores de ruta.")
    if catalogo.lower() in {"system", "samples", "hive_metastore"}:
        raise ValueError("Elegí un catálogo de trabajo de Unity Catalog.")
    if catalogo not in {fila[0] for fila in spark.sql("SHOW CATALOGS").collect()}:
        raise ValueError(f"El catálogo {catalogo!r} no está disponible para este usuario.")

    catalogo_sql = "`" + catalogo.replace("`", "``") + "`"
    tabla = f"{catalogo_sql}.bronze.inmobiliarias"
    ruta = str(Path(raiz_fuentes or f"/Volumes/{catalogo}/bronze/fuentes") / "crm_properati.sqlite")
    registros, sha256 = leer_inmobiliarias(ruta)
    filas_entrada = len(registros)
    fecha_ingesta = datetime.now(timezone.utc)
    esquema = StructType([
        StructField(nombre, LongType() if tipo == "INTEGER" else StringType(), True)
        for nombre, tipo in ESQUEMA_INMOBILIARIAS
    ])
    datos = (
        spark.createDataFrame(registros, schema=esquema)
        .withColumn("_fuente", F.lit("crm_properati.sqlite"))
        .withColumn("_tabla_origen", F.lit("inmobiliarias"))
        .withColumn("_archivo_origen", F.lit(ruta))
        .withColumn("_fecha_ingesta", F.lit(fecha_ingesta))
        .withColumn("_sha256_archivo", F.lit(sha256))
    )
    # Mantener TEXT e INTEGER originales, NULL, vacíos y duplicados.
    verificar_conteo(filas_entrada, datos.count(), "SQLite → Spark; no se escribió la tabla")
    datos.write.format("delta").mode("overwrite").saveAsTable(tabla)
    version = ultima_version(spark, tabla)
    filas_salida = spark.read.option("versionAsOf", version).table(tabla).count()
    verificar_conteo(filas_entrada, filas_salida, "SQLite → Delta; la tabla ya fue escrita")
    return {
        "tabla": f"{catalogo}.bronze.inmobiliarias", "archivo": ruta,
        "filas_entrada": filas_entrada, "filas_salida": filas_salida,
        "sha256_archivo": sha256, "fecha_ingesta_utc": fecha_ingesta.isoformat(),
        "estado": "OK",
        "version_delta": version,
    }
