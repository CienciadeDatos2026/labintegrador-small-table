"""Construcción temporal de ejemplos y variables para riesgo de baja.

La unidad de análisis es una inmobiliaria por día de corte. Solo se usan
eventos cuya fecha sea igual o anterior al corte. La fecha de baja se usa
exclusivamente para construir la etiqueta futura.
"""

from datetime import date, timedelta

from pyspark.sql import functions as F
from pyspark.sql.window import Window


FEATURES = (
    "log1p_reclamos_30d",
    "log1p_reclamos_90d",
    "log1p_consultas_30d",
    "log1p_consultas_90d",
    "dias_desde_ultimo_reclamo",
    "dias_desde_ultima_consulta",
    "antiguedad_meses",
)


def _table(catalog, schema, name):
    safe_catalog = "`" + catalog.replace("`", "``") + "`"
    return f"{safe_catalog}.{schema}.{name}"


def _as_date(value):
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def build_daily_panel(spark, catalog, observation_end=None, horizon_days=30):
    """Devuelve (panel, diagnóstico) usando Silver como fuente.

    `observation_end` debe ser la fecha hasta la que el paquete puede
    considerarse completo. Si se omite, se usa el máximo evento observado
    como aproximación y el diagnóstico lo marca explícitamente.
    """
    if horizon_days <= 0:
        raise ValueError("horizon_days debe ser mayor que cero.")

    claims = spark.table(_table(catalog, "silver", "reclamos")).select(
        F.col("id_inmobiliaria").cast("string").alias("id_inmobiliaria"),
        F.to_date("fecha").alias("fecha_evento"),
    ).filter(F.col("id_inmobiliaria").isNotNull() & F.col("fecha_evento").isNotNull())

    consultations = spark.table(_table(catalog, "silver", "consultas")).select(
        F.col("id_inmobiliaria").cast("string").alias("id_inmobiliaria"),
        F.to_date("fecha_hora").alias("fecha_evento"),
    ).filter(F.col("id_inmobiliaria").isNotNull() & F.col("fecha_evento").isNotNull())

    account_source = spark.table(_table(catalog, "silver", "inmobiliarias"))
    accounts = account_source.filter(F.col("es_actual") == 1).select(
        F.col("id_inmobiliaria").cast("string").alias("id_inmobiliaria"),
        F.to_date("fecha_alta").alias("fecha_alta"),
        F.to_date("fecha_baja").alias("fecha_baja"),
        F.col("provincia").cast("string").alias("provincia"),
    ).filter(F.col("id_inmobiliaria").isNotNull() & F.col("fecha_alta").isNotNull())

    duplicate_accounts = (
        accounts.groupBy("id_inmobiliaria").count().filter(F.col("count") > 1).limit(1).count()
    )
    if duplicate_accounts:
        raise ValueError(
            "silver.inmobiliarias tiene más de una fila es_actual=1 por ID; "
            "resolver la ambigüedad antes de crear el panel E2."
        )

    claim_bounds = claims.agg(F.min("fecha_evento").alias("inicio"), F.max("fecha_evento").alias("fin")).first()
    query_bounds = consultations.agg(
        F.min("fecha_evento").alias("inicio"), F.max("fecha_evento").alias("fin")
    ).first()
    account_bounds = accounts.agg(F.max("fecha_baja").alias("fin_bajas")).first()
    observed_dates = [
        x for x in (claim_bounds["inicio"], claim_bounds["fin"], query_bounds["inicio"],
                    query_bounds["fin"], account_bounds["fin_bajas"]) if x is not None
    ]
    if not observed_dates:
        raise ValueError("No hay fechas utilizables en reclamos, consultas o bajas.")
    if claim_bounds["inicio"] is None or query_bounds["inicio"] is None:
        raise ValueError(
            "Se necesita historia fechada tanto de reclamos como de consultas para "
            "construir las variables de actividad de E2."
        )
    event_start = max(claim_bounds["inicio"], query_bounds["inicio"])
    history_start = min(claim_bounds["inicio"], query_bounds["inicio"])
    # Ambas fuentes deben tener cobertura completa para la ventana más larga.
    # La ventana de 90 días incluye el corte y los 89 días anteriores.
    panel_start = event_start + timedelta(days=89)
    inferred_end = max(observed_dates)
    end_date = _as_date(observation_end) if observation_end else inferred_end
    if end_date < panel_start:
        raise ValueError(
            "La cobertura no alcanza 90 días completos para las fuentes de eventos; "
            "no se puede construir el panel E2 sin ventanas parciales."
        )

    claims_daily = claims.groupBy("id_inmobiliaria", "fecha_evento").agg(
        F.count(F.lit(1)).cast("long").alias("reclamos_dia")
    ).withColumnRenamed("fecha_evento", "fecha")
    queries_daily = consultations.groupBy("id_inmobiliaria", "fecha_evento").agg(
        F.count(F.lit(1)).cast("long").alias("consultas_dia")
    ).withColumnRenamed("fecha_evento", "fecha")

    end_lit = F.lit(end_date).cast("date")
    history_start_lit = F.lit(history_start).cast("date")
    timeline = (
        accounts.filter(F.col("fecha_alta") <= end_lit)
        .withColumn("inicio_cuenta", F.greatest(F.col("fecha_alta"), history_start_lit))
        .withColumn("corte", F.explode(F.sequence(
            F.col("inicio_cuenta"), end_lit, F.expr("interval 1 day")
        )))
        .drop("inicio_cuenta")
    )

    with_claims = timeline.alias("p").join(
        claims_daily.alias("c"),
        (F.col("p.id_inmobiliaria") == F.col("c.id_inmobiliaria")) &
        (F.col("p.corte") == F.col("c.fecha")),
        "left",
    ).select(
        "p.*", F.coalesce(F.col("c.reclamos_dia"), F.lit(0)).alias("reclamos_dia")
    )
    daily = with_claims.alias("p").join(
        queries_daily.alias("q"),
        (F.col("p.id_inmobiliaria") == F.col("q.id_inmobiliaria")) &
        (F.col("p.corte") == F.col("q.fecha")),
        "left",
    ).select(
        "p.*", F.coalesce(F.col("q.consultas_dia"), F.lit(0)).alias("consultas_dia")
    ).withColumn("dia_idx", F.datediff("corte", "fecha_alta"))

    preceding = Window.partitionBy("id_inmobiliaria").orderBy("dia_idx")
    rolling_30 = preceding.rangeBetween(-29, 0)
    rolling_90 = preceding.rangeBetween(-89, 0)
    history = (
        daily
        .withColumn("reclamos_30d", F.sum("reclamos_dia").over(rolling_30))
        .withColumn("reclamos_90d", F.sum("reclamos_dia").over(rolling_90))
        .withColumn("consultas_30d", F.sum("consultas_dia").over(rolling_30))
        .withColumn("consultas_90d", F.sum("consultas_dia").over(rolling_90))
        .withColumn("ultimo_reclamo_idx", F.max(F.when(F.col("reclamos_dia") > 0, F.col("dia_idx"))).over(preceding))
        .withColumn("ultima_consulta_idx", F.max(F.when(F.col("consultas_dia") > 0, F.col("dia_idx"))).over(preceding))
        .withColumn("dias_desde_ultimo_reclamo", F.col("dia_idx") - F.col("ultimo_reclamo_idx"))
        .withColumn("dias_desde_ultima_consulta", F.col("dia_idx") - F.col("ultima_consulta_idx"))
        .withColumn("antiguedad_meses", F.datediff("corte", "fecha_alta") / F.lit(30.4375))
        .withColumn("log1p_reclamos_30d", F.log1p("reclamos_30d"))
        .withColumn("log1p_reclamos_90d", F.log1p("reclamos_90d"))
        .withColumn("log1p_consultas_30d", F.log1p("consultas_30d"))
        .withColumn("log1p_consultas_90d", F.log1p("consultas_90d"))
    )

    # El historial anterior alimenta las ventanas y la recencia, sin crear cortes del panel.
    panel = (
        history.filter((F.col("corte") >= F.lit(panel_start).cast("date")) &
                       (F.col("fecha_baja").isNull() | (F.col("fecha_baja") > F.col("corte"))))
        .withColumn(
            "label_baja_30d",
            F.when(F.date_add("corte", horizon_days) > end_lit, F.lit(None).cast("double"))
             .when(F.col("fecha_baja").isNotNull() &
                   (F.col("fecha_baja") > F.col("corte")) &
                   (F.col("fecha_baja") <= F.date_add("corte", horizon_days)), F.lit(1.0))
             .otherwise(F.lit(0.0)),
        )
        .select("id_inmobiliaria", "provincia", "corte", "fecha_baja", "label_baja_30d",
                "reclamos_30d", "reclamos_90d", "consultas_30d", "consultas_90d", *FEATURES)
    )

    diagnostics = {
        "fecha_inicio_reclamos": str(claim_bounds["inicio"]),
        "fecha_inicio_consultas": str(query_bounds["inicio"]),
        "fecha_inicio_panel_tras_warmup_90d": str(panel_start),
        "fecha_fin_observacion": str(end_date),
        "fin_observacion_inferido": observation_end is None,
        "horizonte_dias": horizon_days,
        "reclamos_fuera_ventana": claims.filter(F.col("fecha_evento") > end_lit).count(),
        "consultas_fuera_ventana": consultations.filter(F.col("fecha_evento") > end_lit).count(),
        "cuentas_actuales": accounts.count(),
    }
    return panel, diagnostics
