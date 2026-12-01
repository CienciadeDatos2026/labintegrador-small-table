"""Cliente LLM liviano (sin dependencias externas) para Text-to-SQL y RAG.

Soporta de forma nativa:
- Google Gemini API (Google AI Studio) vía REST (`LLM_PROVIDER=gemini`).
- Cualquier API compatible con OpenAI (Groq, OpenAI, Databricks Serving)
  vía REST (`LLM_PROVIDER=openai_compatible`).

Carga automáticamente variables desde `.env` en la raíz del repositorio si no
están ya presentes en el entorno del sistema.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
import http.client
import json
import os
from pathlib import Path
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

RAIZ_REPO = Path(__file__).resolve().parents[2]
RUTA_ENV_DEFECTO = RAIZ_REPO / ".env"

GEMINI_MODELO_DEFECTO = "gemini-3.1-flash-lite"
GEMINI_URL_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


@dataclass
class RespuestaLLM:
    """Respuesta estructurada y trazable de una invocación al LLM."""

    texto: str
    modelo: str
    proveedor: str
    tokens_entrada: int | None = None
    tokens_salida: int | None = None
    latencia_ms: int = 0


@dataclass
class LlamadaHerramienta:
    """Invocación de función solicitada por el modelo (Function Calling)."""

    nombre: str
    argumentos: dict[str, Any] = field(default_factory=dict)


@dataclass
class RespuestaConHerramientas:
    """Respuesta estructurada de un turno con Function Calling nativo."""

    texto: str
    llamadas: list[LlamadaHerramienta] = field(default_factory=list)
    raw_parts: list[dict[str, Any]] = field(default_factory=list)
    modelo: str = ""
    proveedor: str = ""
    tokens_entrada: int | None = None
    tokens_salida: int | None = None
    latencia_ms: int = 0


def cargar_env_local(ruta_env: str | Path | None = None) -> dict[str, str]:
    """Lee un archivo .env simple (KEY=VALUE) e inyecta solo variables faltantes."""
    ruta = Path(ruta_env) if ruta_env is not None else RUTA_ENV_DEFECTO
    cargadas: dict[str, str] = {}
    if not ruta.is_file():
        return cargadas

    for linea in ruta.read_text(encoding="utf-8").splitlines():
        limpia = linea.strip()
        if not limpia or limpia.startswith("#") or "=" not in limpia:
            continue
        clave, valor = limpia.split("=", 1)
        clave = clave.strip()
        valor = valor.strip().strip('"').strip("'")
        if not clave:
            continue
        cargadas[clave] = valor
        if clave not in os.environ or not os.environ[clave]:
            os.environ[clave] = valor
    return cargadas


def _json_default(obj: Any) -> Any:
    """Serializa tipos de Spark/SQL (Decimal, date, datetime) a JSON válido."""
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, (date, datetime)):
        return obj.isoformat()
    return str(obj)


class ErrorClienteLLM(RuntimeError):
    """Error controlado al invocar el proveedor de LLM."""


class ClienteLLM:
    """Cliente multi-proveedor con interfaz uniforme `.generar(...)`."""

    def __init__(
        self,
        *,
        proveedor: str | None = None,
        modelo: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout_seg: int = 60,
        ruta_env: str | Path | None = None,
    ) -> None:
        cargar_env_local(ruta_env)

        self.proveedor = (proveedor or os.environ.get("LLM_PROVIDER") or "gemini").strip().lower()
        self.timeout_seg = int(timeout_seg)
        self._http_lock = threading.Lock()
        self._http_conns: dict[tuple[str, str, int], http.client.HTTPConnection] = {}
        self._ssl_ctx = ssl.create_default_context()
        self._usa_proxy = bool(
            os.environ.get("HTTPS_PROXY")
            or os.environ.get("https_proxy")
            or os.environ.get("HTTP_PROXY")
            or os.environ.get("http_proxy")
        )

        if self.proveedor == "gemini":
            self.api_key = (api_key or os.environ.get("GEMINI_API_KEY") or "").strip()
            self.modelo = (modelo or os.environ.get("GEMINI_MODEL") or GEMINI_MODELO_DEFECTO).strip()
            self.base_url = (base_url or GEMINI_URL_BASE).rstrip("/")
            if not self.api_key or self.api_key == "PEGA_TU_API_KEY_AQUI":
                raise ErrorClienteLLM(
                    "Falta configurar GEMINI_API_KEY en el archivo .env (o variable de entorno)."
                )
        elif self.proveedor == "openai_compatible":
            self.api_key = (api_key or os.environ.get("OPENAI_API_KEY") or "").strip()
            self.modelo = (modelo or os.environ.get("OPENAI_MODEL") or "llama-3.3-70b-versatile").strip()
            self.base_url = (
                base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1"
            ).rstrip("/")
            if not self.api_key:
                raise ErrorClienteLLM(
                    "Falta configurar OPENAI_API_KEY en el archivo .env (o variable de entorno)."
                )
        else:
            raise ErrorClienteLLM(
                f"Proveedor LLM no soportado: '{self.proveedor}'. Usá 'gemini' o 'openai_compatible'."
            )

    def generar(
        self,
        prompt_usuario: str,
        *,
        prompt_sistema: str | None = None,
        temperatura: float = 0.0,
        max_tokens: int = 1024,
    ) -> RespuestaLLM:
        """Envía una solicitud de generación de texto al LLM configurado."""
        inicio = time.perf_counter()
        if self.proveedor == "gemini":
            respuesta = self._generar_gemini(
                prompt_usuario,
                prompt_sistema=prompt_sistema,
                temperatura=temperatura,
                max_tokens=max_tokens,
            )
        else:
            respuesta = self._generar_openai_compatible(
                prompt_usuario,
                prompt_sistema=prompt_sistema,
                temperatura=temperatura,
                max_tokens=max_tokens,
            )
        respuesta.latencia_ms = int((time.perf_counter() - inicio) * 1000)
        return respuesta

    def _obtener_conexion_http(
        self, scheme: str, host: str, port: int
    ) -> http.client.HTTPConnection:
        clave = (scheme, host, port)
        conn = self._http_conns.get(clave)
        if conn is None:
            if scheme == "https":
                conn = http.client.HTTPSConnection(
                    host, port, timeout=self.timeout_seg, context=self._ssl_ctx
                )
            else:
                conn = http.client.HTTPConnection(host, port, timeout=self.timeout_seg)
            self._http_conns[clave] = conn
        return conn

    def _descartar_conexion_http(self, scheme: str, host: str, port: int) -> None:
        conn = self._http_conns.pop((scheme, host, port), None)
        if conn is not None:
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass

    def _enviar_keepalive(
        self, url: str, cuerpo: bytes, headers: dict[str, str]
    ) -> tuple[int, str]:
        parsed = urllib.parse.urlsplit(url)
        scheme = parsed.scheme.lower()
        host = parsed.hostname or ""
        port = parsed.port or (443 if scheme == "https" else 80)
        ruta = parsed.path or "/"
        if parsed.query:
            ruta = f"{ruta}?{parsed.query}"
        req_headers = {"Connection": "keep-alive", **headers}

        with self._http_lock:
            for reconexion in range(2):
                conn = self._obtener_conexion_http(scheme, host, port)
                try:
                    conn.request("POST", ruta, body=cuerpo, headers=req_headers)
                    resp = conn.getresponse()
                    raw = resp.read().decode("utf-8", errors="replace")
                    if resp.will_close:
                        self._descartar_conexion_http(scheme, host, port)
                    return resp.status, raw
                except (http.client.HTTPException, ConnectionError, BrokenPipeError):
                    self._descartar_conexion_http(scheme, host, port)
                    if reconexion == 0:
                        continue
                    raise
                except Exception:
                    self._descartar_conexion_http(scheme, host, port)
                    raise
        raise OSError("No se pudo establecer conexión HTTP keep-alive.")

    def _post_json(
        self,
        url: str,
        payload: dict[str, Any],
        headers: dict[str, str],
        *,
        reintentos_http: int = 3,
    ) -> dict[str, Any]:
        cuerpo = json.dumps(payload, default=_json_default).encode("utf-8")
        ultimo_error: Exception | None = None
        for intento in range(reintentos_http + 1):
            try:
                if not self._usa_proxy:
                    status, raw = self._enviar_keepalive(url, cuerpo, headers)
                    if 200 <= status < 300:
                        return json.loads(raw)
                    ultimo_error = ErrorClienteLLM(
                        f"Error HTTP {status} al llamar a {self.proveedor} ({self.modelo}): {raw[:400]}"
                    )
                    if status in {429, 500, 502, 503, 504} and intento < reintentos_http:
                        espera = (15 * (intento + 1)) if status == 429 else (2**intento)
                        time.sleep(espera)
                        continue
                    raise ultimo_error

                req = urllib.request.Request(url, data=cuerpo, headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=self.timeout_seg) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except ErrorClienteLLM:
                raise
            except urllib.error.HTTPError as exc:
                detalle = exc.read().decode("utf-8", errors="replace")
                ultimo_error = ErrorClienteLLM(
                    f"Error HTTP {exc.code} al llamar a {self.proveedor} ({self.modelo}): {detalle[:400]}"
                )
                if exc.code in {429, 500, 502, 503, 504} and intento < reintentos_http:
                    espera = (15 * (intento + 1)) if exc.code == 429 else (2**intento)
                    time.sleep(espera)
                    continue
                raise ultimo_error from exc
            except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError) as exc:
                detalle_red = getattr(exc, "reason", str(exc))
                ultimo_error = ErrorClienteLLM(
                    f"No se pudo conectar con {self.proveedor}: {detalle_red}"
                )
                if intento < reintentos_http:
                    time.sleep(2**intento)
                    continue
                raise ultimo_error from exc
        raise ultimo_error or ErrorClienteLLM("Error desconocido al invocar el LLM.")

    def _config_generacion_gemini(
        self, *, temperatura: float, max_tokens: int
    ) -> dict[str, Any]:
        cfg: dict[str, Any] = {
            "temperature": temperatura,
            "maxOutputTokens": max_tokens,
        }
        # En Gemini 3.x (p. ej. gemini-3-flash-preview) fijar thinkingLevel='minimal'
        # evita segundos extra de razonamiento interno en cada turno de chat/tool-calling.
        if self.modelo.lower().startswith("gemini-3"):
            cfg["thinkingConfig"] = {"thinkingLevel": "minimal"}
        return cfg

    def _generar_gemini(
        self,
        prompt_usuario: str,
        *,
        prompt_sistema: str | None,
        temperatura: float,
        max_tokens: int,
    ) -> RespuestaLLM:
        modelo_url = urllib.parse.quote(self.modelo, safe="")
        url = f"{self.base_url}/{modelo_url}:generateContent?key={urllib.parse.quote(self.api_key, safe='')}"

        payload: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt_usuario}]}],
            "generationConfig": self._config_generacion_gemini(
                temperatura=temperatura,
                max_tokens=max_tokens,
            ),
        }
        if prompt_sistema:
            payload["systemInstruction"] = {"parts": [{"text": prompt_sistema}]}

        data = self._post_json(url, payload, headers={"Content-Type": "application/json"})

        candidatos = data.get("candidates") or []
        if not candidatos:
            bloqueo = data.get("promptFeedback", {})
            raise ErrorClienteLLM(f"Gemini no devolvió candidatos de respuesta: {bloqueo}")

        partes = candidatos[0].get("content", {}).get("parts") or []
        texto = "".join(str(p.get("text", "")) for p in partes).strip()
        uso = data.get("usageMetadata") or {}

        return RespuestaLLM(
            texto=texto,
            modelo=self.modelo,
            proveedor=self.proveedor,
            tokens_entrada=uso.get("promptTokenCount"),
            tokens_salida=uso.get("candidatesTokenCount"),
        )

    def _generar_openai_compatible(
        self,
        prompt_usuario: str,
        *,
        prompt_sistema: str | None,
        temperatura: float,
        max_tokens: int,
    ) -> RespuestaLLM:
        url = f"{self.base_url}/chat/completions"
        mensajes: list[dict[str, str]] = []
        if prompt_sistema:
            mensajes.append({"role": "system", "content": prompt_sistema})
        mensajes.append({"role": "user", "content": prompt_usuario})

        payload = {
            "model": self.modelo,
            "messages": mensajes,
            "temperature": temperatura,
            "max_tokens": max_tokens,
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        data = self._post_json(url, payload, headers=headers)

        opciones = data.get("choices") or []
        if not opciones:
            raise ErrorClienteLLM(f"Respuesta vacía del proveedor {self.proveedor}: {data}")

        texto = str(opciones[0].get("message", {}).get("content", "")).strip()
        uso = data.get("usage") or {}

        return RespuestaLLM(
            texto=texto,
            modelo=self.modelo,
            proveedor=self.proveedor,
            tokens_entrada=uso.get("prompt_tokens"),
            tokens_salida=uso.get("completion_tokens"),
        )

    def generar_con_herramientas(
        self,
        contents: list[dict[str, Any]],
        *,
        herramientas: list[dict[str, Any]],
        prompt_sistema: str | None = None,
        temperatura: float = 0.1,
        max_tokens: int = 1400,
    ) -> RespuestaConHerramientas:
        """Invoca Function Calling nativo sobre Gemini API preservando las partes crudas."""
        if self.proveedor != "gemini":
            raise ErrorClienteLLM(
                "generar_con_herramientas requiere LLM_PROVIDER=gemini en esta implementación."
            )

        inicio = time.perf_counter()
        modelo_url = urllib.parse.quote(self.modelo, safe="")
        url = f"{self.base_url}/{modelo_url}:generateContent?key={urllib.parse.quote(self.api_key, safe='')}"

        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": self._config_generacion_gemini(
                temperatura=temperatura,
                max_tokens=max_tokens,
            ),
        }
        if herramientas:
            payload["tools"] = [{"functionDeclarations": herramientas}]
            payload["toolConfig"] = {"functionCallingConfig": {"mode": "AUTO"}}
        if prompt_sistema:
            payload["systemInstruction"] = {"parts": [{"text": prompt_sistema}]}

        data = self._post_json(url, payload, headers={"Content-Type": "application/json"})

        candidatos = data.get("candidates") or []
        if not candidatos:
            bloqueo = data.get("promptFeedback", {})
            raise ErrorClienteLLM(f"Gemini no devolvió candidatos en Function Calling: {bloqueo}")

        partes = candidatos[0].get("content", {}).get("parts") or []
        textos: list[str] = []
        llamadas: list[LlamadaHerramienta] = []
        for parte in partes:
            if "text" in parte and parte["text"]:
                textos.append(str(parte["text"]))
            if "functionCall" in parte and isinstance(parte["functionCall"], dict):
                fc = parte["functionCall"]
                nombre = str(fc.get("name") or "").strip()
                args = fc.get("args") if isinstance(fc.get("args"), dict) else {}
                if nombre:
                    llamadas.append(LlamadaHerramienta(nombre=nombre, argumentos=args))

        uso = data.get("usageMetadata") or {}
        return RespuestaConHerramientas(
            texto="".join(textos).strip(),
            llamadas=llamadas,
            raw_parts=partes,
            modelo=self.modelo,
            proveedor=self.proveedor,
            tokens_entrada=uso.get("promptTokenCount"),
            tokens_salida=uso.get("candidatesTokenCount"),
            latencia_ms=int((time.perf_counter() - inicio) * 1000),
        )
