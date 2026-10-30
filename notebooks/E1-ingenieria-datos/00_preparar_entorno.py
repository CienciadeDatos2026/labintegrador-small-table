# Databricks notebook source
# MAGIC %md
# MAGIC # Entrega 1 · Preparar el entorno
# MAGIC Ejecutar desde Databricks con cómputo serverless. Este notebook prepara los
# MAGIC espacios para las tres capas y un volumen para los archivos originales.
# MAGIC Abrir la copia sincronizada en el navegador para usar los widgets y `/Volumes/`.
# MAGIC Primero ejecutar la celda de configuración, completar `catalogo` y continuar.
# MAGIC La comprobación de fuentes es opcional hasta terminar la carga de archivos.
# MAGIC Las operaciones de creación usan `IF NOT EXISTS`: se pueden repetir.

# COMMAND ----------

# Elegir un catálogo existente en el que se puedan crear esquemas.
display(spark.sql("SHOW CATALOGS"))
display(spark.sql("SELECT current_user() AS usuario, current_catalog() AS catalogo_actual"))
dbutils.widgets.text("catalogo", "", "Catálogo de trabajo")
dbutils.widgets.dropdown("comprobar_fuentes", "no", ["no", "si"], "Comprobar archivos cargados")

# COMMAND ----------

catalogo = dbutils.widgets.get("catalogo").strip()
if not catalogo:
    raise ValueError("Completá el widget 'catalogo' con un catálogo de la lista anterior.")

# Escapar identificadores SQL; el catálogo también formará parte de una ruta.
if "/" in catalogo or "\\" in catalogo:
    raise ValueError("El catálogo debe ser un nombre, sin separadores de ruta.")

catalogos_disponibles = {fila[0] for fila in spark.sql("SHOW CATALOGS").collect()}
if catalogo not in catalogos_disponibles:
    raise ValueError("El catálogo elegido no aparece en SHOW CATALOGS. Revisá el nombre y el acceso.")
if catalogo.lower() in {"system", "samples", "hive_metastore"}:
    raise ValueError("Elegí un catálogo de trabajo de Unity Catalog; no system, samples ni hive_metastore.")

def identificador(nombre):
    return "`" + nombre.replace("`", "``") + "`"

# COMMAND ----------

# Requiere USE CATALOG y CREATE SCHEMA en el catálogo elegido.
# Si ya existen, los recursos se conservan; este notebook no cambia sus permisos.
for capa in ("bronze", "silver", "gold"):
    esquema = capa
    spark.sql(
        f"CREATE SCHEMA IF NOT EXISTS {identificador(catalogo)}.{identificador(esquema)}"
    )

spark.sql(
    f"CREATE VOLUME IF NOT EXISTS {identificador(catalogo)}.bronze.fuentes"
)
ruta_fuentes = f"/Volumes/{catalogo}/bronze/fuentes"

from pathlib import Path

base = Path(ruta_fuentes)
(base / "consultas").mkdir(parents=True, exist_ok=True)

print(f"Volumen de fuentes: {ruta_fuentes}")
print("Subí reclamos.csv, crm_properati.sqlite y los CSV dentro de consultas/.")
print("Las tablas Bronze, Silver y Gold se crearán al implementar el procesamiento.")
print("Después de subir los archivos, elegí 'si' en comprobar_fuentes y ejecutá la última celda.")

# COMMAND ----------
# MAGIC %md
# MAGIC ## Comprobar la carga
# MAGIC Ejecutar después de subir los archivos al volumen. Solo se comprueba su
# MAGIC presencia y tamaño. No se valida todavía el contenido ni se ingieren datos.
# MAGIC Se esperan los diez CSV mensuales identificados en E0: octubre de 2025 a julio de 2026.

# COMMAND ----------

import pandas as pd

if dbutils.widgets.get("comprobar_fuentes") != "si":
    print("Comprobación omitida. Activala cuando termines de subir las fuentes al volumen.")
else:
    esperados = ["reclamos.csv", "crm_properati.sqlite"] + [
        f"consultas/consultas_2025_{mes:02}.csv" for mes in range(10, 13)
    ] + [
        f"consultas/consultas_2026_{mes:02}.csv" for mes in range(1, 8)
    ]
    filas = []
    for archivo in esperados:
        ruta = base / archivo
        presente = ruta.is_file()
        tamano = ruta.stat().st_size if presente else 0
        filas.append({
            "archivo": archivo,
            "presente": presente,
            "bytes": tamano,
            "estado": "falta" if not presente else ("vacio" if tamano == 0 else "presente"),
        })

    inventario = pd.DataFrame(filas)
    display(inventario)
    adicionales = sorted(
        str(ruta.relative_to(base)).replace("\\", "/")
        for ruta in (base / "consultas").glob("*.csv")
        if str(ruta.relative_to(base)).replace("\\", "/") not in esperados
    )
    if adicionales:
        print("CSV adicionales para revisar:", ", ".join(adicionales))
    if (inventario["estado"] != "presente").any():
        print("Hay archivos faltantes o vacíos. Revisá el inventario antes de comenzar Bronze.")
    else:
        print("Los doce archivos esperados están presentes y no vacíos. Falta validar su contenido en la ingesta.")
