"""Transformación, limpieza, tipado y cuarentena de reclamos para la capa Silver."""

from datetime import datetime, timezone
from pyspark.sql import functions as F
from .calidad import construir_motivos_rechazo, convertir_fecha_segura, resumir_calidad


def clasificar_duplicados_reclamos(df):
    """Clasifica IDs repetidos como copias exactas o conflictos, sin eliminarlos.

    Se conserva como lógica reutilizable para cuando una fuente futura incluya
    repeticiones. No forma parte de la limpieza activa: el CSV actual no repite IDs.
    """
    columnas_negocio = [
        "id_reclamo", "id_inmobiliaria", "fecha", "canal", "categoria",
        "texto", "prioridad_asignada", "fecha_resolucion",
    ]
    por_id = (
        df.filter(F.col("id_reclamo_limpio").isNotNull() & (F.col("id_reclamo_limpio") != ""))
        .groupBy("id_reclamo_limpio")
        .agg(
            F.count("*").alias("_filas_mismo_id"),
            F.countDistinct(F.struct(*[F.col(c) for c in columnas_negocio])).alias("_versiones_negocio"),
        )
        .withColumn(
            "_clasificacion_duplicado",
            F.when(F.col("_filas_mismo_id") == 1, F.lit("sin_duplicado"))
            .when(F.col("_versiones_negocio") == 1, F.lit("copia_exacta"))
            .otherwise(F.lit("conflicto_mismo_id")),
        )
    )
    return df.join(por_id, on="id_reclamo_limpio", how="left")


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
    """Limpia, tipa y segrega anomalías de reclamos a cuarentena."""
    catalogo = validar_catalogo(spark, catalogo)
    catalogo_sql = "`" + catalogo.replace("`", "``") + "`"

    tabla_bronze = f"{catalogo_sql}.bronze.reclamos"
    tabla_silver = f"{catalogo_sql}.silver.reclamos"
    tabla_cuarentena = f"{catalogo_sql}.silver.reclamos_cuarentena"

    df_bronze = spark.table(tabla_bronze)
    filas_entrada = df_bronze.count()
    fecha_proceso = datetime.now(timezone.utc)

    # 1. Parseo seguro de fechas (soporta '14-abr-2025', ISO, dd/mm/yyyy sin fallar en ANSI)
    df_con_fechas = convertir_fecha_segura(df_bronze, "fecha", "fecha_dt")
    df_con_fechas = convertir_fecha_segura(df_con_fechas, "fecha_resolucion", "fecha_resolucion_dt")

    # 2. Estandarización de texto y claves
    df_transformado = (
        df_con_fechas
        .withColumn("id_reclamo_limpio", F.trim(F.col("id_reclamo")))
        .withColumn("id_inmobiliaria_limpio", F.trim(F.col("id_inmobiliaria")))
        .withColumn("canal_limpio", F.trim(F.col("canal")))
        .withColumn("categoria_limpia", F.trim(F.col("categoria")))
        .withColumn("prioridad_limpia", F.trim(F.col("prioridad_asignada")))
    )

    # La clasificación de repetidos queda disponible, pero no se aplica a esta fuente.
    # La exportación actual tiene un ID distinto por fila y no informa cambios de registro.

    # 3. Evaluar de forma independiente todas las reglas de calidad
    c_id_invalido = F.col("id_reclamo_limpio").isNull() | (F.col("id_reclamo_limpio") == "")
    c_inm_invalido = F.col("id_inmobiliaria_limpio").isNull() | (F.col("id_inmobiliaria_limpio") == "")
    c_fecha_invalida = F.col("fecha_dt").isNull()
    c_fecha_resolucion_invalida = (
        F.col("fecha_resolucion").isNotNull()
        & (F.trim(F.col("fecha_resolucion")) != "")
        & F.col("fecha_resolucion_dt").isNull()
    )
    c_fechas_inconsistentes = (
        F.col("fecha_resolucion_dt").isNotNull()
        & (F.col("fecha_resolucion_dt") < F.col("fecha_dt"))
    )
    df_evaluado = df_transformado.withColumn(
        "_motivos_rechazo",
        construir_motivos_rechazo([
            (c_id_invalido, "id_reclamo_invalido_o_nulo"),
            (c_inm_invalido, "id_inmobiliaria_vacio_o_nulo"),
            (c_fecha_invalida, "fecha_creacion_invalida"),
            (c_fecha_resolucion_invalida, "fecha_resolucion_invalida"),
            (c_fechas_inconsistentes, "fecha_resolucion_anterior_a_creacion"),
        ]),
    )

    # 5. Separación: Válidos vs Cuarentena
    df_validos = (
        df_evaluado.filter(F.size(F.col("_motivos_rechazo")) == 0)
        .select(
            F.col("id_reclamo_limpio").alias("id_reclamo"),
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
        df_evaluado.filter(F.size(F.col("_motivos_rechazo")) > 0)
        .select(
            F.col("id_reclamo"),
            F.col("id_inmobiliaria"),
            F.col("fecha"),
            F.col("canal"),
            F.col("categoria"),
            F.col("texto"),
            F.col("prioridad_asignada"),
            F.col("fecha_resolucion"),
            F.col("_motivos_rechazo"),
            F.lit(fecha_proceso).alias("_fecha_rechazo_silver"),
            F.col("_archivo_origen"),
        )
    )

    # 6. Escritura idempotente con overwrite
    df_validos.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(tabla_silver)
    df_cuarentena.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(tabla_cuarentena)

    # 7. Reporte de calidad
    return resumir_calidad(spark, tabla_silver, tabla_cuarentena, "reclamos", filas_entrada)
