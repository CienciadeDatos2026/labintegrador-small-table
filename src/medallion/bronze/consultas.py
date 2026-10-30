"""Ingesta del paquete de consultas, conservando los dos esquemas originales."""

import csv
import hashlib
from datetime import datetime, timezone
from pathlib import Path

from .integridad import ultima_version, verificar_conteo


FORMATOS = {
    "anterior": {
        "tabla": "consultas_oct_dic_2025", "codificacion": "windows-1252",
        "separador": ";",
        "columnas": (
            "NRO_CONSULTA", "FECHA", "AVISO", "USUARIO", "INMOBILIARIA", "ASESOR",
            "CANAL", "MENSAJE", "SECTOR", "FECHA_DERIV", "FECHA_RTA",
        ),
        "archivos": tuple(f"consultas_2025_{mes:02}.csv" for mes in range(10, 13)),
    },
    "actual": {
        "tabla": "consultas_ene_jul_2026", "codificacion": "UTF-8",
        "separador": ",",
        "columnas": (
            "id_consulta", "fecha_hora", "id_aviso", "id_usuario", "id_inmobiliaria",
            "id_asesor", "canal", "texto", "sector_derivado", "fecha_derivacion",
            "fecha_primera_respuesta",
        ),
        "archivos": tuple(f"consultas_2026_{mes:02}.csv" for mes in range(1, 8)),
    },
}


def inspeccionar_consultas(carpeta):
    """Validar todos los archivos antes de escribir. Devolver conteos y metadatos."""
    carpeta = Path(carpeta)
    if not carpeta.is_dir():
        raise FileNotFoundError(f"No se encuentra la carpeta de consultas: {carpeta}")
    esperados = {nombre for formato in FORMATOS.values() for nombre in formato["archivos"]}
    presentes = {ruta.name for ruta in carpeta.glob("*.csv")}
    if faltantes := sorted(esperados - presentes):
        raise FileNotFoundError("Faltan CSV del paquete: " + ", ".join(faltantes))
    if adicionales := sorted(presentes - esperados):
        raise ValueError("Hay CSV sin un formato configurado: " + ", ".join(adicionales))

    inventario = []
    for nombre_formato, formato in FORMATOS.items():
        for nombre in formato["archivos"]:
            ruta = carpeta / nombre
            if not ruta.is_file() or ruta.stat().st_size == 0:
                raise ValueError(f"El archivo no es válido o está vacío: {nombre}")
            huella = hashlib.sha256()
            with ruta.open("rb") as archivo:
                for bloque in iter(lambda: archivo.read(1024 * 1024), b""):
                    if b"\x00" in bloque:
                        raise ValueError(f"El archivo contiene bytes NUL: {nombre}")
                    huella.update(bloque)
            codificacion = "cp1252" if nombre_formato == "anterior" else "utf-8-sig"
            filas = 0
            with ruta.open(encoding=codificacion, newline="") as archivo:
                lector = csv.reader(archivo, delimiter=formato["separador"], strict=True)
                try:
                    if next(lector, None) != list(formato["columnas"]):
                        raise ValueError(f"La cabecera no coincide con el formato esperado: {nombre}")
                    for registro in lector:
                        if not registro:
                            continue
                        if len(registro) != len(formato["columnas"]):
                            raise ValueError(f"Cantidad de campos inválida en {nombre}, línea {lector.line_num}.")
                        filas += 1
                except csv.Error as error:
                    raise ValueError(f"CSV mal formado: {nombre}, línea {lector.line_num}.") from error
            if filas == 0:
                raise ValueError(f"El archivo no contiene registros: {nombre}")
            inventario.append({
                "archivo": nombre, "ruta": str(ruta), "formato": nombre_formato,
                "codificacion": formato["codificacion"], "separador": formato["separador"],
                "filas_entrada": filas, "sha256_archivo": huella.hexdigest(),
            })
    return inventario


