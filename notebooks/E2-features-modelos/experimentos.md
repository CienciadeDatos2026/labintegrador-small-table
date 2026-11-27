# E2 · Registro de experimentos

## Protocolo de evaluación

**Hipótesis de aplicación:** la actividad reciente de reclamos y consultas contiene señales asociadas a una baja en los 30 días siguientes y permite ordenar mejor una lista acotada de cuentas.

**Referencias de comparación.** La primera referencia es una regla propuesta que ordena por número de reclamos en los últimos 30 días. La segunda es una regresión logística que usa solo `log1p_reclamos_30d`. Los pasos de imputación y escalado se ajustan con los datos de entrenamiento.

**Unidad y etiqueta.** Cada observación representa una inmobiliaria activa en un día de corte. La etiqueta indica si registró una baja en los 30 días siguientes. Los cortes sin seguimiento completo quedan sin etiqueta.

**Cobertura de variables:** el paquete de reclamos comienza el 10-abr-2025 y las consultas el 01-oct-2025. Los cortes evaluables empiezan el 29-dic-2025. Los eventos anteriores disponibles alimentan las ventanas históricas y la recencia. Para una cuenta que empieza después, el panel comienza en su alta porque no puede tener eventos anteriores a ella.

**Partición temporal de la corrida:** se entrenó con 125 días de cortes, hasta el **02-may-2026** inclusive. Se excluyeron del entrenamiento los 30 días siguientes (**03-may a 01-jun**) como embargo, porque las etiquetas miran bajas a 30 días. La validación usa los 30 cortes del **02-jun al 01-jul-2026** inclusive. Así, el entrenamiento solo usa cortes anteriores al bloque de validación y sus etiquetas no se extienden dentro de ese bloque. La validación queda al final del período con seguimiento completo.

**Criterio de decisión y costo de errores.** Una **baja omitida** ocurre cuando una cuenta queda fuera de las diez primeras recomendaciones y luego registra una baja dentro del horizonte. Representa una oportunidad de contacto perdida y una posible pérdida de ingresos recurrentes. Por eso usamos el recall@10 como criterio de selección. Una **falsa alarma** ocurre cuando una cuenta recomendada pasa los 30 días sin registrar una baja. La llamada ocupa tiempo y un lugar que podría destinarse a otra cuenta. La precisión@10 mide el uso de esa capacidad. La evaluación compara la detección de bajas con un límite fijo de llamadas y deja fuera los costos monetarios.

**Límite de la agenda evaluada.** El escenario menciona diez llamadas diarias por ejecutivo. Tomamos ese número como límite experimental y evaluamos un único top 10 general por fecha. La distribución de llamadas entre ejecutivos queda fuera del experimento.

**Métricas.** La precisión@10 diaria divide las bajas capturadas por las diez cuentas recomendadas. El recall@10 diario divide las bajas capturadas por todas las bajas observadas para ese corte. Reportamos la precisión promedio de los días evaluados y el recall promedio de los días con bajas.

## Registro

Se volvió a ejecutar el notebook en Databricks con el panel corregido. El primer corte sigue siendo el **29-dic-2025**. El historial previo se incorpora antes de calcular los conteos y la recencia. La corrección conservó las filas y etiquetas de los conjuntos de evaluación. Cambiaron las variables disponibles para cada corte.

El entrenamiento tuvo **125 días**, **250.360 filas** y **6.512 positivos**. La validación, del **02-jun al 01-jul-2026**, tuvo **30 días**, **58.370 filas** y **798 positivos**. El embargo fue del **03-may al 01-jun**. Los positivos son observaciones inmobiliaria-corte, de modo que una misma baja puede contar en varios días.

El fin de observación usado fue **31-jul-2026**. El notebook lo infirió de la fecha máxima observada y coincide con la cobertura indicada en [la documentación del paquete](../../data/README.md). Para reproducir el corte, se puede fijar `fecha_fin_observacion=2026-07-31`.

| Experimento / hipótesis | Cambio respecto a la regla | Precisión@10 macro | Recall@10 macro | Decisión |
| --- | --- | ---: | ---: | --- |
| Más reclamos recientes concentran bajas próximas. | Regla propuesta que ordena por reclamos en 30 días. | 33,00 % | 12,53 % | Conservar como referencia de negocio. |
| Un modelo con el volumen reciente puede mejorar la regla. | Regresión logística simple con `log1p_reclamos_30d`. | 33,00 % | 12,53 % | Dio las mismas métricas que la regla. Conservar como referencia de ML. |
| Recencia, volumen y antigüedad aportan señal combinada. | Regresión logística con siete variables, imputación y escalado ajustados con entrenamiento. | 57,67 % | 21,41 % | Superó las dos referencias simples. |
| Un modelo de árboles puede aprovechar mejor la combinación de variables. | Random Forest con las mismas siete variables y partición. | **68,00 %** | **25,32 %** | Seleccionado para la agenda de demostración. |

Random Forest pasó de **61,00 % a 68,00 %** de precisión y de **22,42 % a 25,32 %** de recall tras la corrección. Con el panel corregido, cerca de **7 de cada 10 cuentas recomendadas por día** registraron una baja dentro del horizonte. La agenda capturó **aproximadamente una de cada cuatro bajas** en el promedio diario.

## Errores y segmentos

