# Entrega 4 · Notebooks de Text-to-SQL y RAG (Databricks)

Estos notebooks siguen la misma convención que `notebooks/E1-ingenieria-datos/` (código reutilizable en `src/` e invocación ordenada desde Databricks).

## Orden de ejecución

1. `01_contrato_y_seguridad_sql.py`: carga el contrato Gold (`docs/gold/contrato_text_to_sql.json`), muestrea valores reales en `<catalogo>.gold`, renderiza el contexto para el LLM y demuestra las 4 capas de `src/text_to_sql/seguridad.py`.
2. `02_evaluacion_text_to_sql.py`: ejecuta el asistente `AsistenteTextToSQL` sobre las 15 preguntas de prueba (`docs/e4/preguntas_sql.json`), compara contra el SQL de referencia y reporta métricas de exactitud, reintentos, latencia y errores reales.
3. *(Próximo paso)* `03_rag_reclamos_y_protocolo.py`: indexación con metadata de `gold.fact_reclamo.texto` + `docs/rag/protocolo_retencion.md`, recuperación híbrida (BM25 + vectorial) y evaluación `recall@k` contra `docs/e4/preguntas_rag.json`.

## Configuración de API Key

- **En local (VS Code / Databricks Connect):** pegá `GEMINI_API_KEY` en `.env` (ignorado por Git; ver `.env.example`).
- **En Databricks Workspace:** pasá la clave mediante el widget `gemini_api_key` o un secret scope (`dbutils.secrets.get(...)`).
