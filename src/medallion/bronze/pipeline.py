"""Coordinación de las tres fuentes y comprobación opcional de recarga."""

from .reclamos import COLUMNAS_RECLAMOS, ingerir_reclamos
from .inmobiliarias import ESQUEMA_INMOBILIARIAS, ingerir_inmobiliarias
from .consultas import FORMATOS, ingerir_consultas
from .protocolo import COLUMNAS_PROTOCOLO, ingerir_protocolo
from .integridad import verificar_versiones


def ejecutar_bronze(spark, catalogo, fuente="todas", verificar_idempotencia=False):
    funciones = {
        "reclamos": ingerir_reclamos,
        "inmobiliarias": ingerir_inmobiliarias,
        "consultas": ingerir_consultas,
        "protocolo_retencion": ingerir_protocolo,
    }
    if fuente not in {"todas", *funciones}:
        raise ValueError(
            "fuente debe ser todas, reclamos, inmobiliarias, consultas o protocolo_retencion."
        )
    seleccion = list(funciones) if fuente == "todas" else [fuente]
    catalogo = catalogo.strip()
    if not catalogo or any(c in catalogo for c in ("/", "\\")):
        raise ValueError("Indicá un catálogo válido.")
    if catalogo.lower() in {"system", "samples", "hive_metastore"}:
        raise ValueError("Elegí un catálogo de trabajo de Unity Catalog.")
    if catalogo not in {fila[0] for fila in spark.sql("SHOW CATALOGS").collect()}:
        raise ValueError("El catálogo no está disponible.")

    raiz_fuentes = f"/Volumes/{catalogo}/bronze/fuentes"
    print(f"Fuentes originales: {raiz_fuentes}")
    columnas = {
        "reclamos": list(COLUMNAS_RECLAMOS),
        "inmobiliarias": [nombre for nombre, _ in ESQUEMA_INMOBILIARIAS],
        "protocolo_retencion": list(COLUMNAS_PROTOCOLO),
        **{formato["tabla"]: list(formato["columnas"]) for formato in FORMATOS.values()},
    }
    resultado = []
    for nombre in seleccion:
        print(f"Iniciando fuente: {nombre}")
        ejecutar = funciones[nombre]
        primera = ejecutar(spark, catalogo, raiz_fuentes=raiz_fuentes)
        tablas = primera["tablas"] if nombre == "consultas" else [primera]
        if verificar_idempotencia:
            print(f"Recargando {nombre} para comparar versiones de negocio...")
            segunda = ejecutar(spark, catalogo, raiz_fuentes=raiz_fuentes)
            tablas_nuevas = segunda["tablas"] if nombre == "consultas" else [segunda]
            for anterior, posterior in zip(tablas, tablas_nuevas, strict=True):
                tabla_corta = anterior["tabla"].rsplit(".", 1)[1]
                clave = tabla_corta if nombre == "consultas" else nombre
                catalogo_sql = "`" + catalogo.replace("`", "``") + "`"
                verificar_versiones(
                    spark, f"{catalogo_sql}.bronze.{tabla_corta}",
                    anterior["version_delta"], posterior["version_delta"], columnas[clave],
                )
            tablas = tablas_nuevas
        for tabla in tablas:
            resultado.append({
                "fuente": nombre, "tabla": tabla["tabla"],
                "filas_entrada": tabla["filas_entrada"], "filas_salida": tabla["filas_salida"],
                "version_delta": tabla["version_delta"],
                "idempotencia": "OK" if verificar_idempotencia else "no solicitada",
                "estado": tabla["estado"],
            })
    return resultado
