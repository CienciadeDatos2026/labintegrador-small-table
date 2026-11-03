# Guía breve · Silver

Silver publica registros tipados y validados a partir de Bronze. Cada entidad tiene una tabla válida y una tabla de cuarentena con filas rechazadas y todos los motivos detectados. Las tablas válidas se reconstruyen en cada ejecución, salvo `inmobiliarias`, cuyo historial observado se conserva.

| Tabla | Granularidad | Contrato principal | Reglas destacadas |
| --- | --- | --- | --- |
| `silver.reclamos` | Una fila por reclamo válido de entrada; no se deduplica automáticamente. | `id_reclamo STRING`, `id_inmobiliaria STRING`, `fecha DATE`, `canal STRING`, `categoria STRING`, `texto STRING`, `prioridad_asignada STRING`, `fecha_resolucion DATE` nullable, `_fecha_procesamiento_silver TIMESTAMP`, `_archivo_origen STRING`. | ID, inmobiliaria y fecha de creación obligatorios. Resolución vacía se permite; si existe, debe parsear y no ser anterior a la creación. El texto se conserva íntegro. |
| `silver.inmobiliarias` | Una fila por versión de negocio observada; varias filas pueden compartir ID. | `id_inmobiliaria STRING`, `razon_social STRING`, `cuit STRING`, `provincia STRING`, `zona STRING`, `plan STRING`, `tarifa_mensual_ars BIGINT`, `fecha_alta DATE`, `fecha_baja DATE` nullable, `_fecha_procesamiento_silver TIMESTAMP`, `_archivo_origen STRING`, `es_actual INT`. | Las copias exactas excedentes van a cuarentena; las filas distintas del mismo ID forman historial. `es_actual = 1` marca la versión más reciente conocida, aunque tenga fecha de baja. |
| `silver.consultas` | Una fila por `(sistema_origen, id_consulta)` válida tras retirar copias exactas redundantes. | `id_consulta STRING`, `fecha_hora TIMESTAMP`, `fecha DATE`, `id_aviso STRING`, `id_usuario STRING`, `id_inmobiliaria STRING`, `id_asesor STRING`, `canal STRING`, `texto STRING`, `sector_derivado STRING`, `fecha_derivacion TIMESTAMP` nullable, `fecha_primera_respuesta TIMESTAMP` nullable, `sistema_origen STRING`, `_archivo_origen STRING`, `_fecha_ingesta TIMESTAMP`, `_fecha_procesamiento_silver TIMESTAMP`. | Unifica nombres antiguos y recientes. Copias exactas extra van a cuarentena; si un ID se repite con contenidos distintos dentro del mismo sistema, todas sus variantes van a cuarentena. Las fechas de derivación y respuesta no se ordenan entre sí; ambas deben ser parseables y no preceder a la consulta. |

## Cuarentena y controles

Las tablas `silver.<entidad>_cuarentena` guardan la fila rechazada, procedencia y `_motivos_rechazo ARRAY<STRING>`. En consultas también se conserva `fila_origen` como JSON completo. Una fila puede tener varios motivos. El reporte de cada ejecución comprueba que las filas evaluadas queden clasificadas como válidas o en cuarentena y muestra los conteos por regla.

La carga de reclamos no elimina duplicados: la función para clasificarlos está disponible para análisis, pero no es una regla activa. En inmobiliarias, una fila idéntica se identifica sobre los campos normalizados de negocio; metadatos de carga no la convierten en otra versión. El historial SCD2 registra versiones de negocio observadas, no fechas efectivas de cambio que la fuente no proporciona.

Detalles de reglas y mapeos:

- [Reclamos](reclamos.md)
- [Inmobiliarias e historial](inmobiliarias.md)
- [Consultas y mapeo de sistemas](consultas.md)
