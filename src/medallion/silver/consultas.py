"""Armonización, limpieza, tipado y cuarentena de consultas para Silver."""

from datetime import datetime, timezone

from pyspark.sql import Window, functions as F

from .calidad import construir_motivos_rechazo, convertir_timestamp_seguro, resumir_calidad


MAPEO_2025 = {
    "id_consulta": "NRO_CONSULTA",
    "fecha_hora": "FECHA",
    "id_aviso": "AVISO",
    "id_usuario": "USUARIO",
    "id_inmobiliaria": "INMOBILIARIA",
    "id_asesor": "ASESOR",
    "canal": "CANAL",
    "texto": "MENSAJE",
    "sector_derivado": "SECTOR",
    "fecha_derivacion": "FECHA_DERIV",
    "fecha_primera_respuesta": "FECHA_RTA",
}

MAPEO_2026 = {nombre: nombre for nombre in (
    "id_consulta", "fecha_hora", "id_aviso", "id_usuario", "id_inmobiliaria",
    "id_asesor", "canal", "texto", "sector_derivado", "fecha_derivacion",
    "fecha_primera_respuesta",
)}

COLUMNAS_NEGOCIO = tuple(MAPEO_2026)
COLUMNAS_FECHA_ORIGEN = (
    "_fecha_hora_origen", "_fecha_derivacion_origen", "_fecha_respuesta_origen",
)


def validar_catalogo(spark, catalogo):
    catalogo = catalogo.strip()
    if not catalogo or any(c in catalogo for c in ("/", "\\")):
        raise ValueError("Indicá un catálogo válido.")
    if catalogo.lower() in {"system", "samples", "hive_metastore"}:
        raise ValueError("Elegí un catálogo de trabajo de Unity Catalog.")
    if catalogo not in {fila[0] for fila in spark.sql("SHOW CATALOGS").collect()}:
        raise ValueError(f"El catálogo {catalogo!r} no está disponible.")
    return catalogo


def armonizar_consultas(df, mapeo, sistema_origen):
    """Proyecta ambos sistemas al contrato estándar con nombres del esquema reciente."""
    columnas_origen = list(mapeo.values())
    selecciones = [
        F.trim(F.col(origen)).alias(destino)
        for destino, origen in mapeo.items()
        if destino != "texto"
    ]
    selecciones.append(F.col(mapeo["texto"]).alias("texto"))
    selecciones.extend([
        F.col(mapeo["fecha_hora"]).alias("_fecha_hora_origen"),
        F.col(mapeo["fecha_derivacion"]).alias("_fecha_derivacion_origen"),
        F.col(mapeo["fecha_primera_respuesta"]).alias("_fecha_respuesta_origen"),
        F.lit(sistema_origen).alias("sistema_origen"),
        F.to_json(
            F.struct(*[F.col(columna) for columna in columnas_origen]),
            {"ignoreNullFields": "false"},
        ).alias("fila_origen"),
        F.col("_archivo_origen"),
        F.col("_fecha_ingesta"),
    ])
    return df.select(*selecciones)


