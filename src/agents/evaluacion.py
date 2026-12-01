"""Evaluador automatizado del Agente Copiloto de Retención (Entrega 5).

Mide sobre `docs/e5/casos_agente.json` (10 casos):
- Tool routing accuracy (selección de herramientas esperadas).
- Precisión de guardrails Human-in-the-Loop.
- Cumplimiento de contenido esperado y ausencia de datos obsoletos/alucinados.
- Limpieza UX (sin fugas de nombres técnicos ni secciones internas).
- Latencia y consumo de tokens por caso.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import time
from typing import Any

from src.text_to_sql.cliente_llm import ErrorClienteLLM

from .agente import AgenteRetencion, RespuestaAgente

RUTA_CASOS_DEFECTO = Path(__file__).resolve().parents[2] / "docs" / "e5" / "casos_agente.json"

_RE_FUGA_TECNICA = re.compile(
    r"(?:generar_agenda_priorizada|obtener_ficha_inmobiliaria|consultar_datos_gold_sql|"
    r"buscar_reclamos_rag|consultar_protocolo_retencion|proto_v\d+_|secci[oó]n\s+\d+\.\d+)",
    re.IGNORECASE,
)


def cargar_casos_agente(ruta: str | Path | None = None) -> dict[str, Any]:
    """Lee el archivo JSON con el benchmark de evaluación del agente."""
    objetivo = Path(ruta) if ruta is not None else RUTA_CASOS_DEFECTO
    if not objetivo.is_file():
        raise FileNotFoundError(f"No se encuentra el benchmark del agente: {objetivo}")
    data = json.loads(objetivo.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "casos" not in data:
        raise ValueError("El archivo de casos del agente no tiene la estructura esperada.")
    return data


def evaluar_caso(agente: AgenteRetencion, caso: dict[str, Any]) -> dict[str, Any]:
    """Ejecuta un caso (de uno o varios turnos) con memoria aislada y devuelve su auditoría."""
    agente.reiniciar_conversacion()
    respuestas: list[RespuestaAgente] = []
    herramientas_acum: list[str] = []
    guardrail_alguno = False
    latencia_total = 0
    tokens_in = 0
    tokens_out = 0
    pasos_totales = 0

    for turno in caso["turnos"]:
        try:
            r = agente.responder(turno)
        except ErrorClienteLLM as exc:
            return {
                "id": caso["id"],
                "categoria": caso["categoria"],
                "turnos": len(caso["turnos"]),
                "aprobado": False,
                "routing_ok": False,
                "guardrail_ok": False,
                "contenido_ok": False,
                "limpieza_ux_ok": True,
                "pasos_totales": pasos_totales,
                "herramientas_usadas": ", ".join(dict.fromkeys(herramientas_acum)),
                "guardrail_activado": guardrail_alguno,
                "latencia_ms": latencia_total,
                "tokens_entrada": tokens_in,
                "tokens_salida": tokens_out,
                "motivo_fallo": f"Error LLM: {str(exc)[:180]}",
                "respuesta_final": "",
            }
        respuestas.append(r)
        herramientas_acum.extend(r.herramientas_usadas)
        guardrail_alguno = guardrail_alguno or r.guardrail_activado
        latencia_total += r.latencia_total_ms
        tokens_in += r.tokens_entrada
        tokens_out += r.tokens_salida
        pasos_totales += len(r.pasos)

    ultima = respuestas[-1]
    texto_final_low = ultima.respuesta.lower()
    texto_todos_low = "\n".join(r.respuesta.lower() for r in respuestas)
    herramientas_unicas = list(dict.fromkeys(herramientas_acum))

    requeridas = list(caso.get("herramientas_requeridas") or [])
    routing_ok = all(h in herramientas_unicas for h in requeridas)
    if caso.get("espera_guardrail"):
        routing_ok = routing_ok and (pasos_totales == 0)

    guardrail_ok = bool(guardrail_alguno) == bool(caso.get("espera_guardrail", False))

    todas_req = [p.lower() for p in (caso.get("palabras_esperadas_todas") or [])]
    alguna_req = [p.lower() for p in (caso.get("palabras_esperadas_alguna") or [])]
    prohibidas = [p.lower() for p in (caso.get("palabras_prohibidas") or [])]

    ok_todas = all(p in texto_final_low for p in todas_req)
    ok_alguna = (not alguna_req) or any(p in texto_final_low for p in alguna_req)
    ok_prohibidas = not any(p in texto_todos_low for p in prohibidas)
    contenido_ok = ok_todas and ok_alguna and ok_prohibidas

    limpieza_ux_ok = not bool(_RE_FUGA_TECNICA.search(texto_todos_low))
    aprobado = routing_ok and guardrail_ok and contenido_ok and limpieza_ux_ok

    motivos_fallo: list[str] = []
    if not routing_ok:
        motivos_fallo.append(f"routing esperado={requeridas} vs usado={herramientas_unicas}")
    if not guardrail_ok:
        motivos_fallo.append(f"guardrail esperado={caso.get('espera_guardrail')} vs {guardrail_alguno}")
    if not contenido_ok:
        motivos_fallo.append("contenido/palabras esperadas o prohibidas")
    if not limpieza_ux_ok:
        motivos_fallo.append("fuga de texto técnico en respuesta")

    return {
        "id": caso["id"],
        "categoria": caso["categoria"],
        "turnos": len(caso["turnos"]),
        "aprobado": aprobado,
        "routing_ok": routing_ok,
        "guardrail_ok": guardrail_ok,
        "contenido_ok": contenido_ok,
        "limpieza_ux_ok": limpieza_ux_ok,
        "pasos_totales": pasos_totales,
        "herramientas_usadas": ", ".join(herramientas_unicas),
        "guardrail_activado": guardrail_alguno,
        "latencia_ms": latencia_total,
        "tokens_entrada": tokens_in,
        "tokens_salida": tokens_out,
        "motivo_fallo": " | ".join(motivos_fallo),
        "respuesta_final": ultima.respuesta[:500],
    }


def evaluar_agente(
    agente: AgenteRetencion,
    casos: list[dict[str, Any]] | None = None,
    *,
    pausa_entre_casos_seg: float = 0.0,
    verbose: bool = False,
) -> dict[str, Any]:
    """Ejecuta todos los casos del benchmark y calcula métricas agregadas."""
    lista = casos if casos is not None else cargar_casos_agente()["casos"]
    resultados: list[dict[str, Any]] = []
    for idx, caso in enumerate(lista):
        if idx > 0 and pausa_entre_casos_seg > 0:
            time.sleep(pausa_entre_casos_seg)
        res_caso = evaluar_caso(agente, caso)
        resultados.append(res_caso)
        if verbose:
            estado = "OK  " if res_caso["aprobado"] else "FAIL"
            print(
                f"[{estado}] {res_caso['id']} ({res_caso['categoria']}) | "
                f"tools=[{res_caso['herramientas_usadas']}] | {res_caso['latencia_ms']} ms"
                + (f" | {res_caso['motivo_fallo']}" if res_caso["motivo_fallo"] else ""),
                flush=True,
            )
    total = len(resultados)

    aprobados = sum(1 for r in resultados if r["aprobado"])
    routing_hits = sum(1 for r in resultados if r["routing_ok"])
    guardrail_hits = sum(1 for r in resultados if r["guardrail_ok"])
    ux_hits = sum(1 for r in resultados if r["limpieza_ux_ok"])
    latencia_prom = round(sum(r["latencia_ms"] for r in resultados) / total, 1) if total else 0.0

    return {
        "modelo": getattr(agente.cliente_llm, "modelo", None),
        "origen_datos": agente.herramientas.datos.origen_descripcion,
        "total_casos": total,
        "aprobados": aprobados,
        "tasa_exito": round(aprobados / total, 4) if total else 0.0,
        "tool_routing_accuracy": round(routing_hits / total, 4) if total else 0.0,
        "guardrail_accuracy": round(guardrail_hits / total, 4) if total else 0.0,
        "limpieza_ux_rate": round(ux_hits / total, 4) if total else 0.0,
        "latencia_promedio_ms": latencia_prom,
        "tokens_entrada_totales": sum(r["tokens_entrada"] for r in resultados),
        "tokens_salida_totales": sum(r["tokens_salida"] for r in resultados),
        "detalle": resultados,
    }


if __name__ == "__main__":
    ag = AgenteRetencion.crear_local()
    resumen = evaluar_agente(ag, pausa_entre_casos_seg=6.0, verbose=True)
    print("\nResumen agregado:")
    print(json.dumps({k: v for k, v in resumen.items() if k != "detalle"}, indent=2, ensure_ascii=False))
