# Entrega 2 · Features y modelos

## Aplicación

La aplicación propuesta es una agenda diaria de inmobiliarias para revisión por Cuentas y Retención. Ordena cuentas por una estimación de baja registrada en los siguientes 30 días. Es una señal para decidir qué revisar, no una afirmación de que la cuenta vaya a irse ni una definición de urgencia del reclamo.

La unidad de modelado es una inmobiliaria activa por fecha de corte diaria. La tabla se genera desde Silver porque E2 permite usar Gold o Silver y las ventanas de eventos se construyen directamente con sus fechas. No se escribe ni modifica ninguna tabla de Medallion.

## Fuentes y etiqueta

- `silver.inmobiliarias`: identidad, fecha de alta, fecha de baja y provincia descriptiva. Se filtra a `es_actual = 1`, por lo que el experimento representa el último ciclo observado por cuenta; no reconstruye ciclos históricos de reingreso. Plan y tarifa se excluyen porque no se conocen sus fechas históricas de vigencia.
- `silver.reclamos`: conteos históricos por inmobiliaria y fecha.
- `silver.consultas`: conteos históricos por inmobiliaria y fecha de consulta. Se incluyen como señal de actividad, no como prueba de conversión o calidad de prospecto.
- Etiqueta `label_baja_30d`: vale 1 si `fecha_baja` cae después del corte y dentro de los 30 días siguientes; vale 0 si el horizonte está observado y no ocurre baja. Cortes sin 30 días completos de seguimiento quedan sin etiqueta.

El fin de observación debe ser la fecha hasta la que se sabe que el extracto está completo. El parámetro `fecha_fin_observacion` permite fijarla. Si se deja vacío, el notebook usa el máximo evento observado como aproximación y lo marca como limitación; las métricas no deben presentarse como definitivas hasta confirmar esa fecha.

## Feature engineering

Las variables se calculan con eventos fechados hasta el día de corte:

- reclamos y consultas en ventanas móviles de 30 y 90 días;
- días desde el último reclamo y la última consulta;
- antigüedad de la cuenta en meses al corte;
- transformación `log1p` de conteos para reducir asimetría;
- imputación por mediana de valores de recencia ausentes, ajustada solo con entrenamiento.

Estas recetas corresponden a agregación temporal, variables de fecha, transformación de variables numéricas e imputación. No se usan la fecha de baja, la fecha de resolución, los tiempos finales de atención, prioridad de Soporte, plan ni tarifa como predictores.

La fuente local de reclamos empieza el 10-abr-2025 y la de consultas el 01-oct-2025. Para no convertir períodos sin archivo de consultas en ceros ni usar ventanas parciales, el panel comienza cuando ambas fuentes tienen 90 días observados (29-dic-2025 en el paquete actual); en cuentas dadas de alta después, comienza en su fecha de alta. Por esta decisión, E2 no modela el tramo inicial anterior a esa cobertura común.

## Línea base y modelos

No se documentó una regla operativa actual de priorización en el escenario. Por eso, el notebook declara como **regla de referencia propuesta**, no como práctica vigente, ordenar por cantidad de reclamos en los últimos 30 días. Además, incluye un **modelo simple de ML** (regresión logística con solo `log1p_reclamos_30d`) como referencia aprendida. Ambos se comparan con:

1. Regresión logística simple, con una variable, imputación mediana y escalado.
2. Regresión logística completa, con siete variables, imputación mediana y escalado.
3. Random Forest, con siete variables, imputación mediana y variables sin escalado.

Todos los métodos usan las mismas fechas y el mismo ranking top-k. El bloque final de fechas maduras se reserva como validación temporal, y se requieren al menos 30 días previos para entrenamiento. Se deja un embargo del horizonte de etiqueta para impedir que las bajas futuras usadas en entrenamiento se solapen con validación.

## Métricas

- `precision@k` macro diaria: fracción de las primeras k cuentas que registran una baja dentro del horizonte.
- `recall@k` macro en días con bajas: fracción de bajas observadas que entran en esas primeras k.

Se usa k=10 como agenda diaria de demostración, conforme a las diez llamadas por ejecutivo mencionadas en la situación. No representa la capacidad total del equipo, cuyo número de ejecutivos no está especificado. Ambas métricas deben reportarse porque hay un costo tanto por falsas alarmas como por bajas no detectadas.

## Cómo ejecutar

1. Confirmar que las tablas Silver de E1 estén actualizadas en el catálogo de Databricks.
2. Abrir `01_riesgo_baja.py` y ejecutarlo como workflow desde la extensión Databricks.
3. Informar el catálogo si no coincide con el actual.
4. Completar `fecha_fin_observacion` con la fecha de cobertura comprobada del paquete; dejar vacío activa el modo diagnóstico aproximado.
5. Revisar la viabilidad temporal, métricas, errores y segmentos que imprime el notebook.

Si faltan días o clases para entrenar y validar, el notebook informa que no hay evidencia suficiente y no inventa métricas. Si el modelo llega a ejecutarse, inspeccionar cinco errores (o todos los disponibles si hay menos), consultar los textos de los reclamos anteriores al corte y redactar explicaciones anonimizadas en `experimentos.md` / resumen de hallazgos.

## Límites

- La cobertura temporal real de la exportación debe confirmarse antes de etiquetar negativos.
- Los datos no informan fechas efectivas históricas de cambios de plan y tarifa.
- Las bajas no prueban que un reclamo o una demora las haya causado.
- La prioridad de Soporte no es una etiqueta independiente de urgencia.
- La agenda prioriza cuentas para revisión; no automatiza ofertas ni reemplaza el criterio de Cuentas.

Ver el protocolo y la plantilla de registro en [`experimentos.md`](experimentos.md).
