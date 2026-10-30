# Databricks notebook source
# MAGIC %md
# MAGIC # Bronze · Reclamos
# MAGIC Ejecutar desde VS Code como Workflow con Serverless. El parámetro `catalogo`
# MAGIC es opcional: vacío usa el catálogo actual. Reconstruye solo `bronze.reclamos`.

# COMMAND ----------

from pathlib import Path
import sys

# Encontrar src tanto desde el notebook sincronizado como desde la raíz del repo.
inicio = Path.cwd()
for candidato in (inicio, *inicio.parents):
    if (candidato / "src" / "ingestion" / "bronze_reclamos.py").is_file():
        ruta_src = str(candidato / "src")
        if ruta_src not in sys.path:
            sys.path.insert(0, ruta_src)
        break
else:
    raise FileNotFoundError("No se encuentra src/ingestion/bronze_reclamos.py. Revisá la sincronización del proyecto.")

from ingestion.bronze_reclamos import ingerir_reclamos

# El Workflow puede enviar este parámetro; no requiere completar un widget a mano.
dbutils.widgets.text("catalogo", "", "Catálogo de trabajo")
catalogo = dbutils.widgets.get("catalogo").strip() or spark.catalog.currentCatalog()
print(f"Destino: {catalogo}.bronze.reclamos")

# COMMAND ----------

resumen = ingerir_reclamos(spark, catalogo)
display(spark.createDataFrame([resumen]))
