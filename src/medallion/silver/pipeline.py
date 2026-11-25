"""Coordinación del pipeline de la capa Silver y generación del reporte de calidad."""

from .reclamos import procesar_reclamos
from .inmobiliarias import procesar_inmobiliarias
from .consultas import procesar_consultas
from .protocolo import procesar_protocolo


def ejecutar_silver(spark, catalogo, fuente="todas"):
    """Ejecuta el pipeline de transformación, limpieza y cuarentena para Silver."""
    funciones = {
        "reclamos": procesar_reclamos,
        "inmobiliarias": procesar_inmobiliarias,
        "consultas": procesar_consultas,
        "protocolo_retencion": procesar_protocolo,
    }

    fuentes_validas = {"todas", *funciones}
    if fuente not in fuentes_validas:
        raise ValueError(f"fuente debe ser una de {fuentes_validas}.")

    seleccion = list(funciones) if fuente == "todas" else [fuente]

    print(f"Iniciando capa Silver en catálogo: {catalogo}")
    resumen = []
    for nombre in seleccion:
        print(f"Procesando entidad: {nombre}...")
        reporte_entidad = funciones[nombre](spark, catalogo)
        resumen.append(reporte_entidad)
        print(
            f"Finalizado {nombre}: {reporte_entidad['porcentaje_aceptacion']} aceptado "
            f"({reporte_entidad['filas_validas_silver']} válidas, "
            f"{reporte_entidad['filas_cuarentena']} en cuarentena)."
        )

    return resumen
