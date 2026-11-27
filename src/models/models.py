"""Líneas base, modelos y métricas temporales para riesgo de baja."""

from pyspark.ml import Pipeline
from pyspark.ml.classification import LogisticRegression, RandomForestClassifier
from pyspark.ml.feature import Imputer, StandardScaler, VectorAssembler
from pyspark.ml.functions import vector_to_array
from pyspark.sql import functions as F
from pyspark.sql.window import Window

from features.features import FEATURES


def temporal_split(panel, horizon_days=30, validation_days=30, min_train_days=30):
    """Reserva el bloque temporal final y deja un embargo del horizonte objetivo."""
    labeled = panel.filter(F.col("label_baja_30d").isNotNull())
    dates = [r["corte"] for r in labeled.select("corte").distinct().orderBy("corte").collect()]
    minimum_dates = validation_days + horizon_days + min_train_days
    if len(dates) < minimum_dates:
        return None, None, {
            "estado": "insuficiente",
            "motivo": (f"Hay {len(dates)} días de corte etiquetados; hacen falta al menos "
                      f"{minimum_dates} para entrenamiento, embargo y validación temporal."),
        }
    validation_start = dates[-validation_days]
    train_end = F.date_sub(F.lit(validation_start).cast("date"), horizon_days + 1)
    train = labeled.filter(F.col("corte") <= train_end)
    validation = labeled.filter(F.col("corte") >= F.lit(validation_start).cast("date"))
    train_stats = train.agg(F.count("*").alias("filas"), F.sum("label_baja_30d").alias("positivos"),
                            F.countDistinct("corte").alias("dias")).first().asDict()
    val_stats = validation.agg(F.count("*").alias("filas"), F.sum("label_baja_30d").alias("positivos"),
                               F.countDistinct("corte").alias("dias")).first().asDict()
    info = {
        "estado": "ok",
        "inicio_validacion": str(validation_start),
        "fin_entrenamiento": str(dates[-validation_days - horizon_days - 1]),
        "dias_embargo": horizon_days,
        "entrenamiento": train_stats,
        "validacion": val_stats,
    }
    if not train_stats["positivos"] or train_stats["positivos"] == train_stats["filas"]:
        info.update(estado="insuficiente", motivo="Entrenamiento no contiene ambas clases.")
        return None, None, info
    if not val_stats["positivos"]:
        info.update(estado="insuficiente", motivo="Validación no contiene bajas positivas.")
        return None, None, info
    return train, validation, info


def _rank_by_day(scored, score_col):
    ordering = [F.col(score_col).desc(), F.col("reclamos_30d").desc(),
                F.col("id_inmobiliaria").asc()]
    w = Window.partitionBy("corte").orderBy(*ordering)
    return scored.withColumn("puesto", F.row_number().over(w))


def _top_k_by_day(scored, score_col, k):
    return _rank_by_day(scored, score_col).filter(F.col("puesto") <= k)


def metrics_at_k(scored, score_col, k=10):
    """Promedia precision@k por día y recall@k en días con bajas observadas."""
    top = _top_k_by_day(scored, score_col, k)
    daily = (
        top.groupBy("corte").agg(
            F.sum("label_baja_30d").alias("capturadas"), F.count("*").alias("seleccionadas")
        ).join(
            scored.groupBy("corte").agg(F.sum("label_baja_30d").alias("positivos_dia")),
            "corte", "inner",
        ).withColumn("precision_at_k", F.col("capturadas") / F.col("seleccionadas"))
        .withColumn("recall_at_k", F.when(F.col("positivos_dia") > 0,
                                          F.col("capturadas") / F.col("positivos_dia")))
    )
    summary = daily.agg(
        F.avg("precision_at_k").alias("precision_at_k_macro"),
        F.avg("recall_at_k").alias("recall_at_k_macro"),
        F.count("*").alias("dias_evaluados"),
        F.sum(F.when(F.col("positivos_dia") > 0, 1).otherwise(0)).alias("dias_con_bajas"),
        F.sum("positivos_dia").alias("positivos_en_cortes"),
    ).first().asDict()
    return summary, daily, top


def _pipeline(model_name, input_features=None):
    input_features = tuple(input_features or FEATURES)
    imputed = [f"{name}_imputed" for name in input_features]
    stages = [
        Imputer(inputCols=list(input_features), outputCols=imputed, strategy="median"),
        VectorAssembler(inputCols=imputed, outputCol="features_raw", handleInvalid="error"),
    ]
    if model_name == "logistic_regression":
        stages.extend([
            StandardScaler(inputCol="features_raw", outputCol="features", withMean=True, withStd=True),
            LogisticRegression(featuresCol="features", labelCol="label_baja_30d", maxIter=50,
                               regParam=0.1, elasticNetParam=0.0),
        ])
    elif model_name == "random_forest":
        stages.append(RandomForestClassifier(featuresCol="features_raw", labelCol="label_baja_30d",
                                             numTrees=80, maxDepth=6, minInstancesPerNode=5, seed=42))
    else:
        raise ValueError(f"Modelo no soportado: {model_name}")
    return Pipeline(stages=stages)


