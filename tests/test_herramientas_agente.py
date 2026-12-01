"""Pruebas unitarias para las 5 herramientas del Agente Copiloto de Retención (E5)."""

from __future__ import annotations

import unittest

from src.agents.datos_local import ProveedorDatosGold
from src.agents.herramientas import CajaHerramientasRetencion, detectar_senales_nlp_e3
from src.text_to_sql.cliente_llm import RespuestaLLM


class _LLMStubSQL:
    def generar(self, prompt_usuario: str, **_kwargs) -> RespuestaLLM:
        return RespuestaLLM(
            texto=(
                "SELECT plan, COUNT(*) AS activas "
                "FROM workspace.gold.dim_inmobiliaria "
                "WHERE es_actual = true AND fecha_baja IS NULL "
                "GROUP BY plan ORDER BY activas DESC LIMIT 10"
            ),
            modelo="stub-e5",
            proveedor="stub",
        )


class TestHerramientasAgente(unittest.TestCase):
    def setUp(self) -> None:
        self.datos = ProveedorDatosGold(catalogo="workspace", forzar_demo=True)
        self.caja = CajaHerramientasRetencion(datos=self.datos, cliente_llm=_LLMStubSQL())

    def test_detectar_senales_nlp_e3_identifica_baja_y_demora(self) -> None:
        senales = detectar_senales_nlp_e3(
            "Urgente: llevamos días sin respuesta por la factura y vamos a dar de baja el plan."
        )
        self.assertIn("menciona_intencion_baja", senales)
        self.assertIn("menciona_demora_soporte", senales)
        self.assertIn("menciona_facturacion_tarifa", senales)
        self.assertIn("menciona_urgencia_explicita", senales)

    def test_tool1_generar_agenda_priorizada_respeta_tope_10_y_ordena_criticas(self) -> None:
        res = self.caja.generar_agenda_priorizada()  # defecto 10
        self.assertLessEqual(len(res["agenda"]), 10)
        self.assertGreaterEqual(len(res["agenda"]), 5)
        primera = res["agenda"][0]
        self.assertEqual(primera["puesto"], 1)
        self.assertEqual(primera["id_inmobiliaria"], "INM-104")
        self.assertEqual(primera["nivel_riesgo"], "CRÍTICO")
        self.assertIn("menciona_intencion_baja", primera["senales_nlp_e3"])

    def test_tool1_mostrar_todas_lista_todas_las_inmobiliarias_con_reclamos(self) -> None:
        res = self.caja.generar_agenda_priorizada(mostrar_todas=True)
        self.assertGreater(len(res["agenda"]), 10)
        self.assertEqual(len(res["agenda"]), res["total_cuentas_con_senales"])
        self.assertIn("90 días", res["ventana_evaluacion"])

    def test_tool1_filtra_por_provincia_y_plan(self) -> None:
        res = self.caja.generar_agenda_priorizada(limite=5, provincia="Buenos Aires", plan="Profesional")
        self.assertTrue(res["agenda"])
        self.assertTrue(all(x["provincia"] == "Buenos Aires" for x in res["agenda"]))
        self.assertTrue(all(x["plan"] == "Profesional" for x in res["agenda"]))

    def test_tool2_obtener_ficha_por_id_y_por_nombre_parcial(self) -> None:
        ficha_id = self.caja.obtener_ficha_inmobiliaria(identificador="INM-104")
        self.assertTrue(ficha_id["encontrada"])
        self.assertEqual(ficha_id["cuenta"]["plan"], "Premium")
        self.assertGreaterEqual(ficha_id["resumen_reclamos"]["abiertos"], 1)
        self.assertTrue(ficha_id["resumen_reclamos"]["alertas_nlp_e3"])

        ficha_nombre = self.caja.obtener_ficha_inmobiliaria(identificador="Estudio Gómez")
        self.assertTrue(ficha_nombre["encontrada"])
        self.assertEqual(ficha_nombre["cuenta"]["id_inmobiliaria"], "INM-108")

    def test_tool3_text_to_sql_ejecuta_sobre_gold_local(self) -> None:
        res = self.caja.consultar_datos_gold_sql(pregunta="¿Cuántas cuentas activas hay por plan?")
        self.assertTrue(res["exito"])
        self.assertEqual(res["total_filas"], 3)

    def test_tool4_y_tool5_rag_reclamos_y_protocolo_vigente(self) -> None:
        rec = self.caja.buscar_reclamos_rag(consulta="factura tipo A", id_inmobiliaria="INM-104", k=2)
        self.assertGreaterEqual(rec["total_encontrados"], 1)
        self.assertEqual(rec["reclamos"][0]["id_reclamo"], "RC-105251")

        proto = self.caja.consultar_protocolo_retencion(
            consulta="descuento maximo plan Premium avisos destacados",
            solo_vigentes=True,
            k=2,
        )
        self.assertGreaterEqual(proto["total_encontrados"], 1)
        self.assertTrue(all(f["vigencia"] == "vigente" for f in proto["fragmentos"]))
        self.assertIn("30%", " ".join(f["texto"] for f in proto["fragmentos"]))

    def test_despacho_rechaza_herramienta_no_autorizada_y_declara_5_tools(self) -> None:
        res = self.caja.ejecutar("enviar_email_cliente", {"destinatario": "a@b.com"})
        self.assertIn("error", res)
        decls = self.caja.especificaciones_gemini()
        self.assertEqual(len(decls), 5)


if __name__ == "__main__":
    unittest.main()
