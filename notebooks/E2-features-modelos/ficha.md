# Ficha del equipo · Entrega 2

Esta ficha conserva el pedido original y registra qué probamos para apoyar la agenda de Cuentas y Retención.

## 1. Equipo

| Equipo | Situación | Área |
| --- | --- | --- |
| Small-Table | 7 · Reclamos urgentes de inmobiliarias | Cuentas y Retención |

## 2. El pedido, con nuestras palabras

La responsable de Cuentas y Retención necesita identificar qué reclamos de inmobiliarias requieren atención antes del día siguiente para organizar las llamadas de cada mañana. El volumen de reclamos dificulta detectar los casos que merecen atención rápida. El área busca reconocer señales de riesgo de baja para priorizar el contacto.

## 3. El problema de datos

### Decisión que apoya E2

Ordenar la revisión diaria de inmobiliarias activas según el riesgo estimado de baja en los próximos 30 días.

### Unidad de análisis

Una inmobiliaria activa en una fecha de corte. La etiqueta indica si registró una baja en los 30 días siguientes. El entrenamiento y la validación usan cortes con seguimiento completo. La agenda de demostración usa el último corte disponible.

### Hipótesis

Combinar el volumen y la recencia de reclamos y consultas con la antigüedad de la cuenta permite detectar más bajas con diez recomendaciones diarias que ordenar solo por cantidad de reclamos recientes.

### Cómo medimos el resultado

Priorizamos el recall@10, la proporción de bajas observadas que entró en la agenda, porque una baja omitida representa una oportunidad de contacto perdida. También medimos la precisión@10, la proporción de recomendaciones que terminó en baja dentro del horizonte, porque una falsa alarma ocupa tiempo y un lugar en la lista. Calculamos ambas métricas por día y luego las promediamos.

### Qué entregamos y qué aprendimos

Una agenda de demostración basada en el ranking general de diez cuentas por día. En la validación del 2 de junio al 1 de julio de 2026, Random Forest quedó primero con **68,00 % de precisión@10 y 25,32 % de recall@10**. La regla de reclamos recientes y la logística simple obtuvieron **33,00 % de precisión@10 y 12,53 % de recall@10** cada una. Los resultados respaldan la hipótesis en ese período. Entre las bajas omitidas hubo cuentas cuyos reclamos expresaban intención de cancelar, una señal textual que las variables del modelo no recogen. [Experimentos](experimentos.md) · [Hallazgos para el área](hallazgos.md)

## 4. Alcance

El alcance comprende a **todas las inmobiliarias clientes del país**. E2 construye las variables desde Silver con reclamos, consultas e información de las cuentas. El top 10 es general para cada fecha y la cobertura se describe por provincia.

## 5. Fuentes

| Fuente | Uso en E2 | Origen | Alcance de la información |
| --- | --- | --- | --- |
| Reclamos, desde `silver.reclamos` | Calcular conteos de 30 y 90 días y días desde el último reclamo. | El CSV de origen contiene 5.285 reclamos y se vincula con las cuentas por `id_inmobiliaria`. | El texto se usó en la revisión de errores. La prioridad asignada quedó fuera del modelo. |
| CRM, desde `silver.inmobiliarias` | Identificar cuentas activas, calcular su antigüedad y construir la etiqueta de baja. La provincia permite analizar cobertura. | La capa Silver prepara los registros a partir de la tabla `inmobiliarias` de SQLite. | El plan y la tarifa quedaron fuera porque falta su historial de vigencia. |
| Consultas, desde `silver.consultas` | Calcular conteos de 30 y 90 días y días desde la última consulta. | Los diez CSV cubren de octubre de 2025 a julio de 2026, con dos esquemas de origen que se integran en Silver. | El experimento midió el aporte conjunto de las consultas y las demás variables. |

## 6. Alcance de los resultados

La evaluación mide la capacidad de priorizar bajas en una agenda experimental. El horizonte de 30 días y el límite de diez recomendaciones diarias definen la prueba. La distribución por ejecutivo, el impacto de las llamadas en la retención y el valor económico de los errores quedan fuera del alcance medido.

## 7. Riesgos y controles

| Riesgo | Tratamiento en E2 |
| --- | --- |
| Confundir la prioridad de Soporte con una urgencia comprobada. | El modelo evalúa bajas registradas dentro de 30 días. |
| Atribuir las bajas a una demora previa. | El análisis interpreta los patrones como asociaciones observadas. |
| Usar datos futuros en una agenda histórica. | Las variables se calculan hasta el corte y la baja posterior se usa como etiqueta. |
| Combinar archivos con esquemas o formatos distintos. | La capa Silver integra las fuentes y proporciona las claves y fechas que usa E2. |
| Interpretar el ranking como óptimo en términos económicos. | Se informan juntas la cobertura de bajas y la precisión de la agenda. La evaluación no asigna valores monetarios a los errores. |
