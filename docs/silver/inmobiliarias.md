# Silver · Inmobiliarias

## Esquema publicado

La tabla `silver.inmobiliarias` conserva las filas distintas de la exportación CRM, con tipos y valores normalizados. Una repetición de `id_inmobiliaria` puede representar otro período de alta o una nueva versión observada; por sí sola no se considera duplicado.

| Columna | Tipo Silver | Regla |
| --- | --- | --- |
| `id_inmobiliaria` | String | Obligatoria, sin espacios externos. Clave de negocio; puede aparecer en varias filas históricas. |
| `razon_social` | String | Obligatoria y sin espacios externos. |
| `cuit` | String | Se quitan guiones; se exige una estructura de 11 dígitos. No se valida el dígito verificador porque los datos son ficticios. |
| `provincia` | String | Se quitan espacios externos. |
| `zona` | String | Se quitan espacios externos. |
| `plan` | String | Se quitan espacios externos. |
| `tarifa_mensual_ars` | Long | Se convierte a entero; valores nulos, no numéricos o negativos van a cuarentena. |
| `fecha_alta` | Date | Obligatoria y parseable. |
| `fecha_baja` | Date, nullable | Puede estar vacía. Si se informa, debe parsearse y no ser anterior a `fecha_alta`. |
| `_fecha_procesamiento_silver` | Timestamp | Momento en que Silver observó esa versión de negocio. |
| `_archivo_origen` | String | Ruta de Bronze que originó la fila. |
| `es_actual` | Integer | `1` para la versión más reciente conocida del ID; `0` para las demás. Puede ser `1` aunque `fecha_baja` esté informada. |

## Duplicados e historial

La comparación de duplicados usa los campos de negocio ya normalizados: ID, razón social, CUIT, provincia, zona, plan, tarifa y fechas de alta/baja. De cada grupo de copias iguales una fila queda en Silver y las copias excedentes van a `silver.inmobiliarias_cuarentena` con el motivo `copia_exacta_repetida`.

Las filas distintas del mismo ID se conservan. Por ejemplo, un registro dado de baja y otro posterior con nueva fecha de alta permanecen en Silver. `es_actual = 1` marca el de mayor `fecha_alta`, aunque tenga `fecha_baja`; no equivale a “cuenta activa”.

En ejecuciones posteriores, una fila ya observada no se vuelve a agregar. Si cambia alguno de sus campos de negocio, se agrega la nueva observación y la anterior permanece en el historial. Las filas que dejan de aparecer en la entrada no se eliminan ni se interpretan como bajas.

Para determinar `es_actual`, Silver ordena primero por fecha de alta y luego por fecha de observación. Si dos filas distintas empatan también en esos criterios y en fecha de baja, el proceso falla con un mensaje para revisar la ambigüedad; no elige una fila arbitrariamente ni la manda a cuarentena.

El reporte de calidad clasifica las filas de esta ejecución: válidas más cuarentena debe igualar el número de filas entrantes. Las válidas pueden incluir versiones históricas de ejecuciones anteriores, por lo que el reporte usa el conteo de filas válidas de la entrada actual.
