# Silver · Consultas

## Esquema publicado

La tabla `silver.consultas` usa los nombres del sistema más reciente, en minúscula. Los identificadores permanecen como texto para conservar ceros iniciales. `fecha_hora`, `fecha_derivacion` y `fecha_primera_respuesta` se publican como Timestamp. `fecha` es la fecha derivada de `fecha_hora`.

| Columna | Tipo Silver | Regla |
| --- | --- | --- |
| `id_consulta` | String | Se eliminan espacios externos. Es la clave candidata junto con `sistema_origen`. |
| `fecha_hora` | Timestamp | Obligatoria y parseable. |
| `fecha` | Date | Derivada de `fecha_hora`. |
| `id_aviso` | String | Se eliminan espacios externos. |
| `id_usuario` | String | Se eliminan espacios externos. |
| `id_inmobiliaria` | String | Obligatoria y sin espacios externos. |
| `id_asesor` | String | Se eliminan espacios externos. |
| `canal` | String | Se eliminan espacios externos. |
| `texto` | String | Se conserva sin modificar para mantener el contenido original. |
| `sector_derivado` | String | Se eliminan espacios externos. |
| `fecha_derivacion` | Timestamp | Opcional. Si viene informada, debe poder parsearse y no preceder la consulta. |
| `fecha_primera_respuesta` | Timestamp | Opcional. Si viene informada, debe poder parsearse y no preceder la consulta. |
| `sistema_origen` | String | `sistema_2025` o `sistema_2026`. |
| `_archivo_origen` | String | Archivo Bronze que originó la fila. |
| `_fecha_ingesta` | Timestamp | Momento de ingesta Bronze. |
| `_fecha_procesamiento_silver` | Timestamp | Momento de transformación Silver. |

Los campos vacíos de fechas opcionales se conservan como nulos. Un campo opcional no vacío que no se puede parsear se manda a cuarentena. `fila_origen` guarda en JSON todos los campos de la fila tal como estaban en su tabla Bronze, con los nombres originales.

No se exige un orden entre `fecha_derivacion` y `fecha_primera_respuesta`. El sector de derivación se carga manualmente y puede registrarse después de una respuesta; por eso, ese orden no se usa para rechazar mensajes. Cada fecha sí debe poder parsearse y no preceder a la consulta.

## Mapeo de sistemas

| Esquema antiguo 2025 | Esquema reciente 2026 y nombre publicado |
| --- | --- |
| `NRO_CONSULTA` | `id_consulta` |
| `FECHA` | `fecha_hora` |
| `AVISO` | `id_aviso` |
| `USUARIO` | `id_usuario` |
| `INMOBILIARIA` | `id_inmobiliaria` |
| `ASESOR` | `id_asesor` |
| `CANAL` | `canal` |
| `MENSAJE` | `texto` |
| `SECTOR` | `sector_derivado` |
| `FECHA_DERIV` | `fecha_derivacion` |
| `FECHA_RTA` | `fecha_primera_respuesta` |

## Duplicados y cuarentena

El perfil local del paquete encontró 1.560 IDs repetidos en los archivos de 2025 y 7.734 en los de 2026. En ambos grupos, todos los IDs repetidos correspondían a filas idénticas. No se encontraron IDs compartidos entre sistemas en este paquete.

La carga aplica una política conservadora por `(sistema_origen, id_consulta)`. Una copia exacta queda en Silver y las copias excedentes se conservan en cuarentena. Si el mismo ID tiene contenido distinto dentro del mismo sistema, todas sus variantes van a cuarentena. No se usa la fecha del evento ni la de ingesta para elegir un ganador.

La cuarentena incluye los campos comunes, los tres textos de fecha originales, `sistema_origen`, ruta y fecha de ingesta, `fila_origen` con la fila completa y `_motivos_rechazo`. Puede registrar varios motivos por fila.

El reporte comprueba `entrada = válidas + cuarentena`. Cada fila se clasifica una sola vez entre esas salidas, aunque sume varios motivos en el desglose.
