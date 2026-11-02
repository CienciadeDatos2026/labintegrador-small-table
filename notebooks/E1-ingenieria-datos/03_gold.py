# Databricks notebook source
# MAGIC %md
# MAGIC # Gold · Modelo dimensional
# MAGIC Ejecutar después de completar Silver. Reconstruye los hechos desde las tablas Silver y mantiene claves surrogate incrementales.

# COMMAND ----------

from pathlib import Path
import sys

inicio = Path.cwd()
for candidato in (inicio, *inicio.parents):
    if (candidato / "src" / "medallion" / "gold" / "pipeline.py").is_file():
        ruta_src = str(candidato / "src")
        if ruta_src not in sys.path:
            sys.path.insert(0, ruta_src)
        break
else:
    raise FileNotFoundError("No se encuentra el pipeline Gold. Revisá la sincronización del repositorio.")

from medallion.gold.pipeline import ejecutar_gold

catalogo = spark.catalog.currentCatalog()

# COMMAND ----------

resumen = ejecutar_gold(spark, catalogo)
display(spark.createDataFrame(resumen))
