"""Métricas de calidad, auditoría y funciones de parseo seguro para la capa Silver."""

from pyspark.sql import functions as F


def limpiar_meses_espanol(col_expr):
    """Normaliza abreviaturas de meses en español (ej: 14-abr-2025 -> 14-04-2025)."""
    c = F.lower(F.trim(col_expr))
    meses = {
        "ene": "01", "feb": "02", "mar": "03", "abr": "04",
        "may": "05", "jun": "06", "jul": "07", "ago": "08",
        "sep": "09", "oct": "10", "nov": "11", "dic": "12",
    }
    for mes_txt, mes_num in meses.items():
        c = F.regexp_replace(c, f"-{mes_txt}-", f"-{mes_num}-")
        c = F.regexp_replace(c, f"/{mes_txt}/", f"-{mes_num}-")
        c = F.regexp_replace(c, f" {mes_txt} ", f"-{mes_num}-")
    return c


def convertir_fecha_segura(df, col_origen, col_destino):
    """Parsea fechas en múltiples formatos usando try_to_date para no romper en modo ANSI."""
    temp_col = f"_temp_f_{col_origen}"
    df_temp = df.withColumn(temp_col, limpiar_meses_espanol(F.col(col_origen)))
    return (
        df_temp.withColumn(
            col_destino,
            F.when(
                F.col(col_origen).isNotNull() & (F.trim(F.col(col_origen)) != ""),
                F.coalesce(
                    F.expr(f"try_to_date({temp_col}, 'dd-MM-yyyy')"),
                    F.expr(f"try_to_date({temp_col}, 'd-M-yyyy')"),
                    F.expr(f"try_to_date({temp_col}, 'yyyy-MM-dd')"),
                    F.expr(f"try_to_date({temp_col}, 'dd/MM/yyyy')"),
                    F.expr(f"try_to_date({temp_col}, 'd/M/yyyy')"),
                    F.expr(f"try_cast({temp_col} as date)"),
                ),
            ).otherwise(F.lit(None).cast("date")),
        )
        .drop(temp_col)
    )


def convertir_timestamp_seguro(df, col_origen, col_destino):
    """Parsea timestamps en múltiples formatos usando try_to_timestamp para no romper en modo ANSI."""
    temp_col = f"_temp_ts_{col_origen}"
    df_temp = df.withColumn(temp_col, limpiar_meses_espanol(F.col(col_origen)))
    return (
        df_temp.withColumn(
            col_destino,
            F.when(
                F.col(col_origen).isNotNull() & (F.trim(F.col(col_origen)) != ""),
                F.coalesce(
                    F.expr(f"try_to_timestamp({temp_col}, 'yyyy-MM-dd HH:mm:ss')"),
                    F.expr(f"try_to_timestamp({temp_col}, 'dd-MM-yyyy HH:mm:ss')"),
                    F.expr(f"try_to_timestamp({temp_col}, 'dd/MM/yyyy HH:mm:ss')"),
                    F.expr(f"try_to_timestamp({temp_col}, 'dd/MM/yyyy HH:mm')"),
                    F.expr(f"try_to_timestamp({temp_col}, 'dd-MM-yyyy HH:mm')"),
                    F.expr(f"try_to_timestamp({temp_col}, 'dd-MM-yyyy')"),
                    F.expr(f"try_to_timestamp({temp_col}, 'yyyy-MM-dd')"),
                    F.expr(f"try_cast({temp_col} as timestamp)"),
                ),
            ).otherwise(F.lit(None).cast("timestamp")),
        )
        .drop(temp_col)
    )


def construir_motivos_rechazo(reglas):
    """Devuelve todos los motivos cuyas reglas resulten verdaderas."""
    motivos = F.array(*[
        F.when(condicion, F.lit(motivo))
        for condicion, motivo in reglas
    ])
    return F.filter(motivos, lambda motivo: motivo.isNotNull())


def resumir_calidad(
    spark,
    tabla_valida,
    tabla_cuarentena,
    nombre_entidad,
    filas_entrada,
    filas_validas_override=None,
):
    """Calcula las métricas de aceptación y conteo para el reporte de calidad."""
    filas_validas = (
        filas_validas_override
        if filas_validas_override is not None
        else spark.table(tabla_valida).count()
    )
    filas_cuarentena = spark.table(tabla_cuarentena).count()
    if filas_validas + filas_cuarentena != filas_entrada:
        raise ValueError(
            f"Balance de calidad inconsistente para {nombre_entidad}: "
            f"entrada={filas_entrada}, válidas={filas_validas}, "
            f"cuarentena={filas_cuarentena}."
        )

    porcentaje_aceptacion = round((filas_validas / filas_entrada * 100), 2) if filas_entrada > 0 else 0.0

    motivos_df = (
        spark.table(tabla_cuarentena)
        .select(F.explode("_motivos_rechazo").alias("_motivo_rechazo"))
        .groupBy("_motivo_rechazo")
        .count()
        .orderBy(F.col("count").desc())
    )
    motivos_lista = [f"{fila['_motivo_rechazo']} ({fila['count']})" for fila in motivos_df.collect()]
    motivos_str = ", ".join(motivos_lista) if motivos_lista else "Ninguno"

    return {
        "entidad": nombre_entidad,
        "filas_entrada_bronze": filas_entrada,
        "filas_validas_silver": filas_validas,
        "filas_cuarentena": filas_cuarentena,
        "porcentaje_aceptacion": f"{porcentaje_aceptacion}%",
        "motivos_descarte": motivos_str,
    }
