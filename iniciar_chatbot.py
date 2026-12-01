"""Script rápido para levantar el Chatbot Web del Agente de Retención en local.

Uso:
    python iniciar_chatbot.py
    python iniciar_chatbot.py --port 8080
    python iniciar_chatbot.py --no-browser

No requiere instalar paquetes externos (usa la biblioteca estándar de Python).
Si todavía no configuraste `.env`, te guía paso a paso para guardar tu propia
API key gratuita de Google Gemini y abre automáticamente el chat en el navegador.
"""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

RAIZ_REPO = Path(__file__).resolve().parent
RUTA_ENV = RAIZ_REPO / ".env"
RUTA_ENV_EXAMPLE = RAIZ_REPO / ".env.example"

PLACEHOLDERS = {
    "",
    "tu_api_key_de_gemini_aqui",
    "your_api_key_here",
    "changeme",
}


def _leer_env(ruta: Path) -> dict[str, str]:
    valores: dict[str, str] = {}
    if not ruta.is_file():
        return valores
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        texto = linea.strip()
        if not texto or texto.startswith("#") or "=" not in texto:
            continue
        clave, valor = texto.split("=", 1)
        valores[clave.strip()] = valor.strip().strip('"').strip("'")
    return valores


def _guardar_gemini_key(api_key: str) -> None:
    if RUTA_ENV.is_file():
        lineas = RUTA_ENV.read_text(encoding="utf-8").splitlines()
    elif RUTA_ENV_EXAMPLE.is_file():
        lineas = RUTA_ENV_EXAMPLE.read_text(encoding="utf-8").splitlines()
    else:
        lineas = [
            "LLM_PROVIDER=gemini",
            "GEMINI_API_KEY=",
            "GEMINI_MODEL=gemini-3.1-flash-lite",
        ]

    actualizado = False
    nuevas_lineas: list[str] = []
    for linea in lineas:
        if linea.strip().startswith("GEMINI_API_KEY="):
            nuevas_lineas.append(f"GEMINI_API_KEY={api_key}")
            actualizado = True
        else:
            nuevas_lineas.append(linea)

    if not actualizado:
        nuevas_lineas.append(f"GEMINI_API_KEY={api_key}")

    RUTA_ENV.write_text("\n".join(nuevas_lineas) + "\n", encoding="utf-8")


def _verificar_api_key() -> bool:
    env_archivo = _leer_env(RUTA_ENV)
    proveedor = (
        os.getenv("LLM_PROVIDER") or env_archivo.get("LLM_PROVIDER") or "gemini"
    ).strip().lower()

    if proveedor == "openai_compatible":
        clave_oa = (
            os.getenv("OPENAI_API_KEY") or env_archivo.get("OPENAI_API_KEY") or ""
        ).strip()
        if clave_oa and clave_oa.lower() not in PLACEHOLDERS:
            return True

    clave_gemini = (
        os.getenv("GEMINI_API_KEY")
        or os.getenv("GOOGLE_API_KEY")
        or env_archivo.get("GEMINI_API_KEY")
        or env_archivo.get("GOOGLE_API_KEY")
        or ""
    ).strip()

    if clave_gemini and clave_gemini.lower() not in PLACEHOLDERS:
        return True

    print("=" * 72)
    print("  Falta configurar tu API key gratuita de Google Gemini (.env)")
    print("=" * 72)
    print("  1. Entrá a: https://aistudio.google.com/apikey")
    print("  2. Iniciá sesión con tu cuenta de Google y hacé clic en 'Create API key'")
    print("  3. Copiá la clave generada (empieza con AIza...)")
    print("  Nota: .env está en .gitignore y nunca se sube a Git.")
    print("=" * 72)

    if not sys.stdin.isatty():
        print("Configurá GEMINI_API_KEY en .env y volvé a ejecutar: python iniciar_chatbot.py")
        return False

    try:
        ingresada = input("\nPegá tu GEMINI_API_KEY (o presioná Enter para cancelar): ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\nCancelado.")
        return False

    if not ingresada or ingresada.lower() in PLACEHOLDERS:
        print("No se ingresó una clave válida. Editá .env manualmente y volvé a intentar.")
        return False

    _guardar_gemini_key(ingresada)
    os.environ["GEMINI_API_KEY"] = ingresada
    print("Clave guardada localmente en .env (excluido de Git). Iniciando chatbot...\n")
    return True


def _asegurar_venv_para_databricks() -> None:
    """Si se pasó `--databricks` fuera del `.venv`, relanza usando el Python del `.venv`."""
    if "--databricks" not in sys.argv[1:]:
        return
    try:
        import databricks.connect  # noqa: F401  # type: ignore[import-not-found]
        return
    except ImportError:
        pass

    candidatos = [
        RAIZ_REPO / ".venv" / "Scripts" / "python.exe",
        RAIZ_REPO / ".venv" / "bin" / "python",
    ]
    for py_venv in candidatos:
        if py_venv.is_file() and Path(sys.executable).resolve() != py_venv.resolve():
            print(f"Usando entorno virtual del proyecto ({py_venv.relative_to(RAIZ_REPO)})...")
            res = subprocess.run([str(py_venv), str(Path(__file__).resolve()), *sys.argv[1:]])
            sys.exit(res.returncode)


def main() -> None:
    if sys.version_info < (3, 10):
        print("Se requiere Python 3.10 o superior para ejecutar el chatbot local.")
        sys.exit(1)

    _asegurar_venv_para_databricks()

    if str(RAIZ_REPO) not in sys.path:
        sys.path.insert(0, str(RAIZ_REPO))

    # Permitir --help sin pedir API key
    if any(arg in {"-h", "--help"} for arg in sys.argv[1:]):
        from src.agents.web.app import main as web_main

        web_main()
        return

    if not _verificar_api_key():
        sys.exit(1)

    from src.agents.web.app import main as web_main

    web_main()


if __name__ == "__main__":
    main()