Estos cinco casos quedaron fuera de la agenda del día y registraron una baja dentro del horizonte. Los puestos y conteos salen de la corrida corregida. La evidencia textual se revisó en los reclamos anteriores a cada corte. El modelo recibe conteos, recencia y antigüedad. Las interpretaciones describen señales que podrían ser útiles y dejan abierta la causa de cada baja.

| Corte | Inmobiliaria | Puesto | Reclamos en 30 / 90 días | Evidencia previa e interpretación |
| --- | --- | ---: | ---: | --- |
| 2026-06-04 | INM-00673 | 16 | 1 / 3 | El 5 de mayo anunció intención de cancelar y el 21 de mayo volvió a plantear que evaluaba irse por la calidad de las consultas. La primera señal quedó fuera de la ventana de 30 días. El modelo recibe el volumen y la recencia de los contactos, por lo que las amenazas explícitas no influyen directamente en la posición. |
| 2026-06-07 | INM-01759 | 40 | 2 / 2 | El 14 de mayo informó que llevaba una semana sin respuesta y que pagaba el plan más caro. El 1 de junio reportó una publicación en conflicto con su exclusividad. El conteo registra dos reclamos, pero no refleja la demora relatada, el valor de la cuenta ni el motivo del reclamo. |
| 2026-06-07 | INM-01744 | 43 | 0 / 2 | En abril reclamó dos veces por facturación incorrecta y planteó dar de baja el servicio. Ambas interacciones estaban en la ventana de 90 días y fuera de la de 30. La recencia baja y la ausencia de una variable de intención ayudan a entender qué información tenía el modelo. |
| 2026-06-08 | INM-01145 | 491 | 0 / 1 | El reclamo más reciente era del 4 de abril, por notificaciones de consultas que no llegaban. Figuraba resuelto desde el 6 de abril. Habían pasado 65 días desde el contacto. La actividad de reclamos reciente era escasa, aunque la inmobiliaria se dio de baja el día siguiente al corte. |
| 2026-06-11 | INM-02113 | 228 | 1 / 1 | El 25 de mayo señaló que algunas consultas llegaban sin datos de contacto. El reclamo figuraba resuelto el 28 de mayo. La variable refleja un reclamo en ambas ventanas, pero el motivo y el estado de resolución no forman parte del puntaje. |

### Desempeño por provincia

Se evaluó el **top 10 general de cada día** sobre las 23 zonas de la validación. Los conteos del ranking se tomaron de la salida de Databricks. Los totales de bajas y de cuentas distintas con baja se reconstruyeron desde el CRM aplicando los mismos cortes y la misma etiqueta a 30 días. La reconstrucción coincide con las **58.370 filas y 798 observaciones positivas** de la validación. El recall provincial divide las capturadas por las observadas acumuladas en cada zona. La métrica general usa el promedio de los porcentajes diarios.

| Provincia o zona | Recomendaciones | Bajas observadas | Capturadas | Omitidas | Falsas alarmas | Cuentas distintas recomendadas | Cuentas distintas con baja | Recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Córdoba | 52 | 42 | 26 | 16 | 26 | 2 | 3 | 61,90 % |
| Capital Federal | 48 | 222 | 21 | 201 | 27 | 3 | 14 | 9,46 % |
| Bs.As. G.B.A. Zona Oeste | 41 | 66 | 22 | 44 | 19 | 3 | 4 | 33,33 % |
| Buenos Aires Costa Atlántica | 35 | 123 | 35 | 88 | 0 | 4 | 9 | 28,46 % |
| Neuquén | 30 | 19 | 19 | 0 | 11 | 1 | 1 | 100,00 % |
| Río Negro | 30 | 23 | 23 | 0 | 7 | 1 | 1 | 100,00 % |
| Santa Fe | 26 | 76 | 26 | 50 | 0 | 3 | 5 | 34,21 % |
| Bs.As. G.B.A. Zona Norte | 20 | 129 | 14 | 115 | 6 | 1 | 7 | 10,85 % |
| Mendoza | 9 | 19 | 9 | 10 | 0 | 1 | 1 | 47,37 % |
| Bs.As. G.B.A. Zona Sur | 9 | 79 | 9 | 70 | 0 | 1 | 6 | 11,39 % |
| Otras 13 zonas | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |

En total hubo **300 recomendaciones**, de las cuales **204** registraron una baja dentro de su horizonte y **96** no la registraron. Quedaron fuera **594 observaciones positivas**. Estos conteos corresponden a inmobiliaria y fecha, así que incluyen repeticiones. En Capital Federal quedaron fuera **201 de 222** observaciones positivas. Neuquén y Río Negro alcanzaron el 100 % de recall con observaciones repetidas de **una sola inmobiliaria con baja en cada zona**. Esos porcentajes son descriptivos de esta corrida y requieren más casos para comparar zonas. Cuando una zona tuvo cero bajas observadas, el recall quedó vacío.

## Resultado y decisión final

Los dos modelos con siete variables ordenaron mejor las bajas que las referencias de un solo conteo. Random Forest obtuvo **68,00 % de precisión@10** y **25,32 % de recall@10**. La regresión logística completa obtuvo **57,67 %** y **21,41 %**, respectivamente. Elegimos Random Forest para armar la agenda de demostración porque detectó más bajas con el mismo límite de contactos.

La evaluación cubre un solo bloque temporal y mide el orden de la agenda. Su alcance se limita a la detección histórica de bajas. Los puntajes se usan para ordenar las cuentas y la prueba no mide el impacto de las llamadas ni el costo económico por plan.
