"""Transformación, limpieza, tipado y cuarentena de inmobiliarias para la capa Silver."""

from datetime import datetime, timezone
from pyspark.sql import Window, functions as F
from pyspark.sql.types import LongType
from .calidad import resumir_calidad


def validar_catalogo(spark, catalogo):
    catalogo = catalogo.strip()
    if not catalogo or any(c in catalogo for c in ("/", "\\")):
        raise ValueError("Indicá un catálogo válido.")
    if catalogo.lower() in {"system", "samples", "hive_metastore"}:
        raise ValueError("Elegí un catálogo de trabajo de Unity Catalog.")
    if catalogo not in {fila[0] for fila in spark.sql("SHOW CATALOGS").collect()}:
        raise ValueError(f"El catálogo {catalogo!r} no está disponible.")
    return catalogo


def procesar_inmobiliarias(spark, catalogo):
    """Limpia, tipa, valida y envía anomalías de inmobiliarias a cuarentena."""
    catalogo = validar_catalogo(spark, catalogo)
    catalogo_sql = "`" + catalogo.replace("`", "``") + "`"

    tabla_bronze = f"{catalogo_sql}.bronze.inmobiliarias"
    tabla_silver = f"{catalogo_sql}.silver.inmobiliarias"
    tabla_cuarentena = f"{catalogo_sql}.silver.inmobiliarias_cuarentena"

    df_bronze = spark.table(tabla_bronze)
    filas_entrada = df_bronze.count()
    fecha_proceso = datetime.now(timezone.utc)

    # 1. Limpieza y tipado según decisiones acordadas
    df_transformado = (
        df_bronze
        .withColumn("id_inmobiliaria_limpio", F.trim(F.col("id_inmobiliaria")))
        .withColumn("razon_social_limpia", F.trim(F.col("razon_social")))
        # CUIT limpio: solo dígitos numéricos
        .withColumn("cuit_limpio", F.regexp_replace(F.trim(F.col("cuit")), "[^0-9]", ""))
        .withColumn("provincia_limpia", F.trim(F.col("provincia")))
        .withColumn("zona_limpia", F.trim(F.col("zona")))
        .withColumn("plan_limpio", F.trim(F.col("plan")))
        .withColumn("tarifa_mensual_num", F.col("tarifa_mensual_ars").cast(LongType()))
        # Fechas como DateType
        .withColumn("fecha_alta_dt", F.to_date(F.col("fecha_alta")))
        .withColumn(
            "fecha_baja_dt",
            F.when(F.trim(F.col("fecha_baja")) != "", F.to_date(F.col("fecha_baja")))
            .otherwise(F.lit(None).cast("date")),
        )
    )

    # 2. Control de duplicados por id_inmobiliaria (conservando el más reciente por fecha de alta)
    ventana_id = Window.partitionBy("id_inmobiliaria_limpio").orderBy(
        F.col("fecha_alta_dt").desc_nulls_last(),
        F.col("_fecha_ingesta").desc_nulls_last()
    )
    df_con_rn = df_transformado.withColumn("_rn", F.row_number().over(ventana_id))

    # 3. Reglas de calidad y detección de rechazos
    c_id_invalido = F.col("id_inmobiliaria_limpio").isNull() | (F.col("id_inmobiliaria_limpio") == "")
    c_fecha_alta_invalida = F.col("fecha_alta_dt").isNull()
    c_tarifa_invalida = F.col("tarifa_mensual_num").isNull() | (F.col("tarifa_mensual_num") < 0)
    c_fechas_inconsistentes = (
        F.col("fecha_baja_dt").isNotNull()
        & (F.col("fecha_baja_dt") < F.col("fecha_alta_dt"))
    )
    c_duplicado = (F.col("_rn") > 1) & (~c_id_invalido)

    df_evaluado = df_con_rn.withColumn(
        "_motivo_rechazo",
        F.when(c_id_invalido, F.lit("id_inmobiliaria_vacio_o_nulo"))
        .when(c_fecha_alta_invalida, F.lit("fecha_alta_invalida"))
        .when(c_tarifa_invalida, F.lit("tarifa_mensual_negativa_o_invalida"))
        .when(c_fechas_inconsistentes, F.lit("fecha_baja_anterior_a_alta"))
        .when(c_duplicado, F.lit("duplicado_id_inmobiliaria"))
        .otherwise(F.lit(None).cast("string"))
    )

    # 4. Separación: Válidos vs Cuarentena
    df_validos = (
        df_evaluado.filter(F.col("_motivo_rechazo").isNull())
        .select(
            F.col("id_inmobiliaria_limpio").alias("id_inmobiliaria"),
            F.col("razon_social_limpia").alias("razon_social"),
            F.col("cuit_limpio").alias("cuit"),
            F.col("provincia_limpia").alias("provincia"),
            F.col("zona_limpia").alias("zona"),
            F.col("plan_limpio").alias("plan"),
            F.col("tarifa_mensual_num").alias("tarifa_mensual_ars"),
            F.col("fecha_alta_dt").alias("fecha_alta"),
            F.col("fecha_baja_dt").alias("fecha_baja"),
            F.lit(fecha_proceso).alias("_fecha_procesamiento_silver"),
            F.col("_archivo_origen"),
        )
    )

    df_cuarentena = (
        df_evaluado.filter(F.col("_motivo_rechazo").isNotNull())
        .select(
            F.col("id_inmobiliaria"),
            F.col("razon_social"),
            F.col("cuit"),
            F.col("provincia"),
            F.col("zona"),
            F.col("plan"),
            F.col("tarifa_mensual_ars"),
            F.col("fecha_alta"),
            F.col("fecha_baja"),
            F.col("_motivo_rechazo"),
            F.lit(fecha_proceso).alias("_fecha_rechazo_silver"),
            F.col("_archivo_origen"),
        )
    )

    # 5. Escritura idempotente con overwrite
    df_validos.write.format("delta").mode("overwrite").saveAsTable(tabla_silver)
    df_cuarentena.write.format("delta").mode("overwrite").saveAsTable(tabla_cuarentena)

    # 6. Reporte de calidad
    return resumir_calidad(spark, tabla_silver, tabla_cuarentena, "inmobiliarias", filas_entrada)
