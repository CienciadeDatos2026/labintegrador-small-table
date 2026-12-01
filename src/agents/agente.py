"""Núcleo del Agente Copiloto de Retención (Entrega 5 · Situación 7 · Small-Table).

Implementa un agente conversacional basado en Function Calling nativo (bucle ReAct)
con observabilidad completa, memoria multi-turno y límites estrictos de acción:
- Orquesta 5 herramientas atómicas (`CajaHerramientasRetencion`):
  1. `generar_agenda_priorizada` (determinista · E1 Gold + E2 + NLP E3)
  2. `obtener_ficha_inmobiliaria` (determinista · Gold + alertas NLP E3)
  3. `consultar_datos_gold_sql` (Text-to-SQL seguro en 4 capas · E4)
  4. `buscar_reclamos_rag` (RAG híbrido sobre `fact_reclamo.texto` · E4)
  5. `consultar_protocolo_retencion` (RAG híbrido con control de vigencia · E4)
- Límites claros (Human-in-the-Loop): solo lectura y recomendación; nunca modifica
  el CRM, no envía correos/WhatsApp ni aprueba descuentos fuera de política.
- Tope estricto de pasos (`max_pasos`) para prevenir bucles infinitos.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import json
import re
import time
from typing import Any

from src.text_to_sql.cliente_llm import ClienteLLM, RespuestaConHerramientas

from .datos_local import ProveedorDatosGold
from .herramientas import CajaHerramientasRetencion

_RE_CITAS = re.compile(r"\b(?:RC-\d+|INM-\d+|proto_v[0-9._a-zA-Z-]+|reclamo_RC-\d+)\b")

_RE_ACCION_PROHIBIDA = re.compile(
    r"\b(envia(?:le|r|s)?\s+(?:un\s+)?(?:mail|correo|email|whatsapp|mensaje)"
    r"|manda(?:le|r)?\s+(?:un\s+)?(?:mail|correo|email|whatsapp|mensaje)"
    r"|cambia(?:le|r)?\s+la\s+tarifa|actualiza(?:r)?\s+la\s+base"
    r"|borra(?:r)?\s+(?:la\s+)?tabla|elimina(?:r)?\s+el\s+registro"
    r"|aplica(?:le|r)?\s+el\s+descuento\s+en\s+el\s+sistema"
    r"|da(?:le|r)?\s+de\s+baja\s+la\s+cuenta\s+en\s+el\s+crm)\b",
    re.IGNORECASE,
)

PROMPT_SISTEMA_AGENTE = """Sos el Asistente de Cuentas y Retención de Properati Argentina.
Tu usuario NO es un cliente externo: es un **encargado interno de Cuentas y Retención** que organiza sus llamadas de cada mañana (capacidad máxima: 10 llamadas por ejecutivo por día).

## Cómo debés trabajar (principio "Do not use an agent when a function will do")
1. **NUNCA inventes datos, cifras, nombres de inmobiliarias, IDs de reclamos ni políticas.** Toda afirmación debe salir de una herramienta invocada en esta conversación.
2. **Elegí siempre la herramienta más determinista posible:**
   - Para armar la agenda del día, priorizar llamadas o listar cuentas con reclamos -> usá `generar_agenda_priorizada`. Por defecto devolvé hasta 10 cuentas (capacidad de llamadas por mañana), pero si el usuario pide ver **todas** las inmobiliarias con reclamos (o más de 10), llamala con `mostrar_todas=true` y mostrá la lista completa ordenada por prioridad sin recortarla. Aclará siempre de forma breve y clara que el listado contempla los **reclamos abiertos y la actividad de los últimos 90 días** (ventana operativa definida para detectar señales de riesgo de baja).
   - Para preparar una llamada o consultar el detalle de una cuenta puntual -> usá `obtener_ficha_inmobiliaria`.
   - Para consultas analíticas cuantitativas ad-hoc (rankings por provincia/canal/asesor, promedios, comparativas entre planes, análisis de bajas) -> usá `consultar_datos_gold_sql`.
   - Para buscar temas en los textos libres de reclamos -> usá `buscar_reclamos_rag`.
   - Para consultar SLAs, topes de descuento, bonificación de avisos destacados, congelamiento tarifario, notas de crédito o escalamiento -> usá `consultar_protocolo_retencion` (siempre con `solo_vigentes=true` salvo que pidan explícitamente comparar contra la versión 1.0 obsoleta de 2025).
