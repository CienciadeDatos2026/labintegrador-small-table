"""Ingesta batch de reclamos desde el volumen a una tabla Delta."""

import csv
import hashlib
from datetime import datetime, timezone
from pathlib import Path


COLUMNAS_RECLAMOS = (
    "id_reclamo", "id_inmobiliaria", "fecha", "canal", "categoria",
    "texto", "prioridad_asignada", "fecha_resolucion",
)


def inspeccionar_reclamos(ruta):
    """Validar formato y contar registros sin modificar ni mostrar su contenido."""
    ruta = Path(ruta)
    if not ruta.is_file():
        raise FileNotFoundError(f"No se encuentra la fuente: {ruta}")
    if ruta.stat().st_size == 0:
        raise ValueError(f"El archivo está vacío: {ruta}")

    huella = hashlib.sha256()
    with ruta.open("rb") as archivo:
        for bloque in iter(lambda: archivo.read(1024 * 1024), b""):
            if b"\x00" in bloque:
                raise ValueError("El CSV contiene bytes NUL. Revisar el original antes de ingerirlo.")
            huella.update(bloque)

    filas = 0
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        lector = csv.reader(archivo, strict=True)
        try:
            cabecera = next(lector, None)
            if cabecera != list(COLUMNAS_RECLAMOS):
                raise ValueError("La cabecera de reclamos.csv no coincide con el esquema esperado.")
            for registro in lector:
                if not registro:  # Líneas vacías fuera de campos entre comillas.
                    continue
                if len(registro) != len(COLUMNAS_RECLAMOS):
                    raise ValueError(
                        f"Cantidad de campos inválida cerca de la línea {lector.line_num}."
                    )
                filas += 1
        except csv.Error as error:
            raise ValueError(
                f"CSV mal formado cerca de la línea {lector.line_num}."
            ) from error
    if filas == 0:
        raise ValueError("El CSV tiene cabecera pero no contiene registros.")
    return filas, huella.hexdigest()


def ingerir_reclamos(spark, catalogo):
    """Reconstruye exclusivamente <catalogo>.bronze.reclamos desde el CSV original.

    Requiere los recursos creados en 00_preparar_entorno. Los datos de negocio
    se reproducen en cada corrida. La fecha de auditoría identifica la nueva carga.
    """
    from pyspark.sql import functions as F
    from pyspark.sql.types import StringType, StructField, StructType

    catalogo = catalogo.strip()
    if not catalogo or any(caracter in catalogo for caracter in ("/", "\\")):
        raise ValueError("El catálogo debe ser un nombre válido, sin separadores de ruta.")
    if catalogo.lower() in {"system", "samples", "hive_metastore"}:
        raise ValueError("Elegí un catálogo de trabajo de Unity Catalog.")
    if catalogo not in {fila[0] for fila in spark.sql("SHOW CATALOGS").collect()}:
        raise ValueError(f"El catálogo {catalogo!r} no está disponible para este usuario.")

    catalogo_sql = "`" + catalogo.replace("`", "``") + "`"
    tabla = f"{catalogo_sql}.bronze.reclamos"
    ruta = f"/Volumes/{catalogo}/bronze/fuentes/reclamos.csv"
    filas_entrada, sha256 = inspeccionar_reclamos(ruta)
    fecha_ingesta = datetime.now(timezone.utc)

    esquema = StructType([
        StructField(nombre, StringType(), True) for nombre in COLUMNAS_RECLAMOS
    ])
    datos = (
        spark.read.format("csv")
        .schema(esquema)
        .options(
            header="true", sep=",", encoding="UTF-8", mode="FAILFAST",
            multiLine="true", quote='"', escape='"',
            ignoreLeadingWhiteSpace="false", ignoreTrailingWhiteSpace="false",
            nullValue="\u0000", emptyValue="",
        )
        .load(ruta)
        .fillna("N/A")  # Conservar los campos vacíos del CSV como cadenas vacías.
        .withColumn("_fuente", F.lit("reclamos.csv"))
        .withColumn("_archivo_origen", F.lit(ruta))
        .withColumn("_fecha_ingesta", F.lit(fecha_ingesta))
        .withColumn("_sha256_archivo", F.lit(sha256))
    )
    filas_leidas = datos.count()
    if filas_leidas != filas_entrada:
        raise ValueError(
            f"Conteos distintos: CSV={filas_entrada}, Spark={filas_leidas}. No se escribió la tabla."
        )

    # Snapshot completo del paquete estático: repetir no acumula registros.
    # No se elimina la tabla previamente ni se habilita evolución automática del esquema.
    datos.write.format("delta").mode("overwrite").saveAsTable(tabla)
    filas_salida = spark.table(tabla).count()
    if filas_salida != filas_entrada:
        raise RuntimeError(
            f"La tabla ya fue escrita, pero el conteo final no coincide: "
            f"CSV={filas_entrada}, Delta={filas_salida}. Revisar la ejecución."
        )
    return {
        "tabla": f"{catalogo}.bronze.reclamos",
        "archivo": ruta,
        "filas_entrada": filas_entrada,
        "filas_salida": filas_salida,
        "sha256_archivo": sha256,
        "fecha_ingesta_utc": fecha_ingesta.isoformat(),
        "estado": "OK",
    }
