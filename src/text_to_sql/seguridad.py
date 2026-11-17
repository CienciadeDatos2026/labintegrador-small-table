"""Validación de seguridad en capas para consultas generadas por Text-to-SQL.

Capas aplicadas antes de ejecutar cualquier consulta en Databricks:
1. Limpieza de formato y restricción a una única sentencia SQL.
2. Solo lectura estricta (únicamente SELECT o WITH ... SELECT; bloqueo de DDL/DML).
3. Lista blanca de tablas: solo se permiten las tablas declaradas en <catalogo>.gold.*.
4. Límite obligatorio de filas (por defecto LIMIT 100; acota cualquier LIMIT mayor).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any

from .contrato import tablas_permitidas

LIMIT_MAXIMO_DEFECTO = 100

PALABRAS_PROHIBIDAS = (
    "DROP",
    "DELETE",
    "UPDATE",
    "INSERT",
    "MERGE",
    "ALTER",
    "CREATE",
    "TRUNCATE",
    "GRANT",
    "REVOKE",
    "DENY",
    "USE",
    "COPY",
    "CALL",
    "EXEC",
    "EXECUTE",
    "OPTIMIZE",
    "VACUUM",
    "MSCK",
    "REFRESH",
    "LOAD",
    "SHOW",
    "DESCRIBE",
    "EXPLAIN",
    "CACHE",
    "UNCACHE",
    "RESET",
)

_RE_BLOQUE_CODE = re.compile(r"```(?:sql)?\s*(.*?)```", re.IGNORECASE | re.DOTALL)
_RE_COMENTARIO_BLOQUE = re.compile(r"/\*.*?\*/", re.DOTALL)
_RE_COMENTARIO_LINEA = re.compile(r"--[^\n]*")
_RE_LITERAL_SIMPLE = re.compile(r"'(?:''|[^'])*'")
_RE_EXTRACT = re.compile(r"\bEXTRACT\s*\([^)]*\)", re.IGNORECASE)
_RE_SUBSTRING_FROM = re.compile(
    r"\b(?:SUBSTRING|TRIM)\s*\([^)]*\)", re.IGNORECASE
)
_RE_PROHIBIDAS = re.compile(
    r"\b(?:" + "|".join(PALABRAS_PROHIBIDAS) + r")\b", re.IGNORECASE
)
_RE_REPLACE_TABLE = re.compile(r"\bREPLACE\s+TABLE\b", re.IGNORECASE)
_RE_SET_COMANDO = re.compile(r"^\s*SET\b", re.IGNORECASE)
_RE_CTE_PRIMERO = re.compile(
    r"\bWITH\s+(?:RECURSIVE\s+)?(`[^`]+`|[a-zA-Z_][a-zA-Z0-9_]*)\s+AS\s*\(",
    re.IGNORECASE,
)
_RE_CTE_SIGUIENTE = re.compile(
    r"\)\s*,\s*(`[^`]+`|[a-zA-Z_][a-zA-Z0-9_]*)\s+AS\s*\(",
    re.IGNORECASE,
)
_RE_TABLA_REF = re.compile(
    r"\b(?:FROM|JOIN)\s+(?!\()((?:`[^`]+`|[a-zA-Z_][a-zA-Z0-9_-]*)"
    r"(?:\s*\.\s*(?:`[^`]+`|[a-zA-Z_][a-zA-Z0-9_-]*)){0,2})",
    re.IGNORECASE,
)
_RE_LIMIT_FINAL = re.compile(
    r"\bLIMIT\s+(ALL|\d+)(?:\s+OFFSET\s+\d+)?\s*$", re.IGNORECASE
)


@dataclass
class ResultadoValidacion:
    """Resultado estructurado de la validación de seguridad de una consulta SQL."""

    valido: bool
    sql_seguro: str | None = None
    errores: list[str] = field(default_factory=list)
    tablas_detectadas: list[str] = field(default_factory=list)
    limit_aplicado: int | None = None
    limit_modificado: bool = False


def limpiar_sql_crudo(texto: str) -> str:
    """Extrae el SQL de posibles bloques markdown y limpia espacios/punto y coma final."""
    if not isinstance(texto, str):
        return ""
    limpio = texto.strip()
    coincidencia = _RE_BLOQUE_CODE.search(limpio)
    if coincidencia:
        limpio = coincidencia.group(1).strip()
    if limpio.endswith(";"):
        limpio = limpio[:-1].rstrip()
    return limpio


def _sanitizar_para_analisis(sql: str) -> str:
    """Elimina comentarios y reemplaza literales de texto para evitar falsos positivos."""
    sin_literales = _RE_LITERAL_SIMPLE.sub("''", sql)
    sin_bloques = _RE_COMENTARIO_BLOQUE.sub(" ", sin_literales)
    sin_lineas = _RE_COMENTARIO_LINEA.sub(" ", sin_bloques)
    return sin_lineas


def _extraer_ctes(sql_analizable: str) -> set[str]:
    nombres: set[str] = set()
    for regex in (_RE_CTE_PRIMERO, _RE_CTE_SIGUIENTE):
        for match in regex.finditer(sql_analizable):
            nombres.add(match.group(1).strip("`").lower())
    return nombres


def _partes_identificador(referencia: str) -> list[str]:
    return [parte.strip().strip("`") for parte in referencia.split(".")]


def _aplicar_limite(sql: str, limite_maximo: int) -> tuple[str, int, bool, str | None]:
    """Garantiza un LIMIT final <= limite_maximo en la consulta externa."""
    coincidencia = _RE_LIMIT_FINAL.search(sql)
    if not coincidencia:
        return f"{sql}\nLIMIT {limite_maximo}", limite_maximo, True, None

    valor_str = coincidencia.group(1).upper()
    if valor_str == "ALL":
        return "", limite_maximo, False, "No se permite LIMIT ALL; usá un límite numérico."

    valor = int(valor_str)
    if valor <= 0:
        return "", limite_maximo, False, "LIMIT debe ser un entero positivo."

    if valor > limite_maximo:
        inicio, fin = coincidencia.span(1)
        sql_acotado = sql[:inicio] + str(limite_maximo) + sql[fin:]
        return sql_acotado, limite_maximo, True, None

    return sql, valor, False, None


def validar_sql(
    sql_crudo: str,
    catalogo: str,
    *,
    esquema: str = "gold",
    tablas_gold: set[str] | None = None,
    limite_maximo: int = LIMIT_MAXIMO_DEFECTO,
) -> ResultadoValidacion:
    """Valida una consulta SQL antes de ejecutarla en Databricks.

    Rechaza cualquier sentencia que no sea de solo lectura, que contenga múltiples
    instrucciones o que referencie tablas fuera de <catalogo>.gold.<tablas_contrato>.
    """
    catalogo_limpio = catalogo.strip().strip("`")
    if not catalogo_limpio:
        raise ValueError("Indicá un catálogo válido para validar el SQL.")
    if limite_maximo <= 0:
        raise ValueError("limite_maximo debe ser mayor a 0.")

    permitidas = {t.lower() for t in (tablas_gold if tablas_gold is not None else tablas_permitidas())}
    esquema_objetivo = esquema.strip().strip("`").lower()
    catalogo_objetivo = catalogo_limpio.lower()

    sql = limpiar_sql_crudo(sql_crudo)
    if not sql:
        return ResultadoValidacion(valido=False, errores=["La consulta SQL está vacía."])

    errores: list[str] = []
    analizable = _sanitizar_para_analisis(sql)

    # Capa 1: Sentencia única (sin ';' internos)
    if ";" in analizable:
        errores.append("Solo se permite una única sentencia SQL (se detectó ';').")

    # Capa 2: Solo lectura estricta
    if not re.match(r"^\s*(?:SELECT|WITH)\b", analizable, re.IGNORECASE):
        errores.append("La consulta debe comenzar con SELECT o WITH.")
    if not re.search(r"\bSELECT\b", analizable, re.IGNORECASE):
        errores.append("La consulta debe contener una cláusula SELECT.")

    prohibidas_encontradas = sorted(
        {m.group(0).upper() for m in _RE_PROHIBIDAS.finditer(analizable)}
    )
    if _RE_REPLACE_TABLE.search(analizable):
        prohibidas_encontradas.append("REPLACE TABLE")
    if _RE_SET_COMANDO.search(analizable):
        prohibidas_encontradas.append("SET")
    if prohibidas_encontradas:
        errores.append(
            "Se detectaron palabras reservadas no permitidas en modo solo lectura: "
            + ", ".join(prohibidas_encontradas)
            + "."
        )

    # Capa 3: Lista blanca de tablas (<catalogo>.gold.*)
    ctes = _extraer_ctes(analizable)
    analizable_tablas = _RE_EXTRACT.sub("EXTRACT()", analizable)
    analizable_tablas = _RE_SUBSTRING_FROM.sub("FUNC()", analizable_tablas)

    tablas_detectadas: list[str] = []
    for match in _RE_TABLA_REF.finditer(analizable_tablas):
        ref_cruda = match.group(1)
        partes = _partes_identificador(ref_cruda)

        if len(partes) == 1:
            if partes[0].lower() in ctes:
                continue
            errores.append(
                f"Tabla sin calificar no permitida: '{ref_cruda}'. "
                f"Usá el nombre completo {catalogo_limpio}.{esquema_objetivo}.<tabla>."
            )
            continue

        if len(partes) == 2:
            errores.append(
                f"Falta especificar el catálogo en '{ref_cruda}'. "
                f"Usá {catalogo_limpio}.{esquema_objetivo}.<tabla>."
            )
            continue

        cat_ref, sch_ref, tbl_ref = (p.lower() for p in partes)
        tabla_norm = f"{cat_ref}.{sch_ref}.{tbl_ref}"
        tablas_detectadas.append(tabla_norm)

        if cat_ref != catalogo_objetivo or sch_ref != esquema_objetivo:
            errores.append(
                f"Acceso denegado a '{ref_cruda}': solo se permiten tablas en "
                f"'{catalogo_limpio}.{esquema_objetivo}'."
            )
        elif tbl_ref not in permitidas:
            errores.append(
                f"Tabla '{tbl_ref}' no está habilitada en el contrato Gold. "
                f"Permitidas: {', '.join(sorted(permitidas))}."
            )

    if not tablas_detectadas and not errores:
        errores.append(
            f"La consulta debe referenciar al menos una tabla de {catalogo_limpio}.{esquema_objetivo}."
        )

    if errores:
        return ResultadoValidacion(
            valido=False,
            errores=errores,
            tablas_detectadas=sorted(set(tablas_detectadas)),
        )

    # Capa 4: Aplicación o acotamiento de LIMIT
    sql_final, limit_aplicado, limit_modificado, error_limit = _aplicar_limite(
        sql, limite_maximo
    )
    if error_limit:
        return ResultadoValidacion(
            valido=False,
            errores=[error_limit],
            tablas_detectadas=sorted(set(tablas_detectadas)),
        )

    return ResultadoValidacion(
        valido=True,
        sql_seguro=sql_final,
        errores=[],
        tablas_detectadas=sorted(set(tablas_detectadas)),
        limit_aplicado=limit_aplicado,
        limit_modificado=limit_modificado,
    )
