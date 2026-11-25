# Databricks notebook source
# MAGIC %md
# MAGIC # E4 · 03 · RAG sobre Reclamos Gold y Protocolo de Retención
# MAGIC Indexa `gold.fact_reclamo.texto` (con metadata de `dim_inmobiliaria`, `dim_prioridad`,
# MAGIC `dim_categoria_reclamo` y `dim_fecha`) junto con `docs/rag/protocolo_retencion.md`
# MAGIC (control de vigencia `v2.0 vigente` vs `v1.0 obsoleta`), compara recuperadores
# MAGIC (**BM25**, **TF-IDF coseno** e **Híbrido RRF**) con `Recall@k` / `MRR`, y evalúa
# MAGIC abstención ante preguntas fuera de alcance.

# COMMAND ----------

import json
import os
from pathlib import Path
import sys

inicio = Path.cwd()
for candidato in (inicio, *inicio.parents):
    if (candidato / "src" / "rag" / "corpus.py").is_file():
        raiz_repo = candidato
        if str(raiz_repo) not in sys.path:
            sys.path.insert(0, str(raiz_repo))
        break
else:
    raise FileNotFoundError("No se encuentra el paquete src/rag. Revisá la sincronización del repo.")

from src.rag.asistente_rag import AsistenteRAG, evaluar_recall_at_k
from src.rag.corpus import cargar_reclamos_desde_spark
from src.rag.pipeline_protocolo import (
    cargar_protocolo_desde_gold,
    ejecutar_medallion_protocolo,
)
from src.rag.recuperador import RecuperadorBM25, RecuperadorHibrido, RecuperadorTFIDF
from src.text_to_sql.cliente_llm import ClienteLLM, cargar_env_local

cargar_env_local(raiz_repo / ".env")

try:
    dbutils.widgets.text("gemini_api_key", "", "Gemini API Key (opcional si usa .env)")  # noqa: F821
    key_widget = dbutils.widgets.get("gemini_api_key").strip()  # noqa: F821
    if key_widget:
        os.environ["GEMINI_API_KEY"] = key_widget
except NameError:
    pass

catalogo = spark.catalog.currentCatalog()

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Ingesta Medallion del protocolo (Bronze -> Silver -> Gold) y carga del corpus Gold

# COMMAND ----------

conteos_proto = ejecutar_medallion_protocolo(spark, catalogo)
print("Pipeline Medallion del protocolo (Bronze -> Silver -> Gold):", conteos_proto)

chunks_protocolo = cargar_protocolo_desde_gold(spark, catalogo)
chunks_reclamos = cargar_reclamos_desde_spark(spark, catalogo)
corpus_total = chunks_protocolo + chunks_reclamos

print(f"Chunks de protocolo normativo (desde Gold): {len(chunks_protocolo)}")
print(f"Chunks de reclamos Gold con metadata: {len(chunks_reclamos):,}")
print(f"Total corpus indexado: {len(corpus_total):,}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Comparativa de recuperadores: BM25 vs TF-IDF vs Híbrido RRF (`Recall@3`, `Recall@5`, `MRR`)

# COMMAND ----------

ruta_bench = raiz_repo / "docs" / "e4" / "preguntas_rag.json"
bench = json.loads(ruta_bench.read_text(encoding="utf-8"))

recuperadores = {
    "BM25": RecuperadorBM25(corpus_total),
    "TF-IDF Coseno": RecuperadorTFIDF(corpus_total),
    "Híbrido (RRF)": RecuperadorHibrido(corpus_total),
}

filas_comp = []
for nombre, rec in recuperadores.items():
    m3 = evaluar_recall_at_k(rec, bench["preguntas"], k=3)
    m5 = evaluar_recall_at_k(rec, bench["preguntas"], k=5)
    filas_comp.append(
        {
            "recuperador": nombre,
            "preguntas_evaluadas": m3["total_evaluadas"],
            "recall_at_3": m3["recall_at_k"],
            "mrr_at_3": m3["mrr"],
            "recall_at_5": m5["recall_at_k"],
            "mrr_at_5": m5["mrr"],
        }
    )

display(spark.createDataFrame(filas_comp))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Demo de generación fundamentada con citas, control de vigencia y abstención

# COMMAND ----------

cliente_llm = ClienteLLM()
asistente_rag = AsistenteRAG(
    recuperador=recuperadores["Híbrido (RRF)"],
    cliente_llm=cliente_llm,
    k_defecto=4,
)

preguntas_demo = [
    ("Política vigente (v2.0)", "¿Cuál es el tiempo máximo para contactar un reclamo urgente y qué descuento puedo dar a un Plan Oro?", {"tipo": "politica"}),
    ("Reclamos reales (fact_reclamo)", "¿Qué problemas reportan las inmobiliarias con la facturación o cobros?", {"tipo": "reclamo"}),
    ("Prueba de abstención (R11)", "¿Cuál es el salario bruto mensual de los ejecutivos de retención?", {}),
]

for titulo, pregunta, filtros in preguntas_demo:
    resp = asistente_rag.responder(pregunta, filtros=filtros, solo_vigentes=True)
    print("=" * 80)
    print(f"[{titulo}] {pregunta}")
    print(f"Abstención: {resp.abstencion} | Citas: {resp.citas} | Latencia: {resp.latencia_ms} ms")
    print(f"Respuesta:\n{resp.respuesta}\n")
