# Databricks notebook source
# MAGIC %md
# MAGIC # E4 · 02 · Asistente Text-to-SQL y Evaluación sobre Benchmark (15 preguntas)
# MAGIC Ejecuta el asistente `AsistenteTextToSQL` sobre la capa Gold de Databricks con muestreo dinámico,
# MAGIC validación de seguridad en capas y bucle de autocorrección ante errores de Spark SQL.

# COMMAND ----------

import json
import os
from pathlib import Path
import sys

inicio = Path.cwd()
for candidato in (inicio, *inicio.parents):
    if (candidato / "src" / "text_to_sql" / "asistente.py").is_file():
        raiz_repo = candidato
        if str(raiz_repo) not in sys.path:
            sys.path.insert(0, str(raiz_repo))
        break
else:
    raise FileNotFoundError("No se encuentra el paquete src/text_to_sql. Revisá la sincronización del repo.")

from src.text_to_sql.asistente import AsistenteTextToSQL, crear_ejecutor_spark
from src.text_to_sql.cliente_llm import ClienteLLM, cargar_env_local
from src.text_to_sql.contrato import cargar_contrato, obtener_valores_ejemplo_databricks
from src.text_to_sql.evaluacion import coinciden_resultados

cargar_env_local(raiz_repo / ".env")

# En Databricks Workspace se puede pasar la API key por widget si no existe .env
try:
    dbutils.widgets.text("gemini_api_key", "", "Gemini API Key (opcional si usa .env)")  # noqa: F821
    key_widget = dbutils.widgets.get("gemini_api_key").strip()  # noqa: F821
    if key_widget:
        os.environ["GEMINI_API_KEY"] = key_widget
except NameError:
    pass

catalogo = spark.catalog.currentCatalog()
identidad = spark.sql("SELECT current_user()").first()[0]
contrato = cargar_contrato()
valores_ejemplo = obtener_valores_ejemplo_databricks(spark, catalogo, contrato)
ejecutor_sql = crear_ejecutor_spark(spark)

cliente_llm = ClienteLLM()
asistente = AsistenteTextToSQL(
    catalogo=catalogo,
    cliente_llm=cliente_llm,
    ejecutor_sql=ejecutor_sql,
    contrato=contrato,
    valores_ejemplo=valores_ejemplo,
    max_reintentos=2,
)
print(f"Asistente listo | Catálogo: {catalogo} | Modelo: {cliente_llm.modelo}")
print(f"Identidad de ejecución SQL: {identidad}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Demo interactiva · Pregunta de gerencia Q01

# COMMAND ----------

pregunta_demo = (
    "¿Cuáles son las 10 inmobiliarias activas con más reclamos sin resolver, "
    "y qué plan y tarifa mensual pagan?"
)
demo = asistente.consultar(pregunta_demo, redactar_respuesta=True)

print(f"Éxito: {demo.exito} | Intentos: {len(demo.intentos)}")
print("\nSQL ejecutado:\n", demo.sql_final)
print("\nRespuesta ejecutiva:\n", demo.respuesta_natural)
if demo.filas:
    display(spark.createDataFrame(demo.filas))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Evaluación completa contra `docs/e4/preguntas_sql.json` (15 preguntas)

# COMMAND ----------

ruta_bench = raiz_repo / "docs" / "e4" / "preguntas_sql.json"
benchmark = json.loads(ruta_bench.read_text(encoding="utf-8"))

registros_eval = []
for item in benchmark["preguntas"]:
    qid = item["id"]
    pregunta = item["pregunta"]
    sql_ref = item["sql_referencia"].format(catalogo=catalogo)

    columnas_ref, filas_ref = ejecutor_sql(sql_ref)
    res = asistente.consultar(pregunta, redactar_respuesta=False)

    registros_eval.append(
        {
            "id": qid,
            "es_gerencia": bool(item["es_gerencia"]),
            "dificultad": item["dificultad"],
            "exito_ejecucion": bool(res.exito),
            "intentos": len(res.intentos),
            "filas_generadas": len(res.filas),
            "filas_referencia": len(filas_ref),
            "coincide_n_filas": bool(res.exito and len(res.filas) == len(filas_ref)),
            "coincide_resultado": res.exito and coinciden_resultados(
                columnas_ref, filas_ref, res.columnas, res.filas
            ),
            "latencia_total_ms": sum(i.latencia_llm_ms + i.latencia_sql_ms for i in res.intentos),
            "error_final": res.error_final or "",
            "sql_generado": res.sql_final or "",
        }
    )

total = len(registros_eval)
exitosas = sum(1 for r in registros_eval if r["exito_ejecucion"])
primer_intento = sum(1 for r in registros_eval if r["exito_ejecucion"] and r["intentos"] == 1)
coincide_filas = sum(1 for r in registros_eval if r["coincide_n_filas"])
resultados_correctos = sum(1 for r in registros_eval if r["coincide_resultado"])

print(f"Total preguntas: {total}")
print(f"Ejecución válida: {exitosas}/{total} ({exitosas / total:.1%})")
print(f"Éxito al 1er intento: {primer_intento}/{total} ({primer_intento / total:.1%})")
print(f"Coincidencia en cantidad de filas vs referencia: {coincide_filas}/{total} ({coincide_filas / total:.1%})")
print(f"Resultados correctos vs referencia: {resultados_correctos}/{total} ({resultados_correctos / total:.1%})")

display(spark.createDataFrame(registros_eval))
