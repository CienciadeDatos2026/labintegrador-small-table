# E2 · Hallazgos para Cuentas y Retención

## Qué decisión apoyamos

La agenda ayuda a Cuentas y Retención a decidir qué inmobiliarias revisar primero. Usa la actividad histórica de cada cuenta para ordenarlas según el riesgo estimado de baja en los próximos 30 días.

## Qué encontramos

Comparamos cuatro formas de ordenar la agenda en los mismos 30 días, del 2 de junio al 1 de julio de 2026. Los modelos aprendieron con datos anteriores y cada lista tuvo diez cuentas. Ese límite de prueba toma como referencia las diez llamadas diarias que menciona un ejecutivo.

| Método | Precisión@10 media por día | Recall@10 medio por día |
| --- | ---: | ---: |
| Regla por cantidad de reclamos recientes | 33,00 % | 12,53 % |
| Regresión logística con reclamos recientes | 33,00 % | 12,53 % |
| Regresión logística con siete variables | 57,67 % | 21,41 % |
| Random Forest con siete variables | **68,00 %** | **25,32 %** |

Con Random Forest, **casi 7 de cada 10 cuentas recomendadas por día** registraron una baja en los 30 días siguientes. La agenda detectó **aproximadamente una de cada cuatro bajas** en el promedio diario. La regla de reclamos recientes y la logística simple acertaron en unas 3 de cada 10 recomendaciones y detectaron cerca del 12,5 % de las bajas.

Esto respalda la hipótesis de la ficha para el período evaluado: combinar reclamos, consultas, recencia y antigüedad ayuda a priorizar mejor que mirar solo el número reciente de reclamos. También encontramos bajas que el modelo dejó fuera, incluso cuando el texto de reclamos anteriores expresaba intención de cancelar. Esa intención no está representada en los conteos.

En Capital Federal quedaron fuera de la agenda **201 de 222 casos de baja**. Cada caso corresponde a una inmobiliaria en un día de evaluación y varias cuentas se repiten. En Neuquén y Río Negro la agenda incluyó todos los casos observados de baja. En cada una de esas dos zonas, los casos correspondían a una sola inmobiliaria. El desglose describe la cobertura de la agenda en esas fechas. [Detalle por provincia](experimentos.md#desempeño-por-provincia)

## Uso de la agenda

Elegimos Random Forest para la agenda de demostración porque detectó más bajas con los mismos diez lugares. Una baja omitida puede representar una oportunidad de contacto perdida. Una recomendación que no termina en baja ocupa tiempo y un lugar en la lista. El ejecutivo puede usar el orden sugerido para revisar las cuentas antes de decidir a quién contactar.

Los resultados describen la capacidad de priorizar bajas en el período evaluado. El impacto de las llamadas sobre la retención y los costos por plan están fuera del alcance de esta prueba.
