"""Métricas de calidad, auditoría y funciones auxiliares para la capa Silver."""

from pyspark.sql import functions as F


def resumir_calidad(spark, tabla_valida, tabla_cuarentena, nombre_entidad, filas_entrada):
    """Calcula las métricas de aceptación y conteo para el reporte de calidad."""
    filas_validas = spark.table(tabla_valida).count()
    filas_cuarentena = spark.table(tabla_cuarentena).count()

    porcentaje_aceptacion = round((filas_validas / filas_entrada * 100), 2) if filas_entrada > 0 else 0.0

    motivos_df = (
        spark.table(tabla_cuarentena)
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

