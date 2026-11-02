"""Transformación, limpieza, tipado y cuarentena de inmobiliarias para la capa Silver."""

from datetime import datetime, timezone
from functools import reduce
from operator import or_

from pyspark.sql import Window, functions as F
from pyspark.sql.types import LongType
from .calidad import construir_motivos_rechazo, convertir_fecha_segura, resumir_calidad


def validar_catalogo(spark, catalogo):
    catalogo = catalogo.strip()
    if not catalogo or any(c in catalogo for c in ("/", "\\")):
        raise ValueError("Indicá un catálogo válido.")
    if catalogo.lower() in {"system", "samples", "hive_metastore"}:
        raise ValueError("Elegí un catálogo de trabajo de Unity Catalog.")
    if catalogo not in {fila[0] for fila in spark.sql("SHOW CATALOGS").collect()}:
        raise ValueError(f"El catálogo {catalogo!r} no está disponible.")
    return catalogo


def _tabla_silver_existe(spark, catalogo_sql):
    tablas = spark.sql(
        f"SHOW TABLES IN {catalogo_sql}.silver LIKE 'inmobiliarias'"
    ).collect()
    return any(fila["tableName"] == "inmobiliarias" for fila in tablas)


def _guardar_scd2_inmobiliarias(spark, df_entrada, tabla_silver, catalogo_sql):
    """Guarda nuevas versiones y conserva las anteriores con es_actual=0."""
    if not _tabla_silver_existe(spark, catalogo_sql):
        (
            df_entrada.withColumn("es_actual", F.lit(1).cast("int"))
            .write.format("delta").mode("overwrite").saveAsTable(tabla_silver)
        )
        return

    columnas_existentes = spark.table(tabla_silver).columns
    if "es_actual" not in columnas_existentes:
        # Migra la tabla Silver actual: cada fila existente es la única versión conocida.
        spark.sql(f"ALTER TABLE {tabla_silver} ADD COLUMNS (es_actual INT)")
        spark.sql(f"UPDATE {tabla_silver} SET es_actual = 1")
    else:
        spark.sql(f"UPDATE {tabla_silver} SET es_actual = 1 WHERE es_actual IS NULL")

    df_actuales = (
        spark.table(tabla_silver)
        .filter(F.col("es_actual") == 1)
        .alias("actual")
    )
    df_entrantes = df_entrada.alias("entrante")

    columnas_versionadas = [
        "razon_social", "cuit", "provincia", "zona", "plan",
        "tarifa_mensual_ars", "fecha_alta", "fecha_baja",
    ]
    diferencias = [
        ~F.col(f"entrante.{columna}").eqNullSafe(F.col(f"actual.{columna}"))
        for columna in columnas_versionadas
    ]
    df_cambios = (
        df_entrantes.join(df_actuales, on="id_inmobiliaria", how="inner")
        .filter(reduce(or_, diferencias))
        .select("id_inmobiliaria")
        .distinct()
    )

    # Materializar las claves antes de modificar la tabla: el MERGE no lee de su propio destino.
    ids_cambio = [fila["id_inmobiliaria"] for fila in df_cambios.collect()]
    if ids_cambio:
        esquema_id = spark.table(tabla_silver).select("id_inmobiliaria").schema
        df_cambios_materializados = spark.createDataFrame(
            [(id_inmobiliaria,) for id_inmobiliaria in ids_cambio],
            schema=esquema_id,
        )
        vista_cambios = "_ids_cambio_scd2_inmobiliarias"
        df_cambios_materializados.createOrReplaceTempView(vista_cambios)
        try:
            # Primero se cierra la versión anterior; luego se inserta la nueva.
            spark.sql(
                f"""
                MERGE INTO {tabla_silver} AS destino
                USING {vista_cambios} AS cambios
                ON destino.id_inmobiliaria = cambios.id_inmobiliaria
                   AND destino.es_actual = 1
                WHEN MATCHED THEN UPDATE SET es_actual = 0
                """
            )
        finally:
            spark.catalog.dropTempView(vista_cambios)

    ids_actuales = (
        spark.table(tabla_silver)
        .filter(F.col("es_actual") == 1)
        .select("id_inmobiliaria")
    )
    df_nuevas_versiones = (
        df_entrada.join(ids_actuales, on="id_inmobiliaria", how="left_anti")
        .withColumn("es_actual", F.lit(1).cast("int"))
    )
    columnas_destino = spark.table(tabla_silver).columns
    (
        df_nuevas_versiones.select(*columnas_destino)
        .write.format("delta").mode("append").saveAsTable(tabla_silver)
    )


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

    # 1. Parseo seguro de fechas (soporta múltiples formatos y meses en español)
    df_con_fechas = convertir_fecha_segura(df_bronze, "fecha_alta", "fecha_alta_dt")
    df_con_fechas = convertir_fecha_segura(df_con_fechas, "fecha_baja", "fecha_baja_dt")

    # 2. Limpieza y tipado según decisiones acordadas
    df_transformado = (
        df_con_fechas
        .withColumn("id_inmobiliaria_limpio", F.trim(F.col("id_inmobiliaria")))
        .withColumn("razon_social_limpia", F.trim(F.col("razon_social")))
        # Se quitan guiones de presentación; otros caracteres invalidan el formato.
        # No se controla el dígito verificador: el paquete declara estos CUIT ficticios.
        .withColumn("cuit_limpio", F.regexp_replace(F.trim(F.col("cuit")), "-", ""))
        .withColumn("provincia_limpia", F.trim(F.col("provincia")))
        .withColumn("zona_limpia", F.trim(F.col("zona")))
        .withColumn("plan_limpio", F.trim(F.col("plan")))
        .withColumn("tarifa_mensual_num", F.col("tarifa_mensual_ars").cast(LongType()))
    )

    # 3. Control de duplicados por id_inmobiliaria (conservando el más reciente por fecha de alta)
    ventana_id = Window.partitionBy("id_inmobiliaria_limpio").orderBy(
        F.col("fecha_alta_dt").desc_nulls_last(),
        F.col("_fecha_ingesta").desc_nulls_last()
    )
    df_con_rn = df_transformado.withColumn("_rn", F.row_number().over(ventana_id))

    # 4. Reglas de calidad y detección de rechazos
    c_id_invalido = F.col("id_inmobiliaria_limpio").isNull() | (F.col("id_inmobiliaria_limpio") == "")
    c_razon_social_invalida = (
        F.col("razon_social_limpia").isNull() | (F.col("razon_social_limpia") == "")
    )
    c_cuit_invalido = ~F.coalesce(
        F.trim(F.col("cuit")).rlike(r"^(?:[0-9]{11}|[0-9]{2}-[0-9]{8}-[0-9])$"),
        F.lit(False),
    )
    c_fecha_alta_invalida = F.col("fecha_alta_dt").isNull()
    c_fecha_baja_invalida = (
        F.col("fecha_baja").isNotNull()
        & (F.trim(F.col("fecha_baja")) != "")
        & F.col("fecha_baja_dt").isNull()
    )
    c_tarifa_invalida = F.col("tarifa_mensual_num").isNull() | (F.col("tarifa_mensual_num") < 0)
    c_fechas_inconsistentes = (
        F.col("fecha_baja_dt").isNotNull()
        & (F.col("fecha_baja_dt") < F.col("fecha_alta_dt"))
    )
    c_duplicado = (F.col("_rn") > 1) & (~c_id_invalido)

    df_evaluado = df_con_rn.withColumn(
        "_motivos_rechazo",
        construir_motivos_rechazo([
            (c_id_invalido, "id_inmobiliaria_vacio_o_nulo"),
            (c_razon_social_invalida, "razon_social_vacia_o_nula"),
            (c_cuit_invalido, "cuit_formato_invalido"),
            (c_fecha_alta_invalida, "fecha_alta_invalida"),
            (c_fecha_baja_invalida, "fecha_baja_invalida"),
            (c_tarifa_invalida, "tarifa_mensual_negativa_o_invalida"),
            (c_fechas_inconsistentes, "fecha_baja_anterior_a_alta"),
            (c_duplicado, "duplicado_id_inmobiliaria"),
        ]),
    )

    # 5. Separación: Válidos vs Cuarentena
    df_validos = (
        df_evaluado.filter(F.size(F.col("_motivos_rechazo")) == 0)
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
        df_evaluado.filter(F.size(F.col("_motivos_rechazo")) > 0)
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
            F.col("_motivos_rechazo"),
            F.lit(fecha_proceso).alias("_fecha_rechazo_silver"),
            F.col("_archivo_origen"),
        )
    )

    # 6. Historial SCD tipo 2: solo crea una versión si cambiaron atributos de negocio.
    filas_validas_entrada = df_validos.count()
    _guardar_scd2_inmobiliarias(spark, df_validos, tabla_silver, catalogo_sql)

    # La cuarentena representa la evaluación de esta ejecución y se reconstruye.
    df_cuarentena.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(tabla_cuarentena)

    # 7. Reporte de calidad
    return resumir_calidad(
        spark,
        tabla_silver,
        tabla_cuarentena,
        "inmobiliarias",
        filas_entrada,
        filas_validas_override=filas_validas_entrada,
    )
