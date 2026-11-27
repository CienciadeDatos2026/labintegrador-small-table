# E2 · Registro de experimentos

## Protocolo definido antes de comparar

**Hipótesis de aplicación:** la actividad reciente de reclamos y consultas contiene señales asociadas a una baja en los 30 días siguientes y permite ordenar mejor una lista acotada de cuentas.

**Referencias previas a los modelos completos:** (1) regla propuesta, no confirmada como práctica actual, que ordena por número de reclamos en los últimos 30 días; y (2) regresión logística simple con una sola variable (`log1p_reclamos_30d`), que aprende una probabilidad de baja a partir del volumen reciente de reclamos. La imputación y el escalado del modelo se ajustan solo con entrenamiento.

**Unidad / etiqueta:** inmobiliaria activa por día de corte; baja dentro de los siguientes 30 días. Los cortes sin seguimiento completo no reciben etiqueta.

**Cobertura de variables:** el paquete de reclamos comienza el 10-abr-2025 y las consultas el 01-oct-2025. Se excluyen cortes previos al 29-dic-2025 para que cada variable de ventana de 90 días cuente con cobertura en ambas fuentes. Para una cuenta que empieza después, el panel comienza en su alta porque no puede tener eventos anteriores a ella.

**Partición temporal de la corrida:** se entrenó con 125 días de cortes, hasta el **02-may-2026** inclusive. Se excluyeron del entrenamiento los 30 días siguientes (**03-may a 01-jun**) como embargo, porque las etiquetas miran bajas a 30 días. La validación usa los 30 cortes del **02-jun al 01-jul-2026** inclusive. Así, el entrenamiento solo usa cortes anteriores al bloque de validación y sus etiquetas no se extienden dentro de ese bloque. La validación queda al final del período con seguimiento completo.

**Criterio de decisión y costo de errores:** definimos el error desde el objetivo medido: predecir si una inmobiliaria activa registrará una baja en los próximos 30 días. Una **baja no priorizada** es una cuenta que se da de baja en ese horizonte y quedó fuera de las primeras diez recomendaciones. Para el área, representa una oportunidad de contacto que el ranking no señaló a tiempo y la posible pérdida de ingresos recurrentes; por eso, intentamos reducir este error y usamos `recall@10` como criterio principal. Una **falsa alarma** es una cuenta recomendada que no registra una baja en esos 30 días. No significa que su reclamo fuera irrelevante ni que la llamada necesariamente hubiera sido inútil: sí significa que uno de los espacios de la agenda se asignó a una cuenta sin la baja observada en el horizonte, con el tiempo de contacto asociado y la posibilidad de desplazar otra cuenta. Por eso observamos `precision@10` como control de la eficiencia de la agenda.

No encontramos costos monetarios por llamada, baja o plan ni una capacidad total acordada con el área. La importancia económica de una baja también puede variar por plan, dato que no tenemos disponible históricamente para la evaluación. No asignamos importes ficticios ni afirmamos que este balance sea el óptimo económico: es una hipótesis operativa razonada por la recurrencia de la suscripción y el límite de contactos. La elección del modelo queda provisional hasta validar con Cuentas y Retención el valor de cada plan, el costo de contacto/oferta y la capacidad real.

**Límite de la agenda evaluada:** usamos `k=10` porque en la situación un ejecutivo menciona que puede hacer diez buenas llamadas por día. En el notebook, `k=10` significa diez cuentas para cada fecha de corte del ranking evaluado; no se modela la asignación entre ejecutivos ni se debe interpretar como diez llamadas por persona para todo el equipo. Es un límite experimental para comparar métodos, pendiente de confirmar con el área.

**Métricas:** `precision@10` diaria mide qué fracción de las diez cuentas recomendadas registra una baja en los siguientes 30 días; `recall@10` diaria mide qué fracción de las bajas observadas ese día quedó entre las diez recomendadas. Reportamos el promedio macro diario de ambas: precisión sobre los días evaluados y recall sobre los días con bajas. La primera aproxima eficiencia de la agenda; la segunda, cobertura de bajas.

## Registro

Resultados copiados de la corrida compartida de Databricks. La partición temporal reportó 125 días y 250.360 filas de entrenamiento, con 6.512 positivos; la validación tuvo 30 días, 58.370 filas y 798 positivos. El entrenamiento terminó el **02-may-2026**, la validación fue del **02-jun al 01-jul-2026** y se dejó un embargo del **03-may al 01-jun** (30 días). Los 798 positivos son observaciones inmobiliaria-corte: una misma cuenta puede aparecer positiva en varios cortes cercanos.

