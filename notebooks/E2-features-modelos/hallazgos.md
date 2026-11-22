# E2 · Resumen para Cuentas y Retención

> **Estado:** plantilla pendiente de completar después de ejecutar `01_riesgo_baja.py` en Databricks con una fecha de fin de observación confirmada. No se inventan resultados antes de medirlos.

## Qué decisión apoya

Ordenar una agenda de revisión de inmobiliarias para que Cuentas y Retención pueda decidir a quién contactar primero. El modelo estima asociación con una baja registrada en los próximos 30 días; no determina urgencia ni causalidad.

## Resultado de la evaluación

- Cobertura temporal confirmada: **pendiente**.
- Cortes, casos positivos de entrenamiento y validación: **pendiente**.
- Regla propuesta de actividad reciente: precision@10 **pendiente**, recall@10 **pendiente**.
- Regresión logística: precision@10 **pendiente**, recall@10 **pendiente**.
- Random Forest: precision@10 **pendiente**, recall@10 **pendiente**.
- Decisión del equipo y comparación con la línea base: **pendiente**.

## Qué encontramos y qué significa

Completar con las señales temporales observadas, su aporte frente a la regla y si la mejora es suficiente para justificar una prueba controlada de agenda. Traducir las métricas a “de cada diez cuentas recomendadas...” e informar también cuántas bajas se dejaron fuera.

## Límites y próximos pasos

Completar con los cinco errores revisados (o todos los disponibles si hubiera menos), el desempeño por provincia y las limitaciones de cobertura, horizonte, clases y capacidad real de llamadas. El plan y la tarifa no se modelan porque las fuentes no indican cuándo entraron en vigor históricamente.
