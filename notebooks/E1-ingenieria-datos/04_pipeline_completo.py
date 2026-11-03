# Databricks notebook source
# MAGIC %md
# MAGIC # Entrega 1 · Pipeline Medallion completo
# MAGIC Ejecuta Bronze → Silver → Gold en orden y sobre el catálogo seleccionado.
# MAGIC Si una capa falla, la ejecución se detiene y no inicia la siguiente.
# MAGIC Para trabajar una sola capa o fuente, usar `01_bronze.py`, `02_silver.py` o `03_gold.py`.

# COMMAND ----------

from pathlib import Path
import sys

inicio = Path.cwd()
for candidato in (inicio, *inicio.parents):
    if (candidato / "src" / "medallion" / "pipeline.py").is_file():
        ruta_src = str(candidato / "src")
        if ruta_src not in sys.path:
            sys.path.insert(0, ruta_src)
        break
else:
    raise FileNotFoundError(
        "No se encuentra el orquestador Medallion. Revisá la sincronización del repositorio."
    )

from medallion.pipeline import ejecutar_pipeline_completo

dbutils.widgets.text("catalogo", "", "Catálogo")
dbutils.widgets.dropdown(
    "verificar_recarga_bronze", "no", ["no", "si"], "Comprobar recarga Bronze"
)

catalogo = dbutils.widgets.get("catalogo").strip() or spark.catalog.currentCatalog()
verificar = dbutils.widgets.get("verificar_recarga_bronze").strip().lower()
if verificar not in {"si", "no"}:
    raise ValueError("verificar_recarga_bronze debe ser si o no.")

# COMMAND ----------

resultados = ejecutar_pipeline_completo(
    spark,
    catalogo,
    verificar_recarga_bronze=(verificar == "si"),
)

print("Resultado Bronze")
display(spark.createDataFrame(resultados["bronze"]))

print("Resultado Silver")
display(spark.createDataFrame(resultados["silver"]))

print("Resultado Gold")
display(spark.createDataFrame(resultados["gold"]))