def run_comparison(train, validation, k=10):
    """Evalúa regla, modelo ML simple y dos familias ML sobre el mismo bloque temporal."""
    results = {}
    baseline = validation.withColumn("score_regla", F.col("reclamos_30d").cast("double"))
    baseline_metrics, baseline_daily, baseline_top = metrics_at_k(baseline, "score_regla", k)
    results["regla_reclamos_30d"] = {
        "metrics": baseline_metrics, "daily": baseline_daily, "top_k": baseline_top,
        "predictions": baseline,
    }

    # Referencia de ML simple solicitada por E2: aprende una probabilidad usando
    # solamente el volumen de reclamos recientes. El Imputer y el escalado se
    # ajustan dentro del Pipeline, únicamente con el conjunto de entrenamiento.
    simple_features = ("log1p_reclamos_30d",)
    simple_model = _pipeline("logistic_regression", input_features=simple_features).fit(train)
    simple_predictions = simple_model.transform(validation).withColumn(
        "score_modelo", vector_to_array("probability")[1]
    )
    simple_metrics, simple_daily, simple_top = metrics_at_k(
        simple_predictions, "score_modelo", k
    )
    results["logistic_regression_simple_reclamos_30d"] = {
        "metrics": simple_metrics, "daily": simple_daily, "top_k": simple_top,
        "predictions": simple_predictions, "model": simple_model,
    }

    for name in ("logistic_regression", "random_forest"):
        fitted = _pipeline(name).fit(train)
        predicted = fitted.transform(validation).withColumn(
            "score_modelo", vector_to_array("probability")[1]
        )
        metrics, daily, top = metrics_at_k(predicted, "score_modelo", k)
        results[name] = {
            "metrics": metrics, "daily": daily, "top_k": top,
            "predictions": predicted, "model": fitted,
        }
    return results


def segment_summary(scored, score_col, segment_col="provincia", k=10):
    """Evalúa la cobertura del top-k global diario sobre todos los cortes de cada segmento."""
    ranked = _rank_by_day(scored, score_col)
    recommended = F.col("puesto") <= k
    positive = F.col("label_baja_30d") == 1
    return (
        ranked.groupBy(segment_col)
        .agg(
            F.count(F.when(recommended, 1)).alias("cuentas_recomendadas"),
            F.count(F.when(positive, 1)).alias("bajas_observadas"),
            F.count(F.when(recommended & positive, 1)).alias("bajas_capturadas"),
            F.count(F.when(recommended & (F.col("label_baja_30d") == 0), 1)).alias("falsas_alarmas"),
            F.countDistinct(F.when(recommended, F.col("id_inmobiliaria"))).alias("inmobiliarias_distintas"),
            F.countDistinct(F.when(positive, F.col("id_inmobiliaria"))).alias("inmobiliarias_distintas_con_baja"),
        )
        .withColumn("bajas_omitidas", F.col("bajas_observadas") - F.col("bajas_capturadas"))
        .withColumn(
            "recall_at_k",
            F.when(F.col("bajas_observadas") > 0, F.col("bajas_capturadas") / F.col("bajas_observadas")),
        )
        .orderBy(F.col("cuentas_recomendadas").desc(), F.col(segment_col).asc())
    )


def ranking_errors(scored, score_col, k=10, limit=5):
    """Ejemplos de falsas alarmas (top-k) y bajas no priorizadas en validación."""
    top = _top_k_by_day(scored, score_col, k).withColumn("tipo_error", F.lit("falsa_alarma"))
    w = Window.partitionBy("corte").orderBy(F.col(score_col).desc(), F.col("id_inmobiliaria").asc())
    below = (scored.withColumn("puesto", F.row_number().over(w))
             .filter((F.col("puesto") > k) & (F.col("label_baja_30d") == 1))
             .withColumn("tipo_error", F.lit("baja_no_priorizada")))
    cols = ["corte", "id_inmobiliaria", "provincia", "tipo_error", "puesto", score_col,
            "reclamos_30d", "reclamos_90d", "consultas_30d", "consultas_90d",
            "dias_desde_ultimo_reclamo", "dias_desde_ultima_consulta"]
    errors = top.filter(F.col("label_baja_30d") == 0).select(*cols).unionByName(
        below.select(*cols)
    )
    one_per_account = Window.partitionBy("id_inmobiliaria", "tipo_error").orderBy(F.col("corte").desc())
    return (errors.withColumn("caso_reciente", F.row_number().over(one_per_account))
            .filter(F.col("caso_reciente") == 1)
            .drop("caso_reciente")
            .orderBy("tipo_error", "corte", "puesto").limit(limit))