def ingerir_consultas(spark, catalogo, raiz_fuentes=None):
    """Reconstruir dos tablas Delta sin unificar campos ni deduplicar registros."""
    from pyspark.sql import functions as F
    from pyspark.sql.types import StringType, StructField, StructType

    catalogo = catalogo.strip()
    if not catalogo or any(caracter in catalogo for caracter in ("/", "\\")):
        raise ValueError("El catálogo debe ser un nombre válido, sin separadores de ruta.")
    if catalogo.lower() in {"system", "samples", "hive_metastore"}:
        raise ValueError("Elegí un catálogo de trabajo de Unity Catalog.")
    if catalogo not in {fila[0] for fila in spark.sql("SHOW CATALOGS").collect()}:
        raise ValueError(f"El catálogo {catalogo!r} no está disponible para este usuario.")

    carpeta = str(Path(raiz_fuentes or f"/Volumes/{catalogo}/bronze/fuentes") / "consultas")
    inventario = inspeccionar_consultas(carpeta)
    catalogo_sql = "`" + catalogo.replace("`", "``") + "`"
    fecha_ingesta = datetime.now(timezone.utc)
    preparados = []
    for nombre_formato, formato in FORMATOS.items():
        esquema = StructType([
            StructField(columna, StringType(), True) for columna in formato["columnas"]
        ])
        archivos = [item for item in inventario if item["formato"] == nombre_formato]
        conjunto = None
        for item in archivos:
            datos = (
                spark.read.format("csv").schema(esquema)
                .options(
                    header="true", sep=formato["separador"],
                    encoding=formato["codificacion"], mode="FAILFAST",
                    multiLine="true", quote='"', escape='"',
                    ignoreLeadingWhiteSpace="false", ignoreTrailingWhiteSpace="false",
                    nullValue="\u0000", emptyValue="",
                )
                .load(item["ruta"])
                .fillna("")
                .withColumn("_fuente", F.lit("consultas"))
                .withColumn("_archivo_origen", F.lit(item["ruta"]))
                .withColumn("_fecha_ingesta", F.lit(fecha_ingesta))
                .withColumn("_codificacion", F.lit(item["codificacion"]))
                .withColumn("_sha256_archivo", F.lit(item["sha256_archivo"]))
            )
            conjunto = datos if conjunto is None else conjunto.unionByName(datos)

        conteos = {
            fila["_archivo_origen"]: fila["count"]
            for fila in conjunto.groupBy("_archivo_origen").count().collect()
        }
        for item in archivos:
            verificar_conteo(
                item["filas_entrada"], conteos.get(item["ruta"], 0),
                f"CSV → Spark, {item['archivo']}; no se escribieron tablas de consultas",
            )
        preparados.append((formato, conjunto, archivos))

    resumen = []
    # Se validaron ambos grupos antes de escribir. Cada tabla tiene su propio commit Delta.
    # Coordinar las ejecuciones: estas dos escrituras no forman una transacción conjunta.
    for formato, datos, archivos in preparados:
        nombre_tabla = formato["tabla"]
        tabla_sql = f"{catalogo_sql}.bronze.{nombre_tabla}"
        filas_entrada = sum(item["filas_entrada"] for item in archivos)
        datos.write.format("delta").mode("overwrite").saveAsTable(tabla_sql)
        version = ultima_version(spark, tabla_sql)
        filas_salida = spark.read.option("versionAsOf", version).table(tabla_sql).count()
        verificar_conteo(filas_entrada, filas_salida, f"CSV → Delta, {nombre_tabla}; la tabla ya fue escrita")
        resumen.append({
            "tabla": f"{catalogo}.bronze.{nombre_tabla}", "archivos": len(archivos),
            "filas_entrada": filas_entrada, "filas_salida": filas_salida,
            "fecha_ingesta_utc": fecha_ingesta.isoformat(), "estado": "OK",
            "version_delta": version,
        })
    return {"tablas": resumen, "archivos": inventario}
