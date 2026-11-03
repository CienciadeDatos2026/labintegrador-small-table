# Linaje · Tablas Gold

Las tablas Gold se reconstruyen desde Silver. Las claves surrogate existentes se conservan y los miembros nuevos reciben claves consecutivas; las dos tablas de hechos se sobrescriben a partir de su granularidad de negocio.

## Dimensiones

| Destino Gold | Origen Silver | Transformaciones principales |
| --- | --- | --- |
| `dim_inmobiliaria` | `silver.inmobiliarias` | Proyecta atributos de cuenta, convierte tarifa a `DECIMAL(18,2)`, conserva `fecha_alta`, `fecha_baja` y `es_actual`, y renombra `_fecha_procesamiento_silver` a `version_observada_en`. Cada versión observada de una inmobiliaria constituye un miembro. |
| `dim_canal` | `silver.reclamos.canal` y `silver.consultas.canal` | Une ambos conjuntos, aplica minúsculas y trim, elimina nulos/vacíos y conserva valores distintos. Es una dimensión conformada para los dos hechos. |
| `dim_categoria_reclamo` | `silver.reclamos.categoria` | Quita espacios externos y conserva categorías distintas no vacías. |
| `dim_prioridad` | `silver.reclamos.prioridad_asignada` | Quita espacios externos y conserva valores distintos no vacíos. Representa prioridad de origen. |
| `dim_fecha` | Fechas de reclamos (`fecha`, `fecha_resolucion`) y consultas (`fecha`, `fecha_derivacion`, `fecha_primera_respuesta`) | Convierte valores a fecha, une los roles, elimina nulos y fechas repetidas, y deriva atributos de calendario. |

## Hechos

| Destino Gold | Origen Silver | Enlaces y medidas |
| --- | --- | --- |
| `fact_reclamo` | `silver.reclamos` | Conserva una fila por `id_reclamo`; enlaza inmobiliaria actual, fecha de reclamo, fecha de resolución, canal, categoría y prioridad. Conserva `texto` y calcula `dias_hasta_resolucion` con `datediff` cuando hay resolución. |
| `fact_consulta` | `silver.consultas` | Conserva una fila por `(sistema_origen, id_consulta)`; enlaza inmobiliaria actual, fecha de consulta, derivación, primera respuesta y canal. Mantiene IDs de aviso/usuario/asesor, sector y timestamps originales. Calcula `segundos_hasta_primera_respuesta` como diferencia entre la primera respuesta y la consulta en segundos; queda nulo si no hay respuesta. |

## Reglas de relación y límites

- Cada hecho apunta a cero o una fila de dimensión por cada FK; una fila de dimensión puede estar relacionada con muchas filas de hechos (1 a muchos).
- Para inmobiliaria, los hechos enlazan la versión marcada actualmente por Silver. La fuente no aporta fechas efectivas históricas de cambios de plan o tarifa, así que el enlace no afirma cuál era el plan vigente al momento del evento.
- Las fechas opcionales sin dato no tienen FK de fecha. No se crea una fila “desconocido” con clave 0.
- `dim_canal` combina etiquetas iguales tras normalizar espacios y mayúsculas/minúsculas; no fuerza equivalencias semánticas entre etiquetas diferentes.
- No se agrega una vista agregada ni se cambia el grano. Los análisis agregados pueden construirse después según las preguntas de negocio.
