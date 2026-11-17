"""Carga y enriquecimiento dinámico del contrato de datos Gold para Text-to-SQL."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

RUTA_CONTRATO_DEFECTO = (
    Path(__file__).resolve().parents[2] / "docs" / "gold" / "contrato_text_to_sql.json"
)


def _identificador(nombre: str) -> str:
    return "`" + nombre.replace("`", "``") + "`"


def _validar_catalogo_nombre(catalogo: str) -> str:
    catalogo = catalogo.strip()
    if not catalogo or any(c in catalogo for c in ("/", "\\", ";", "\n", "\r")):
        raise ValueError("Indicá un nombre de catálogo válido.")
    if catalogo.lower() in {"system", "samples", "hive_metastore"}:
        raise ValueError("Elegí un catálogo de trabajo de Unity Catalog.")
    return catalogo


def cargar_contrato(ruta: str | Path | None = None) -> dict[str, Any]:
    """Lee el contrato JSON versionado del esquema Gold."""
    ruta_objetivo = Path(ruta) if ruta is not None else RUTA_CONTRATO_DEFECTO
    if not ruta_objetivo.is_file():
        raise FileNotFoundError(f"No se encuentra el contrato de datos: {ruta_objetivo}")
    with ruta_objetivo.open("r", encoding="utf-8") as archivo:
        contrato = json.load(archivo)
    if not isinstance(contrato, dict) or "tablas" not in contrato:
        raise ValueError("El archivo de contrato no tiene la estructura esperada.")
    return contrato


def tablas_permitidas(contrato: dict[str, Any] | None = None) -> set[str]:
    """Devuelve el conjunto exacto de tablas Gold habilitadas en el contrato."""
    datos = contrato if contrato is not None else cargar_contrato()
    return set(datos["tablas"].keys())


def obtener_valores_ejemplo_databricks(
    spark: Any,
    catalogo: str,
    contrato: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Consulta en solo lectura valores reales de ejemplo y rangos en <catalogo>.gold.

    Devuelve un diccionario serializable con:
    - valores_distintos: mapa 'tabla.columna' -> lista ordenada de valores reales.
    - rango_fechas: {'min': 'YYYY-MM-DD', 'max': 'YYYY-MM-DD'} de dim_fecha.
    - conteos: cantidad de filas por tabla Gold.
    """
    datos = contrato if contrato is not None else cargar_contrato()
    catalogo_limpio = _validar_catalogo_nombre(catalogo)
    catalogo_sql = _identificador(catalogo_limpio)
    esquema_sql = _identificador(datos.get("esquema", "gold"))
    permitidas = tablas_permitidas(datos)

    muestreo = datos.get("muestreo_dinamico", {})
    limite = int(muestreo.get("max_valores_por_columna", 20))
    valores_distintos: dict[str, list[str]] = {}

    for item in muestreo.get("columnas", []):
        tabla = item["tabla"]
        columna = item["columna"]
        if tabla not in permitidas:
            raise ValueError(f"Tabla de muestreo fuera del contrato: {tabla}")
        columnas_validas = {c["nombre"] for c in datos["tablas"][tabla]["columnas"]}
        if columna not in columnas_validas:
            raise ValueError(f"Columna de muestreo fuera del contrato: {tabla}.{columna}")

        tabla_fq = f"{catalogo_sql}.{esquema_sql}.{_identificador(tabla)}"
        col_sql = _identificador(columna)
        filtro_extra = item.get("filtro")
        condicion = f"{col_sql} IS NOT NULL AND TRIM(CAST({col_sql} AS STRING)) <> ''"
        if filtro_extra:
            condicion = f"({filtro_extra}) AND ({condicion})"

        consulta = (
            f"SELECT DISTINCT CAST({col_sql} AS STRING) AS valor "
            f"FROM {tabla_fq} "
            f"WHERE {condicion} "
            f"ORDER BY valor "
            f"LIMIT {limite}"
        )
        filas = spark.sql(consulta).collect()
        valores_distintos[f"{tabla}.{columna}"] = [str(f["valor"]) for f in filas]

    rango_fechas: dict[str, str | None] = {"min": None, "max": None}
    if "dim_fecha" in permitidas:
        fila_rango = spark.sql(
            f"SELECT CAST(MIN(fecha) AS STRING) AS min_f, CAST(MAX(fecha) AS STRING) AS max_f "
            f"FROM {catalogo_sql}.{esquema_sql}.{_identificador('dim_fecha')}"
        ).first()
        if fila_rango is not None:
            rango_fechas = {"min": fila_rango["min_f"], "max": fila_rango["max_f"]}

    conteos: dict[str, int] = {}
    for tabla in permitidas:
        tabla_fq = f"{catalogo_sql}.{esquema_sql}.{_identificador(tabla)}"
        fila_conteo = spark.sql(f"SELECT COUNT(*) AS n FROM {tabla_fq}").first()
        conteos[tabla] = int(fila_conteo["n"]) if fila_conteo is not None else 0

    return {
        "catalogo": catalogo_limpio,
        "valores_distintos": valores_distintos,
        "rango_fechas": rango_fechas,
        "conteos": conteos,
    }


