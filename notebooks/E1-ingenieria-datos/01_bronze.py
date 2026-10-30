# Databricks notebook source
# MAGIC %md
# MAGIC # Bronze
# MAGIC Ejecutar desde VS Code con Run File as Workflow. Los parámetros tienen valores
# MAGIC por defecto: catálogo actual, todas las fuentes y una sola carga.

# COMMAND ----------

from pathlib import Path
import sys

inicio = Path.cwd()
for candidato in (inicio, *inicio.parents):
    if (candidato / "src" / "medallion" / "bronze" / "pipeline.py").is_file():
        raiz = candidato
        ruta_src = str(raiz / "src")
        if ruta_src not in sys.path:
            sys.path.insert(0, ruta_src)
        break
else:
    raise FileNotFoundError("No se encuentra el pipeline. Revisá la sincronización del repositorio completo.")

from medallion.bronze.pipeline import ejecutar_bronze

dbutils.widgets.text("catalogo", "", "Catálogo")
dbutils.widgets.text("fuente", "todas", "Fuente")
dbutils.widgets.text("verificar_idempotencia", "no", "Comprobar recarga")
catalogo = dbutils.widgets.get("catalogo").strip() or spark.catalog.currentCatalog()
fuente = dbutils.widgets.get("fuente").strip().lower()
verificar = dbutils.widgets.get("verificar_idempotencia").strip().lower()
if verificar not in {"si", "no"}:
    raise ValueError("verificar_idempotencia debe ser si o no.")

# COMMAND ----------

resumen = ejecutar_bronze(
    spark, catalogo, fuente,
    verificar_idempotencia=verificar == "si",
)
display(spark.createDataFrame(resumen))
