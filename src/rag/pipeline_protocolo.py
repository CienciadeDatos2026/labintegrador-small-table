"""Helper de carga Gold y ejecución puntual del protocolo vía `src/medallion/`."""

from __future__ import annotations

from typing import Any

from src.medallion.bronze.protocolo import ingerir_protocolo
from src.medallion.silver.protocolo import procesar_protocolo

from .corpus import Chunk


def _cat(catalogo: str) -> str:
    return "`" + catalogo.strip().strip("`").replace("`", "``") + "`"


def ejecutar_gold_protocolo(spark: Any, catalogo: str) -> int:
    """Publica `<catalogo>.gold.corpus_protocolo_retencion` desde Silver."""
    cat = _cat(catalogo)
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {cat}.`gold`")
    spark.sql(
        f"""
        CREATE OR REPLACE TABLE {cat}.`gold`.`corpus_protocolo_retencion` AS
        SELECT
            id_documento AS chunk_id,
            fuente,
            'politica' AS tipo,
            version,
            vigencia,
            CAST(fecha_publicacion AS STRING) AS fecha,
            seccion,
            texto_limpio AS texto
        FROM {cat}.`silver`.`protocolo_retencion`
        ORDER BY version DESC, chunk_id ASC
        """
    )
    return int(
        spark.sql(f"SELECT COUNT(*) AS n FROM {cat}.`gold`.`corpus_protocolo_retencion`").first()["n"]
    )


def ejecutar_medallion_protocolo(spark: Any, catalogo: str) -> dict[str, int]:
    """Ejecuta Bronze -> Silver -> Gold del protocolo usando los módulos de `src/medallion/`."""
    res_bronze = ingerir_protocolo(spark, catalogo)
    res_silver = procesar_protocolo(spark, catalogo)
    n_gold = ejecutar_gold_protocolo(spark, catalogo)
    return {
        "bronze": int(res_bronze["filas_salida"]),
        "silver": int(res_silver["filas_validas_silver"]),
        "gold": n_gold,
    }


def cargar_protocolo_desde_gold(spark: Any, catalogo: str) -> list[Chunk]:
    """Carga los chunks del protocolo directamente desde `<catalogo>.gold.corpus_protocolo_retencion`."""
    cat = _cat(catalogo)
    filas = spark.sql(
        f"""
        SELECT chunk_id, fuente, tipo, version, vigencia, fecha, seccion, texto
        FROM {cat}.`gold`.`corpus_protocolo_retencion`
        ORDER BY chunk_id ASC
        """
    ).collect()
    return [
        Chunk(
            chunk_id=str(f["chunk_id"]),
            texto=str(f["texto"]),
            metadata={
                "fuente": str(f["fuente"]),
                "tipo": str(f["tipo"]),
                "version": str(f["version"]),
                "vigencia": str(f["vigencia"]),
                "fecha": str(f["fecha"]),
                "seccion": str(f["seccion"]),
            },
        )
        for f in filas
    ]
