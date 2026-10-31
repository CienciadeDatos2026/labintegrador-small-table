# Decisiones · E1 / Bronze

| Decisión | Alternativas | Evidencia y motivo | Consecuencia |
| --- | --- | --- | --- |
| Ingesta batch de una exportación fija. | Streaming o CDC. | Disponemos de archivos exportados, no de conexiones a sistemas vivos. | No se promete actualización continua, una nueva exportación requiere un nuevo contrato. |
| Databricks, Unity Catalog y Delta, código versionado en Git. | Procesamiento local con pandas, Polars o DuckDB. | El equipo eligió aprender Databricks y compartir almacenamiento y cómputo. | Depende de permisos, cuotas y costos de la plataforma, el volumen actual no exige Spark por tamaño. |
| Reconstruir cada tabla con `overwrite`. | Append o carga incremental. | El paquete es estático y las recargas no deben acumular filas. | Cada carga renueva metadatos. La idempotencia se evalúa sobre los campos de negocio, incluidos duplicados. |
| Un notebook coordinador y funciones por fuente en `src/medallion/bronze/`. | Notebooks independientes por fuente. | Tres fuentes batch que forman una misma capa. | `01_bronze.py` admite todas o una sola, las tablas permanecen separadas. |
| CSV como texto, sin imputación ni normalización. | Inferir fechas y números, sustituir faltantes por N/A. | Bronze debe conservar los valores de origen, hay cambios de sistema y formatos. | Campo vacío de CSV se representa como cadena vacía. Un N/A literal original se conserva. Las reglas de limpieza quedan en Silver. |
| Conservar tipos TEXT/INTEGER y NULL de SQLite. | Convertir todo a texto o usar pandas con inferencia. | Se verificó el esquema de `inmobiliarias`, pandas podría convertir enteros con faltantes a flotantes. | INTEGER se representa con Long de Spark, TEXT con String y SQL NULL con null. No se parsean fechas. |
| Extraer inicialmente solo `inmobiliarias` del CRM. | Incorporar las siete tablas del SQLite. | El alcance de E0 requiere atributos de cuenta y altas/bajas para relacionarlos con reclamos. | El SQLite completo se preserva, otras tablas requieren una justificación posterior para ingerirse. |
| Separar consultas por esquema de origen. | Renombrar/unificar columnas en Bronze. | Oct–dic 2025: punto y coma, Windows-1252 y nombres antiguos. Ene–jul 2026: `,`, UTF-8 y nuevos nombres. | Dos tablas Bronze por período. Silver deberá revisar correspondencias antes de unificarlas. |
| Leer directamente los originales del volumen. | Mantener copias automáticas versionadas y un manifiesto obligatorio. | El paquete académico es estático y ya está conservado localmente y en el volumen. | Se retiró el mecanismo de snapshots. La reconstrucción depende de conservar el paquete original, no se duplican los datos automáticamente. |
| Fallar ante archivos faltantes, errores de formato o diferencias de conteo. | Omitir registros o evolucionar el esquema automáticamente. | No se ha acordado cómo interpretar cambios de estructura. | Se informa el error, sin descartar filas silenciosamente ni implementar cuarentena. |
| Validaciones sencillas y comprobación exacta de recarga opcional. | Huellas agregadas por fila en todas las cargas. | Es suficiente para el alcance académico y facilita explicar los controles. | La carga normal verifica lectura, esquema y conteos. No afirma igualdad de contenido solo por tener igual cantidad de filas. El modo de recarga compara versiones con EXCEPT ALL en ambos sentidos, excluyendo metadatos. |

La lectura completa de CSV en Python, las comprobaciones reiteradas y SQLite en memoria son límites conocidos de este diseño. El análisis de escalabilidad y costos de E1 deberá explicar cómo cambiarlos ante ×100, no se supone que serverless elimine esos límites.


# Decisiones · E1 / Silver

| Decisión | Alternativas | Evidencia y motivo | Consecuencia |
| --- | --- | --- | --- |
| Tablas de cuarentena (`_cuarentena`) para registros con anomalías. | Filtrar/eliminar filas silenciosamente o abortar todo el pipeline. | La consigna exige explicar qué pasa con registros inválidos y reportar motivos de descarte. | El pipeline no se interrumpe por filas corruptas y se preserva trazabilidad completa para auditoría. |
| Tipado estricto de `id_reclamo` a entero (`LongType`) y fechas a `DateType`. | Mantener campos como String o usar TimestampType. | Los identificadores son numéricos y las fechas de reclamo no contienen granularidad horaria en la fuente. | Filas con identificadores no numéricos o fechas corruptas se envían a cuarentena. |
| Deduplicación por `id_reclamo` priorizando el evento más reciente. | Descartar arbitrariamente o permitir duplicados en Silver. | Un reclamo con mismo ID duplicado falsea conteos y rompe claves primarias en Gold. | Se conserva el registro más reciente y los duplicados van a cuarentena como `duplicado_id_reclamo`. |
| Preservar columna `texto` original sin alteraciones ni lematización agresiva. | Limpiar signos, pasar a minúsculas o eliminar stop words en Silver. | El texto se usará en E3 (NLP) y E4 (RAG), donde embeddings y LLMs se benefician de la puntuación y redacción original. | La limpieza textual se restringe a normalización de nulos y espacios extremos. |
| Normalización de CUIT numérico y tipado de fechas/tarifas en `inmobiliarias`. | Conservar CUIT con guiones o texto libre. | Facilita búsquedas exactas e integridad referencial con reclamos y futuras fuentes. | CUITs quedan como cadenas puras de dígitos; tarifas negativas o fechas de baja anteriores al alta van a cuarentena. |
| Unificación de `consultas` 2025 y 2026 en una sola tabla Silver. | Mantener dos tablas Silver separadas. | Silver debe entregar un esquema por entidad de negocio; las diferencias eran solo nombres de columnas por cambio de sistema. | Mapeo explícito y unívoco a nombres estándar en minúsculas, tipando `id_consulta` a Long y fechas a Timestamp/Date. |