def renderizar_contexto_prompt(
    catalogo: str,
    contrato: dict[str, Any] | None = None,
    valores_ejemplo: dict[str, Any] | None = None,
) -> str:
    """Construye el texto de contexto estructurado para inyectar al LLM."""
    datos = contrato if contrato is not None else cargar_contrato()
    catalogo_limpio = _validar_catalogo_nombre(catalogo)
    esquema = datos.get("esquema", "gold")
    ejemplos = (valores_ejemplo or {}).get("valores_distintos", {})
    conteos = (valores_ejemplo or {}).get("conteos", {})
    rango_fechas = (valores_ejemplo or {}).get("rango_fechas", {})

    lineas: list[str] = [
        f"# Esquema disponible: {catalogo_limpio}.{esquema} ({datos.get('dialecto', 'Spark SQL')})",
        datos.get("descripcion", "").strip(),
        "",
    ]

    if rango_fechas.get("min") and rango_fechas.get("max"):
        lineas.append(
            f"Rango calendario en dim_fecha: {rango_fechas['min']} a {rango_fechas['max']}."
        )
        lineas.append("")

    lineas.append("## Tablas y columnas")
    for nombre_tabla, info in datos["tablas"].items():
        sufijo_filas = f" (~{conteos[nombre_tabla]:,} filas)" if nombre_tabla in conteos else ""
        lineas.append(
            f"\n### {catalogo_limpio}.{esquema}.{nombre_tabla} [{info['tipo']}]{sufijo_filas}"
        )
        lineas.append(f"- Grano: {info['grano']}")
        lineas.append(f"- Descripción: {info['descripcion'].strip()}")
        lineas.append("- Columnas:")
        for col in info["columnas"]:
            etiquetas: list[str] = [col["tipo"]]
            if col.get("pk"):
                etiquetas.append("PK")
            if col.get("fk"):
                etiquetas.append(f"FK->{col['fk']}")
            if col.get("nullable") is False:
                etiquetas.append("NOT NULL")
            clave_muestra = f"{nombre_tabla}.{col['nombre']}"
            muestra_txt = ""
            if clave_muestra in ejemplos and ejemplos[clave_muestra]:
                valores_fmt = ", ".join(repr(v) for v in ejemplos[clave_muestra])
                muestra_txt = f" | Valores reales: [{valores_fmt}]"
            lineas.append(
                f"  - {col['nombre']} ({', '.join(etiquetas)}): {col['descripcion']}{muestra_txt}"
            )

    lineas.append("\n## Glosario de negocio")
    for termino, definicion in datos.get("glosario", {}).items():
        lineas.append(f"- {termino}: {definicion}")

    lineas.append("\n## Reglas SQL obligatorias")
    for regla in datos.get("reglas_sql", []):
        lineas.append(f"- {regla.format(catalogo=catalogo_limpio)}")

    return "\n".join(lineas)
