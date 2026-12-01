"""Herramientas atómicas del Agente Copiloto de Retención (Entrega 5).

Integra en un único catálogo tipado (compatible con Gemini Function Calling) las
capacidades construidas en E1, E2, E3 y E4 respetando el principio
«Do not use an agent when a function will do»:

1. `generar_agenda_priorizada` (determinista · E1 Gold + señales E2 + reglas NLP E3)
2. `obtener_ficha_inmobiliaria` (determinista · ficha completa + alertas NLP E3)
3. `consultar_datos_gold_sql` (Text-to-SQL seguro en 4 capas · E4)
4. `buscar_reclamos_rag` (RAG híbrido con metadata sobre `fact_reclamo.texto` · E4)
5. `consultar_protocolo_retencion` (RAG híbrido con control de vigencia · E4)
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import re
import threading
import unicodedata
from typing import Any

from src.rag.recuperador import RecuperadorHibrido
from src.text_to_sql.asistente import AsistenteTextToSQL
from src.text_to_sql.cliente_llm import ClienteLLM

from .datos_local import ProveedorDatosGold

# Reglas textuales exactas descubiertas y validadas en E3 (notebooks/E3-nlp/01_preprocesamiento_representaciones.py)
PATRONES_NLP_E3: dict[str, re.Pattern[str]] = {
    "menciona_intencion_baja": re.compile(
        r"\b(baja|cancel\w*|dar(me|nos|se)? de baja|dejar el portal|no seguir)\b",
        re.IGNORECASE,
    ),
    "menciona_facturacion_tarifa": re.compile(
        r"\b(factur\w*|factura|cobro|cobrar|tarifa|precio|plan)\b",
        re.IGNORECASE,
    ),
    "menciona_calidad_consultas": re.compile(
        r"\b(consult\w*|contacto\w*|lead\w*|prospect\w*|datos de contacto|no sirven)\b",
        re.IGNORECASE,
    ),
    "menciona_demora_soporte": re.compile(
        r"\b(sin respuesta|no respond\w*|no contest\w*|demora|tardan|hace dias|llevo dias|semana sin)\b",
        re.IGNORECASE,
    ),
    "menciona_urgencia_explicita": re.compile(
        r"\b(urgente|hoy|inmediato|a la brevedad|antes de manana)\b",
        re.IGNORECASE,
    ),
}

ETIQUETAS_NLP_LEGIBLES: dict[str, str] = {
    "menciona_intencion_baja": "Intención explícita de baja/cancelación",
    "menciona_facturacion_tarifa": "Reclamo de facturación o tarifa",
    "menciona_calidad_consultas": "Queja por caída o calidad de consultas",
    "menciona_demora_soporte": "Demora o falta de respuesta de Soporte",
    "menciona_urgencia_explicita": "Urgencia explícita en el mensaje",
}


def _normalizar_sin_tildes(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", str(texto or "").lower())
        if unicodedata.category(c) != "Mn"
    )


def detectar_senales_nlp_e3(texto: str) -> list[str]:
    """Evalúa las 5 reglas de riesgo textual de la Entrega 3 sobre un texto de reclamo."""
    limpio = _normalizar_sin_tildes(texto)
    return [nombre for nombre, patron in PATRONES_NLP_E3.items() if patron.search(limpio)]


def _escapar_literal_sql(valor: str) -> str:
    return str(valor).replace("'", "''").strip()


class CajaHerramientasRetencion:
    """Contenedor ejecutable y auto-documentado de las 5 herramientas del Agente E5."""

    def __init__(
        self,
        *,
        datos: ProveedorDatosGold,
        cliente_llm: ClienteLLM | Any | None = None,
        limite_reclamos_rag: int | None = None,
    ) -> None:
        self.datos = datos
        self.catalogo = datos.catalogo
        self.cliente_llm = cliente_llm
        self._cache_lock = threading.Lock()
        self._cache_inmobiliarias_actuales: list[dict[str, Any]] | None = None
        self._cache_datos_agenda_base: dict[str, Any] | None = None
        self._cache_fichas: dict[int, dict[str, Any]] = {}

        # Corpus RAG cargado 100% desde Gold (en paralelo si corre sobre Databricks Spark)
        if datos.spark is not None:
            with ThreadPoolExecutor(max_workers=2) as pool:
                fut_proto = pool.submit(datos.cargar_chunks_protocolo)
                fut_rec = pool.submit(datos.cargar_chunks_reclamos, limite_reclamos_rag)
                self._chunks_protocolo = fut_proto.result()
                self._chunks_reclamos = fut_rec.result()
        else:
            self._chunks_protocolo = datos.cargar_chunks_protocolo()
            self._chunks_reclamos = datos.cargar_chunks_reclamos(limite=limite_reclamos_rag)

        self._rec_protocolo = RecuperadorHibrido(self._chunks_protocolo)
        self._rec_reclamos = RecuperadorHibrido(self._chunks_reclamos)

        # Text-to-SQL de E4 (perezoso si todavía no se inyectó cliente_llm)
        self._valores_ejemplo: dict[str, Any] | None = None
        self._asistente_sql: AsistenteTextToSQL | None = None

    def limpiar_cache(self) -> None:
        """Limpia la caché en memoria de consultas Gold (útil si cambia el snapshot)."""
        with self._cache_lock:
            self._cache_inmobiliarias_actuales = None
            self._cache_datos_agenda_base = None
            self._cache_fichas.clear()

    def _obtener_inmobiliarias_actuales(self) -> list[dict[str, Any]]:
        """Devuelve `dim_inmobiliaria` (`es_actual = true`) cacheada en memoria."""
        with self._cache_lock:
            if self._cache_inmobiliarias_actuales is not None:
                return self._cache_inmobiliarias_actuales

        cat = self.catalogo
        _, filas = self.datos.ejecutar_sql(
            f"""
            SELECT
                inmobiliaria_sk, id_inmobiliaria, razon_social, cuit, provincia,
                zona, COALESCE(plan, 'sin_plan') AS plan,
                COALESCE(tarifa_mensual_ars, 0) AS tarifa_mensual_ars,
                fecha_alta, fecha_baja
            FROM {cat}.gold.dim_inmobiliaria
            WHERE es_actual = true
            """
        )
        lista = [dict(c) for c in filas]
        with self._cache_lock:
            self._cache_inmobiliarias_actuales = lista
        return lista

    def _obtener_datos_agenda_base(self) -> dict[str, Any]:
        """Carga una única vez los insumos base de la agenda (reclamos 90d + consultas 30d)."""
        with self._cache_lock:
            if self._cache_datos_agenda_base is not None:
                return self._cache_datos_agenda_base

        cat = self.catalogo
        _, fila_max = self.datos.ejecutar_sql(
            f"""
            SELECT MAX(f.fecha) AS fecha_corte
            FROM {cat}.gold.fact_reclamo r
            JOIN {cat}.gold.dim_fecha f ON r.fecha_reclamo_sk = f.fecha_sk
            """
        )
        fecha_corte_str = str((fila_max[0]["fecha_corte"] if fila_max else None) or "2026-07-31")[:10]
        fecha_corte = date.fromisoformat(fecha_corte_str)
        inicio_30d = (fecha_corte - timedelta(days=30)).isoformat()
        inicio_90d = (fecha_corte - timedelta(days=90)).isoformat()

        sql_reclamos = f"""
            SELECT
                r.inmobiliaria_sk,
                r.id_reclamo,
                r.fecha_resolucion_sk,
                r.dias_hasta_resolucion,
                r.texto,
                f.fecha AS fecha_reclamo,
                COALESCE(p.prioridad_asignada, 'sin_prioridad') AS prioridad,
                COALESCE(c.categoria, 'sin_categoria') AS categoria
            FROM {cat}.gold.fact_reclamo r
            JOIN {cat}.gold.dim_inmobiliaria i
              ON r.inmobiliaria_sk = i.inmobiliaria_sk
            JOIN {cat}.gold.dim_fecha f
              ON r.fecha_reclamo_sk = f.fecha_sk
            LEFT JOIN {cat}.gold.dim_prioridad p
              ON r.prioridad_sk = p.prioridad_sk
            LEFT JOIN {cat}.gold.dim_categoria_reclamo c
              ON r.categoria_sk = c.categoria_sk
            WHERE i.es_actual = true
              AND i.fecha_baja IS NULL
              AND (r.fecha_resolucion_sk IS NULL OR f.fecha >= '{inicio_90d}')
        """
        sql_consultas = f"""
            SELECT
                q.inmobiliaria_sk,
                COUNT(*) AS consultas_30d,
                SUM(CASE WHEN q.fecha_primera_respuesta_sk IS NULL THEN 1 ELSE 0 END) AS sin_responder_30d
            FROM {cat}.gold.fact_consulta q
            JOIN {cat}.gold.dim_fecha f ON q.fecha_consulta_sk = f.fecha_sk
            WHERE f.fecha >= '{inicio_30d}'
            GROUP BY q.inmobiliaria_sk
        """

        if self.datos.spark is not None:
            with ThreadPoolExecutor(max_workers=3) as pool:
                fut_inm = pool.submit(self._obtener_inmobiliarias_actuales)
                fut_rec = pool.submit(self.datos.ejecutar_sql, sql_reclamos)
                fut_cons = pool.submit(self.datos.ejecutar_sql, sql_consultas)
                inmobiliarias_actuales = fut_inm.result()
                _, reclamos_raw = fut_rec.result()
                _, consultas_raw = fut_cons.result()
        else:
            inmobiliarias_actuales = self._obtener_inmobiliarias_actuales()
            _, reclamos_raw = self.datos.ejecutar_sql(sql_reclamos)
            _, consultas_raw = self.datos.ejecutar_sql(sql_consultas)

        reclamos_por_sk: dict[int, list[dict[str, Any]]] = {}
        for r in reclamos_raw:
            sk = int(r["inmobiliaria_sk"])
            reclamos_por_sk.setdefault(sk, []).append(dict(r))

        consultas_por_sk = {
            int(q["inmobiliaria_sk"]): {
                "consultas_30d": int(q["consultas_30d"] or 0),
                "sin_responder_30d": int(q["sin_responder_30d"] or 0),
            }
            for q in consultas_raw
            if q["inmobiliaria_sk"] is not None
        }

        base = {
            "fecha_corte_str": fecha_corte_str,
            "inicio_30d": inicio_30d,
            "inicio_90d": inicio_90d,
            "cuentas_activas": [c for c in inmobiliarias_actuales if c.get("fecha_baja") is None],
            "reclamos_por_sk": reclamos_por_sk,
            "consultas_por_sk": consultas_por_sk,
        }
        with self._cache_lock:
            self._cache_datos_agenda_base = base
        return base

    def _obtener_asistente_sql(self) -> AsistenteTextToSQL:
        if self._asistente_sql is None:
            if self.cliente_llm is None:
                raise RuntimeError("Se requiere `cliente_llm` para invocar `consultar_datos_gold_sql`.")
            if self._valores_ejemplo is None:
                self._valores_ejemplo = self.datos.obtener_valores_ejemplo()
            self._asistente_sql = AsistenteTextToSQL(
                catalogo=self.catalogo,
                cliente_llm=self.cliente_llm,
                ejecutor_sql=self.datos.crear_ejecutor_sql(),
                valores_ejemplo=self._valores_ejemplo,
                max_reintentos=2,
            )
        return self._asistente_sql

    # ------------------------------------------------------------------
    # Tool 1: Agenda diaria priorizada (determinista · E1 + E2 + E3)
    # ------------------------------------------------------------------
    def generar_agenda_priorizada(
        self,
        *,
        limite: int = 10,
        mostrar_todas: bool = False,
        provincia: str | None = None,
        plan: str | None = None,
    ) -> dict[str, Any]:
        """Genera la agenda priorizada (por defecto top 10 diario; o todas con `mostrar_todas=True`)."""
        top_n = 100 if mostrar_todas else max(1, min(int(limite or 10), 100))
        base = self._obtener_datos_agenda_base()
        fecha_corte_str = base["fecha_corte_str"]
        inicio_30d = base["inicio_30d"]
        inicio_90d = base["inicio_90d"]
        cuentas_raw = base["cuentas_activas"]
        reclamos_por_sk_global = base["reclamos_por_sk"]
        consultas_por_sk = base["consultas_por_sk"]

        prov_norm = _normalizar_sin_tildes(provincia) if provincia else None
        plan_norm = _normalizar_sin_tildes(plan) if plan else None

        cuentas: dict[int, dict[str, Any]] = {}
        for c in cuentas_raw:
            if prov_norm and prov_norm not in _normalizar_sin_tildes(c.get("provincia") or ""):
                continue
            if plan_norm and plan_norm not in _normalizar_sin_tildes(c.get("plan") or ""):
                continue
            cuentas[int(c["inmobiliaria_sk"])] = c

        if not cuentas:
            return {
                "fecha_corte": fecha_corte_str,
                "filtros": {"provincia": provincia, "plan": plan, "limite": top_n},
                "total_cuentas_evaluadas": 0,
                "agenda": [],
                "nota_metodologica": "No se encontraron inmobiliarias activas para los filtros solicitados.",
            }

        reclamos_por_sk = {sk: reclamos_por_sk_global[sk] for sk in cuentas if sk in reclamos_por_sk_global}

        # 4) Scoring determinista transparente combinando E1 + E2 + E3
        evaluadas: list[dict[str, Any]] = []
        for sk, cta in cuentas.items():
            recs = reclamos_por_sk.get(sk, [])
            abiertos = [r for r in recs if r.get("fecha_resolucion_sk") is None]
            rec_30d = [r for r in recs if str(r.get("fecha_reclamo") or "")[:10] >= inicio_30d]
            rec_90d = [r for r in recs if str(r.get("fecha_reclamo") or "")[:10] >= inicio_90d]

            # Señales NLP exactas de E3 sobre el texto concatenado de los últimos 90d / abiertos
            texto_concat = " ".join(str(r.get("texto") or "") for r in recs)
            senales_nlp = detectar_senales_nlp_e3(texto_concat)
            cons = consultas_por_sk.get(sk, {"consultas_30d": 0, "sin_responder_30d": 0})

            # Ponderación determinista alineada a los hallazgos de E2 y E3:
            # - Reclamo abierto (+28 c/u, tope 42)
            # - Volumen reclamos 30d/90d (E2: +10 por rec 30d hasta 20; +4 por rec 90d hasta 12)
            # - Señales NLP E3: intención de baja (+25), demora/sin respuesta (+18),
            #   urgencia explícita (+10), facturación/tarifa (+8), calidad consultas (+7)
            # - Baja actividad de consultas recientes (<= 3 consultas en 30d: +6)
            score = 0
            motivos: list[str] = []

            if abiertos:
                score += min(42, len(abiertos) * 28)
                motivos.append(f"{len(abiertos)} reclamo(s) abierto(s)")
            if rec_30d:
                score += min(20, len(rec_30d) * 10)
            elif rec_90d:
                score += min(12, len(rec_90d) * 4)

            pesos_nlp = {
                "menciona_intencion_baja": 25,
                "menciona_demora_soporte": 18,
                "menciona_urgencia_explicita": 10,
                "menciona_facturacion_tarifa": 8,
                "menciona_calidad_consultas": 7,
            }
            for s in senales_nlp:
                score += pesos_nlp.get(s, 5)
                motivos.append(ETIQUETAS_NLP_LEGIBLES[s])

            if cons["consultas_30d"] <= 3 and (abiertos or rec_30d):
                score += 6
                motivos.append(f"baja actividad de consultas ({cons['consultas_30d']} en 30d)")

            score_acotado = min(100, score)
            if score_acotado == 0:
                if mostrar_todas and recs:
                    score_acotado = 5
                    motivos.append(f"{len(recs)} reclamo(s) histórico(s) registrado(s)")
                else:
                    continue

            if score_acotado >= 70:
                nivel = "CRÍTICO"
            elif score_acotado >= 45:
                nivel = "ALTO"
            elif score_acotado >= 25:
                nivel = "MEDIO"
            else:
                nivel = "BAJO"

            recs_ordenados = sorted(
                recs,
                key=lambda x: (x.get("fecha_resolucion_sk") is not None, str(x.get("fecha_reclamo") or "")),
            )
            ultimo_id = recs_ordenados[0]["id_reclamo"] if recs_ordenados else None

            evaluadas.append(
                {
                    "id_inmobiliaria": str(cta["id_inmobiliaria"]),
                    "razon_social": str(cta.get("razon_social") or ""),
                    "plan": str(cta.get("plan") or "sin_plan"),
                    "tarifa_mensual_ars": float(cta.get("tarifa_mensual_ars") or 0.0),
                    "provincia": str(cta.get("provincia") or ""),
                    "reclamos_abiertos": len(abiertos),
                    "reclamos_30d": len(rec_30d),
                    "reclamos_90d": len(rec_90d),
                    "consultas_30d": cons["consultas_30d"],
                    "senales_nlp_e3": senales_nlp,
                    "score_riesgo": score_acotado,
                    "nivel_riesgo": nivel,
                    "reclamo_referencia": ultimo_id,
                    "motivo_prioridad": "; ".join(motivos[:4]),
                }
            )

        evaluadas.sort(
            key=lambda x: (
                -x["score_riesgo"],
                -x["reclamos_abiertos"],
                -x["tarifa_mensual_ars"],
                x["id_inmobiliaria"],
            )
        )
        agenda = []
        for idx, item in enumerate(evaluadas[:top_n], start=1):
            agenda.append({"puesto": idx, **item})

        return {
            "fecha_corte": fecha_corte_str,
            "ventana_evaluacion": (
                f"Reclamos abiertos y actividad de los últimos 90 días "
                f"(desde {inicio_90d} hasta {fecha_corte_str}), ventana operativa "
                f"definida por el equipo para detectar señales de riesgo de baja."
            ),
            "filtros": {
                "provincia": provincia,
                "plan": plan,
                "limite": top_n,
                "mostrar_todas": bool(mostrar_todas),
            },
            "capacidad_maxima_diaria": 10,
            "total_cuentas_con_senales": len(evaluadas),
            "agenda": agenda,
            "nota_metodologica": (
                "Priorización determinista sobre reclamos abiertos y últimos 90 días combinando "
                "datos de cuenta, actividad reciente y señales textuales de los reclamos. "
                "Representa señal de riesgo para revisión humana, no causalidad ni certeza de baja."
            ),
        }

    # ------------------------------------------------------------------
    # Tool 2: Ficha completa de una inmobiliaria (determinista · Gold + E3)
    # ------------------------------------------------------------------
    def obtener_ficha_inmobiliaria(self, *, identificador: str) -> dict[str, Any]:
        """Devuelve ficha integral de una inmobiliaria por ID o nombre parcial."""
        buscado = str(identificador or "").strip()
        if not buscado:
            return {"encontrada": False, "error": "Indicá un ID o nombre de inmobiliaria."}

        cat = self.catalogo
        cuentas_raw = self._obtener_inmobiliarias_actuales()

        buscado_norm = _normalizar_sin_tildes(buscado)
        exactas = [
            c for c in cuentas_raw
            if _normalizar_sin_tildes(c["id_inmobiliaria"]) == buscado_norm
            or _normalizar_sin_tildes(c.get("razon_social") or "") == buscado_norm
        ]
        parciales = exactas or [
            c for c in cuentas_raw
            if buscado_norm in _normalizar_sin_tildes(c["id_inmobiliaria"])
            or buscado_norm in _normalizar_sin_tildes(c.get("razon_social") or "")
        ]

        if not parciales:
            return {
                "encontrada": False,
                "identificador_buscado": buscado,
                "mensaje": f"No se encontró ninguna inmobiliaria que coincida con '{buscado}'.",
            }
        if len(parciales) > 1 and not exactas:
            return {
                "encontrada": False,
                "ambigua": True,
                "candidatas": [
                    {
                        "id_inmobiliaria": str(c["id_inmobiliaria"]),
                        "razon_social": str(c.get("razon_social") or ""),
                        "plan": str(c.get("plan") or ""),
                        "provincia": str(c.get("provincia") or ""),
                    }
                    for c in parciales[:10]
                ],
                "mensaje": "Hay varias inmobiliarias coincidentes; especificá el ID o razón social exacta.",
            }

        cta = parciales[0]
        sk = int(cta["inmobiliaria_sk"])

        with self._cache_lock:
            if sk in self._cache_fichas:
                return self._cache_fichas[sk]

        sql_reclamos = f"""
            SELECT
                r.id_reclamo,
                f.fecha AS fecha_reclamo,
                CASE WHEN r.fecha_resolucion_sk IS NULL THEN 'abierto' ELSE 'resuelto' END AS estado,
                r.dias_hasta_resolucion,
                COALESCE(p.prioridad_asignada, 'sin_prioridad') AS prioridad,
                COALESCE(c.categoria, 'sin_categoria') AS categoria,
                COALESCE(cn.canal, 'sin_canal') AS canal,
                r.texto
            FROM {cat}.gold.fact_reclamo r
            LEFT JOIN {cat}.gold.dim_fecha f ON r.fecha_reclamo_sk = f.fecha_sk
            LEFT JOIN {cat}.gold.dim_prioridad p ON r.prioridad_sk = p.prioridad_sk
            LEFT JOIN {cat}.gold.dim_categoria_reclamo c ON r.categoria_sk = c.categoria_sk
            LEFT JOIN {cat}.gold.dim_canal cn ON r.canal_sk = cn.canal_sk
            WHERE r.inmobiliaria_sk = {sk}
            ORDER BY f.fecha DESC, r.id_reclamo DESC
            LIMIT 10
        """
        sql_consultas = f"""
            SELECT
                COUNT(*) AS total_consultas,
                SUM(CASE WHEN fecha_primera_respuesta_sk IS NULL THEN 1 ELSE 0 END) AS sin_responder,
                ROUND(AVG(segundos_hasta_primera_respuesta / 3600.0), 2) AS promedio_respuesta_horas
            FROM {cat}.gold.fact_consulta
            WHERE inmobiliaria_sk = {sk}
        """

        if self.datos.spark is not None:
            with ThreadPoolExecutor(max_workers=2) as pool:
                fut_rec = pool.submit(self.datos.ejecutar_sql, sql_reclamos)
                fut_cons = pool.submit(self.datos.ejecutar_sql, sql_consultas)
                _, reclamos = fut_rec.result()
                _, cons_res = fut_cons.result()
        else:
            _, reclamos = self.datos.ejecutar_sql(sql_reclamos)
            _, cons_res = self.datos.ejecutar_sql(sql_consultas)

        cons = cons_res[0] if cons_res else {}

        abiertos = sum(1 for r in reclamos if r.get("estado") == "abierto")
        demoras = [
            float(r["dias_hasta_resolucion"])
            for r in reclamos
            if r.get("dias_hasta_resolucion") is not None
        ]
        todas_senales = sorted(
            {
                s
                for r in reclamos
                for s in detectar_senales_nlp_e3(str(r.get("texto") or ""))
            }
        )

        ficha = {
            "encontrada": True,
            "cuenta": {
                "id_inmobiliaria": str(cta["id_inmobiliaria"]),
                "razon_social": str(cta.get("razon_social") or ""),
                "plan": str(cta.get("plan") or "sin_plan"),
                "tarifa_mensual_ars": float(cta.get("tarifa_mensual_ars") or 0.0),
                "provincia": str(cta.get("provincia") or ""),
                "zona": str(cta.get("zona") or ""),
                "fecha_alta": str(cta.get("fecha_alta") or ""),
                "fecha_baja": str(cta["fecha_baja"]) if cta.get("fecha_baja") else None,
                "estado_cuenta": "baja" if cta.get("fecha_baja") else "activa",
            },
            "resumen_reclamos": {
                "total_ultimos_10": len(reclamos),
                "abiertos": abiertos,
                "demora_promedio_dias": round(sum(demoras) / len(demoras), 2) if demoras else None,
                "alertas_nlp_e3": [ETIQUETAS_NLP_LEGIBLES[s] for s in todas_senales],
                "codigos_nlp_e3": todas_senales,
            },
            "resumen_consultas": {
                "total_consultas": int(cons.get("total_consultas") or 0),
                "sin_responder": int(cons.get("sin_responder") or 0),
                "promedio_respuesta_horas": cons.get("promedio_respuesta_horas"),
            },
            "reclamos_recientes": [
                {
                    "id_reclamo": str(r["id_reclamo"]),
                    "fecha": str(r.get("fecha_reclamo") or ""),
                    "estado": str(r.get("estado") or ""),
                    "prioridad": str(r.get("prioridad") or ""),
                    "categoria": str(r.get("categoria") or ""),
                    "canal": str(r.get("canal") or ""),
                    "texto": str(r.get("texto") or "")[:400],
                }
                for r in reclamos[:5]
            ],
        }
        with self._cache_lock:
            self._cache_fichas[sk] = ficha
        return ficha

    # ------------------------------------------------------------------
    # Tool 3: Text-to-SQL seguro sobre Gold (E4)
    # ------------------------------------------------------------------
    def consultar_datos_gold_sql(self, *, pregunta: str) -> dict[str, Any]:
        """Ejecuta una pregunta analítica ad-hoc sobre Gold usando Text-to-SQL seguro (E4)."""
        asistente = self._obtener_asistente_sql()
        res = asistente.consultar(pregunta, redactar_respuesta=False)
        return {
            "exito": res.exito,
            "sql_ejecutado": res.sql_final,
            "intentos": len(res.intentos),
            "columnas": res.columnas,
            "total_filas": len(res.filas),
            "filas": res.filas[:25],
            "error": res.error_final,
        }

    # ------------------------------------------------------------------
    # Tool 4: RAG sobre textos de reclamos Gold (E4)
    # ------------------------------------------------------------------
    def buscar_reclamos_rag(
        self,
        *,
        consulta: str,
        id_inmobiliaria: str | None = None,
        plan: str | None = None,
        k: int = 4,
    ) -> dict[str, Any]:
        """Busca evidencia cualitativa en `gold.fact_reclamo.texto` con filtros de metadata."""
        top_k = max(1, min(int(k or 4), 8))
        filtros: dict[str, Any] = {"tipo": "reclamo"}
        if id_inmobiliaria:
            filtros["id_inmobiliaria"] = str(id_inmobiliaria).strip()
        if plan:
            filtros["plan"] = str(plan).strip()

        resultados = self._rec_reclamos.buscar(consulta, k=top_k, filtros=filtros)
        return {
            "consulta": consulta,
            "filtros": filtros,
            "total_encontrados": len(resultados),
            "reclamos": [
                {
                    "chunk_id": r.chunk.chunk_id,
                    "id_reclamo": r.chunk.metadata.get("id_reclamo"),
                    "id_inmobiliaria": r.chunk.metadata.get("id_inmobiliaria"),
                    "razon_social": r.chunk.metadata.get("razon_social"),
                    "plan": r.chunk.metadata.get("plan"),
                    "fecha": r.chunk.metadata.get("fecha"),
                    "prioridad": r.chunk.metadata.get("prioridad"),
                    "categoria": r.chunk.metadata.get("categoria"),
                    "score": round(r.score, 4),
                    "senales_nlp_e3": detectar_senales_nlp_e3(r.chunk.texto),
                    "texto": r.chunk.texto[:450],
                }
                for r in resultados
            ],
        }

    # ------------------------------------------------------------------
    # Tool 5: RAG sobre protocolo interno de retención con control de vigencia (E4)
    # ------------------------------------------------------------------
    def consultar_protocolo_retencion(
        self,
        *,
        consulta: str,
        solo_vigentes: bool = True,
        k: int = 3,
    ) -> dict[str, Any]:
        """Consulta SLAs, descuentos, avisos bonificados y escalamiento en el protocolo Gold."""
        top_k = max(1, min(int(k or 3), 5))
        filtros: dict[str, Any] = {"tipo": "politica"}
        if solo_vigentes:
            filtros["vigencia"] = "vigente"

        resultados = self._rec_protocolo.buscar(consulta, k=top_k, filtros=filtros)
        return {
            "consulta": consulta,
            "solo_vigentes": bool(solo_vigentes),
            "total_encontrados": len(resultados),
            "fragmentos": [
                {
                    "chunk_id": r.chunk.chunk_id,
                    "version": r.chunk.metadata.get("version"),
                    "vigencia": r.chunk.metadata.get("vigencia"),
                    "fecha": r.chunk.metadata.get("fecha"),
                    "seccion": r.chunk.metadata.get("seccion"),
                    "score": round(r.score, 4),
                    "texto": r.chunk.texto,
                }
                for r in resultados
            ],
            "nota_guardrail": (
                "Aplicar únicamente los topes de la versión vigente (v2.0). "
                "El agente solo recomienda acciones al ejecutivo; no modifica tarifas ni envía mensajes."
            ),
        }

    # ------------------------------------------------------------------
    # Despacho genérico y declaraciones JSON Schema para Gemini Function Calling
    # ------------------------------------------------------------------
    def ejecutar(self, nombre_herramienta: str, argumentos: dict[str, Any] | None = None) -> dict[str, Any]:
        """Despacha de forma segura una llamada de herramienta por nombre."""
        args = dict(argumentos or {})
        mapa = {
            "generar_agenda_priorizada": self.generar_agenda_priorizada,
            "obtener_ficha_inmobiliaria": self.obtener_ficha_inmobiliaria,
            "consultar_datos_gold_sql": self.consultar_datos_gold_sql,
            "buscar_reclamos_rag": self.buscar_reclamos_rag,
            "consultar_protocolo_retencion": self.consultar_protocolo_retencion,
        }
        funcion = mapa.get(nombre_herramienta)
        if funcion is None:
            return {
                "error": f"Herramienta no autorizada o inexistente: '{nombre_herramienta}'.",
                "herramientas_disponibles": sorted(mapa),
            }
        try:
            return funcion(**args)
        except TypeError as exc:
            return {"error": f"Argumentos inválidos para '{nombre_herramienta}': {exc}"}
        except Exception as exc:  # noqa: BLE001
            return {"error": f"Error al ejecutar '{nombre_herramienta}': {exc}"}

    @staticmethod
    def especificaciones_gemini() -> list[dict[str, Any]]:
        """Declaraciones de herramientas en formato `functionDeclarations` de Gemini API."""
        return [
            {
                "name": "generar_agenda_priorizada",
                "description": (
                    "Genera la agenda priorizada de inmobiliarias activas con reclamos combinando "
                    "datos de la cuenta, actividad reciente y señales de riesgo detectadas en los textos "
                    "de reclamos. Por defecto devuelve hasta 10 cuentas (capacidad diaria de un ejecutivo), "
                    "pero si el usuario pide ver TODAS las inmobiliarias con reclamos o más de 10, pasá "
                    "`mostrar_todas=true` o un `limite` mayor."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "limite": {
                            "type": "INTEGER",
                            "description": "Cantidad de cuentas a devolver (defecto 10; hasta 100).",
                        },
                        "mostrar_todas": {
                            "type": "BOOLEAN",
                            "description": "Si es true, lista todas las inmobiliarias activas que tengan reclamos registrados (no solo el top 10).",
                        },
                        "provincia": {
                            "type": "STRING",
                            "description": "Filtro opcional por provincia (ej. 'Buenos Aires', 'Córdoba', 'Capital Federal').",
                        },
                        "plan": {
                            "type": "STRING",
                            "description": "Filtro opcional por plan Gold ('Premium', 'Profesional' o 'Básico').",
                        },
                    },
                },
            },
            {
                "name": "obtener_ficha_inmobiliaria",
                "description": (
                    "Obtiene la ficha determinista completa de una inmobiliaria específica: "
                    "plan, tarifa mensual ARS, provincia, antigüedad, estado, resumen de reclamos y "
                    "consultas, alertas detectadas en sus mensajes y texto de sus últimos reclamos. Usala SIEMPRE para "
                    "preparar una llamada o investigar una cuenta puntual."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "identificador": {
                            "type": "STRING",
                            "description": "ID de la inmobiliaria (ej. 'INM-104') o nombre/razón social parcial (ej. 'Juárez', 'Estudio Gómez').",
                        },
                    },
                    "required": ["identificador"],
                },
            },
            {
                "name": "consultar_datos_gold_sql",
                "description": (
                    "Ejecuta una consulta analítica cuantitativa ad-hoc sobre la capa Gold usando "
                    "Text-to-SQL seguro (solo lectura, 4 capas de validación). Usala para rankings, "
                    "promedios, comparativas por plan/provincia/canal/asesor, métricas de consultas "
                    "o análisis histórico de bajas no cubiertos por las funciones fijas."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "pregunta": {
                            "type": "STRING",
                            "description": "Pregunta analítica clara en castellano sobre reclamos, consultas o inmobiliarias.",
                        },
                    },
                    "required": ["pregunta"],
                },
            },
            {
                "name": "buscar_reclamos_rag",
                "description": (
                    "Busca semánticamente evidencia textual en los reclamos libres de inmobiliarias "
                    "(`gold.fact_reclamo.texto`) con filtros opcionales por cliente o plan. Usala para "
                    "entender motivos profundos de quejas, buscar precedentes o revisar reclamos por tema."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "consulta": {
                            "type": "STRING",
                            "description": "Tema o palabras clave a buscar en el texto de los reclamos.",
                        },
                        "id_inmobiliaria": {
                            "type": "STRING",
                            "description": "Filtro opcional por ID exacto de inmobiliaria (ej. 'INM-104').",
                        },
                        "plan": {
                            "type": "STRING",
                            "description": "Filtro opcional por plan ('Premium', 'Profesional', 'Básico').",
                        },
                        "k": {
                            "type": "INTEGER",
                            "description": "Cantidad de reclamos a recuperar (1 a 8, defecto 4).",
                        },
                    },
                    "required": ["consulta"],
                },
            },
            {
                "name": "consultar_protocolo_retencion",
                "description": (
                    "Consulta el protocolo interno de retención en Gold (`corpus_protocolo_retencion`) "
                    "para verificar SLAs de atención, topes máximos de descuento por plan, paquetes de "
                    "avisos destacados bonificados, congelamiento tarifario, notas de crédito y matriz "
                    "de escalamiento. Por defecto filtra únicamente la política v2.0 vigente."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "consulta": {
                            "type": "STRING",
                            "description": "Consulta sobre política de retención, SLA, descuento, plan o escalamiento.",
                        },
                        "solo_vigentes": {
                            "type": "BOOLEAN",
                            "description": "Si es true (defecto) excluye la versión 1.0 obsoleta de 2025.",
                        },
                        "k": {
                            "type": "INTEGER",
                            "description": "Cantidad de fragmentos normativos a recuperar (1 a 5, defecto 3).",
                        },
                    },
                    "required": ["consulta"],
                },
            },
        ]