La cobertura hasta el **31-jul-2026** está documentada en [`data/README.md`](../../data/README.md), que indica que los sistemas internos llegan hasta esa fecha. Lo contrastamos con las fuentes locales: el CSV de consultas tiene registros hasta el 31-jul-2026 y reclamos y fechas de baja del CRM hasta el 30-jul-2026. Por lo tanto, la corrida usó el fin de observación correcto, aunque el notebook lo infirió automáticamente. Para que futuras corridas sean reproducibles, ingresar `2026-07-31` explícitamente en el parámetro `fecha_fin_observacion`.

| Experimento / hipótesis | Cambio respecto a la regla | Precision@10 macro | Recall@10 macro | Decisión |
| --- | --- | ---: | ---: | --- |
| Regla propuesta: más reclamos en 30 días concentran más bajas próximas. | Ranking por `reclamos_30d`. | 0,3300 | 0,1253 | Referencia simple, pero quedó por debajo de los modelos completos en este bloque temporal. No es una regla actual confirmada del área. |
| Modelo simple: el volumen reciente permite aprender mejor que la regla directa. | Regresión logística con `log1p_reclamos_30d` solamente. | 0,3300 | 0,1253 | No mejoró frente a la regla; en este resultado produjo las mismas métricas. Mantenerlo como referencia de ML simple. |
| Regresión logística completa: recencia, volumen y antigüedad aportan señal combinada. | Siete variables; imputación mediana y escalado ajustados en train. | 0,5933 | 0,2203 | Superó la regla y el modelo simple. Resultado muy cercano al Random Forest. |
| Random Forest: las interacciones no lineales mejoran el ranking. | Mismas siete variables y partición; modelo basado en árboles. | 0,6100 | 0,2242 | Mejor resultado observado por ambas métricas, aunque la ventaja frente a la regresión logística completa es pequeña. Selección provisional, sujeta a costos operativos y nueva validación. |

Las métricas son promedios macro diarios sobre 30 fechas. En términos del área, en un día promedio el Random Forest puso en el top 10 aproximadamente **6 de cada 10 cuentas recomendadas que luego registraron una baja**; el ranking capturó cerca del **22 % de las bajas por día con bajas**, en promedio. La regla y el modelo simple pusieron aproximadamente 3 de cada 10 y capturaron cerca del 12,5 %. Estos valores no son cuentas únicas acumuladas: las etiquetas son ventanas futuras de 30 días evaluadas en cortes diarios consecutivos y una inmobiliaria puede repetirse.

## Errores y segmentos

Para entender estos cinco casos, revisamos los reclamos previos a cada corte y si ya estaban resueltos. El modelo solo usa cantidades y recencia de reclamos y consultas, además de la antigüedad de la cuenta; no interpreta el texto, la categoría ni la prioridad. Las explicaciones de la tabla son posibles motivos del error, no causas comprobadas de las bajas.

| Corte | Inmobiliaria (ID) | Tipo de error | Evidencia disponible antes del corte | Qué pasó / interpretación del error |
| --- | --- | --- | --- | --- |
| 2026-06-03 | INM-00673 | Baja no priorizada; puesto 20, score 0,392 | 2 reclamos en 30 días y 3 en 90 días. El 05-may el texto expresa intención de dar de baja el servicio a fin de mes; el 21-may plantea que evalúan dejar el portal por la calidad de las consultas. El primero figura con prioridad alta y resolución el mismo día; el segundo se resolvió el 27-may. | Había dos señales textuales explícitas de posible baja, pero el modelo solo recibió los conteos, recencia y actividad de consultas, no el contenido ni la categoría/prioridad. El ranking quedó diez puestos por debajo del top 10. Es un falso negativo compatible con una limitación de representación del reclamo, no evidencia de que el reclamo haya causado la baja. |
| 2026-06-03 | INM-00068 | Baja no priorizada; puesto 22, score 0,378 | 3 reclamos en 30 días y 4 en 90 días. El 28-may reclama por una factura incorrecta repetida y pide respuesta ese día o dar de baja el servicio; prioridad baja y resolución el 30-may. También hubo reclamos previos por consultas de baja calidad y facturación. | La frecuencia estaba reflejada en los predictores, pero la intención explícita de cancelar, la repetición del problema de facturación y la prioridad asignada no. Aunque tuvo más reclamos que varios otros casos, su puntaje quedó fuera del top 10; el modelo no distingue severidad o contenido. |
| 2026-06-07 | INM-01744 | Baja no priorizada; puesto 28, score 0,263 | 0 reclamos en 30 días y 2 en 90 días. El 14-abr reclama por una segunda factura incorrecta y amenaza con dar de baja si no recibe respuesta; el 19-abr repite el reclamo. Ambos se resolvieron antes del corte (14 y 21-abr). El ciclo de cuenta modelado comenzó el 28-mar; el reclamo del 15-mar es anterior a ese ciclo y no entra en el panel. | Existió una amenaza explícita, pero ocurrió unas siete semanas antes del corte y no hubo reclamos en los 30 días previos. La ventana reciente y la resolución anterior pudieron hacer que el patrón pareciera menos actual; el modelo tampoco interpreta el texto ni el tema repetido. El caso muestra que una señal histórica de intención puede perder peso con la recencia. |
| 2026-06-07 | INM-01759 | Baja no priorizada; puesto 38, score 0,121 | 2 reclamos en 30 días y 2 en 90 días. El 14-may el texto dice que llevaba una semana sin respuesta de Soporte y que pagaba el plan más caro; se registró prioridad baja y se resolvió el 15-may. El 01-jun reporta un conflicto por una propiedad en exclusiva; se resolvió el 02-jun. | El conteo de dos reclamos sí estaba disponible, pero el modelo no incorporó la demora de soporte relatada, el valor expresado de la cuenta, la prioridad ni los temas. Ninguno de los textos revisados expresa intención explícita de cancelar; la baja quedó fuera del top 10 con señales que el modelo agregado representa de forma limitada. |
| 2026-06-08 | INM-01145 | Baja no priorizada; puesto 578, score 0,009 | 0 reclamos en 30 días y 1 en 90 días. El reclamo del 04-abr indica que no llegaban notificaciones de consultas; prioridad alta y resolución el 06-abr. El reclamo anterior por facturación, del 12-feb, queda fuera de la ventana de 90 días y se resolvió el 17-feb. | En el corte no había reclamos recientes: el último tenía unos 65 días y constaba resuelto. Esto coincide con un puntaje muy bajo y explica por qué la regla de recencia/volumen no elevó la cuenta. Aun así, la cuenta se dio de baja dentro del horizonte; el resultado indica que la actividad de reclamos disponible no capturó todos los riesgos. No se puede atribuir la baja a esos reclamos. |

