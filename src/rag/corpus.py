"""Carga y chunking con metadata para el sistema RAG (Protocolo + Reclamos Gold)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Any

RUTA_PROTOCOLO_DEFECTO = (
    Path(__file__).resolve().parents[2] / "docs" / "rag" / "protocolo_retencion.md"
)

_RE_ENCABEZADO = re.compile(r"^(#{2,3})\s+(.+?)\s*$")


@dataclass
class Chunk:
    """Unidad mínima indexable con texto y metadata estructurada para filtrado."""

    chunk_id: str
    texto: str
    metadata: dict[str, Any] = field(default_factory=dict)


def _slug(texto: str) -> str:
    limpio = re.sub(r"[^a-zA-Z0-9]+", "_", texto.lower()).strip("_")
    return limpio[:48] or "seccion"


def chunkear_protocolo_markdown(ruta: str | Path | None = None) -> list[Chunk]:
    """Divide `protocolo_retencion.md` por secciones preservando vigencia y versión.

    Reglas de etiquetado de vigencia:
    - Secciones bajo `## 4. Versión 1.0 (Obsoleta...)` -> `vigencia="obsoleta"`, `version="v1.0"`.
    - Resto de secciones operativas (`v2.0`, `FAQ`, `Objetivo`, `Control de Versiones`)
      -> `vigencia="vigente"`, `version="v2.0"`.
    """
    ruta_objetivo = Path(ruta) if ruta is not None else RUTA_PROTOCOLO_DEFECTO
    if not ruta_objetivo.is_file():
        raise FileNotFoundError(f"No se encuentra el documento de protocolo: {ruta_objetivo}")

    lineas = ruta_objetivo.read_text(encoding="utf-8").splitlines()
    bloques: list[tuple[str, str, list[str]]] = []

    seccion_h2 = "introduccion"
    seccion_actual = "introduccion"
    buffer: list[str] = []

    for linea in lineas:
        m = _RE_ENCABEZADO.match(linea)
        if m:
            if buffer:
                contenido = "\n".join(buffer).strip()
                if contenido:
                    bloques.append((seccion_h2, seccion_actual, buffer))
                buffer = []
            nivel, titulo = m.group(1), m.group(2).strip()
            if nivel == "##":
                seccion_h2 = titulo
                seccion_actual = titulo
            else:
                seccion_actual = f"{seccion_h2} > {titulo}"
            buffer.append(linea)
        else:
            buffer.append(linea)

    if buffer:
        contenido = "\n".join(buffer).strip()
        if contenido:
            bloques.append((seccion_h2, seccion_actual, buffer))

    chunks: list[Chunk] = []
    for idx, (h2, titulo_completo, lineas_bloque) in enumerate(bloques, start=1):
        texto = "\n".join(lineas_bloque).strip()
        # Omitir bloques puramente decorativos o índice
        if len(texto) < 40 or "índice general" in h2.lower():
            continue

        es_obsoleta = "versión 1.0" in h2.lower() or "obsoleta" in h2.lower()
        vigencia = "obsoleta" if es_obsoleta else "vigente"
        version = "v1.0" if es_obsoleta else "v2.0"
        fecha_doc = "2025-01-15" if es_obsoleta else "2026-01-02"

        chunk_id = f"proto_{version}_{idx:02d}_{_slug(titulo_completo)}"
        chunks.append(
            Chunk(
                chunk_id=chunk_id,
                texto=texto,
                metadata={
                    "fuente": ruta_objetivo.name,
                    "tipo": "politica",
                    "vigencia": vigencia,
                    "version": version,
                    "fecha": fecha_doc,
                    "seccion": titulo_completo,
                },
            )
        )

    return chunks


def cargar_reclamos_desde_registros(registros: list[dict[str, Any]]) -> list[Chunk]:
    """Convierte registros de reclamos (Gold) en Chunks con metadata de cliente."""
    chunks: list[Chunk] = []
    for reg in registros:
        texto_crudo = str(reg.get("texto") or "").strip()
        if not texto_crudo:
            continue
        id_reclamo = str(reg.get("id_reclamo") or f"REC-{len(chunks) + 1}")
        id_inmob = reg.get("id_inmobiliaria")
        razon_social = str(reg.get("razon_social") or "").strip()
        plan = str(reg.get("plan") or "sin_plan").strip()
        prioridad = str(reg.get("prioridad_asignada") or "sin_prioridad").strip()
        categoria = str(reg.get("categoria") or "sin_categoria").strip()
        fecha = str(reg.get("fecha_reclamo") or "").strip()

        encabezado = (
            f"[Reclamo {id_reclamo} | Inmobiliaria {id_inmob} ({razon_social}) | "
            f"Plan: {plan} | Prioridad: {prioridad} | Categoría: {categoria} | Fecha: {fecha}]"
        )
        chunks.append(
            Chunk(
                chunk_id=f"reclamo_{id_reclamo}",
                texto=f"{encabezado}\n{texto_crudo}",
                metadata={
                    "fuente": "gold.fact_reclamo",
                    "tipo": "reclamo",
                    "vigencia": "vigente",
                    "id_reclamo": id_reclamo,
                    "id_inmobiliaria": id_inmob,
                    "razon_social": razon_social,
                    "plan": plan,
                    "prioridad": prioridad,
                    "categoria": categoria,
                    "fecha": fecha,
                },
            )
        )
    return chunks


def cargar_reclamos_desde_spark(
    spark: Any,
    catalogo: str,
    *,
    limite: int | None = None,
) -> list[Chunk]:
    """Lee `fact_reclamo.texto` unido a sus dimensiones Gold en Databricks."""
    cat = catalogo.strip().strip("`")
    clausula_limit = f"LIMIT {int(limite)}" if limite is not None else ""
    sql = f"""
        SELECT
            r.id_reclamo,
            r.texto,
            i.id_inmobiliaria,
            i.razon_social,
            COALESCE(i.plan, 'sin_plan') AS plan,
            COALESCE(p.prioridad_asignada, 'sin_prioridad') AS prioridad_asignada,
            COALESCE(c.categoria, 'sin_categoria') AS categoria,
            CAST(f.fecha AS STRING) AS fecha_reclamo
        FROM `{cat}`.`gold`.`fact_reclamo` r
        JOIN `{cat}`.`gold`.`dim_inmobiliaria` i
          ON r.inmobiliaria_sk = i.inmobiliaria_sk AND i.es_actual = true
        LEFT JOIN `{cat}`.`gold`.`dim_prioridad` p
          ON r.prioridad_sk = p.prioridad_sk
        LEFT JOIN `{cat}`.`gold`.`dim_categoria_reclamo` c
          ON r.categoria_sk = c.categoria_sk
        LEFT JOIN `{cat}`.`gold`.`dim_fecha` f
          ON r.fecha_reclamo_sk = f.fecha_sk
        WHERE r.texto IS NOT NULL AND TRIM(r.texto) <> ''
        ORDER BY f.fecha DESC, r.id_reclamo ASC
        {clausula_limit}
    """
    filas = [fila.asDict(recursive=True) for fila in spark.sql(sql).collect()]
    return cargar_reclamos_desde_registros(filas)
