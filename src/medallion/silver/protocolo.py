"""Transformación Silver del protocolo interno de retención (limpieza, vigencia y deduplicación)."""

from __future__ import annotations


def procesar_protocolo(spark, catalogo):
    """Limpia y normaliza `<catalogo>.bronze.protocolo_retencion_raw` hacia Silver."""
    catalogo_sql = "`" + catalogo.strip().strip("`").replace("`", "``") + "`"
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {catalogo_sql}.`silver`")

    tabla_bronze = f"{catalogo_sql}.`bronze`.`protocolo_retencion_raw`"
    tabla_silver = f"{catalogo_sql}.`silver`.`protocolo_retencion`"

    total_bronze = int(spark.sql(f"SELECT COUNT(*) AS n FROM {tabla_bronze}").first()["n"])

    spark.sql(
        f"""
        CREATE OR REPLACE TABLE {tabla_silver} AS
        SELECT
            TRIM(id_documento) AS id_documento,
            TRIM(fuente) AS fuente,
            LOWER(TRIM(version_raw)) AS version,
            CASE
                WHEN UPPER(TRIM(estado_raw)) LIKE '%OBSOLET%'
                  OR LOWER(TRIM(version_raw)) = 'v1.0'
                THEN 'obsoleta'
                ELSE 'vigente'
            END AS vigencia,
            CAST(fecha_publicacion_raw AS DATE) AS fecha_publicacion,
            TRIM(seccion_raw) AS seccion,
            TRIM(texto_crudo) AS texto_limpio,
            _source_file,
            _ingested_at
        FROM (
            SELECT
                *,
                ROW_NUMBER() OVER (
                    PARTITION BY TRIM(id_documento)
                    ORDER BY _ingested_at DESC
                ) AS rn
            FROM {tabla_bronze}
            WHERE texto_crudo IS NOT NULL AND TRIM(texto_crudo) <> ''
        )
        WHERE rn = 1
        """
    )

    total_silver = int(spark.sql(f"SELECT COUNT(*) AS n FROM {tabla_silver}").first()["n"])
    cuarentena = max(total_bronze - total_silver, 0)
    pct = (total_silver / total_bronze * 100.0) if total_bronze else 0.0

    return {
        "entidad": "protocolo_retencion",
        "filas_leidas_bronze": total_bronze,
        "filas_validas_silver": total_silver,
        "filas_cuarentena": cuarentena,
        "porcentaje_aceptacion": f"{pct:.2f}%",
        "estado": "OK",
    }
