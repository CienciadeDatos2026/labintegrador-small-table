"""Script rápido para exportar la capa Gold real desde Databricks a SQLite local.

Uso:
    python exportar_gold_local.py
    python exportar_gold_local.py --iniciar
    python exportar_gold_local.py --catalogo workspace --salida data/gold/gold_local.sqlite
    python exportar_gold_local.py --profile DEFAULT

Descarga todas las tablas de `<catalogo>.gold.*` (`dim_*`, `fact_*` y
`corpus_protocolo_retencion`) en `data/gold/gold_local.sqlite` con índices listos
para que `python iniciar_chatbot.py` funcione con todos los datos reales en
milisegundos y sin viajes de red a Databricks.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys
import time

RAIZ_REPO = Path(__file__).resolve().parent
RUTA_ENV = RAIZ_REPO / ".env"
URL_DRIVE_SQLITE = "https://drive.google.com/drive/folders/1SbkBs0vCxuXbNzebdM6yYrvysPQT-Na0?usp=sharing"


def _asegurar_venv_para_databricks() -> bool:
    """Si `databricks-connect` no está en el Python actual, relanza usando `.venv`."""
    try:
        import databricks.connect  # noqa: F401  # type: ignore[import-not-found]
        return True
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

    return False


def _verificar_credenciales(perfil: str | None) -> bool:
    """Comprueba si hay credenciales de Databricks en `.env`, entorno o `~/.databrickscfg`."""
    from src.text_to_sql.cliente_llm import cargar_env_local

    cargar_env_local(RUTA_ENV)
    host = (os.getenv("DATABRICKS_HOST") or "").strip()
    token = (os.getenv("DATABRICKS_TOKEN") or "").strip()
    tiene_cfg = (Path.home() / ".databrickscfg").is_file()

    if (host and token) or perfil or tiene_cfg:
        return True

    print("=" * 72)
    print("  Faltan credenciales de Databricks para exportar Gold desde local")
    print("=" * 72)
    print("  Agregá estas variables en tu archivo `.env` (excluido de Git):")
    print("    DATABRICKS_HOST=https://tu-workspace.cloud.databricks.com")
    print("    DATABRICKS_TOKEN=dapi...tu_token...")
    print("    DATABRICKS_CATALOGO=workspace")
    print("")
    print("  Alternativa sin Databricks: descargá `gold_local.sqlite` ya exportado")
    print(f"  desde Drive y guardalo en `data/gold/gold_local.sqlite`:")
    print(f"    {URL_DRIVE_SQLITE}")
    print("=" * 72)
    return False


def main() -> None:
    if sys.version_info < (3, 10):
        print("Se requiere Python 3.10 o superior.")
        sys.exit(1)

    parser = argparse.ArgumentParser(
        description="Exporta `<catalogo>.gold.*` desde Databricks Serverless a `data/gold/gold_local.sqlite`."
    )
    parser.add_argument(
        "--catalogo",
        default=None,
        help="Catálogo de Unity Catalog en Databricks (defecto: DATABRICKS_CATALOGO o 'workspace').",
    )
    parser.add_argument(
        "--salida",
        default=None,
        help="Ruta destino del snapshot SQLite (defecto: data/gold/gold_local.sqlite).",
    )
    parser.add_argument(
        "--profile",
        default=None,
        help="Perfil opcional de `~/.databrickscfg` si no usás DATABRICKS_HOST/TOKEN en `.env`.",
    )
    parser.add_argument(
        "--iniciar",
        action="store_true",
        help="Levantar automáticamente `iniciar_chatbot.py` apenas termine la exportación.",
    )
    args = parser.parse_args()

    if not _asegurar_venv_para_databricks():
        print("=" * 72)
        print("  No se encontró `databricks-connect` ni el entorno virtual `.venv`")
        print("=" * 72)
        print("  Para instalar `.venv` con Python 3.12 + databricks-connect (una sola vez):")
        print("    python -m pip install --user uv")
        print("    python -m uv sync --frozen")
        print("    python exportar_gold_local.py")
        print("")
        print("  Alternativa sin instalar nada ni usar Databricks:")
        print("    Descargá `gold_local.sqlite` desde Google Drive y copialo en")
        print("    `data/gold/gold_local.sqlite`:")
        print(f"    {URL_DRIVE_SQLITE}")
        print("=" * 72)
        sys.exit(1)

    if str(RAIZ_REPO) not in sys.path:
        sys.path.insert(0, str(RAIZ_REPO))

    if not _verificar_credenciales(args.profile):
        sys.exit(1)

    from src.agents.datos_local import (
        RUTA_SQLITE_DEFECTO,
        crear_sesion_databricks,
        exportar_gold_a_sqlite,
    )

    catalogo = (args.catalogo or os.getenv("DATABRICKS_CATALOGO") or "workspace").strip()
    destino = Path(args.salida) if args.salida else RUTA_SQLITE_DEFECTO

    print("=" * 72)
    print(f"  Exportando capa Gold desde Databricks ({catalogo}.gold)")
    print(f"  Destino local: {destino}")
    print("=" * 72)

    t0 = time.perf_counter()
    print("Conectando a Databricks Serverless...", flush=True)
    spark = crear_sesion_databricks(perfil=args.profile)
    ruta_final = exportar_gold_a_sqlite(spark, catalogo=catalogo, ruta_salida=destino)
    seg = time.perf_counter() - t0

    print("=" * 72)
    print(f"  Listo en {seg:.1f}s -> {ruta_final}")
    print("  Ahora podés levantar el chatbot a velocidad local con:")
    print("    python iniciar_chatbot.py")
    print("=" * 72)

    if args.iniciar:
        print("\nIniciando chatbot con el snapshot local...\n", flush=True)
        res = subprocess.run([sys.executable, str(RAIZ_REPO / "iniciar_chatbot.py")])
        sys.exit(res.returncode)


if __name__ == "__main__":
    main()
