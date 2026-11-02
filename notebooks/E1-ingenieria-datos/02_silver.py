# Databricks notebook source
# MAGIC %md
# MAGIC # Silver · Limpieza, Tipado y Calidad
# MAGIC Ejecutar desde VS Code con **Run File as Workflow** o directamente en Databricks.
# MAGIC Aplica reglas de negocio, tipado estricto, deduplicación y envía anomalías a tablas de cuarentena.

# COMMAND ----------

from pathlib import Path
import sys

inicio = Path.cwd()
for candidato in (inicio, *inicio.parents):
    if (candidato / "src" / "medallion" / "silver" / "pipeline.py").is_file():
        raiz = candidato
        ruta_src = str(raiz / "src")
        if ruta_src not in sys.path:
            sys.path.insert(0, ruta_src)
        break
else:
    raise FileNotFoundError("No se encuentra el pipeline de Silver. Revisá la sincronización del repositorio.")

from medallion.silver.pipeline import ejecutar_silver

dbutils.widgets.text("catalogo", "", "Catálogo")
dbutils.widgets.dropdown("fuente", "reclamos", ["todas", "reclamos", "inmobiliarias", "consultas"], "Fuente")
catalogo = dbutils.widgets.get("catalogo").strip() or spark.catalog.currentCatalog()
fuente = dbutils.widgets.get("fuente").strip().lower()

# COMMAND ----------

# MAGIC %md
# MAGIC ## Ejecución y Reporte de Calidad

# COMMAND ----------

resumen = ejecutar_silver(spark, catalogo, fuente)
df_resumen = spark.createDataFrame(resumen)
display(df_resumen)

# COMMAND ----------

# MAGIC %md
# MAGIC ### Detalle de Cuarentena (si hubo descartes)

# COMMAND ----------

fuentes_cuarentena = (
    ["reclamos", "inmobiliarias", "consultas"] if fuente == "todas" else [fuente]
)
catalogo_sql = "`" + catalogo.replace("`", "``") + "`"

for nombre_fuente in fuentes_cuarentena:
    tabla_cuarentena = f"{catalogo_sql}.silver.{nombre_fuente}_cuarentena"
    print(f"Cuarentena: {tabla_cuarentena}")
    df_cuarentena = spark.table(tabla_cuarentena)
    display(df_cuarentena)

