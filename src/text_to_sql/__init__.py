"""Asistente Text-to-SQL sobre el esquema Gold de Properati (Entrega 4)."""

from .contrato import (
    RUTA_CONTRATO_DEFECTO,
    cargar_contrato,
    obtener_valores_ejemplo_databricks,
    renderizar_contexto_prompt,
    tablas_permitidas,
)

__all__ = [
    "RUTA_CONTRATO_DEFECTO",
    "cargar_contrato",
    "obtener_valores_ejemplo_databricks",
    "renderizar_contexto_prompt",
    "tablas_permitidas",
]
