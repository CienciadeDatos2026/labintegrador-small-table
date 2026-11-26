# E2 · Registro de experimentos

## Protocolo definido antes de comparar

**Hipótesis de aplicación:** la actividad reciente de reclamos y consultas contiene señales asociadas a una baja en los 30 días siguientes y permite ordenar mejor una lista acotada de cuentas.

**Referencias previas a los modelos completos:** (1) regla propuesta, no confirmada como práctica actual, que ordena por número de reclamos en los últimos 30 días; y (2) regresión logística simple con una sola variable (`log1p_reclamos_30d`), que aprende una probabilidad de baja a partir del volumen reciente de reclamos. La imputación y el escalado del modelo se ajustan solo con entrenamiento.

**Unidad / etiqueta:** inmobiliaria activa por día de corte; baja dentro de los siguientes 30 días. Los cortes sin seguimiento completo no reciben etiqueta.

**Cobertura de variables:** el paquete de reclamos comienza el 10-abr-2025 y las consultas el 01-oct-2025. Se excluyen cortes previos al 29-dic-2025 para que cada variable de ventana de 90 días cuente con cobertura en ambas fuentes. Para una cuenta que empieza después, el panel comienza en su alta porque no puede tener eventos anteriores a ella.

**Partición:** fechas anteriores para entrenamiento y bloque final de fechas maduras para validación. Se deja un embargo de 30 días entre ambos bloques para evitar solapamiento de resultados futuros.

**Métricas:** precision@10 y recall@10 diarios; reportar ambas por el costo de falsas alarmas y bajas no detectadas. El top 10 es una capacidad de demostración por ejecutivo/día, no la capacidad total del área.

## Registro

Los resultados numéricos dependen de la ejecución sobre las tablas Silver reales en Databricks y se deben completar con la salida del notebook `01_riesgo_baja.py`. No se incluyen valores estimados ni fabricados.

| Experimento / hipótesis | Cambio respecto a la regla | Validación temporal | Decisión |
| --- | --- | --- | --- |
| Regla de actividad: cuentas con más reclamos en 30 días concentran más bajas próximas. | Ranking por `reclamos_30d`. | Ejecutar notebook; completar precision@10, recall@10, días/casos. | Pendiente de resultados. |
| Modelo simple: el volumen de reclamos recientes permite aprender un ranking de riesgo mejor que la regla directa. | Regresión logística con `log1p_reclamos_30d` solamente; misma partición temporal y mismo k. | Ejecutar notebook; completar precision@10, recall@10, días/casos. | Pendiente de resultados. |
| Regresión logística: recencia, volumen y antigüedad aportan señal combinada. | Siete variables temporales; imputación mediana y escalado aprendidos en train. | Ejecutar notebook; completar precision@10, recall@10, días/casos. | Pendiente de resultados. |
| Random Forest: las interacciones no lineales de las mismas señales mejoran el ranking. | Misma partición y variables que la regresión logística; familia basada en árboles. | Ejecutar notebook; completar precision@10, recall@10, días/casos. | Pendiente de resultados. |

## Errores y segmentos

Después de ejecutar, registrar hasta cinco falsas alarmas o bajas no priorizadas del mejor ranking disponible. Para cada caso, inspeccionar los reclamos que existían antes del corte, ocultar datos personales y explicar si influyeron la repetición, recencia, falta de contexto u otra limitación. No inferir motivos a partir de `fecha_baja` únicamente.

Completar el desempeño por provincia con el resumen de segmentos del notebook. La provincia es descriptiva y no forma parte de las variables predictoras. Señalar explícitamente los segmentos con poco soporte.

| Corte | Inmobiliaria (ID) | Tipo de error | Evidencia disponible antes del corte | Explicación revisada por el equipo |
| --- | --- | --- | --- | --- |
| Pendiente | Pendiente | Pendiente | Pendiente | Pendiente |

## Resultado y decisión final

Pendiente de ejecución en Databricks. Una vez incorporados los resultados, indicar si el texto/metadatos, la regla o los modelos justifican una agenda experimental; describir precision@10 y recall@10 en lenguaje de Cuentas; y dejar claros la cobertura real, la fecha de corte y los límites de causalidad e historial de plan/tarifa.
