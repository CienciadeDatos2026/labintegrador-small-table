"""Coordinación del pipeline de la capa Silver y generación del reporte de calidad."""

from .reclamos import procesar_reclamos
from .inmobiliarias import procesar_inmobiliarias


def ejecutar_silver(spark, catalogo, fuente="todas"):
    """Ejecuta el pipeline de transformación y limpieza para Silver."""
    funciones = {
        "reclamos": procesar_reclamos,
        "inmobiliarias": procesar_inmobiliarias,
        # 'consultas' se integrará tras la definición con el equipo
    }

    fuentes_validas = {"todas", "reclamos", "inmobiliarias"}
    if fuente not in fuentes_validas:
        raise ValueError(f"fuente debe ser una de {fuentes_validas}. 'consultas' está pendiente.")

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
