"""Servidor web local (sin dependencias externas) para el Chatbot del Agente E5.

Ejecución local:
    python -m src.agents.web.app
    python -m src.agents.web.app --port 8000 --no-browser

Endpoints expuestos:
- GET  /                    -> Interfaz del chatbot con la mascota del equipo.
- GET  /static/mascota.jpg  -> Avatar de la mascota del chatbot.
- GET  /api/status          -> Estado del agente (modelo, origen de datos, herramientas).
- POST /api/chat            -> Envía un mensaje al agente y devuelve respuesta + traza observable.
- POST /api/reset           -> Reinicia la memoria conversacional de la sesión.
"""

from __future__ import annotations

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from typing import Any
import webbrowser

from src.agents.agente import AgenteRetencion
from src.agents.datos_local import crear_sesion_databricks
from src.text_to_sql.cliente_llm import ErrorClienteLLM

DIR_STATIC = Path(__file__).resolve().parent / "static"

MODELOS_DISPONIBLES = [
    {"id": "gemini-3.1-flash-lite", "etiqueta": "Gemini 3.1 Flash Lite (Rápido)"},
    {"id": "gemini-3-flash-preview", "etiqueta": "Gemini 3 Flash (Equilibrado)"},
    {"id": "gemini-flash-lite-latest", "etiqueta": "Gemini Flash Lite Latest"},
]


