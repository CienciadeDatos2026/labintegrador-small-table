# Entrega 4 · Notebooks de Text-to-SQL y RAG (Databricks)

Estos notebooks siguen la misma convención que `notebooks/E1-ingenieria-datos/` (código reutilizable en `src/` e invocación ordenada desde Databricks).

## Orden de ejecución

1. `01_contrato_y_seguridad_sql.py`: carga el contrato Gold (`docs/gold/contrato_text_to_sql.json`), muestrea valores reales en `<catalogo>.gold`, renderiza el contexto para el LLM y demuestra las 4 capas de `src/text_to_sql/seguridad.py`.
2. `02_evaluacion_text_to_sql.py`: ejecuta el asistente `AsistenteTextToSQL` sobre las 15 preguntas de prueba (`docs/e4/preguntas_sql.json`), compara los valores devueltos con los del SQL de referencia y reporta resultados correctos, reintentos, latencia y errores.
3. `03_rag_reclamos_y_protocolo.py`: indexación con metadata de `gold.fact_reclamo.texto` + `docs/rag/protocolo_retencion.md`, recuperación híbrida (BM25 + TF-IDF coseno) y evaluación `recall@k` contra `docs/e4/preguntas_rag.json`.

## Configuración de API Key

- **En local (VS Code / Databricks Connect):** pegá `GEMINI_API_KEY` en `.env` (ignorado por Git; ver `.env.example`).
- **En Databricks Workspace:** pasá la clave mediante el widget `gemini_api_key` o un secret scope (`dbutils.secrets.get(...)`).

## Permisos de ejecución de Text-to-SQL

Ejecutá `02_evaluacion_text_to_sql.py` con una identidad dedicada de solo lectura. En Unity Catalog necesita `USE CATALOG` en el catálogo, `USE SCHEMA` en `gold` y `SELECT` en las tablas del [contrato Gold](../../docs/gold/contrato_text_to_sql.json).

En el workspace del equipo, la identidad configurada es `small-table-e4-text-to-sql-reader`. Para reproducir la corrida con esa identidad, conectate por OAuth con Databricks Connect o seleccioná la identidad en **Run as** si ejecutás el notebook como un Job. [OAuth para identidades de servicio](https://docs.databricks.com/aws/en/dev-tools/auth/oauth-m2m) · [Identidad de ejecución de Jobs](https://docs.databricks.com/aws/en/jobs/privileges)

Registrá la identidad que imprime el notebook y verificá en Unity Catalog sus permisos efectivos en el catálogo, el esquema y las tablas. Revisá también la propiedad de esos objetos y los permisos que pueda heredar por pertenecer a grupos, con especial atención a `MODIFY`, permisos de creación, `MANAGE` y `ALL PRIVILEGES`. La identidad que prepara las tablas mediante Medallion puede tener sus propios permisos de escritura. [Gestión de permisos en Unity Catalog](https://docs.databricks.com/aws/en/data-governance/unity-catalog/manage-privileges/)
