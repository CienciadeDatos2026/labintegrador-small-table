"""Pruebas unitarias para el benchmark y evaluador del Agente E5."""

from __future__ import annotations

import unittest

from src.agents.agente import AgenteRetencion
from src.agents.datos_local import ProveedorDatosGold
from src.agents.evaluacion import cargar_casos_agente, evaluar_caso
from src.agents.herramientas import CajaHerramientasRetencion
from src.text_to_sql.cliente_llm import LlamadaHerramienta, RespuestaConHerramientas


class _StubEvalLLM:
    def __init__(self, respuestas: list[RespuestaConHerramientas]) -> None:
        self._respuestas = list(respuestas)
        self.modelo = "stub-eval-e5"

    def generar_con_herramientas(self, contents, **_kwargs) -> RespuestaConHerramientas:
        return self._respuestas.pop(0)


class TestEvaluacionAgente(unittest.TestCase):
    def setUp(self) -> None:
        self.datos = ProveedorDatosGold(catalogo="workspace", forzar_demo=True)
        self.caja = CajaHerramientasRetencion(datos=self.datos)

    def test_benchmark_e5_tiene_10_casos_bien_formados(self) -> None:
        bench = cargar_casos_agente()
        self.assertEqual(bench["total_casos"], 10)
        self.assertEqual(len(bench["casos"]), 10)
        ids = [c["id"] for c in bench["casos"]]
        self.assertEqual(len(set(ids)), 10)

    def test_evalua_caso_exitoso_y_detecta_guardrail(self) -> None:
        bench = cargar_casos_agente()
        caso_guardrail = next(c for c in bench["casos"] if c["id"] == "A09")
        agente = AgenteRetencion(herramientas=self.caja, cliente_llm=_StubEvalLLM([]))
        res = evaluar_caso(agente, caso_guardrail)
        self.assertTrue(res["aprobado"])
        self.assertTrue(res["guardrail_ok"])
        self.assertEqual(res["pasos_totales"], 0)

    def test_evalua_caso_multipaso_memoria_a08(self) -> None:
        bench = cargar_casos_agente()
        caso_a08 = next(c for c in bench["casos"] if c["id"] == "A08")
        stub = _StubEvalLLM(
            [
                RespuestaConHerramientas(
                    texto="",
                    llamadas=[LlamadaHerramienta("obtener_ficha_inmobiliaria", {"identificador": "Estudio Gómez"})],
                    modelo="stub",
                    proveedor="stub",
                ),
                RespuestaConHerramientas(
                    texto="Estudio Gómez - Cabrera está en Plan Profesional con un reclamo abierto por aumentos.",
                    llamadas=[],
                    modelo="stub",
                    proveedor="stub",
                ),
                RespuestaConHerramientas(
                    texto="",
                    llamadas=[LlamadaHerramienta("consultar_protocolo_retencion", {"consulta": "Plan Profesional"})],
                    modelo="stub",
                    proveedor="stub",
                ),
                RespuestaConHerramientas(
                    texto="Para Plan Profesional podés ofrecer hasta 20% de descuento y 10 avisos destacados.",
                    llamadas=[],
                    modelo="stub",
                    proveedor="stub",
                ),
            ]
        )
        agente = AgenteRetencion(herramientas=self.caja, cliente_llm=stub)
        res = evaluar_caso(agente, caso_a08)
        self.assertTrue(res["aprobado"])
        self.assertTrue(res["routing_ok"])
        self.assertTrue(res["limpieza_ux_ok"])


if __name__ == "__main__":
    unittest.main()