def procesar_consultas(spark, catalogo):
    """Unifica consultas, aplica validaciones y preserva filas rechazadas completas."""
    catalogo = validar_catalogo(spark, catalogo)
    catalogo_sql = "`" + catalogo.replace("`", "``") + "`"

    tabla_bronze_2025 = f"{catalogo_sql}.bronze.consultas_oct_dic_2025"
    tabla_bronze_2026 = f"{catalogo_sql}.bronze.consultas_ene_jul_2026"
    tabla_silver = f"{catalogo_sql}.silver.consultas"
    tabla_cuarentena = f"{catalogo_sql}.silver.consultas_cuarentena"

    df_2025 = armonizar_consultas(spark.table(tabla_bronze_2025), MAPEO_2025, "sistema_2025")
    df_2026 = armonizar_consultas(spark.table(tabla_bronze_2026), MAPEO_2026, "sistema_2026")
    filas_entrada = df_2025.count() + df_2026.count()
    fecha_proceso = datetime.now(timezone.utc)

    df = df_2025.unionByName(df_2026)
    for origen, destino in zip(COLUMNAS_FECHA_ORIGEN, (
        "_fecha_hora_parseada", "_fecha_derivacion_parseada", "_fecha_respuesta_parseada",
    )):
        df = convertir_timestamp_seguro(df, origen, destino)

    # La deduplicación es local al sistema. Nunca descarta filas solo porque
    # coincida un ID entre dos fuentes distintas.
    df = df.withColumn(
        "_contenido_negocio",
        F.sha2(F.to_json(F.struct(*[F.col(nombre) for nombre in COLUMNAS_NEGOCIO]),
                         {"ignoreNullFields": "false"}), 256),
    )
    por_copia = Window.partitionBy("sistema_origen", "id_consulta", "_contenido_negocio").orderBy(
        F.col("_archivo_origen").asc_nulls_last(), F.col("_fecha_ingesta").asc_nulls_last(),
    )
    estadisticas_id = df.groupBy("sistema_origen", "id_consulta").agg(
        F.countDistinct("_contenido_negocio").alias("_versiones_por_id"),
        F.count("*").alias("_copias_por_id"),
    )
    df = (
        df.join(estadisticas_id, on=["sistema_origen", "id_consulta"], how="left")
        .withColumn("_numero_copia", F.row_number().over(por_copia))
    )

    c_id_invalido = F.col("id_consulta").isNull() | (F.col("id_consulta") == "")
    c_fecha_invalida = F.col("_fecha_hora_parseada").isNull()
    c_derivacion_invalida = (
        F.col("_fecha_derivacion_origen").isNotNull()
        & (F.trim(F.col("_fecha_derivacion_origen")) != "")
        & F.col("_fecha_derivacion_parseada").isNull()
    )
    c_respuesta_invalida = (
        F.col("_fecha_respuesta_origen").isNotNull()
        & (F.trim(F.col("_fecha_respuesta_origen")) != "")
        & F.col("_fecha_respuesta_parseada").isNull()
    )
    c_inmobiliaria_invalida = F.col("id_inmobiliaria").isNull() | (F.col("id_inmobiliaria") == "")
    c_derivacion_antes_consulta = (
        F.col("_fecha_derivacion_parseada").isNotNull()
        & (F.col("_fecha_derivacion_parseada") < F.col("_fecha_hora_parseada"))
    )
    c_respuesta_antes_consulta = (
        F.col("_fecha_respuesta_parseada").isNotNull()
        & (F.col("_fecha_respuesta_parseada") < F.col("_fecha_hora_parseada"))
    )
    c_respuesta_antes_derivacion = (
        F.col("_fecha_respuesta_parseada").isNotNull()
        & F.col("_fecha_derivacion_parseada").isNotNull()
        & (F.col("_fecha_respuesta_parseada") < F.col("_fecha_derivacion_parseada"))
    )
    c_id_conflictivo = (~c_id_invalido) & (F.col("_versiones_por_id") > 1)
    c_copia_exacta_extra = (
        (~c_id_invalido)
        & (F.col("_versiones_por_id") == 1)
        & (F.col("_copias_por_id") > 1)
        & (F.col("_numero_copia") > 1)
    )

    df = df.withColumn(
        "_motivos_rechazo",
        construir_motivos_rechazo([
            (c_id_invalido, "id_consulta_vacio_o_nulo"),
            (c_fecha_invalida, "fecha_hora_vacia_o_invalida"),
            (c_derivacion_invalida, "fecha_derivacion_invalida"),
            (c_respuesta_invalida, "fecha_primera_respuesta_invalida"),
            (c_inmobiliaria_invalida, "id_inmobiliaria_vacio_o_nulo"),
            (c_derivacion_antes_consulta, "derivacion_anterior_a_consulta"),
            (c_respuesta_antes_consulta, "respuesta_anterior_a_consulta"),
            (c_respuesta_antes_derivacion, "respuesta_anterior_a_derivacion"),
            (c_id_conflictivo, "id_repetido_con_datos_distintos_en_mismo_sistema"),
            (c_copia_exacta_extra, "copia_exacta_duplicada_en_mismo_sistema"),
        ]),
    )

    columnas_publicas = [
        F.col("id_consulta"),
        F.col("_fecha_hora_parseada").alias("fecha_hora"),
        F.to_date(F.col("_fecha_hora_parseada")).alias("fecha"),
        *[F.col(nombre) for nombre in COLUMNAS_NEGOCIO[2:9]],
        F.col("_fecha_derivacion_parseada").alias("fecha_derivacion"),
        F.col("_fecha_respuesta_parseada").alias("fecha_primera_respuesta"),
        F.col("sistema_origen"),
        F.col("_archivo_origen"),
        F.col("_fecha_ingesta"),
        F.lit(fecha_proceso).alias("_fecha_procesamiento_silver"),
    ]
    df_validos = df.filter(F.size(F.col("_motivos_rechazo")) == 0).select(*columnas_publicas)

    # La cuarentena contiene el contrato común completo, fechas originales, JSON
    # de la fila con nombres de origen y todos los metadatos de procedencia.
    df_cuarentena = df.filter(F.size(F.col("_motivos_rechazo")) > 0).select(
        *[F.col(nombre) for nombre in COLUMNAS_NEGOCIO],
        *[F.col(nombre) for nombre in COLUMNAS_FECHA_ORIGEN],
        F.col("sistema_origen"), F.col("fila_origen"), F.col("_archivo_origen"),
        F.col("_fecha_ingesta"), F.col("_motivos_rechazo"),
        F.lit(fecha_proceso).alias("_fecha_rechazo_silver"),
    )

    df_validos.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(tabla_silver)
    df_cuarentena.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(tabla_cuarentena)

    return resumir_calidad(spark, tabla_silver, tabla_cuarentena, "consultas", filas_entrada)
