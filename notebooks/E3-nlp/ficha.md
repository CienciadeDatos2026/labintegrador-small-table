# Ficha del equipo · Entrega 3

| Equipo | Situación | Área |
| --- | --- | --- |
| Small-Table | 7 · Reclamos urgentes de inmobiliarias | Cuentas y Retención |

## Decisión que apoya la entrega

Cuentas y Retención necesita decidir a qué inmobiliarias contactar primero cada mañana. La E3 evalúa si el contenido de los reclamos de Soporte mejora el ranking de riesgo de baja de la E2, que ya usaba el volumen y la recencia de reclamos y consultas, además de la antigüedad de la cuenta.

La unidad de análisis es una inmobiliaria activa en una fecha de corte. El ranking prioriza hasta diez cuentas por día según su riesgo de registrar una baja en los 30 días siguientes.

## Fuentes y preparación

| Fuente | Uso |
| --- | --- |
| `silver.reclamos` | Texto libre de Soporte y variables de volumen y recencia de reclamos. |
| `silver.inmobiliarias` | Identificación de cuentas activas, antigüedad y fecha de baja para construir la etiqueta. |
| `silver.consultas` | Variables de volumen y recencia de consultas de la E2. |

La corrida procesó **5.285 reclamos de 1.931 inmobiliarias**. Para cada cuenta y corte se reunieron los reclamos de los últimos 90 días, incluido el día del corte. Se normalizó el texto, se enmascararon correos, teléfonos, enlaces y posibles nombres, y se usó una sola copia de cada texto normalizado idéntico dentro de cada ventana. Las cuentas sin texto también se incluyeron en la comparación.

## Comparación y resultados

Comparamos el Random Forest de E2 con dos variantes que sumaron, por separado, reglas de texto o TF-IDF a las siete variables tabulares. Las reglas detectaron intención de baja, facturación o tarifas, consultas, demoras de Soporte y urgencia. TF-IDF usó un vocabulario de hasta 1.000 términos ajustado solo con datos de entrenamiento.

Los tres modelos usaron la misma partición temporal de E2, con 30 días de separación entre entrenamiento y validación. La validación abarcó del **2 de junio al 1 de julio de 2026**. La precisión@10 mide qué proporción de las cuentas priorizadas se dio de baja en el plazo. El recall@10 mide qué proporción de las bajas de cada corte quedó en el top 10. Ambas métricas se promediaron por día.

| Modelo | Precisión@10 | Recall@10 |
| --- | ---: | ---: |
| Random Forest de E2 | 68,00 % | 25,32 % |
| Random Forest + reglas | **72,00 %** | **26,63 %** |
| Random Forest + TF-IDF | 70,67 % | 26,50 % |

Las dos variantes mejoraron el ranking en la corrida. Las reglas obtuvieron el mejor resultado, con **4 puntos porcentuales más de precisión@10** y **12 aciertos adicionales** a lo largo de los 30 cortes diarios respecto de E2.

## Hallazgos y alcance

- En entrenamiento, «sin respuesta» apareció en el **15,10 %** de las filas con baja y en el **0,60 %** de las filas sin baja. Las ventanas diarias se solapan, por lo que una misma cuenta puede aparecer en varios cortes.
- En un caso, una cuenta que había planteado cancelar por un problema de facturación pasó del puesto 15 al 3 y se dio de baja 30 días después del corte. En las cuatro falsas alarmas revisadas, las bajas ocurrieron entre 32 y 45 días después, fuera del horizonte evaluado.
- La normalización conservó errores de tipeo y el enmascarado de posibles nombres ocultó palabras comunes en algunos mensajes. Los resultados corresponden a un período de validación y miden el desempeño del ranking. El efecto de las llamadas sobre la retención queda fuera de esa medición.

El detalle de los hallazgos y los pasos para reproducir la corrida en Databricks están en el [informe de E3](README.md). El [notebook de evaluación](02_riesgo_baja_nlp.py) ejecuta el flujo completo.
