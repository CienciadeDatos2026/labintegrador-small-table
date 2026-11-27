# Databricks notebook source
# MAGIC %md
# MAGIC # Priorización de inmobiliarias por riesgo de baja
# MAGIC 
# MAGIC La idea es ayudar a Cuentas y Retención a ordenar una agenda de revisión.
# MAGIC La unidad es una inmobiliaria por día de corte. La etiqueta indica una baja
# MAGIC observada en los 30 días siguientes. La prioridad de Soporte no se usa como
# MAGIC verdad de terreno porque la situación dice que no mide la urgencia de forma
# MAGIC confiable. El modelo es una señal para revisión humana, no una certeza.
# MAGIC 
# MAGIC El notebook parte de Silver para construir ventanas temporales.  El bloque temporal final se reserva para validar;
# MAGIC se deja un embargo de 30 días entre entrenamiento y validación para que las
# MAGIC etiquetas del entrenamiento no miren el período de validación. Las fechas de
# MAGIC corte empiezan una vez que hay 90 días completos observados en ambas fuentes
# MAGIC de eventos; consultas tiene menos historia que reclamos.

# COMMAND ----------
# MAGIC %md
# MAGIC ## 1. Preparar la ejecución
# MAGIC Esta celda importa las funciones desde `src`, configura los parámetros
# MAGIC del análisis y muestra el catálogo y las variables predictoras. El widget de
# MAGIC fin de observación debe completarse con la última fecha hasta la que el paquete
# MAGIC de datos esté completo; si queda vacío, se usará una aproximación que se marcará
# MAGIC en el diagnóstico.

# COMMAND ----------

from pathlib import Path
import sys
from pyspark.sql import functions as F
from pyspark.ml.functions import vector_to_array

inicio = Path.cwd()
for candidato in (inicio, *inicio.parents):
    if (candidato / "src" / "features" / "features.py").is_file():
        ruta_src = str(candidato / "src")
        if ruta_src not in sys.path:
            sys.path.insert(0, ruta_src)
        break
else:
    raise FileNotFoundError("No se encuentra src/features/features.py; revisar la sincronización.")

from features.features import build_daily_panel, FEATURES
from models.models import (
    run_comparison,
    segment_summary,
    temporal_split,
    ranking_errors,
)

dbutils.widgets.text("catalogo", "", "Catálogo E1 (vacío: actual)")
dbutils.widgets.text("fecha_fin_observacion", "", "Fin de observación YYYY-MM-DD (recomendado)")
dbutils.widgets.text("horizonte_dias", "30", "Horizonte de baja")
dbutils.widgets.text("dias_validacion", "30", "Días de validación temporal")
dbutils.widgets.text("k_priorizacion", "10", "Cuentas priorizadas por día")

catalogo = dbutils.widgets.get("catalogo").strip() or spark.catalog.currentCatalog()
fecha_fin = dbutils.widgets.get("fecha_fin_observacion").strip() or None
horizonte = int(dbutils.widgets.get("horizonte_dias"))
dias_validacion = int(dbutils.widgets.get("dias_validacion"))
k = int(dbutils.widgets.get("k_priorizacion"))
if k < 1:
    raise ValueError("k_priorizacion debe ser al menos 1.")

print(f"Catálogo: {catalogo}")
print(f"Variables de modelo: {', '.join(FEATURES)}")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 2. Construir el panel y revisar la cobertura
# MAGIC Se arma una fila por inmobiliaria activa y fecha de corte. A partir de Silver
# MAGIC se calculan las variables históricas y la etiqueta de baja a 30 días. Esta celda
# MAGIC informa el período observado y muestra, por fecha, cuántas cuentas están activas,
# MAGIC cuántas bajas futuras se observan y qué etiquetas todavía no maduraron. Revisá
# MAGIC el fin de observación antes de interpretar métricas.

# COMMAND ----------

panel, diagnostico = build_daily_panel(
    spark,
    catalogo,
    observation_end=fecha_fin,
    horizon_days=horizonte,
)
print(diagnostico)
if diagnostico["fin_observacion_inferido"]:
    print(
        "ATENCIÓN: se usó el máximo evento observado como aproximación al fin de "
        "observación. Confirmar la fecha de extracción del paquete y volver a correr "
        "con fecha_fin_observacion explícita antes de interpretar las métricas."
    )

display(
    panel.groupBy("corte").agg(
        F.count("*").alias("cuentas_activas"),
        F.sum("label_baja_30d").alias("bajas_30d"),
        F.sum(F.when(F.col("label_baja_30d").isNull(), 1).otherwise(0)).alias("etiquetas_no_maduras"),
    ).orderBy("corte")
)

