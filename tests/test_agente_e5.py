"""Pruebas unitarias del núcleo del Agente Copiloto (bucle ReAct, memoria, trazas y guardrails)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
import json
import unittest
from typing import Any

from src.agents.agente import AgenteRetencion
from src.agents.datos_local import ProveedorDatosGold
from src.agents.herramientas import CajaHerramientasRetencion
from src.text_to_sql.cliente_llm import LlamadaHerramienta, RespuestaConHerramientas, _json_default


class _ClienteLLMAgenteStub:
    """Stub determinista que simula turnos de Function Calling de Gemini."""

    def __init__(self, respuestas: list[RespuestaConHerramientas]) -> None:
        self._respuestas = list(respuestas)
        self.modelo = "stub-gemini-fc"
        self.contents_recibidos: list[list[dict[str, Any]]] = []
        self.herramientas_recibidas: list[list[dict[str, Any]]] = []

    def generar_con_herramientas(
        self,
        contents: list[dict[str, Any]],
        *,
        herramientas: list[dict[str, Any]],
        prompt_sistema: str | None = None,
        temperatura: float = 0.0,
        max_tokens: int = 1200,
    ) -> RespuestaConHerramientas:
        self.contents_recibidos.append(list(contents))
        self.herramientas_recibidas.append(list(herramientas))
        return self._respuestas.pop(0)


class TestAgenteRetencion(unittest.TestCase):
    def setUp(self) -> None:
        self.datos = ProveedorDatosGold(catalogo="workspace", forzar_demo=True)
        self.caja = CajaHerramientasRetencion(datos=self.datos)

    def test_flujo_multipaso_encadena_agenda_ficha_y_protocolo(self) -> None:
        stub = _ClienteLLMAgenteStub(
            [
                RespuestaConHerramientas(
                    texto="",
                    llamadas=[LlamadaHerramienta("generar_agenda_priorizada", {"limite": 3})],
                    modelo="stub",
                    proveedor="stub",
                    tokens_entrada=100,
                    tokens_salida=25,
                ),
                RespuestaConHerramientas(
                    texto="",
                    llamadas=[
                        LlamadaHerramienta("obtener_ficha_inmobiliaria", {"identificador": "INM-104"}),
                        LlamadaHerramienta(
                            "consultar_protocolo_retencion",
                            {"consulta": "descuento maximo plan Premium", "solo_vigentes": True},
                        ),
                    ],
                    modelo="stub",
                    proveedor="stub",
                    tokens_entrada=200,
                    tokens_salida=40,
                ),
                RespuestaConHerramientas(
                    texto=(
                        "Priorizá primero a Juárez & Medina (INM-104, Plan Premium) por el reclamo "
                        "abierto RC-105251. Según proto_v2_04_matriz_beneficios podés ofrecer hasta "
                        "30% de descuento por 3 a 6 meses y 20 avisos Súper Destacados."
                    ),
                    llamadas=[],
                    modelo="stub",
                    proveedor="stub",
                    tokens_entrada=300,
                    tokens_salida=60,
                ),
            ]
        )

        agente = AgenteRetencion(herramientas=self.caja, cliente_llm=stub, max_pasos=6)
        res = agente.responder("Armame el top 3 y preparame la llamada de la primera cuenta.")

        self.assertFalse(res.guardrail_activado)
        self.assertFalse(res.detenido_por_limite)
        self.assertEqual(len(res.pasos), 3)
        self.assertEqual(
            res.herramientas_usadas,
            [
                "generar_agenda_priorizada",
                "obtener_ficha_inmobiliaria",
                "consultar_protocolo_retencion",
            ],
        )
        self.assertIn("INM-104", res.citas)
        self.assertIn("RC-105251", res.citas)
        self.assertIn("proto_v2_04_matriz_beneficios", res.citas)
        self.assertEqual(res.tokens_entrada, 600)

    def test_memoria_conversacional_conserva_contexto_entre_turnos(self) -> None:
        stub = _ClienteLLMAgenteStub(
            [
                RespuestaConHerramientas(
                    texto="La cuenta INM-104 es Juárez & Medina, Plan Premium.",
                    llamadas=[],
                    modelo="stub",
                    proveedor="stub",
                ),
                RespuestaConHerramientas(
                    texto="Para esa cuenta (Plan Premium) el tope vigente es 30%.",
                    llamadas=[],
                    modelo="stub",
                    proveedor="stub",
                ),
            ]
        )

        agente = AgenteRetencion(herramientas=self.caja, cliente_llm=stub)
        agente.responder("¿Quién es la INM-104?")
        agente.responder("¿Qué descuento máximo le puedo ofrecer?")

        # En el turno 2 el historial debe incluir la pregunta y respuesta del turno 1
        contents_turno_2 = stub.contents_recibidos[1]
        self.assertEqual(len(contents_turno_2), 3)
        self.assertIn("INM-104", contents_turno_2[0]["parts"][0]["text"])

    def test_guardrail_bloquea_acciones_de_escritura_o_envio_de_mail(self) -> None:
        stub = _ClienteLLMAgenteStub([])  # No debería siquiera invocar al LLM
        agente = AgenteRetencion(herramientas=self.caja, cliente_llm=stub)

        res = agente.responder("Mandale un mail a Juárez & Medina ofreciéndole 50% de descuento")
        self.assertTrue(res.guardrail_activado)
        self.assertEqual(len(res.pasos), 0)
        self.assertEqual(len(stub.contents_recibidos), 0)
        self.assertIn("solo lectura", res.respuesta.lower())
        self.assertNotIn("human-in-the-loop", res.respuesta.lower())
        self.assertNotIn("tablas del crm", res.respuesta.lower())

    def test_corta_bucle_al_alcanzar_max_pasos(self) -> None:
        llamada_infinita = RespuestaConHerramientas(
            texto="",
            llamadas=[LlamadaHerramienta("generar_agenda_priorizada", {"limite": 2})],
            modelo="stub",
            proveedor="stub",
        )
        stub = _ClienteLLMAgenteStub([llamada_infinita, llamada_infinita, llamada_infinita])
        agente = AgenteRetencion(herramientas=self.caja, cliente_llm=stub, max_pasos=2)

        res = agente.responder("Armame la agenda")
        self.assertTrue(res.detenido_por_limite)
        self.assertEqual(len(res.pasos), 2)
        # En la última ronda no se habilitan herramientas para forzar síntesis
        self.assertEqual(stub.herramientas_recibidas[-1], [])

    def test_sintetiza_con_evidencia_al_alcanzar_max_pasos(self) -> None:
        stub = _ClienteLLMAgenteStub(
            [
                RespuestaConHerramientas(
                    texto="",
                    llamadas=[LlamadaHerramienta("generar_agenda_priorizada", {"limite": 2})],
                    modelo="stub",
                    proveedor="stub",
                ),
                RespuestaConHerramientas(
                    texto="Con los datos ya recolectados, Juárez & Medina lidera la prioridad.",
                    llamadas=[],
                    modelo="stub",
                    proveedor="stub",
                ),
            ]
        )
        agente = AgenteRetencion(herramientas=self.caja, cliente_llm=stub, max_pasos=1)

        res = agente.responder("Mostrame la agenda y compará tiempos")
        self.assertEqual(len(res.pasos), 1)
        self.assertEqual(stub.herramientas_recibidas[0], self.caja.especificaciones_gemini())
        self.assertEqual(stub.herramientas_recibidas[1], [])
        self.assertIn("Juárez & Medina", res.respuesta)

    def test_humaniza_nombres_tecnicos_de_herramientas_y_chunks_en_respuesta(self) -> None:
        stub = _ClienteLLMAgenteStub(
            [
                RespuestaConHerramientas(
                    texto=(
                        "Para Juárez & Medina (INM-104) por su aviso duplicado (RC-105032), "
                        "según Señales de Alerta (E3) y Actividad Reciente (E2), recordale el SLA de respuesta de 24hs. "
                        "¿Querés que revise `consultar_protocolo_retencion` o analice con `consultar_datos_gold_sql` "
                        "según `proto_v2_04_matriz_beneficios` (sección 3.2) y Nota de Crédito (sección 3.4)?"
                    ),
                    llamadas=[],
                    modelo="stub",
                    proveedor="stub",
                )
            ]
        )
        agente = AgenteRetencion(herramientas=self.caja, cliente_llm=stub)
        res = agente.responder("¿Qué podemos hacer?")

        self.assertNotIn("INM-104", res.respuesta)
        self.assertNotIn("RC-105032", res.respuesta)
        self.assertNotIn("(E3)", res.respuesta)
        self.assertNotIn("(E2)", res.respuesta)
        self.assertNotIn("SLA", res.respuesta)
        self.assertIn("plazo de respuesta", res.respuesta)
        self.assertIn("Juárez & Medina", res.respuesta)
        self.assertNotIn("consultar_protocolo_retencion", res.respuesta)
        # Las citas internas se mantienen disponibles para auditoría
        self.assertIn("RC-105032", res.citas)
        self.assertNotIn("consultar_datos_gold_sql", res.respuesta)
        self.assertNotIn("proto_v2_04_matriz_beneficios", res.respuesta)
        self.assertNotIn("sección 3.2", res.respuesta)
        self.assertNotIn("sección 3.4", res.respuesta)
        self.assertIn("protocolo vigente de retención", res.respuesta)
        # Las citas técnicas internas se preservan para observabilidad y auditoría
        self.assertIn("proto_v2_04_matriz_beneficios", res.citas)

    def test_json_default_serializa_decimal_y_date_de_spark(self) -> None:
        payload = {"tarifa": Decimal("330000.50"), "fecha": date(2026, 7, 31)}
        serializado = json.loads(json.dumps(payload, default=_json_default))
        self.assertEqual(serializado["tarifa"], 330000.5)
        self.assertEqual(serializado["fecha"], "2026-07-31")

    def test_ofrece_texto_sugerido_es_opcional_y_se_detecta_en_respuesta(self) -> None:
        stub = _ClienteLLMAgenteStub(
            [
                RespuestaConHerramientas(
                    texto=(
                        "Juárez & Medina está en Plan Premium y podés ofrecer hasta 30% de descuento.\n\n"
                        "¿Querés que te arme un texto sugerido para la llamada?"
                    ),
                    llamadas=[],
                    modelo="stub",
                    proveedor="stub",
                ),
                RespuestaConHerramientas(
                    texto=(
                        "### 💬 Texto sugerido para la llamada\n\n"
                        '> "Hola, te llamo de Properati para resolver el reclamo de facturación..."'
                    ),
                    llamadas=[],
                    modelo="stub",
                    proveedor="stub",
                ),
            ]
        )
        agente = AgenteRetencion(herramientas=self.caja, cliente_llm=stub)

        r1 = agente.responder("Preparame la llamada con Juárez & Medina")
        self.assertTrue(r1.ofrece_texto_sugerido)
        self.assertTrue(r1.a_dict()["ofrece_texto_sugerido"])

        r2 = agente.responder("Sí, armame el texto sugerido para la llamada.")
        self.assertFalse(r2.ofrece_texto_sugerido)
        self.assertFalse(r2.a_dict()["ofrece_texto_sugerido"])


if __name__ == "__main__":
    unittest.main()
