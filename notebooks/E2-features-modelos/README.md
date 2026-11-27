# Entrega 2 · Features y modelos

[Ficha del equipo para E2](ficha.md) · [Registro de experimentos](experimentos.md) · [Hallazgos para Cuentas y Retención](hallazgos.md)

## Solución

La solución propuesta es una agenda diaria de inmobiliarias para revisión por Cuentas y Retención. Ordena cuentas por una estimación de baja registrada en los siguientes 30 días. Es una señal para decidir qué revisar, no una afirmación de que la cuenta vaya a irse ni una definición de urgencia del reclamo.

La unidad de modelado es una inmobiliaria activa por fecha de corte diaria. La tabla se genera desde Silver porque y las ventanas de eventos se construyen directamente con sus fechas. 

## Fuentes y etiqueta

- `silver.inmobiliarias`: identidad, fecha de alta, fecha de baja y provincia descriptiva. Se filtra a `es_actual = 1`, por lo que el experimento representa el último ciclo observado por cuenta; no reconstruye ciclos históricos de reingreso. Plan y tarifa se excluyen porque no se conocen sus fechas históricas de vigencia.
- `silver.reclamos`: conteos históricos por inmobiliaria y fecha.
- `silver.consultas`: conteos históricos por inmobiliaria y fecha de consulta. Se incluyen como señal de actividad, no como prueba de conversión o calidad de prospecto.
- Etiqueta `label_baja_30d`: vale 1 si `fecha_baja` cae después del corte y dentro de los 30 días siguientes; vale 0 si el horizonte está observado y no ocurre baja. Cortes sin 30 días completos de seguimiento quedan sin etiqueta.

El fin de observación debe ser la fecha hasta la que se sabe que el extracto está completo. El parámetro `fecha_fin_observacion` permite fijarla. Si se deja vacío, el notebook usa el máximo evento observado como aproximación y lo marca como limitación; las métricas no deben presentarse como definitivas hasta confirmar esa fecha.

## Feature Engineering

Las variables se calculan con eventos fechados hasta el día de corte. Cada grupo de variables responde a una hipótesis sobre señales que Cuentas y Retención podría usar para ordenar su revisión:

| Decisión de feature engineering | Transformación implementada | Justificación para esta situación |
| --- | --- | --- |
| Variables temporales | Conteos de reclamos y consultas en ventanas móviles de 30 y 90 días; días desde el último reclamo y desde la última consulta; antigüedad de la cuenta en meses al corte. | El volumen en 30 días representa tensión o actividad reciente; compararlo con 90 días ayuda a distinguir un pico reciente de una acumulación sostenida. La recencia señala si la interacción es actual o distante. La antigüedad aporta contexto: el mismo volumen puede tener distinto significado en una cuenta nueva y en una de larga trayectoria. Las ventanas terminan en el corte y no incluyen eventos futuros. |
| Transformación de conteos | Aplicación de `log1p` a los conteos de reclamos y consultas de 30 y 90 días. | Los conteos pueden concentrarse en valores bajos y tener unos pocos valores muy altos. `log1p` conserva el orden y la información de cero, pero reduce el peso de valores extremos para que unas pocas cuentas con mucha actividad no dominen el ajuste de la regresión logística. Se conservan también los conteos originales para interpretar y ordenar la regla de referencia. |
| Imputación de recencia | Imputación por mediana de los días desde el último reclamo o consulta cuando no existe un evento previo observable; la mediana se aprende dentro del pipeline usando únicamente el entrenamiento. | Si no hubo eventos anteriores, la recencia queda indefinida, no equivale a cero días. La mediana permite que los modelos acepten esas filas sin usar información de validación para preparar el entrenamiento. La ausencia de actividad también queda reflejada en los conteos, que valen cero cuando la cobertura de la ventana está confirmada. |

No se codifican variables categóricas ni se discretizan variables numéricas: las variables predictoras elegidas son numéricas y ya representan volumen, recencia y antigüedad, y no hay una hipótesis de negocio que justifique convertirlas en categorías o intervalos. Tampoco se recortan conteos altos: pueden representar una secuencia real de reclamos relevante para retención, y `log1p` reduce su asimetría sin borrar esa señal. Si la exploración o los errores muestran que estas decisiones perjudican el ranking, se pueden evaluar como experimentos separados y registrar el resultado, no agregarlas sin medir.