### Desempeño por provincia

La salida agrupa las recomendaciones del top 10 diario del Random Forest en los 30 días de validación: 300 apariciones de recomendaciones, no 300 cuentas únicas. Provincia es descriptiva y no fue predictor. Los conteos reportados fueron:

| Provincia | Recomendaciones | Bajas capturadas | Falsas alarmas | Cuentas distintas recomendadas |
| --- | ---: | ---: | ---: | ---: |
| Santa Fe | 53 | 41 | 12 | 3 |
| Córdoba | 52 | 26 | 26 | 2 |
| Capital Federal | 52 | 10 | 42 | 6 |
| Buenos Aires Costa Atlántica | 36 | 34 | 2 | 5 |
| Neuquén | 30 | 19 | 11 | 1 |
| Bs. As. G.B.A. Zona Oeste | 30 | 13 | 17 | 1 |
| Río Negro | 28 | 23 | 5 | 1 |
| Bs. As. G.B.A. Zona Sur | 16 | 14 | 2 | 1 |
| Mendoza | 3 | 3 | 0 | 1 |

Los resultados varían entre provincias, pero varias filas representan solo una a seis inmobiliarias únicas repetidas en varios cortes. No permiten concluir que el modelo generalice mejor o peor en una provincia; hacen falta más cuentas independientes y una métrica por segmento calculada con denominadores explícitos. Mendoza, con tres recomendaciones de una sola cuenta, tiene soporte especialmente bajo.

## Resultado y decisión final

En el bloque temporal evaluado, las siete variables combinadas ordenaron mejor las bajas que la regla de reclamos recientes y que la regresión logística simple de un predictor. Random Forest obtuvo el mejor resultado observado (`precision@10` medio diario 0,6100; `recall@10` medio diario 0,2242), apenas por encima de la regresión logística completa (0,5933 y 0,2203). Lo seleccionamos provisionalmente porque el criterio inicial prioriza recall@10, con precision@10 como control del uso de la agenda. La diferencia pequeña no demuestra una superioridad estable: no calculamos intervalos de incertidumbre ni validamos otros períodos. La mejora respalda probar el ranking como apoyo a una agenda acotada, pero no demuestra que una llamada evite la baja ni que el modelo esté calibrado como probabilidad real.

La fecha fin usada en la corrida fue **2026-07-31** y coincide con la cobertura indicada para el paquete. La próxima ejecución debe informarla explícitamente en el widget. No se puede afirmar causalidad. Plan y tarifa no se incluyeron por falta de fechas históricas de vigencia. Para cerrar la decisión operativa faltan los costos reales de falsas alarmas y bajas no detectadas, el valor histórico de cada plan y la cantidad de contactos que puede absorber el equipo; por eso, `k=10` y Random Forest son referencias experimentales, no una política aprobada. Las explicaciones de errores describen señales observadas antes del corte, pero no determinan la causa de las bajas.
