"""Ingesta Bronze del protocolo interno de retención (Situación 7 · RAG/Agente)."""

from __future__ import annotations

from datetime import datetime, timezone

try:
    from rag.generar_protocolo import generar_registros_protocolo
except ImportError:
    from src.rag.generar_protocolo import generar_registros_protocolo

COLUMNAS_PROTOCOLO = (
    "id_documento",
    "fuente",
    "version_raw",
    "estado_raw",
    "fecha_publicacion_raw",
    "seccion_raw",
    "texto_crudo",
)


def ingerir_protocolo(spark, catalogo, raiz_fuentes=None):  # noqa: ARG001
    """Ingesta cruda del protocolo sintético en `<catalogo>.bronze.protocolo_retencion_raw`."""
    catalogo_sql = "`" + catalogo.strip().strip("`").replace("`", "``") + "`"
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {catalogo_sql}.`bronze`")

    registros = generar_registros_protocolo()
    ts_ingesta = datetime.now(timezone.utc).isoformat()
    filas = [
        {
            "id_documento": str(r["id_documento"]),
            "fuente": str(r["fuente"]),
            "version_raw": str(r["version_raw"]),
            "estado_raw": str(r["estado_raw"]),
            "fecha_publicacion_raw": str(r["fecha_publicacion"]),
            "seccion_raw": str(r["seccion"]),
            "texto_crudo": str(r["texto_crudo"]),
            "_source_file": "src/rag/generar_protocolo.py",
            "_ingested_at": ts_ingesta,
        }
        for r in registros
    ]

    tabla_fq = f"{catalogo_sql}.`bronze`.`protocolo_retencion_raw`"
    (
        spark.createDataFrame(filas)
        .write.format("delta")
        .mode("overwrite")
        .option("overwriteSchema", "true")
        .saveAsTable(tabla_fq)
    )

    hist = spark.sql(f"DESCRIBE HISTORY {tabla_fq} LIMIT 1").first()
    version_delta = int(hist["version"]) if hist is not None else 0
    n = len(filas)
    return {
        "tabla": f"{catalogo.strip()}.bronze.protocolo_retencion_raw",
        "filas_entrada": n,
        "filas_salida": n,
        "version_delta": version_delta,
        "estado": "OK",
    }
