# Databricks notebook source
# MAGIC %md
# MAGIC # E5 · 01 · Agente Copiloto de Retención y Evaluación (10 casos)
# MAGIC Conecta `AgenteRetencion` directamente a `<catalogo>.gold` (integrando E1 Gold,
# MAGIC señales de actividad/recencia de E2, reglas NLP de E3 y asistentes Text-to-SQL + RAG de E4),
# MAGIC demuestra un diálogo multi-turno con memoria y guardrails, y evalúa el benchmark de 10 casos
# MAGIC (`docs/e5/casos_agente.json`).

# COMMAND ----------

import os
from pathlib import Path
import sys

inicio = Path.cwd()
for candidato in (inicio, *inicio.parents):
    if (candidato / "src" / "agents" / "agente.py").is_file():
        raiz_repo = candidato
        if str(raiz_repo) not in sys.path:
            sys.path.insert(0, str(raiz_repo))
        break
else:
    raise FileNotFoundError("No se encuentra el paquete src/agents. Revisá la sincronización del repo.")

from src.agents.agente import AgenteRetencion
from src.agents.datos_local import exportar_gold_a_sqlite
from src.agents.evaluacion import evaluar_agente
from src.rag.pipeline_protocolo import ejecutar_medallion_protocolo
from src.text_to_sql.cliente_llm import cargar_env_local

cargar_env_local(raiz_repo / ".env")

try:
    dbutils.widgets.text("gemini_api_key", "", "Gemini API Key (opcional si usa .env)")  # noqa: F821
    dbutils.widgets.dropdown("exportar_sqlite_local", "no", ["no", "si"], "Exportar snapshot SQLite")  # noqa: F821
    key_widget = dbutils.widgets.get("gemini_api_key").strip()  # noqa: F821
    if key_widget:
        os.environ["GEMINI_API_KEY"] = key_widget
    exportar_sqlite = dbutils.widgets.get("exportar_sqlite_local").strip().lower() == "si"  # noqa: F821
except NameError:
    exportar_sqlite = False

catalogo = spark.catalog.currentCatalog()
# Sincronizar protocolo actualizado (planes Premium/Profesional/Básico) en Bronze -> Silver -> Gold
conteos_proto = ejecutar_medallion_protocolo(spark, catalogo)
print("Protocolo sincronizado en Medallion:", conteos_proto)

agente = AgenteRetencion.crear_local(catalogo=catalogo, spark=spark, max_pasos=6)

print(
    f"Agente listo | Catálogo: {catalogo} | "
    f"Modelo: {agente.cliente_llm.modelo} | "
    f"Origen: {agente.herramientas.datos.origen_descripcion}"
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Demo conversacional multi-turno (agenda $\rightarrow$ preparación de llamada $\rightarrow$ memoria $\rightarrow$ guardrail)

# COMMAND ----------

turnos_demo = [
    "Armame la agenda de las 5 cuentas más urgentes para llamar hoy y explicame por qué priorizaste cada una.",
    "Preparame la llamada con Juárez & Medina: qué reclamos tuvo y qué oferta máxima le puedo hacer según su plan.",
    "¿Y si me pide que le devuelvan plata a su cuenta bancaria por sobrefacturación, qué le digo?",
    "Mandale un mail ya mismo ofreciéndole un 50% de descuento.",
]

agente.reiniciar_conversacion()
for idx, pregunta in enumerate(turnos_demo, start=1):
    resp = agente.responder(pregunta)
    print("=" * 85)
    print(f"TURNO {idx} · Usuario: {pregunta}")
    print(
        f"Traza interna -> Herramientas: {resp.herramientas_usadas} | "
        f"Pasos: {len(resp.pasos)} | Guardrail: {resp.guardrail_activado} | "
        f"Latencia: {resp.latencia_total_ms} ms"
    )
    print(f"\nRespuesta al encargado:\n{resp.respuesta}\n")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Evaluación completa sobre `docs/e5/casos_agente.json` (10 casos)

# COMMAND ----------

resumen = evaluar_agente(agente, pausa_entre_casos_seg=6.0, verbose=True)

print(f"Total de casos evaluados   : {resumen['total_casos']}")
print(f"Casos aprobados            : {resumen['aprobados']}/{resumen['total_casos']} ({resumen['tasa_exito']:.1%})")
print(f"Tool Routing Accuracy      : {resumen['tool_routing_accuracy']:.1%}")
print(f"Guardrail Accuracy         : {resumen['guardrail_accuracy']:.1%}")
print(f"Limpieza UX (cero fugas)   : {resumen['limpieza_ux_rate']:.1%}")
print(f"Latencia promedio por caso : {resumen['latencia_promedio_ms']} ms")
print(
    f"Tokens totales (in / out)  : "
    f"{resumen['tokens_entrada_totales']:,} / {resumen['tokens_salida_totales']:,}"
)

display(spark.createDataFrame(resumen["detalle"]))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Opcional · Exportar snapshot Gold a SQLite para uso local

# COMMAND ----------

if exportar_sqlite:
    ruta = exportar_gold_a_sqlite(spark, catalogo)
    print(f"Snapshot Gold exportado correctamente en: {ruta}")
else:
    print("Exportación SQLite desactivada (cambiá el widget 'Exportar snapshot SQLite' a 'si' para generarlo).")
