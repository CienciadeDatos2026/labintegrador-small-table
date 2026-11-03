"""Transformación, limpieza, tipado y cuarentena de inmobiliarias para la capa Silver."""

from datetime import datetime, timezone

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
    """Acumula versiones de negocio sin duplicar una recarga idéntica.

    Las filas con distinto contenido son versiones que se conservan. Si un
    paquete posterior modifica una fila ya conocida, se agrega una observación
    nueva y se mantiene la anterior como historial.
    """
    columnas_negocio = [
        "id_inmobiliaria", "razon_social", "cuit", "provincia", "zona", "plan",
        "tarifa_mensual_ars", "fecha_alta", "fecha_baja",
    ]
    columna_firma = "_firma_negocio_silver"

    def con_firma(dataframe):
        return dataframe.withColumn(
            columna_firma,
            F.sha2(
                F.to_json(
                    F.struct(*[F.col(nombre) for nombre in columnas_negocio]),
                    {"ignoreNullFields": "false"},
                ),
                256,
            ),
        )

    if _tabla_silver_existe(spark, catalogo_sql):
        existentes = spark.table(tabla_silver)
        if "es_actual" not in existentes.columns:
            existentes = existentes.withColumn("es_actual", F.lit(1).cast("int"))
        # Compatibilidad con la tabla previa, que ya guardaba el mismo contrato
        # de negocio y metadatos. La marca se recalcula más abajo para el historial.
        existentes = existentes.select(*df_entrada.columns, "es_actual")
        firmas_existentes = con_firma(existentes).select(columna_firma).distinct()
        nuevas = (
            con_firma(df_entrada)
            .join(firmas_existentes, on=columna_firma, how="left_anti")
            .drop(columna_firma)
            .withColumn("es_actual", F.lit(0).cast("int"))
        )
        historia = existentes.drop("es_actual").unionByName(nuevas.drop("es_actual"))

        # Si una misma fila se había acumulado más de una vez en una tabla vieja,
        # se deja una sola copia en el historial.
        historia_firmada = con_firma(historia)
        ventana_copias = Window.partitionBy(columna_firma).orderBy(
            F.col("_fecha_procesamiento_silver").asc_nulls_last(),
            F.col("_archivo_origen").asc_nulls_last(),
        )
        historia = (
            historia_firmada.withColumn("_rn_firma", F.row_number().over(ventana_copias))
            .filter(F.col("_rn_firma") == 1)
            .drop(columna_firma, "_rn_firma")
        )
    else:
        historia = df_entrada

    # La cuenta actual es el registro de mayor fecha_alta. Ante una misma alta,
    # prevalece la observación más reciente; luego, la fila sin fecha_baja o con
    # baja más tardía. Si aún hay empate, no se inventa cuál es la versión actual.
    ventana_prioridad = Window.partitionBy("id_inmobiliaria").orderBy(
        F.col("fecha_alta").desc_nulls_last(),
        F.col("_fecha_procesamiento_silver").desc_nulls_last(),
        F.when(F.col("fecha_baja").isNull(), F.lit(1)).otherwise(F.lit(0)).desc(),
        F.col("fecha_baja").desc_nulls_last(),
    )
    con_prioridad = historia.withColumn("_prioridad_actual", F.dense_rank().over(ventana_prioridad))
    empates = (
        con_prioridad.filter(F.col("_prioridad_actual") == 1)
        .groupBy("id_inmobiliaria").count().filter(F.col("count") > 1).limit(1).collect()
    )
    if empates:
        raise ValueError(
            "Hay registros distintos de una inmobiliaria empatados como versión actual "
            "por fecha_alta, observación y fecha_baja. Revisá esos registros antes de "
            "publicar Silver, no se enviaron a cuarentena ni se descartaron."
        )

    salida = (
        historia.withColumn("_rn_actual", F.row_number().over(ventana_prioridad))
        .withColumn("es_actual", F.when(F.col("_rn_actual") == 1, 1).otherwise(0).cast("int"))
        .drop("_rn_actual")
    )
    (
        salida.write.format("delta").mode("overwrite")
        .option("overwriteSchema", "true").saveAsTable(tabla_silver)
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

    # 3. Distinguir copias exactas de filas históricas diferentes.
    columnas_negocio = [
        "id_inmobiliaria_limpio", "razon_social_limpia", "cuit_limpio",
        "provincia_limpia", "zona_limpia", "plan_limpio", "tarifa_mensual_num",
        "fecha_alta_dt", "fecha_baja_dt",
    ]
    df_firmado = df_transformado.withColumn(
        "_firma_negocio",
        F.sha2(
            F.to_json(
                F.struct(*[F.col(nombre) for nombre in columnas_negocio]),
                {"ignoreNullFields": "false"},
            ),
            256,
        ),
    )
    ventana_copias = Window.partitionBy("_firma_negocio").orderBy(
        F.col("_archivo_origen").asc_nulls_last(),
        F.col("_fecha_ingesta").asc_nulls_last(),
    )
    df_con_rn = df_firmado.withColumn("_numero_copia", F.row_number().over(ventana_copias))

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
    c_copia_exacta = F.col("_numero_copia") > 1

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
            (c_copia_exacta, "copia_exacta_repetida"),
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

    # 6. Historial SCD tipo 2: conserva filas históricas y versiones observadas.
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
