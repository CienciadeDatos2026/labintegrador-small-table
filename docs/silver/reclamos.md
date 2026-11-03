# Silver · Reclamos

## Tabla válida

`silver.reclamos` conserva el texto original del reclamo y transforma las columnas necesarias para relacionar y analizar cada caso.

| Columna | Tipo | Regla |
| --- | --- | --- |
| `id_reclamo` | STRING | Obligatoria, se quitan espacios externos. |
| `id_inmobiliaria` | STRING | Obligatoria, se quitan espacios externos. |
| `fecha` | DATE | Obligatoria y parseable; se aceptan los formatos presentes en el paquete. |
| `canal` | STRING | Se quitan espacios externos; se preserva el valor de origen. |
| `categoria` | STRING | Se quitan espacios externos; se preserva el valor de origen. |
| `texto` | STRING | Se conserva íntegro para análisis posteriores, incluido NLP. |
| `prioridad_asignada` | STRING | Se quitan espacios externos; representa la prioridad registrada por origen. |
| `fecha_resolucion` | DATE, nullable | Un vacío es válido. Si se informa, debe parsear y no ser anterior a `fecha`. |
| `_fecha_procesamiento_silver` | TIMESTAMP | Momento técnico de transformación. |
| `_archivo_origen` | STRING | Ruta de la tabla/archivo de origen en Bronze. |

Las filas con problemas se publican en `silver.reclamos_cuarentena` con los campos originales, `_motivos_rechazo ARRAY<STRING>`, `_fecha_rechazo_silver` y `_archivo_origen`.

## Duplicados

La carga no deduplica reclamos: el paquete actual no muestra IDs repetidos y no hay evidencia de que una repetición signifique una actualización. Se conserva una función de perfilado para distinguir copia exacta de conflicto si aparecen repeticiones en otra exportación; no participa en el procesamiento activo.