# COMMAND ----------
# MAGIC %md
# MAGIC ## 3. Separar pasado y futuro, comparar métodos y analizar errores
# MAGIC Se reserva el bloque temporal final para validación y se deja un embargo del
# MAGIC horizonte de predicción entre entrenamiento y validación. Si hay datos suficientes,
# MAGIC se comparan la regla de reclamos recientes, la regresión logística simple, la
# MAGIC regresión logística completa y el Random Forest usando el mismo top-k. Luego se
# MAGIC muestran las métricas, ejemplos de errores y resultados por provincia. La selección
# MAGIC del mejor modelo por recall es provisional y debe leerse junto con precision y el
# MAGIC costo operativo de cada tipo de error.

# COMMAND ----------

train, validation, split_info = temporal_split(
    panel,
    horizon_days=horizonte,
    validation_days=dias_validacion,
)
print("Partición temporal:", split_info)

if train is None or validation is None:
    print(
        "No se entrenaron modelos: la historia o las bajas no alcanzan para una "
        "validación temporal con dos clases. Este resultado es un diagnóstico de "
        "viabilidad, no una evaluación de rendimiento. Revisar cobertura, fecha fin "
        "de observación y horizonte antes de reformular el objetivo."
    )
else:
    comparacion = run_comparison(train, validation, k=k)
    filas_metricas = []
    for nombre, resultado in comparacion.items():
        metricas = resultado["metrics"]
        filas_metricas.append({
            "metodo": nombre,
            f"precision_at_{k}_macro": metricas["precision_at_k_macro"],
            f"recall_at_{k}_macro": metricas["recall_at_k_macro"],
            "dias_evaluados": metricas["dias_evaluados"],
            "dias_con_bajas": metricas["dias_con_bajas"],
            "positivos_en_cortes": metricas["positivos_en_cortes"],
        })
    display(spark.createDataFrame(filas_metricas).orderBy(f"recall_at_{k}_macro", ascending=False))

    # La regla es una referencia propuesta (más reclamos en los últimos 30 días),
    # no se afirma que sea el orden usado actualmente por el área.
    mejor = max(
        (nombre for nombre in comparacion if nombre != "regla_reclamos_30d"),
        key=lambda nombre: comparacion[nombre]["metrics"]["recall_at_k_macro"] or -1,
    )
    print(f"Modelo elegido provisionalmente por recall@{k}: {mejor}")
    print("La selección es provisional: confirmar con el área el costo relativo de falsas alarmas y bajas no detectadas.")

    print("Errores de ranking en validación (hasta cinco ejemplos; revisar cada caso antes de describirlo):")
    display(ranking_errors(comparacion[mejor]["predictions"], "score_modelo", k=k, limit=5))

    print(f"Cobertura por provincia del top {k} general de cada día:")
    print("Recall por provincia = bajas capturadas / bajas observadas, sumando los cortes de validación.")
    print("Una inmobiliaria puede aparecer en varios cortes. Si no hubo bajas observadas, el recall queda vacío.")
    display(segment_summary(comparacion[mejor]["predictions"], "score_modelo", "provincia", k=k))

    # Vista de salida para la agenda en el último corte observable. Los datos del
    # corte más reciente todavía no tienen etiqueta madura y no se evalúan aquí.
    corte_reciente = panel.agg(F.max("corte")).first()[0]
    prediccion_reciente = comparacion[mejor]["model"].transform(
        panel.filter(F.col("corte") == corte_reciente)
    ).withColumn(
        "riesgo_estimado", vector_to_array("probability")[1]
    ).orderBy(F.col("riesgo_estimado").desc())
    print(f"Agenda de revisión de demostración para el corte {corte_reciente} (no es una predicción validada en producción):")
    display(prediccion_reciente.select(
        "corte", "id_inmobiliaria", "provincia", "riesgo_estimado",
        "reclamos_30d", "reclamos_90d", "consultas_30d", "consultas_90d",
        "dias_desde_ultimo_reclamo", "dias_desde_ultima_consulta", "antiguedad_meses",
    ).limit(k))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Lectura de resultados
# MAGIC 
# MAGIC - `precision@k`: proporción de las cuentas de la agenda diaria que registran una baja en el horizonte.
# MAGIC - `recall@k`: proporción de las bajas observadas ese día que aparecen en la agenda.
# MAGIC - La regla de 30 días y los modelos se miden en las mismas fechas y con el mismo k.
# MAGIC - Los días con más de 30 días de futuro no disponible quedan sin etiqueta y se excluyen de entrenamiento/evaluación.
# MAGIC - No interpretar la asociación como causalidad. No usar la prioridad de Soporte como urgencia validada.
# MAGIC - El plan y la tarifa no entran al modelo: Gold/Silver no informa cuándo entraron en vigencia históricamente.
# MAGIC - La selección por recall@k da más peso a no perder bajas, pero debe revisarse junto con precision@k y el costo real de las llamadas/ofertas.