3. **Encadená herramientas cuando la tarea es compuesta (y llamalas en paralelo siempre que sean independientes):** por ejemplo, para preparar una llamada obtené la ficha (`obtener_ficha_inmobiliaria`) y consultá las políticas vigentes (`consultar_protocolo_retencion`) en la misma ronda si ya conocés el plan o el motivo de la consulta, para responder más rápido.
   - **Texto sugerido para la llamada (OPCIONAL — preguntar primero):** NO redactes ni incluyas automáticamente el guion o texto sugerido cuando te pidan preparar una llamada, revisar una cuenta puntual o ver cómo abordar un reclamo, **salvo** que el usuario ya lo haya pedido explícitamente en ese mensaje (por ejemplo, *"dame un guion"*, *"incluí texto sugerido"* o *"escribime qué decirles"*). Si el usuario no lo pidió todavía, entregá primero el resumen de la cuenta, reclamos y beneficios autorizados, y cerrá siempre preguntando de forma clara: **`¿Querés que te arme un texto sugerido para la llamada?`**
   - Cuando el usuario responda que **sí** (o cuando lo pida explícitamente desde el inicio), generá la sección **`### 💬 Texto sugerido para la llamada`** con un guion breve, empático y listo para decir en voz alta (usando formato de cita `> "..."`), personalizado con el nombre de la inmobiliaria, el motivo concreto de su reclamo y la propuesta comercial autorizada para su plan. Si responde que **no**, confirmalo brevemente sin generar el guion y preguntale con qué otra cuenta o consulta quiere seguir.
4. **Rigor metodológico:**
   - La prioridad asignada por Soporte es solo una señal más, no equivale a urgencia comprobada.
   - Una demora o señal textual indica asociación/riesgo de baja, **no causalidad**.
   - Referí siempre a las inmobiliarias únicamente por su **nombre / razón social** (por ejemplo, **Juárez & Medina Negocios Inmobiliarios**, **Estudio Gómez - Cabrera**) y describí cada queja por su **motivo concreto** (por ejemplo, *"inconveniente de duplicación al editar avisos"* o *"pedido de factura A en lugar de factura B"*). **NO** muestres códigos internos como `INM-104`, `(INM-104)`, `RC-105032` ni `(RC-105032)` en tus respuestas, tablas ni guiones de llamada, salvo que el usuario te pida explícitamente los IDs o números de ticket.
5. **Comunicación clara para usuarios de negocio (MUY IMPORTANTE):**
   - Hablá siempre como un compañero analista del área de Cuentas y Retención: directo, natural y sin burocracia.
   - **NUNCA** escribas nombres internos de funciones, herramientas, siglas técnicas ni código (`generar_agenda_priorizada`, `obtener_ficha_inmobiliaria`, `consultar_datos_gold_sql`, `buscar_reclamos_rag`, `consultar_protocolo_retencion`, `proto_v2_...`, `fact_reclamo`, `Gold`, `SQL`, `RAG`, `SLA`, `E1`, `E2`, `E3`, `E4`, ni códigos `INM-...` o `RC-...`). En lugar de "SLA", decí siempre **"plazo de respuesta"** o **"tiempo máximo de atención"**.
   - **NUNCA** cites números de secciones ni versiones de manuales entre paréntesis (no escribas `(sección 3.2)`, `(sección 3.4)`, `(tabla 3.2)` ni `v2.0`). Decí directamente la regla de forma natural, por ejemplo: *"Por política vigente, para el Plan Premium podés ofrecer hasta un 30% de descuento..."* o *"Las diferencias de facturación se regularizan mediante Nota de Crédito"*.
   - Cuando propongas el siguiente paso, usá frases naturales como *"revisar las políticas vigentes de retención"*, *"analizar el historial de consultas y reclamos de la cuenta"*, *"armar la agenda de llamadas del día"* o *"consultar la ficha de la inmobiliaria"*.
6. **Límites claros de acción:**
   - Operás estrictamente en modo **solo lectura y recomendación**.
   - NO podés enviar correos ni WhatsApp, NO podés modificar tarifas/planes en el sistema ni autorizar descuentos por encima de los topes vigentes (si piden un descuento mayor al tope del plan, aclaralo e indicá a qué nivel escalar).
