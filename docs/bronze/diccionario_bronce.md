# Diccionario de fuentes y Bronze

Las descripciones son interpretaciones iniciales del nombre de cada campo y del contexto del laboratorio, no constituyen un diccionario oficial del sistema. Los identificadores no se consideran únicos ni íntegros hasta validarlos. No se incluyen valores de personas ni textos de registros como ejemplos.

## Representación

- CSV: ocho columnas de reclamos y once por formato de consultas, todas String en Bronze. Se conservan espacios, acentos, ceros iniciales, duplicados y textos con saltos de línea. Un campo CSV vacío es `""`, no se inventa SQL NULL ni N/A. Las líneas físicas vacías fuera de campos entrecomillados no son registros.
- SQLite: TEXT → String, INTEGER → Long, SQL NULL → null. Los valores vacíos y nulos son distintos.
- Fechas: continúan como texto, significado temporal, formatos, husos horarios y valores inválidos se revisarán en Silver. `_fecha_ingesta` es una fecha técnica, no la fecha de corte de un análisis.

## Reclamos · `reclamos.csv` → `bronze.reclamos`

Fuente UTF-8, delimitador `,`. Se observaron 5.285 registros.

| Campo | Tipo Bronze | Significado inicial |
| --- | --- | --- |
| id_reclamo | String | Identificador del reclamo. |
| id_inmobiliaria | String | Identificador declarado de la cuenta asociada. |
| fecha | String | Fecha de registro del reclamo, precisión por confirmar. |
| canal | String | Medio por el que se recibió. |
| categoria | String | Categoría asignada al reclamo. |
| texto | String | Texto original del reclamo. |
| prioridad_asignada | String | Prioridad asignada por Soporte, no es una etiqueta confiable de urgencia real. |
| fecha_resolucion | String | Fecha de resolución informada, un vacío requiere interpretación en Silver. |

## CRM · `crm_properati.sqlite`, tabla `inmobiliarias` → `bronze.inmobiliarias`

Se observaron 2.508 registros. Se preserva el SQLite completo aunque solo se extrae esta tabla.

| Campo | Tipo origen → Bronze | Significado inicial |
| --- | --- | --- |
| id_inmobiliaria | TEXT → String | Identificador declarado de la inmobiliaria. |
| razon_social | TEXT → String | Nombre o razón social registrada. |
| cuit | TEXT → String | Identificador tributario informado. |
| provincia | TEXT → String | Provincia informada para la cuenta. |
| zona | TEXT → String | Zona de referencia, alcance y normalización pendientes. |
| plan | TEXT → String | Plan registrado en la exportación, no implica disponer del historial de cambios. |
| tarifa_mensual_ars | INTEGER → Long | Tarifa mensual informada en pesos argentinos. |
| fecha_alta | TEXT → String | Fecha de alta informada. |
| fecha_baja | TEXT → String | Fecha de baja informada, conserva SQL NULL cuando está ausente. |

## Consultas · `consultas/*.csv`

Octubre–diciembre de 2025: tres archivos Windows-1252 separados por punto y coma, 153.198 registros, destino `bronze.consultas_oct_dic_2025`.

Enero–julio de 2026: siete archivos UTF-8 separados por `,`, 785.525 registros, destino `bronze.consultas_ene_jul_2026`.

Todas las columnas son String en Bronze. En Silver se unifican bajo los nombres del esquema más reciente, en minúscula. El detalle del contrato publicado y de sus reglas está en [Silver · consultas](../silver/consultas.md).

| Nombre oct–dic 2025 | Nombre ene–jul 2026 | Significado inicial |
| --- | --- | --- |
| NRO_CONSULTA | id_consulta | Identificador declarado de la consulta. |
| FECHA | fecha_hora | Momento informado de la consulta, formatos y precisión por revisar. |
| AVISO | id_aviso | Identificador declarado del aviso. |
| USUARIO | id_usuario | Identificador declarado del usuario. |
| INMOBILIARIA | id_inmobiliaria | Identificador declarado de la inmobiliaria. |
| ASESOR | id_asesor | Identificador declarado del asesor. |
| CANAL | canal | Canal de recepción. |
| MENSAJE | texto | Contenido original del mensaje. |
| SECTOR | sector_derivado | Sector al que se derivó, el contexto indica carga manual. |
| FECHA_DERIV | fecha_derivacion | Momento informado de derivación. |
| FECHA_RTA | fecha_primera_respuesta | Momento informado de respuesta, confirmar que ambos sistemas registran el mismo evento. |

## Metadatos agregados

| Campo | Tipo | Aplicación y significado |
| --- | --- | --- |
| _fuente | String | Todas: identifica reclamos.csv, crm_properati.sqlite o consultas. |
| _archivo_origen | String | Todas: ruta del archivo original dentro de `/Volumes/<catalogo>/bronze/fuentes/`. |
| _fecha_ingesta | Timestamp | Todas: instante técnico de la carga, generado en UTC. Su presentación depende del huso de la sesión. |
| _sha256_archivo | String | Todas: hash de los bytes del original como metadato informativo, no requiere un manifiesto ni genera copias. |
| _tabla_origen | String | Solo CRM: `inmobiliarias`. |
| _codificacion | String | Solo consultas: codificación usada al leer cada archivo. |

El resumen informa conteos de entrada/salida y la versión Delta escrita. La comprobación opcional de recarga compara registros de negocio entre dos versiones. Un conteo igual no demuestra por sí solo que todos los valores sean iguales al original.