def crear_servidor_chat(
    agente: AgenteRetencion,
    *,
    host: str = "127.0.0.1",
    port: int = 8000,
) -> ThreadingHTTPServer:
    """Construye una instancia lista de `ThreadingHTTPServer` enlazada al agente."""
    lock = threading.Lock()

    class _ChatHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            # Silenciar ruido HTTP excesivo; los errores reales sí salen por stderr
            return

        def _enviar_bytes(self, cuerpo: bytes, content_type: str, status: int = HTTPStatus.OK) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(cuerpo)

        def _enviar_json(self, payload: dict[str, Any], status: int = HTTPStatus.OK) -> None:
            cuerpo = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
            self._enviar_bytes(cuerpo, "application/json; charset=utf-8", status=status)

        def _leer_json(self) -> dict[str, Any]:
            largo = int(self.headers.get("Content-Length") or "0")
            if largo <= 0:
                return {}
            crudo = self.rfile.read(largo).decode("utf-8", errors="replace")
            return json.loads(crudo)

        def do_GET(self) -> None:  # noqa: N802
            ruta = self.path.split("?", 1)[0]
            if ruta in {"/", "/index.html"}:
                html = (DIR_STATIC / "index.html").read_bytes()
                self._enviar_bytes(html, "text/html; charset=utf-8")
                return

            if ruta == "/static/mascota.jpg":
                img_path = DIR_STATIC / "mascota.jpg"
                if not img_path.is_file():
                    self._enviar_json({"error": "Imagen de mascota no encontrada"}, HTTPStatus.NOT_FOUND)
                    return
                self._enviar_bytes(img_path.read_bytes(), "image/jpeg")
                return

            if ruta == "/api/status":
                modelo_actual = getattr(agente.cliente_llm, "modelo", "desconocido")
                self._enviar_json(
                    {
                        "estado": "ok",
                        "modelo": modelo_actual,
                        "modelos_disponibles": MODELOS_DISPONIBLES,
                        "herramientas": [h["name"] for h in agente.herramientas.especificaciones_gemini()],
                        "turnos_en_memoria": len(agente.historial) // 2,
                        "modo_datos": agente.herramientas.datos.modo,
                        "origen_datos": agente.herramientas.datos.origen_descripcion,
                    }
                )
                return

            self._enviar_json({"error": f"Ruta no encontrada: {ruta}"}, HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:  # noqa: N802
            ruta = self.path.split("?", 1)[0]
            if ruta == "/api/reset":
                with lock:
                    agente.reiniciar_conversacion()
                self._enviar_json({"estado": "ok", "mensaje": "Conversación reiniciada."})
                return

            if ruta == "/api/model":
                try:
                    cuerpo = self._leer_json()
                except json.JSONDecodeError:
                    self._enviar_json({"error": "JSON inválido en la solicitud."}, HTTPStatus.BAD_REQUEST)
                    return

                nuevo_modelo = str(cuerpo.get("modelo") or "").strip()
                ids_validos = {m["id"] for m in MODELOS_DISPONIBLES}
                if nuevo_modelo not in ids_validos:
                    self._enviar_json(
                        {"error": f"Modelo no disponible: '{nuevo_modelo}'."},
                        HTTPStatus.BAD_REQUEST,
                    )
                    return

                with lock:
                    agente.cliente_llm.modelo = nuevo_modelo
                self._enviar_json({"estado": "ok", "modelo": nuevo_modelo})
                return

            if ruta == "/api/chat":
                try:
                    cuerpo = self._leer_json()
                except json.JSONDecodeError:
                    self._enviar_json({"error": "JSON inválido en la solicitud."}, HTTPStatus.BAD_REQUEST)
                    return

                mensaje = str(cuerpo.get("mensaje") or "").strip()
                if not mensaje:
                    self._enviar_json({"error": "El campo 'mensaje' no puede estar vacío."}, HTTPStatus.BAD_REQUEST)
                    return

                try:
                    with lock:
                        resp = agente.responder(mensaje)
                    self._enviar_json(resp.a_dict())
                except ErrorClienteLLM as exc:
                    self._enviar_json({"error": f"Error del proveedor LLM: {exc}"}, HTTPStatus.BAD_GATEWAY)
                except Exception as exc:  # noqa: BLE001
                    self._enviar_json({"error": f"Error interno del agente: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            self._enviar_json({"error": f"Ruta no encontrada: {ruta}"}, HTTPStatus.NOT_FOUND)

    return ThreadingHTTPServer((host, int(port)), _ChatHandler)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inicia la interfaz web local del Agente Copiloto de Retención (Entrega 5)."
    )
    parser.add_argument("--host", default="127.0.0.1", help="Host de escucha (defecto: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Puerto HTTP local (defecto: 8000)")
    parser.add_argument(
        "--sqlite",
        default=None,
        help="Ruta opcional a un snapshot SQLite real de Gold (defecto: data/gold/gold_local.sqlite).",
    )
    parser.add_argument(
        "--databricks",
        action="store_true",
        help="Conectar en vivo a Databricks Serverless (<catalogo>.gold) usando databricks-connect.",
    )
    parser.add_argument(
        "--catalogo",
        default="workspace",
        help="Catálogo de Unity Catalog en Databricks (defecto: workspace).",
    )
    parser.add_argument(
        "--profile",
        default=None,
        help="Perfil opcional de Databricks CLI/SDK al usar --databricks.",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="No abrir el navegador automáticamente al iniciar.",
    )
    args = parser.parse_args()

    spark = None
    if args.databricks:
        print("Conectando en vivo a Databricks Serverless (workspace.gold)...")
        spark = crear_sesion_databricks(perfil=args.profile)

    agente = AgenteRetencion.crear_local(
        catalogo=args.catalogo,
        spark=spark,
        ruta_sqlite=args.sqlite,
    )
    resumen = agente.herramientas.datos.resumen_datos()
    conteos = resumen["conteos"]
    servidor = crear_servidor_chat(agente, host=args.host, port=args.port)
    url = f"http://{args.host}:{args.port}"

    print("=" * 72)
    print("  Agente Copiloto de Retención · Properati Argentina (Equipo Small-Table)")
    print("=" * 72)
    print(f"  URL local   : {url}")
    print(f"  Modelo LLM  : {getattr(agente.cliente_llm, 'modelo', 'desconocido')}")
    print(f"  Fuente Gold : {agente.herramientas.datos.origen_descripcion}")
    print(
        f"  Registros   : {conteos['dim_inmobiliaria']:,} inmobiliarias · "
        f"{conteos['fact_reclamo']:,} reclamos · "
        f"{conteos['fact_consulta']:,} consultas"
    )
    if not resumen["es_dataset_completo"]:
        print("  [AVISO] Estás corriendo en modo prueba reducido (15 cuentas) porque no")
        print("          existe data/gold/gold_local.sqlite. Para usar TODOS los datos")
        print("          reales de Properati, exportá el snapshot desde Databricks")
        print("          (notebooks/E5-agentes/01_evaluacion_agente.py) o usá --databricks.")
    print("  Seguridad   : Solo lectura y acompañamiento (Ctrl+C para detener)")
    print("=" * 72)

    # Precalentar caché de agenda y valores de ejemplo en segundo plano para que
    # la primera consulta del usuario responda en milisegundos.
    def _precalentar_cache() -> None:
        try:
            agente.herramientas._obtener_datos_agenda_base()
            agente.herramientas.datos.obtener_valores_ejemplo()
        except Exception:  # noqa: BLE001
            pass

    threading.Thread(target=_precalentar_cache, daemon=True).start()

    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()

    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor detenido por el usuario.")
    finally:
        servidor.server_close()


if __name__ == "__main__":
    main()
