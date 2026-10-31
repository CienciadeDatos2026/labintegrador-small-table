"""Transformación, limpieza, tipado y cuarentena de reclamos para la capa Silver."""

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


def procesar_reclamos(spark, catalogo):
    """Limpia, tipa, deduplica y segrega anomalías de reclamos a cuarentena."""
    catalogo = validar_catalogo(spark, catalogo)
    catalogo_sql = "`" + catalogo.replace("`", "``") + "`"
    
    tabla_bronze = f"{catalogo_sql}.bronze.reclamos"
    tabla_silver = f"{catalogo_sql}.silver.reclamos"
    tabla_cuarentena = f"{catalogo_sql}.silver.reclamos_cuarentena"
    
    df_bronze = spark.table(tabla_bronze)
    filas_entrada = df_bronze.count()
    fecha_proceso = datetime.now(timezone.utc)

    # 1. Tipado y estandarización inicial
    df_transformado = (
        df_bronze
        .withColumn("id_reclamo_num", F.col("id_reclamo").cast(LongType()))
        .withColumn("id_inmobiliaria_limpio", F.trim(F.col("id_inmobiliaria")))
        .withColumn("fecha_dt", F.to_date(F.col("fecha")))
        .withColumn(
            "fecha_resolucion_dt",
            F.when(F.trim(F.col("fecha_resolucion")) != "", F.to_date(F.col("fecha_resolucion")))
            .otherwise(F.lit(None).cast("date")),
        )
        .withColumn("canal_limpio", F.trim(F.col("canal")))
        .withColumn("categoria_limpia", F.trim(F.col("categoria")))
        .withColumn("prioridad_limpia", F.trim(F.col("prioridad_asignada")))
    )

    # 2. Detección de duplicados por id_reclamo (priorizando fecha más reciente)
    ventana_id = Window.partitionBy("id_reclamo_num").orderBy(
        F.col("fecha_dt").desc_nulls_last(),
        F.col("_fecha_ingesta").desc_nulls_last()
    )
    df_con_rn = df_transformado.withColumn("_rn", F.row_number().over(ventana_id))

    # 3. Reglas de negocio y asignación de motivo de rechazo
    c_id_invalido = F.col("id_reclamo_num").isNull() | (F.col("id_reclamo_num") <= 0)
    c_inm_invalido = F.col("id_inmobiliaria_limpio").isNull() | (F.col("id_inmobiliaria_limpio") == "")
    c_fecha_invalida = F.col("fecha_dt").isNull()
    c_fechas_inconsistentes = (
        F.col("fecha_resolucion_dt").isNotNull()
        & (F.col("fecha_resolucion_dt") < F.col("fecha_dt"))
    )
    c_duplicado = (F.col("_rn") > 1) & (~c_id_invalido)

    df_evaluado = df_con_rn.withColumn(
        "_motivo_rechazo",
        F.when(c_id_invalido, F.lit("id_reclamo_invalido_o_nulo"))
        .when(c_inm_invalido, F.lit("id_inmobiliaria_vacio_o_nulo"))
        .when(c_fecha_invalida, F.lit("fecha_creacion_invalida"))
        .when(c_fechas_inconsistentes, F.lit("fecha_resolucion_anterior_a_creacion"))
        .when(c_duplicado, F.lit("duplicado_id_reclamo"))
        .otherwise(F.lit(None).cast("string"))
    )

    # 4. Separación: Válidos vs Cuarentena
    df_validos = (
        df_evaluado.filter(F.col("_motivo_rechazo").isNull())
        .select(
            F.col("id_reclamo_num").alias("id_reclamo"),
            F.col("id_inmobiliaria_limpio").alias("id_inmobiliaria"),
            F.col("fecha_dt").alias("fecha"),
            F.col("canal_limpio").alias("canal"),
            F.col("categoria_limpia").alias("categoria"),
            F.col("texto"),  # Conservar texto íntegro para E3 NLP
            F.col("prioridad_limpia").alias("prioridad_asignada"),
            F.col("fecha_resolucion_dt").alias("fecha_resolucion"),
            F.lit(fecha_proceso).alias("_fecha_procesamiento_silver"),
            F.col("_archivo_origen"),
        )
    )

    df_cuarentena = (
        df_evaluado.filter(F.col("_motivo_rechazo").isNotNull())
        .select(
            F.col("id_reclamo"),
            F.col("id_inmobiliaria"),
            F.col("fecha"),
            F.col("canal"),
            F.col("categoria"),
            F.col("texto"),
            F.col("prioridad_asignada"),
            F.col("fecha_resolucion"),
            F.col("_motivo_rechazo"),
            F.lit(fecha_proceso).alias("_fecha_rechazo_silver"),
            F.col("_archivo_origen"),
        )
    )

    # 5. Escritura idempotente con overwrite
    df_validos.write.format("delta").mode("overwrite").saveAsTable(tabla_silver)
    df_cuarentena.write.format("delta").mode("overwrite").saveAsTable(tabla_cuarentena)

    # 6. Reporte de calidad
    return resumir_calidad(spark, tabla_silver, tabla_cuarentena, "reclamos", filas_entrada)

