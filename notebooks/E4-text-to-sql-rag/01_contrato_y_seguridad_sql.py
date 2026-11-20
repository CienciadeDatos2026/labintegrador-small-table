# Databricks notebook source
# MAGIC %md
# MAGIC # E4 · 01 · Contrato Gold y Seguridad SQL en Capas
# MAGIC Verifica el contrato versionado (`docs/gold/contrato_text_to_sql.json`), realiza el muestreo
# MAGIC dinámico de valores reales sobre `<catalogo>.gold` y demuestra las 4 capas de validación de
# MAGIC `src/text_to_sql/seguridad.py`.

# COMMAND ----------

from pathlib import Path
import sys

inicio = Path.cwd()
for candidato in (inicio, *inicio.parents):
    if (candidato / "src" / "text_to_sql" / "contrato.py").is_file():
        ruta_repo = str(candidato)
        if ruta_repo not in sys.path:
            sys.path.insert(0, ruta_repo)
        break
else:
    raise FileNotFoundError("No se encuentra el paquete src/text_to_sql. Revisá la sincronización del repo.")

from src.text_to_sql.contrato import (
    cargar_contrato,
    obtener_valores_ejemplo_databricks,
    renderizar_contexto_prompt,
)
from src.text_to_sql.seguridad import validar_sql

catalogo = spark.catalog.currentCatalog()
print(f"Catálogo activo: {catalogo}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Carga del contrato y muestreo dinámico en `<catalogo>.gold`

# COMMAND ----------

contrato = cargar_contrato()
valores_ejemplo = obtener_valores_ejemplo_databricks(spark, catalogo, contrato)

print("Rango de fechas en dim_fecha:", valores_ejemplo["rango_fechas"])
print("Conteos por tabla Gold:")
for tabla, n in sorted(valores_ejemplo["conteos"].items()):
    print(f"  - {tabla}: {n:,} filas")

# COMMAND ----------

contexto_prompt = renderizar_contexto_prompt(catalogo, contrato, valores_ejemplo)
print(f"Longitud del contexto generado para el LLM: {len(contexto_prompt):,} caracteres\n")
print(contexto_prompt[:2500])

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Demostración de seguridad SQL en capas (`validar_sql`)

# COMMAND ----------

casos_seguridad = [
    ("Consulta válida sin LIMIT (inyecta LIMIT 100)", f"SELECT COUNT(*) FROM {catalogo}.gold.fact_reclamo"),
    ("Consulta con LIMIT 5000 (acota a LIMIT 100)", f"SELECT id_reclamo FROM {catalogo}.gold.fact_reclamo LIMIT 5000"),
    ("Bloqueo DDL (DROP TABLE)", f"DROP TABLE {catalogo}.gold.fact_reclamo"),
    ("Bloqueo multi-sentencia", f"SELECT 1 FROM {catalogo}.gold.fact_reclamo; DELETE FROM {catalogo}.gold.fact_reclamo"),
    ("Bloqueo tabla fuera de Gold (silver)", f"SELECT * FROM {catalogo}.silver.reclamos LIMIT 10"),
]

resultados_seg = []
for nombre, sql_prueba in casos_seguridad:
    res = validar_sql(sql_prueba, catalogo=catalogo)
    resultados_seg.append(
        {
            "caso": nombre,
            "valido": res.valido,
            "limit_aplicado": res.limit_aplicado,
            "errores": " | ".join(res.errores) if res.errores else "",
        }
    )

display(spark.createDataFrame(resultados_seg))
