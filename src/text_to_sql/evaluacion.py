"""Comparación de resultados del conjunto de prueba de Text-to-SQL."""

from collections import Counter
from decimal import Decimal
from typing import Any


def _valores_fila(fila: dict[str, Any], columnas: list[str]) -> tuple[Any, ...]:
    valores = []
    for columna in columnas:
        valor = fila[columna]
        if isinstance(valor, bool):
            valor = ("booleano", valor)
        elif isinstance(valor, float):
            valor = Decimal(str(valor))
        valores.append(valor)
    return tuple(valores)


def coinciden_resultados(
    columnas_ref: list[str],
    filas_ref: list[dict[str, Any]],
    columnas_generadas: list[str],
    filas_generadas: list[dict[str, Any]],
) -> bool:
    """Compara las filas y sus multiplicidades, sin depender de su orden."""
    nombres_ref = [columna.casefold() for columna in columnas_ref]
    generadas_por_nombre = {columna.casefold(): columna for columna in columnas_generadas}
    if not (
        len(columnas_ref) == len(set(nombres_ref))
        == len(columnas_generadas) == len(generadas_por_nombre)
    ):
        return False

    # Las columnas con los mismos nombres se alinean por nombre. Las proyecciones
    # con alias alternativos se comparan por posición.
    if set(nombres_ref) == generadas_por_nombre.keys():
        columnas_generadas = [generadas_por_nombre[nombre] for nombre in nombres_ref]

    esperadas = Counter(_valores_fila(fila, columnas_ref) for fila in filas_ref)
    try:
        obtenidas = Counter(_valores_fila(fila, columnas_generadas) for fila in filas_generadas)
    except TypeError:
        # El benchmark espera valores escalares, no estructuras como arrays o mapas.
        return False
    return esperadas == obtenidas
