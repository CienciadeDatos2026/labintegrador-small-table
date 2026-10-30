"""Conteos de carga y comprobación opcional de idempotencia en Delta."""


def verificar_conteo(esperado, observado, etapa):
    """Detener la ejecución si cambia la cantidad de registros en una etapa."""
    if esperado != observado:
        raise ValueError(f"Conteos distintos ({etapa}): origen={esperado}, observado={observado}.")


def verificar_versiones(spark, tabla_sql, version_a, version_b, columnas):
    """Comparación exacta de valores y multiplicidades, sin columnas técnicas."""
    anterior = spark.read.option("versionAsOf", version_a).table(tabla_sql).select(*columnas)
    posterior = spark.read.option("versionAsOf", version_b).table(tabla_sql).select(*columnas)
    if anterior.schema != posterior.schema:
        raise ValueError(f"Cambió el esquema de negocio al recargar {tabla_sql}.")
    if anterior.exceptAll(posterior).limit(1).count() or posterior.exceptAll(anterior).limit(1).count():
        raise ValueError(f"La recarga cambió registros de negocio en {tabla_sql}.")


def ultima_version(spark, tabla_sql):
    return int(spark.sql(f"DESCRIBE HISTORY {tabla_sql} LIMIT 1").first()["version"])
