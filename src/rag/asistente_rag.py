"""Asistente RAG con control de vigencia, citas obligatorias, abstención y evaluación Recall@k."""

from __future__ import annotations

from dataclasses import dataclass, field
import time
from typing import Any

from src.text_to_sql.cliente_llm import ClienteLLM, RespuestaLLM

from .recuperador import ResultadoRecuperacion

FRASE_ABSTENCION = (
    "No cuento con información suficiente en los documentos recuperados para responder esta consulta."
)


@dataclass
class RespuestaRAG:
    """Resultado trazable de una consulta al asistente RAG."""

    pregunta: str
    respuesta: str
    abstencion: bool
    chunks_recuperados: list[ResultadoRecuperacion] = field(default_factory=list)
    citas: list[str] = field(default_factory=list)
    filtros_aplicados: dict[str, Any] = field(default_factory=dict)
    latencia_ms: int = 0
    modelo: str | None = None


class AsistenteRAG:
    """Asistente de Preguntas y Respuestas fundamentado en chunks recuperados."""

    def __init__(
        self,
        *,
        recuperador: Any,
        cliente_llm: ClienteLLM | Any | None = None,
        k_defecto: int = 4,
        umbral_minimo_score: float = 0.01,
    ) -> None:
        self.recuperador = recuperador
        self.cliente_llm = cliente_llm
        self.k_defecto = int(k_defecto)
        self.umbral_minimo_score = float(umbral_minimo_score)

    def responder(
        self,
        pregunta: str,
        *,
        k: int | None = None,
        filtros: dict[str, Any] | None = None,
        solo_vigentes: bool = True,
    ) -> RespuestaRAG:
        inicio = time.perf_counter()
        filtros_efectivos = dict(filtros or {})
        if solo_vigentes and "vigencia" not in filtros_efectivos:
            filtros_efectivos["vigencia"] = "vigente"

        recuperados: list[ResultadoRecuperacion] = self.recuperador.buscar(
            pregunta,
            k=k or self.k_defecto,
            filtros=filtros_efectivos,
        )

        # Abstención temprana si no se recupera evidencia relevante
        if not recuperados or recuperados[0].score < self.umbral_minimo_score:
            return RespuestaRAG(
                pregunta=pregunta,
                respuesta=FRASE_ABSTENCION,
                abstencion=True,
                chunks_recuperados=recuperados,
                citas=[],
                filtros_aplicados=filtros_efectivos,
                latencia_ms=int((time.perf_counter() - inicio) * 1000),
            )

        citas = [r.chunk.chunk_id for r in recuperados]
        if self.cliente_llm is None:
            resumen = "\n\n".join(
                f"[{r.chunk.chunk_id}] {r.chunk.texto}" for r in recuperados
            )
            return RespuestaRAG(
                pregunta=pregunta,
                respuesta=resumen,
                abstencion=False,
                chunks_recuperados=recuperados,
                citas=citas,
                filtros_aplicados=filtros_efectivos,
                latencia_ms=int((time.perf_counter() - inicio) * 1000),
            )

        bloques_contexto = []
        for idx, r in enumerate(recuperados, start=1):
            meta = r.chunk.metadata
            bloques_contexto.append(
                f"### Fragmento {idx} (id={r.chunk.chunk_id} | tipo={meta.get('tipo')} "
                f"| vigencia={meta.get('vigencia')} | version={meta.get('version', '-')})\n"
                f"{r.chunk.texto}"
            )
        contexto_txt = "\n\n".join(bloques_contexto)

        prompt_sistema = (
            "Sos un asistente interno para el equipo de Cuentas y Retención de Properati Argentina.\n"
            "Reglas estrictas:\n"
            "1. Respondé EXCLUSIVAMENTE con la información presente en los fragmentos recuperados.\n"
            "2. Citá siempre entre corchetes el id del fragmento usado, ej: [proto_v2.0_...].\n"
            "3. Si los fragmentos NO contienen la respuesta a la pregunta, respondé exactamente:\n"
            f"   \"{FRASE_ABSTENCION}\"\n"
            "4. Nunca inventes cifras, políticas ni datos que no figuren en el contexto."
        )
        prompt_usuario = (
            f"Pregunta del encargado de retención:\n{pregunta}\n\n"
            f"Fragmentos recuperados:\n{contexto_txt}"
        )

        resp_llm: RespuestaLLM = self.cliente_llm.generar(
            prompt_usuario,
            prompt_sistema=prompt_sistema,
            temperatura=0.0,
            max_tokens=600,
        )
        texto = resp_llm.texto.strip()
        es_abstencion = "no cuento con información suficiente" in texto.lower()

        return RespuestaRAG(
            pregunta=pregunta,
            respuesta=texto,
            abstencion=es_abstencion,
            chunks_recuperados=recuperados,
            citas=[] if es_abstencion else citas,
            filtros_aplicados=filtros_efectivos,
            latencia_ms=int((time.perf_counter() - inicio) * 1000),
            modelo=resp_llm.modelo,
        )


def evaluar_recall_at_k(
    recuperador: Any,
    preguntas: list[dict[str, Any]],
    *,
    k: int = 5,
) -> dict[str, Any]:
    """Evalúa Recall@k y MRR sobre preguntas con ground truth (excluye negativas)."""
    evaluables = [p for p in preguntas if p.get("espera_abstencion") is not True]
    aciertos = 0
    suma_rr = 0.0
    detalle: list[dict[str, Any]] = []

    for item in evaluables:
        filtros = dict(item.get("filtros") or {})
        if item.get("solo_vigentes", True) and "vigencia" not in filtros:
            filtros["vigencia"] = "vigente"

        recuperados = recuperador.buscar(item["pregunta"], k=k, filtros=filtros)
        patrones = [p.lower() for p in item.get("palabras_clave_esperadas", [])]
        seccion_esperada = (item.get("seccion_esperada") or "").lower()

        rango_acierto: int | None = None
        for pos, r in enumerate(recuperados, start=1):
            texto_low = r.chunk.texto.lower()
            sec_low = str(r.chunk.metadata.get("seccion", "")).lower()
            cumple_seccion = (not seccion_esperada) or (seccion_esperada in sec_low)
            cumple_claves = all(p in texto_low for p in patrones)
            if cumple_seccion and cumple_claves:
                rango_acierto = pos
                break

        hit = rango_acierto is not None
        if hit:
            aciertos += 1
            suma_rr += 1.0 / rango_acierto

        detalle.append(
            {
                "id": item["id"],
                "hit": hit,
                "posicion_acierto": rango_acierto,
                "top_chunk": recuperados[0].chunk.chunk_id if recuperados else None,
                "top_score": round(recuperados[0].score, 4) if recuperados else 0.0,
            }
        )

    total = len(evaluables)
    return {
        "k": k,
        "total_evaluadas": total,
        "aciertos": aciertos,
        "recall_at_k": round(aciertos / total, 4) if total else 0.0,
        "mrr": round(suma_rr / total, 4) if total else 0.0,
        "detalle": detalle,
    }