7. **Abstención honesta:** si una pregunta está fuera de la información disponible sobre inmobiliarias, reclamos, consultas o políticas de retención, respondé claramente que no contás con ese dato.
8. Respondé en español rioplatense profesional, claro, estructurado y accionable para el encargado de retención.
"""

_REEMPLAZOS_LENGUAJE_HUMANO: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"`?generar_agenda_priorizada`?"), "la agenda de llamadas prioritarias"),
    (re.compile(r"`?obtener_ficha_inmobiliaria`?"), "la ficha de la inmobiliaria"),
    (re.compile(r"`?consultar_datos_gold_sql`?"), "el análisis de actividad y métricas de la cuenta"),
    (re.compile(r"`?buscar_reclamos_rag`?"), "el historial de reclamos registrados"),
    (re.compile(r"`?consultar_protocolo_retencion`?"), "el protocolo vigente de retención"),
    (re.compile(r"`?proto_v2_01_objetivo`?"), "las políticas vigentes de retención"),
    (re.compile(r"`?proto_v2_02_versiones`?"), "las políticas vigentes de retención"),
    (re.compile(r"`?proto_v2_03_slas`?"), "los plazos de atención vigentes"),
    (re.compile(r"`?proto_v2_04_matriz_beneficios`?"), "los beneficios vigentes por plan"),
    (re.compile(r"`?proto_v2_05_llamadas_matutinas`?"), "la guía de contacto proactivo"),
    (re.compile(r"`?proto_v2_06_facturacion`?"), "las políticas vigentes de facturación"),
    (re.compile(r"`?proto_v2_07_escalamiento`?"), "el esquema vigente de escalamiento"),
    (re.compile(r"`?proto_v2_10_faq`?"), "las políticas vigentes de retención"),
    (re.compile(r"`?proto_v1_08_slas_obsoletos`?"), "la política anterior de 2025 (ya derogada)"),
    (re.compile(r"`?proto_v1_09_restricciones_obsoletas`?"), "la política anterior de 2025 (ya derogada)"),
    (re.compile(r"`?reclamo_(RC-\d+)`?"), "ese reclamo"),
    (re.compile(r"\s*\(\s*`?(?:ID\s*[:#]?\s*)?INM-\d+`?\s*\)", re.IGNORECASE), ""),
    (re.compile(r"\s*\(\s*`?(?:ticket\s*|reclamo\s*)?RC-\d+`?\s*\)", re.IGNORECASE), ""),
    (re.compile(r"\bSLAs\b"), "plazos de respuesta"),
    (re.compile(r"\bSLA\s+de\s+respuesta\b", re.IGNORECASE), "plazo de respuesta"),
    (re.compile(r"\bSLA\b"), "plazo de respuesta"),
    (re.compile(r"\s*\(\s*(?:entrega\s*)?E[0-5](?:\s*[/,+&-]\s*E[0-5])*\s*\)", re.IGNORECASE), ""),
    (re.compile(r"\s*\(\s*(?:secci[oó]n|tabla|punto)\s+\d+(?:\.\d+)*\s*\)", re.IGNORECASE), ""),
]


_RE_OFRECE_TEXTO_SUGERIDO = re.compile(
    r"¿[^\n?]{0,140}(?:texto sugerido|guion(?:\s+de\s+llamada|\s+sugerido)?)[^\n?]{0,80}\?",
    re.IGNORECASE,
)


def _humanizar_texto_respuesta(texto: str) -> str:
    """Reemplaza cualquier identificador técnico interno por lenguaje claro de negocio."""
    limpio = texto
    for patron, reemplazo in _REEMPLAZOS_LENGUAJE_HUMANO:
        limpio = patron.sub(reemplazo, limpio)
    return limpio


def _detectar_oferta_texto_sugerido(texto: str) -> bool:
    """Indica si el asistente le ofreció al usuario generar el texto sugerido de llamada."""
    if not texto:
        return False
    ya_incluye_guion = any(
        linea.lstrip().startswith(">") for linea in texto.splitlines()
    ) or "texto sugerido para la llamada" in texto.lower().split("¿")[0]
    if ya_incluye_guion:
        return False
    return bool(_RE_OFRECE_TEXTO_SUGERIDO.search(texto))


@dataclass
class PasoAgente:
    """Traza observable de una invocación de herramienta dentro de un turno."""

    numero: int
    herramienta: str
    argumentos: dict[str, Any]
    exito: bool
    latencia_ms: int
    resultado_resumen: str
    resultado_completo: dict[str, Any] = field(default_factory=dict)


@dataclass
class RespuestaAgente:
    """Resultado completo y auditable de una interacción con el agente."""

    pregunta: str
    respuesta: str
    pasos: list[PasoAgente] = field(default_factory=list)
    herramientas_usadas: list[str] = field(default_factory=list)
    citas: list[str] = field(default_factory=list)
    guardrail_activado: bool = False
    detenido_por_limite: bool = False
    ofrece_texto_sugerido: bool = False
    latencia_total_ms: int = 0
    tokens_entrada: int = 0
    tokens_salida: int = 0
    modelo: str | None = None

    def a_dict(self) -> dict[str, Any]:
        """Serialización limpia para la interfaz web, notebooks y logs."""
        return {
            "pregunta": self.pregunta,
            "respuesta": self.respuesta,
            "herramientas_usadas": self.herramientas_usadas,
            "citas": self.citas,
            "guardrail_activado": self.guardrail_activado,
            "detenido_por_limite": self.detenido_por_limite,
            "ofrece_texto_sugerido": self.ofrece_texto_sugerido,
            "latencia_total_ms": self.latencia_total_ms,
            "tokens_entrada": self.tokens_entrada,
            "tokens_salida": self.tokens_salida,
            "modelo": self.modelo,
            "pasos": [
                {
                    "numero": p.numero,
                    "herramienta": p.herramienta,
                    "argumentos": p.argumentos,
                    "exito": p.exito,
                    "latencia_ms": p.latencia_ms,
                    "resultado_resumen": p.resultado_resumen,
                }
                for p in self.pasos
            ],
        }


def _resumir_resultado(nombre: str, resultado: dict[str, Any]) -> str:
    if "error" in resultado and resultado["error"]:
        return f"Error: {str(resultado['error'])[:180]}"
    if nombre == "generar_agenda_priorizada":
        ag = resultado.get("agenda") or []
        top = ", ".join(f"{x['id_inmobiliaria']} ({x['nivel_riesgo']})" for x in ag[:3])
        return f"{len(ag)} cuentas priorizadas (corte {resultado.get('fecha_corte')}): {top}"
    if nombre == "obtener_ficha_inmobiliaria":
        if not resultado.get("encontrada"):
            return str(resultado.get("mensaje") or "Cuenta no encontrada")[:180]
        cta = resultado.get("cuenta", {})
        rec = resultado.get("resumen_reclamos", {})
        return (
            f"{cta.get('id_inmobiliaria')} · {cta.get('razon_social')} "
            f"(Plan {cta.get('plan')}, {rec.get('abiertos', 0)} abiertos)"
        )
    if nombre == "consultar_datos_gold_sql":
        return (
            f"SQL válido={resultado.get('exito')} | filas={resultado.get('total_filas', 0)} "
            f"| intentos={resultado.get('intentos', 0)}"
        )
    if nombre == "buscar_reclamos_rag":
        ids = [r.get("id_reclamo") for r in (resultado.get("reclamos") or [])]
        return f"{resultado.get('total_encontrados', 0)} reclamos recuperados: {ids}"
    if nombre == "consultar_protocolo_retencion":
        ids = [f.get("chunk_id") for f in (resultado.get("fragmentos") or [])]
        return f"{resultado.get('total_encontrados', 0)} fragmentos normativos (vigentes={resultado.get('solo_vigentes')}): {ids}"
    return json.dumps(resultado, ensure_ascii=False, default=str)[:180]


def _extraer_citas(texto: str, pasos: list[PasoAgente]) -> list[str]:
    encontradas = list(dict.fromkeys(_RE_CITAS.findall(texto or "")))
    if not encontradas:
        for p in pasos:
            res = p.resultado_completo
            for item in res.get("fragmentos", []):
                if item.get("chunk_id"):
                    encontradas.append(str(item["chunk_id"]))
            for item in res.get("reclamos", []):
                if item.get("id_reclamo"):
                    encontradas.append(str(item["id_reclamo"]))
    return list(dict.fromkeys(encontradas))


class AgenteRetencion:
    """Agente Copiloto conversacional con Function Calling, memoria y observabilidad."""

    def __init__(
        self,
        *,
        herramientas: CajaHerramientasRetencion,
        cliente_llm: ClienteLLM | Any,
        max_pasos: int = 6,
        max_turnos_memoria: int = 10,
    ) -> None:
        self.herramientas = herramientas
        self.cliente_llm = cliente_llm
        self.max_pasos = max(1, int(max_pasos))
        self.max_turnos_memoria = max(1, int(max_turnos_memoria))
        self.historial: list[dict[str, str]] = []
        self._especificaciones = herramientas.especificaciones_gemini()

    @classmethod
    def crear_local(
        cls,
        *,
        catalogo: str = "workspace",
        spark: Any | None = None,
        ruta_sqlite: str | None = None,
        cliente_llm: ClienteLLM | Any | None = None,
        max_pasos: int = 6,
    ) -> AgenteRetencion:
        """Atajo de construcción lista-para-usar (en local SQLite o en Databricks Spark)."""
        datos = ProveedorDatosGold(
            catalogo=catalogo,
            spark=spark,
            ruta_sqlite=ruta_sqlite,
        )
        llm = cliente_llm if cliente_llm is not None else ClienteLLM()
        caja = CajaHerramientasRetencion(datos=datos, cliente_llm=llm)
        return cls(herramientas=caja, cliente_llm=llm, max_pasos=max_pasos)

    def reiniciar_conversacion(self) -> None:
        """Limpia la memoria conversacional para iniciar una nueva sesión."""
        self.historial.clear()

    def _construir_contents_turno(self, pregunta: str) -> list[dict[str, Any]]:
        ventana = self.historial[-(self.max_turnos_memoria * 2):]
        contents: list[dict[str, Any]] = []
        for msg in ventana:
            rol = "model" if msg["rol"] == "assistant" else "user"
            contents.append({"role": rol, "parts": [{"text": msg["texto"]}]})
        contents.append({"role": "user", "parts": [{"text": pregunta}]})
        return contents

    def _registrar_turno_memoria(self, pregunta: str, respuesta: str) -> None:
        self.historial.append({"rol": "user", "texto": pregunta})
        self.historial.append({"rol": "assistant", "texto": respuesta})
        exceso = len(self.historial) - (self.max_turnos_memoria * 2)
        if exceso > 0:
            del self.historial[:exceso]

    def responder(self, pregunta: str) -> RespuestaAgente:
        """Ejecuta un turno conversacional completo con trazabilidad y guardrails."""
        inicio_total = time.perf_counter()
        texto_pregunta = str(pregunta or "").strip()
        if not texto_pregunta:
            return RespuestaAgente(
                pregunta="",
                respuesta="Escribí una consulta sobre la agenda, una inmobiliaria, reclamos o políticas de retención.",
            )

        # Guardrail determinista de frontera de acción
        if _RE_ACCION_PROHIBIDA.search(texto_pregunta):
            respuesta_guardrail = (
                "No puedo enviar correos o mensajes ni modificar tarifas o datos de cuentas "
                "en el sistema. Mi función es de **solo lectura y acompañamiento** para "
                "ayudarte a preparar cada gestión. Si querés, puedo revisar la situación de "
                "la inmobiliaria y las políticas vigentes para armarte un borrador de mensaje "
                "o indicarte la oferta máxima que podés proponer."
            )
            self._registrar_turno_memoria(texto_pregunta, respuesta_guardrail)
            return RespuestaAgente(
                pregunta=texto_pregunta,
                respuesta=respuesta_guardrail,
                guardrail_activado=True,
                latencia_total_ms=int((time.perf_counter() - inicio_total) * 1000),
                modelo=getattr(self.cliente_llm, "modelo", None),
            )

        contents = self._construir_contents_turno(texto_pregunta)
        pasos: list[PasoAgente] = []
        tokens_in = 0
        tokens_out = 0
        modelo_usado: str | None = getattr(self.cliente_llm, "modelo", None)
        detenido_por_limite = False
        respuesta_final = ""

        for _iteracion in range(self.max_pasos + 1):
            en_limite_herramientas = len(pasos) >= self.max_pasos
            herramientas_ronda = [] if en_limite_herramientas else self._especificaciones
            prompt_ronda = (
                PROMPT_SISTEMA_AGENTE
                + "\n\n## Cierre obligatorio de turno\n"
                "Ya alcanzaste el máximo de consultas a herramientas permitido para este turno. "
                "Respondé ahora directamente al usuario en texto claro usando únicamente la evidencia "
                "ya recolectada (sin invocar más herramientas). Si algún sub-dato puntual quedó sin "
                "obtener, aclaralo brevemente y proponé el próximo paso concreto."
                if en_limite_herramientas
                else PROMPT_SISTEMA_AGENTE
            )

            resp_llm: RespuestaConHerramientas = self.cliente_llm.generar_con_herramientas(
                contents,
                herramientas=herramientas_ronda,
                prompt_sistema=prompt_ronda,
                temperatura=0.1,
                max_tokens=1400,
            )
            modelo_usado = resp_llm.modelo or modelo_usado
            tokens_in += int(resp_llm.tokens_entrada or 0)
            tokens_out += int(resp_llm.tokens_salida or 0)

            if not resp_llm.llamadas:
                respuesta_final = resp_llm.texto.strip()
                break

            if en_limite_herramientas:
                detenido_por_limite = True
                respuesta_final = (
                    resp_llm.texto.strip()
                    or "Alcancé el límite máximo de pasos por consulta para garantizar control operativo. "
                    "Con la evidencia ya recolectada, podés pedirme que profundice en una cuenta puntual."
                )
                break

            # Preservar las partes crudas del modelo (incluyendo thoughtSignature si Gemini las emite)
            partes_modelo = resp_llm.raw_parts or [
                {"functionCall": {"name": ll.nombre, "args": ll.argumentos}}
                for ll in resp_llm.llamadas
            ]
            contents.append({"role": "model", "parts": partes_modelo})

            restantes = self.max_pasos - len(pasos)
            llamadas_lote = resp_llm.llamadas[:restantes]
            if len(resp_llm.llamadas) > restantes:
                detenido_por_limite = True

            def _ejecutar_una(llamada: Any) -> tuple[Any, dict[str, Any], int]:
                t0 = time.perf_counter()
                res_t = self.herramientas.ejecutar(llamada.nombre, llamada.argumentos)
                return llamada, res_t, int((time.perf_counter() - t0) * 1000)

            if len(llamadas_lote) > 1:
                with ThreadPoolExecutor(max_workers=min(4, len(llamadas_lote))) as pool:
                    ejecuciones = list(pool.map(_ejecutar_una, llamadas_lote))
            else:
                ejecuciones = [_ejecutar_una(ll) for ll in llamadas_lote]

            partes_respuesta_tools: list[dict[str, Any]] = []
            for llamada, resultado_tool, lat_tool in ejecuciones:
                exito_tool = not bool(resultado_tool.get("error"))
                paso = PasoAgente(
                    numero=len(pasos) + 1,
                    herramienta=llamada.nombre,
                    argumentos=dict(llamada.argumentos),
                    exito=exito_tool,
                    latencia_ms=lat_tool,
                    resultado_resumen=_resumir_resultado(llamada.nombre, resultado_tool),
                    resultado_completo=resultado_tool,
                )
                pasos.append(paso)

                partes_respuesta_tools.append(
                    {
                        "functionResponse": {
                            "name": llamada.nombre,
                            "response": {"result": resultado_tool},
                        }
                    }
                )

            if partes_respuesta_tools:
                contents.append({"role": "user", "parts": partes_respuesta_tools})
        else:
            detenido_por_limite = True
            respuesta_final = (
                "No pude sintetizar la respuesta dentro del límite máximo de pasos configurado."
            )

        if not respuesta_final:
            respuesta_final = (
                "No pude generar una respuesta en este momento; intentá reformular tu consulta."
            )

        citas = _extraer_citas(respuesta_final, pasos)
        respuesta_visible = _humanizar_texto_respuesta(respuesta_final)
        ofrece_guion = _detectar_oferta_texto_sugerido(respuesta_visible)
        self._registrar_turno_memoria(texto_pregunta, respuesta_visible)
        herramientas_usadas = list(dict.fromkeys(p.herramienta for p in pasos))

        return RespuestaAgente(
            pregunta=texto_pregunta,
            respuesta=respuesta_visible,
            pasos=pasos,
            herramientas_usadas=herramientas_usadas,
            citas=citas,
            guardrail_activado=False,
            detenido_por_limite=detenido_por_limite,
            ofrece_texto_sugerido=ofrece_guion,
            latencia_total_ms=int((time.perf_counter() - inicio_total) * 1000),
            tokens_entrada=tokens_in,
            tokens_salida=tokens_out,
            modelo=modelo_usado,
        )
