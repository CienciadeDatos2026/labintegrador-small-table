"""Pruebas de integración del servidor web local del Chatbot E5."""

from __future__ import annotations

import json
import threading
import unittest
import urllib.request

from src.agents.agente import AgenteRetencion
from src.agents.datos_local import ProveedorDatosGold
from src.agents.herramientas import CajaHerramientasRetencion
from src.agents.web.app import crear_servidor_chat
from src.text_to_sql.cliente_llm import RespuestaConHerramientas


class _StubWebLLM:
    modelo = "stub-web-e5"

    def generar_con_herramientas(self, contents, **_kwargs) -> RespuestaConHerramientas:
        return RespuestaConHerramientas(
            texto="Respuesta de prueba desde el chatbot local para INM-104.",
            llamadas=[],
            modelo=self.modelo,
            proveedor="stub",
        )


class TestWebChatLocal(unittest.TestCase):
    def setUp(self) -> None:
        datos = ProveedorDatosGold(catalogo="workspace", forzar_demo=True)
        caja = CajaHerramientasRetencion(datos=datos)
        agente = AgenteRetencion(herramientas=caja, cliente_llm=_StubWebLLM())
        self.servidor = crear_servidor_chat(agente, host="127.0.0.1", port=0)
        self.puerto = self.servidor.server_address[1]
        self.hilo = threading.Thread(target=self.servidor.serve_forever, daemon=True)
        self.hilo.start()

    def tearDown(self) -> None:
        self.servidor.shutdown()
        self.servidor.server_close()
        self.hilo.join(timeout=2)

    def test_endpoints_principales_mascota_status_chat_y_reset(self) -> None:
        base = f"http://127.0.0.1:{self.puerto}"

        with urllib.request.urlopen(f"{base}/") as r:
            self.assertEqual(r.status, 200)
            html = r.read().decode("utf-8")
            self.assertIn("/static/mascota.jpg", html)
            self.assertIn("Asistente de Retención", html)
            self.assertIn("Espere...", html)
            self.assertNotIn("Ver traza", html)
            self.assertIn("choice-btn yes", html)
            self.assertIn("No, gracias", html)
            self.assertIn("Respondido en", html)

        with urllib.request.urlopen(f"{base}/static/mascota.jpg") as r:
            self.assertEqual(r.status, 200)
            img = r.read()
            self.assertGreater(len(img), 1000)

        with urllib.request.urlopen(f"{base}/api/status") as r:
            status = json.loads(r.read().decode("utf-8"))
            self.assertEqual(status["estado"], "ok")
            self.assertEqual(len(status["herramientas"]), 5)
            self.assertGreaterEqual(len(status["modelos_disponibles"]), 2)

        req_model = urllib.request.Request(
            f"{base}/api/model",
            data=json.dumps({"modelo": "gemini-3-flash-preview"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_model) as r:
            model_res = json.loads(r.read().decode("utf-8"))
            self.assertEqual(model_res["modelo"], "gemini-3-flash-preview")

        req_chat = urllib.request.Request(
            f"{base}/api/chat",
            data=json.dumps({"mensaje": "Hola, ¿cómo estás?"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_chat) as r:
            chat = json.loads(r.read().decode("utf-8"))
            self.assertIn("INM-104", chat["respuesta"])
            self.assertFalse(chat["guardrail_activado"])
            self.assertFalse(chat["ofrece_texto_sugerido"])

        req_reset = urllib.request.Request(f"{base}/api/reset", data=b"{}", method="POST")
        with urllib.request.urlopen(req_reset) as r:
            reset = json.loads(r.read().decode("utf-8"))
            self.assertEqual(reset["estado"], "ok")


if __name__ == "__main__":
    unittest.main()
