"""Armonización, limpieza, tipado y cuarentena de consultas para la capa Silver."""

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


def parsear_fechas(columna):
    """Parsea formatos mixtos (con o sin hora) a Timestamp de Spark."""
    col_str = F.trim(columna)
    return F.when(
        (col_str != "") & col_str.isNotNull(),
        F.coalesce(
            F.to_timestamp(col_str, "yyyy-MM-dd HH:mm:ss"),
            F.to_timestamp(col_str, "yyyy-MM-dd"),
            F.to_timestamp(col_str),
        ),
    ).otherwise(F.lit(None).cast("timestamp"))


def procesar_consultas(spark, catalogo):
    """Unifica las dos tablas Bronze de consultas en una sola tabla Silver limpia."""
    catalogo = validar_catalogo(spark, catalogo)
    catalogo_sql = "`" + catalogo.replace("`", "``") + "`"

    tabla_bronze_2025 = f"{catalogo_sql}.bronze.consultas_oct_dic_2025"
    tabla_bronze_2026 = f"{catalogo_sql}.bronze.consultas_ene_jul_2026"
    tabla_silver = f"{catalogo_sql}.silver.consultas"
    tabla_cuarentena = f"{catalogo_sql}.silver.consultas_cuarentena"

    df_2025 = spark.table(tabla_bronze_2025)
    df_2026 = spark.table(tabla_bronze_2026)
    filas_entrada = df_2025.count() + df_2026.count()
    fecha_proceso = datetime.now(timezone.utc)

    # 1. Armonización de esquema 2025 (nombres históricos en mayúsculas)
    df_2025_armonizado = df_2025.select(
        F.col("NRO_CONSULTA").cast(LongType()).alias("id_consulta_num"),
        parsear_fechas(F.col("FECHA")).alias("fecha_hora_ts"),
        F.trim(F.col("AVISO")).alias("id_aviso_limpio"),
        F.trim(F.col("USUARIO")).alias("id_usuario_limpio"),
        F.trim(F.col("INMOBILIARIA")).alias("id_inmobiliaria_limpio"),
        F.trim(F.col("ASESOR")).alias("id_asesor_limpio"),
        F.trim(F.col("CANAL")).alias("canal_limpio"),
        F.col("MENSAJE").alias("texto_limpio"),
        F.trim(F.col("SECTOR")).alias("sector_limpio"),
        parsear_fechas(F.col("FECHA_DERIV")).alias("fecha_derivacion_ts"),
        parsear_fechas(F.col("FECHA_RTA")).alias("fecha_rta_ts"),
        F.col("_archivo_origen"),
        F.col("_fecha_ingesta"),
        F.col("NRO_CONSULTA").alias("id_consulta_orig"),
        F.col("FECHA").alias("fecha_hora_orig"),
    )

    # 2. Armonización de esquema 2026 (nombres modernos en minúsculas)
    df_2026_armonizado = df_2026.select(
        F.col("id_consulta").cast(LongType()).alias("id_consulta_num"),
        parsear_fechas(F.col("fecha_hora")).alias("fecha_hora_ts"),
        F.trim(F.col("id_aviso")).alias("id_aviso_limpio"),
        F.trim(F.col("id_usuario")).alias("id_usuario_limpio"),
        F.trim(F.col("id_inmobiliaria")).alias("id_inmobiliaria_limpio"),
        F.trim(F.col("id_asesor")).alias("id_asesor_limpio"),
        F.trim(F.col("canal")).alias("canal_limpio"),
        F.col("texto").alias("texto_limpio"),
        F.trim(F.col("sector_derivado")).alias("sector_limpio"),
        parsear_fechas(F.col("fecha_derivacion")).alias("fecha_derivacion_ts"),
        parsear_fechas(F.col("fecha_primera_respuesta")).alias("fecha_rta_ts"),
        F.col("_archivo_origen"),
        F.col("_fecha_ingesta"),
        F.col("id_consulta").alias("id_consulta_orig"),
        F.col("fecha_hora").alias("fecha_hora_orig"),
    )

    # 3. Unión bajo el esquema común
    df_unificado = df_2025_armonizado.unionByName(df_2026_armonizado)

    # 4. Control de duplicados por id_consulta (se conserva el más reciente)
    ventana_id = Window.partitionBy("id_consulta_num").orderBy(
        F.col("fecha_hora_ts").desc_nulls_last(),
        F.col("_fecha_ingesta").desc_nulls_last(),
    )
    df_con_rn = df_unificado.withColumn("_rn", F.row_number().over(ventana_id))

    # 5. Reglas de calidad y detección de rechazos
    c_id_invalido = F.col("id_consulta_num").isNull() | (F.col("id_consulta_num") <= 0)
    c_fecha_invalida = F.col("fecha_hora_ts").isNull()
    c_inm_invalida = F.col("id_inmobiliaria_limpio").isNull() | (F.col("id_inmobiliaria_limpio") == "")
    c_rta_inconsistente = (
        F.col("fecha_rta_ts").isNotNull()
        & (F.col("fecha_rta_ts") < F.col("fecha_hora_ts"))
    )
    c_duplicado = (F.col("_rn") > 1) & (~c_id_invalido)

    df_evaluado = df_con_rn.withColumn(
        "_motivo_rechazo",
        F.when(c_id_invalido, F.lit("id_consulta_invalido_o_nulo"))
        .when(c_fecha_invalida, F.lit("fecha_hora_invalida"))
        .when(c_inm_invalida, F.lit("id_inmobiliaria_vacio_o_nulo"))
        .when(c_rta_inconsistente, F.lit("fecha_respuesta_anterior_a_consulta"))
        .when(c_duplicado, F.lit("duplicado_id_consulta"))
        .otherwise(F.lit(None).cast("string")),
    )

    # 6. Separación: Válidos vs Cuarentena
    df_validos = (
        df_evaluado.filter(F.col("_motivo_rechazo").isNull())
        .select(
            F.col("id_consulta_num").alias("id_consulta"),
            F.col("fecha_hora_ts").alias("fecha_hora"),
            F.to_date(F.col("fecha_hora_ts")).alias("fecha"),
            F.col("id_aviso_limpio").alias("id_aviso"),
            F.col("id_usuario_limpio").alias("id_usuario"),
            F.col("id_inmobiliaria_limpio").alias("id_inmobiliaria"),
            F.col("id_asesor_limpio").alias("id_asesor"),
            F.col("canal_limpio").alias("canal"),
            F.col("texto_limpio").alias("texto"),
            F.col("sector_limpio").alias("sector_derivado"),
            F.col("fecha_derivacion_ts").alias("fecha_derivacion"),
            F.col("fecha_rta_ts").alias("fecha_primera_respuesta"),
            F.lit(fecha_proceso).alias("_fecha_procesamiento_silver"),
            F.col("_archivo_origen"),
        )
    )

    df_cuarentena = (
        df_evaluado.filter(F.col("_motivo_rechazo").isNotNull())
        .select(
            F.col("id_consulta_orig").alias("id_consulta"),
            F.col("fecha_hora_orig").alias("fecha_hora"),
            F.col("id_inmobiliaria_limpio").alias("id_inmobiliaria"),
            F.col("texto_limpio").alias("texto"),
            F.col("_motivo_rechazo"),
            F.lit(fecha_proceso).alias("_fecha_rechazo_silver"),
            F.col("_archivo_origen"),
        )
    )

    # 7. Escritura idempotente con overwrite
    df_validos.write.format("delta").mode("overwrite").saveAsTable(tabla_silver)
    df_cuarentena.write.format("delta").mode("overwrite").saveAsTable(tabla_cuarentena)

    # 8. Reporte de calidad
    return resumir_calidad(spark, tabla_silver, tabla_cuarentena, "consultas", filas_entrada)
