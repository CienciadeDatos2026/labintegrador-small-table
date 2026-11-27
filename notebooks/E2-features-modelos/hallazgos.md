# E2 · Hallazgos para Cuentas y Retención

## Qué decisión apoyamos

En esta entrega probamos si la información histórica ayuda a ordenar qué inmobiliarias activas revisar primero. Para cada cuenta y fecha de corte, estimamos si registraría una baja en los 30 días siguientes. El ranking es una señal para organizar el trabajo del equipo; no determina que una cuenta se vaya ni si un reclamo debe atenderse antes del día siguiente.

## Qué encontramos

Evaluamos cuatro alternativas sobre las mismas 30 fechas posteriores, usando el historial anterior para entrenar. La cobertura del paquete llega hasta el 31-jul-2026, según su documentación. La lista de evaluación contiene diez cuentas por fecha.

| Método | Precisión@10 media por día | Recall@10 medio por día |
| --- | ---: | ---: |
| Regla propuesta: más reclamos en 30 días | 0,330 | 0,125 |
| Regresión logística simple: solo reclamos recientes | 0,330 | 0,125 |
| Regresión logística con siete variables | 0,593 | 0,220 |
| Random Forest con siete variables | **0,610** | **0,224** |

La regla propuesta y el modelo simple dieron el mismo resultado: en promedio, alrededor de **3 de cada 10 cuentas** del top 10 diario registraron una baja en los siguientes 30 días. La lista capturó cerca del **12,5 % de las bajas por día**, en promedio. Los modelos con más variables mejoraron el ordenamiento. Random Forest quedó primero, aunque su ventaja frente a la regresión logística completa fue pequeña.

Esto respalda parcialmente nuestra hipótesis: combinar reclamos, consultas, recencia y antigüedad ayuda a priorizar mejor que mirar solo el número reciente de reclamos. También encontramos bajas que el modelo dejó fuera, incluso cuando el texto de reclamos anteriores expresaba intención de cancelar. El modelo actual usa conteos y recencia; no interpreta esos textos.

## Qué recomendamos y qué falta saber

Usar Random Forest como **referencia experimental** para ordenar una agenda acotada de revisión, junto con el criterio del ejecutivo. No recomendamos automatizar llamadas, ofertas ni decisiones de retención a partir del puntaje. El equipo debe decidir el límite de llamadas y cómo ponderar una falsa alarma frente a una baja no detectada: todavía no contamos con costos monetarios ni capacidad total confirmada.

Los resultados corresponden a una validación temporal de 30 días del paquete disponible. `precision@10` y `recall@10` son promedios diarios: una misma inmobiliaria puede aparecer en varios cortes, así que no representan cuentas únicas acumuladas. Evalúan el orden de la lista; no verificamos si los puntajes representan probabilidades calibradas. Provincia se revisó como segmento, pero varias provincias tienen muy pocas cuentas únicas recomendadas, por lo que no alcanza para concluir que el modelo funcione mejor en una zona. El plan y la tarifa no se incorporaron porque las fuentes no informan sus fechas históricas de vigencia. Por último, estos datos muestran asociaciones y no permiten afirmar que un reclamo o una llamada causen una baja o la eviten.
