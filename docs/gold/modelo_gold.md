# Modelo Gold

## Granularidad

- `fact_reclamo`: una fila por `id_reclamo`.
- `fact_consulta`: una fila por `(sistema_origen, id_consulta)`.

Las tablas de hechos no tienen una clave surrogate propia. Se conserva la clave de negocio del evento y se comprueba que la granularidad sea única antes de publicar.

## Dimensiones y relaciones

| Dimensión | Clave y atributos principales | Asociaciones |
| --- | --- | --- |
| `dim_inmobiliaria` | `inmobiliaria_sk` (PK incremental), `id_inmobiliaria`, `razon_social`, `cuit`, `provincia`, `zona`, `plan`, `tarifa_mensual_ars`, `fecha_alta`, `fecha_baja`, `es_actual`, `version_observada_en` | 1 a muchos con cada hecho. Cada hecho apunta a una versión actual de la inmobiliaria. La columna temporal registra cuándo Silver observó esa versión. |
| `dim_canal` | `canal_sk` (PK incremental), `canal` | 1 a muchos con `fact_reclamo` y `fact_consulta`. Es una dimensión conformada con la unión de los canales observados en ambas fuentes. |
| `dim_categoria_reclamo` | `categoria_sk` (PK incremental), `categoria` | 1 a muchos con `fact_reclamo`. |
| `dim_prioridad` | `prioridad_sk` (PK incremental), `prioridad_asignada` | 1 a muchos con `fact_reclamo`. Representa la prioridad que asignó el sistema, no una etiqueta de urgencia validada. |
| `dim_fecha` | `fecha_sk` (PK incremental), `fecha`, `anio`, `trimestre`, `mes_numero`, `mes_nombre`, `semana_iso`, `dia_mes`, `dia_semana_numero`, `dia_semana_nombre`, `es_fin_de_semana` | 1 a muchos por cada rol de fecha: creación/resolución de reclamo y consulta/derivación/primera respuesta de consulta. |

Las claves de dimensiones comienzan en 1. En la primera ejecución se asignan en orden determinista; las ejecuciones posteriores conservan las claves existentes y asignan a los miembros nuevos valores consecutivos desde `MAX(SK) + 1`. Las dimensiones conservan miembros antiguos aunque ya no aparezcan en la fuente.

Las claves foráneas opcionales quedan nulas si falta el dato o no se encuentra una correspondencia. No se reserva el valor 0.

## Tablas de hechos

### `fact_reclamo`

| Campo | Tipo Delta | Uso |
| --- | --- | --- |
| `id_reclamo` | STRING | Clave de negocio y grano de la tabla. |
| `inmobiliaria_sk` | BIGINT, nullable | FK a `dim_inmobiliaria`. |
| `fecha_reclamo_sk` | BIGINT | FK a `dim_fecha`, rol de fecha del reclamo. |
| `fecha_resolucion_sk` | BIGINT, nullable | FK a `dim_fecha`, rol de fecha de resolución. |
| `canal_sk` | BIGINT, nullable | FK a `dim_canal`. |
| `categoria_sk` | BIGINT, nullable | FK a `dim_categoria_reclamo`. |
| `prioridad_sk` | BIGINT, nullable | FK a `dim_prioridad`. |
| `texto` | STRING | Texto original para consultar el caso y habilitar usos posteriores de NLP. |
| `dias_hasta_resolucion` | INT, nullable | Diferencia en días entre creación y resolución. |

### `fact_consulta`

| Campo | Tipo Delta | Uso |
| --- | --- | --- |
| `sistema_origen` | STRING | Parte de la clave de negocio compuesta. |
| `id_consulta` | STRING | Parte de la clave de negocio compuesta. |
| `inmobiliaria_sk` | BIGINT, nullable | FK a `dim_inmobiliaria`, cuando el vínculo es identificable. |
| `fecha_consulta_sk` | BIGINT | FK a `dim_fecha`, rol de consulta. |
| `fecha_derivacion_sk` | BIGINT, nullable | FK a `dim_fecha`, rol de derivación. |
| `fecha_primera_respuesta_sk` | BIGINT, nullable | FK a `dim_fecha`, rol de primera respuesta. |
| `canal_sk` | BIGINT, nullable | FK a `dim_canal`. |
| `id_aviso` | STRING, nullable | Identificador de aviso de origen. |
| `id_usuario` | STRING, nullable | Identificador de usuario de origen. |
| `id_asesor` | STRING, nullable | Identificador de asesor de origen. |
| `sector_derivado` | STRING, nullable | Sector registrado en la consulta. |
| `fecha_hora_consulta` | TIMESTAMP | Fecha y hora exactas de la consulta. |
| `fecha_hora_derivacion` | TIMESTAMP, nullable | Fecha y hora exactas de derivación. |
| `fecha_hora_primera_respuesta` | TIMESTAMP, nullable | Fecha y hora exactas de primera respuesta. |
| `segundos_hasta_primera_respuesta` | BIGINT, nullable | Tiempo entre consulta y primera respuesta. |

## Alcance y límites temporales

Las versiones de inmobiliaria se conservan en `dim_inmobiliaria`, con `es_actual` y `version_observada_en`. Como las fuentes no indican la fecha efectiva en que cambiaron el plan o la tarifa, los hechos se relacionan con la versión actual conocida. No debe interpretarse como el plan histórico vigente al momento del reclamo o consulta.

La fecha de corte de la extracción describe el paquete completo y no se repite en las filas Gold.

`fact_consulta` permite analizar volumen, canales y tiempos de atención. No demuestra calidad de prospectos ni conversión comercial. Las fechas opcionales de derivación y respuesta pueden faltar. `sector_derivado` permanece como atributo de la consulta.

El origen Silver y las transformaciones de cada dimensión y hecho se describen en [Linaje Gold](linaje_gold.md). El flujo completo, las decisiones de capas y el escenario de escalabilidad/costos están en [Arquitectura Medallion](../arquitectura_medallion.md).
