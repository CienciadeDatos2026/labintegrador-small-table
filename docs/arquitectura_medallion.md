# Arquitectura de datos · Entrega 1

## Flujo

![Diagrama de arquitectura Medallion de izquierda a derecha, con relaciones 1 a muchos entre dimensiones y hechos Gold](arquitectura_medallion.svg)

El volumen `/Volumes/<catalogo>/bronze/fuentes` es la zona de aterrizaje (*staging*): allí se cargan los archivos originales antes de leerlos a Bronze. Es una etapa de almacenamiento previo, no una cuarta capa Medallion. Los notebooks `01_bronze.py`, `02_silver.py` y `03_gold.py` permiten ejecutar cada capa por separado. `04_pipeline_completo.py` llama al orquestador `src/medallion/pipeline.py`, que ejecuta Bronze → Silver → Gold en una misma corrida y se detiene si una etapa falla. Las capas se escriben como tablas Delta en los esquemas `bronze`, `silver` y `gold` del catálogo elegido.

## Por qué esta arquitectura

- La entrega es una carga batch de un paquete fijo; no hay una fuente viva ni requisito de latencia continua que justifique streaming o CDC.
- Bronze separa la captura de la interpretación: mantiene tablas por fuente y por formato de consultas, con valores de negocio sin limpieza.
- Silver tipa y valida cada entidad; aparta filas inválidas en cuarentena con su contenido y motivos. Unifica los dos esquemas de consultas. En inmobiliarias conserva versiones distintas del mismo ID y distingue la última observación conocida.
- Gold expone dos granos de evento separados (`fact_reclamo` y `fact_consulta`) y dimensiones compartidas cuando el significado es común, como inmobiliaria, canal y fecha.
- Delta y Unity Catalog permiten almacenar tablas con transacciones y gobernar el acceso; el código queda versionado en Git, mientras que datos y tablas residen en Databricks.

El diseño sigue el flujo ascendente Bronze → Silver → Gold: cada capa añade contrato y significado a la anterior. Las salidas Gold no sustituyen a Silver, que sigue siendo la capa reutilizable para futuros análisis.

## Escalabilidad ×100

El paquete de entrada ocupa aproximadamente **275,6 MB (262,8 MiB)** según los tamaños de los doce archivos mostrados en la verificación de carga. A ×100 serían aproximadamente **27,6 GB** de entrada, antes de contar tablas Delta, archivos de trabajo y metadatos. La ejecución actual fue validada con el paquete original; no se ha medido el tiempo ni el costo a ×100.

Los principales límites actuales son la lectura y perfilado completo de CSV en Python antes de Spark y la lectura de SQLite con una copia temporal/filas en memoria del driver. Con un paquete cien veces mayor habría que:

1. Medir duración, memoria del driver, volumen Delta escrito y cuotas en una ejecución representativa.
2. Cambiar los lectores Python de CSV a lectura distribuida en Spark, conservando explícitamente dialecto, encoding, esquema y controles de registros.
3. Evitar cargar toda la tabla SQLite en memoria del driver; extraer por lotes o convertir una vez la tabla origen a un formato columnar distribuido.
4. Revisar particionamiento y tamaño de archivos para evitar demasiados archivos pequeños; particionar solo si el volumen y las consultas lo justifican.
5. Recién si aparece una fuente cambiante o cargas frecuentes, evaluar incremental/CDC. El paquete actual es estático, por eso las capas válidas se reconstruyen y no se acumulan a ciegas.
6. Automatizar y medir el flujo con Jobs/pipelines si la frecuencia o el costo manual lo justifican; serverless no elimina los límites de memoria, lectura ni cuotas.

## Estimación de cómputo y almacenamiento

**Entorno usado:** Databricks Free Edition con cómputo serverless y almacenamiento predeterminado. La edición se ofrece sin costo y con cuotas de uso; la documentación indica que incluye cómputo serverless y almacenamiento predeterminado. Para este laboratorio, el costo directo de plataforma/cómputo y del almacenamiento predeterminado es **USD 0**, sujeto a las condiciones y cuotas vigentes de Free Edition. No es una estimación aplicable a una cuenta paga ni una garantía de disponibilidad.

**Tamaño medido:** 275.560.385 bytes (275,6 MB decimales) de archivos fuente: `reclamos.csv`, `crm_properati.sqlite` y diez CSV de consultas. Es solo el paquete original, no el tamaño real del almacenamiento Delta. Las tablas Bronze, Silver, Gold y cuarentenas pueden ocupar más; la cantidad real debe consultarse en Databricks después de una ejecución.

Para comparar con un despliegue pago, estimar por separado:

- **Cómputo Databricks:** `DBU consumidas × tarifa por DBU de la SKU, región y modalidad` (o la tarifa serverless publicada para el producto). Para esta ejecución no se dispone de una factura/consumo DBU con la que calcular un importe productivo.
- **Almacenamiento cloud:** `GB-mes realmente almacenados × tarifa del proveedor, región y clase de almacenamiento`, más solicitudes y transferencia si aplican. Los precios dependen del proveedor y la región, que no forman parte de la configuración Free Edition del equipo.

Por eso no asignamos un costo ficticio a un despliegue pago. La calculadora oficial de Databricks permite estimar cómputo por producto; los costos de almacenamiento e infraestructura dependen del proveedor cloud. Para medir el footprint Delta se puede consultar `DESCRIBE DETAIL <catalogo>.<esquema>.<tabla>` y sumar `sizeInBytes` de las tablas, evitando contar dos veces fuentes y réplicas.

## Referencias

- [Databricks Free Edition: descripción y almacenamiento predeterminado](https://docs.databricks.com/aws/en/getting-started/free-edition)
- [Limitaciones y cuotas de Free Edition](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)
- [Precios y calculadora de Databricks](https://www.databricks.com/product/pricing)
- [Calculadora de precios por producto](https://www.databricks.com/product/pricing/product-pricing/instance-types)