La transformación y la imputación son parte de la preparación del modelo y se ajustan con entrenamiento cuando corresponde. La regla de referencia usa el conteo original de reclamos de 30 días, sin imputación, pues un conteo ausente por evento no observado se trata como cero solo dentro del período de cobertura confirmado.

No se usan la fecha de baja, la fecha de resolución, los tiempos finales de atención, prioridad de Soporte, plan ni tarifa como predictores. La baja se utiliza únicamente para construir la etiqueta futura. Plan y tarifa se excluyen porque las tablas disponibles no informan sus fechas históricas de vigencia.

La fuente local de reclamos empieza el 10-abr-2025 y la de consultas el 01-oct-2025. Para no convertir períodos sin archivo de consultas en ceros ni usar ventanas parciales, el panel comienza cuando ambas fuentes tienen 90 días observados (29-dic-2025 en el paquete actual); en cuentas dadas de alta después, comienza en su fecha de alta. Por esta decisión no se modela el tramo inicial anterior a esa cobertura común.

## Línea base y modelos

No se documentó una regla operativa actual de priorización en el escenario. Por eso, se utiliza como **regla de referencia propuesta**, no como práctica vigente, ordenar por cantidad de reclamos en los últimos 30 días. Además, incluye un **modelo simple de ML** (regresión logística con solo `log1p_reclamos_30d`) como referencia aprendida. Ambos se comparan con:

1. Regresión logística simple, con una variable, imputación mediana y escalado.
2. Regresión logística completa, con siete variables, imputación mediana y escalado.
3. Random Forest, con siete variables, imputación mediana y variables sin escalado.

Todos los métodos usan las mismas fechas y el mismo ranking top-k. En la corrida documentada, el entrenamiento cubrió 125 días hasta el 02-may-2026; se dejó un embargo de 30 días (03-may a 01-jun) y se validó con los 30 cortes del 02-jun al 01-jul-2026. El embargo corresponde al horizonte de la etiqueta y evita que las ventanas futuras de las etiquetas de entrenamiento se solapen con la validación.

## Métricas

- `precision@k` macro diaria: promedio, por fecha, de la fracción de las primeras k cuentas que registran una baja dentro del horizonte.
- `recall@k` macro diaria: promedio entre las fechas con bajas de la fracción de bajas observadas que entran en esas primeras k.

Se usa k=10 como agenda diaria experimental, tomando como referencia las diez llamadas por día que menciona un ejecutivo en la situación. La implementación genera diez recomendaciones por fecha para el ranking global evaluado; no distribuye las cuentas entre ejecutivos ni representa la capacidad total del equipo.

El objetivo de la etiqueta es detectar una baja registrada en los 30 días posteriores al corte. Una baja que ocurre y queda fuera del top 10 es una **baja no priorizada**: puede representar una oportunidad de contacto perdida y la posible pérdida de ingresos recurrentes, por lo que usamos `recall@10` como criterio inicial para medir cuántas bajas detecta la agenda. Una **falsa alarma** es una cuenta recomendada que no registra una baja en ese horizonte; no implica que el reclamo no fuera importante ni que contactarla fuera inútil, pero el contacto ocupa tiempo y un espacio limitado que podría destinarse a otra cuenta. `precision@10` mide qué proporción de la agenda termina con una baja observada y sirve como control de ese uso de capacidad.

No tenemos importes de suscripciones por cuenta, costos de llamadas/ofertas ni capacidad total confirmada. Además, sin vigencia histórica del plan no podemos ponderar de forma fiable el ingreso en riesgo. Por eso no afirmamos que este balance sea el óptimo económico: `recall@10` es una hipótesis operativa fundada en el costo potencial de perder ingreso recurrente, y `precision@10` hace visible la carga de falsas alarmas. El modelo ganador y el top 10 son provisionales hasta contrastar esos supuestos con el área.

## Cómo ejecutar

1. Confirmar que las tablas Silver de E1 estén actualizadas en el catálogo de Databricks.
2. Abrir `riesgo_baja.py` y ejecutarlo como workflow desde la extensión Databricks.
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
