# Databricks notebook source
# MAGIC %md
# MAGIC # Bronze · Inmobiliarias
# MAGIC Ejecutar desde VS Code como Workflow con Serverless. `catalogo` vacío usa
# MAGIC el catálogo actual. Reconstruye únicamente `bronze.inmobiliarias` desde SQLite.

# COMMAND ----------

from pathlib import Path
import sys

inicio = Path.cwd()
for candidato in (inicio, *inicio.parents):
    if (candidato / "src" / "ingestion" / "bronze_inmobiliaria.py").is_file():
        ruta_src = str(candidato / "src")
        if ruta_src not in sys.path:
            sys.path.insert(0, ruta_src)
        break
else:
    raise FileNotFoundError("No se encuentra src/ingestion/bronze_inmobiliaria.py. Revisá la sincronización.")

from ingestion.bronze_inmobiliaria import ingerir_inmobiliarias

dbutils.widgets.text("catalogo", "", "Catálogo de trabajo")
catalogo = dbutils.widgets.get("catalogo").strip() or spark.catalog.currentCatalog()
print(f"Destino: {catalogo}.bronze.inmobiliarias")

# COMMAND ----------

resumen = ingerir_inmobiliarias(spark, catalogo)
display(spark.createDataFrame([resumen]))
