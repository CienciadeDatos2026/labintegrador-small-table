"""Orquesta de punta a punta las capas Bronze, Silver y Gold."""

from .bronze.pipeline import ejecutar_bronze
from .silver.pipeline import ejecutar_silver
from .gold.pipeline import ejecutar_gold


def ejecutar_pipeline_completo(
    spark,
    catalogo,
    verificar_recarga_bronze=False,
):
    """Ejecuta las tres capas en orden y propaga cualquier error para detenerse.

    Bronze se ejecuta primero sobre las fuentes del volumen. Solo si termina
    correctamente se inicia Silver; Gold comienza únicamente si Silver termina.
    Las funciones individuales de cada capa siguen disponibles para ejecuciones
    parciales.
    """
    catalogo = catalogo.strip()
    if not catalogo:
        raise ValueError("Indicá un catálogo de trabajo.")

    print(f"Pipeline Medallion completo · catálogo: {catalogo}")

    print("\n[1/3] Bronze · ingesta de todas las fuentes")
    resumen_bronze = ejecutar_bronze(
        spark,
        catalogo,
        fuente="todas",
        verificar_idempotencia=verificar_recarga_bronze,
    )

    print("\n[2/3] Silver · limpieza y validación de todas las fuentes")
    resumen_silver = ejecutar_silver(spark, catalogo, fuente="todas")

    print("\n[3/3] Gold · dimensiones y hechos")
    resumen_gold = ejecutar_gold(spark, catalogo)

    print("\nPipeline Medallion completo finalizado correctamente.")
    return {
        "bronze": resumen_bronze,
        "silver": resumen_silver,
        "gold": resumen_gold,
    }
