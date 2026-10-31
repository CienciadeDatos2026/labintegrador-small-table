"""Coordinación del pipeline de la capa Silver y generación del reporte de calidad."""

from .reclamos import procesar_reclamos


def ejecutar_silver(spark, catalogo, fuente="todas"):
    """Ejecuta el pipeline de transformación y limpieza para Silver."""
    funciones = {
        "reclamos": procesar_reclamos,
        # 'inmobiliarias' y 'consultas' se integrarán en el siguiente commit
    }
    
    fuentes_validas = {"todas", "reclamos", "inmobiliarias", "consultas"}
    if fuente not in fuentes_validas:
        raise ValueError(f"fuente debe ser una de {fuentes_validas}.")
    
    seleccion = [f for f in ["reclamos"] if fuente in {"todas", f}]
    
    print(f"Iniciando capa Silver en catálogo: {catalogo}")
    resumen = []
    for nombre in seleccion:
        print(f"Procesando entidad: {nombre}...")
        reporte_entidad = funciones[nombre](spark, catalogo)
        resumen.append(reporte_entidad)
        print(f"Finalizado {nombre}: {reporte_entidad['porcentaje_aceptacion']} aceptado.")
        
    return resumen

