# Laboratorio Integrador · Ciencia de Datos

## 👥 El equipo

| Rol | Integrantes |
| --- | --- |
| **Equipo** | Small-Table |
| **Integrantes** | Gomez, Marcelo Edgardo · Martinez, Agostina Denise · Nuñez, Ian Lautaro · Tourn, Miguel Agustin |

## 🎯 El desafío

Trabajamos sobre la situación [**Reclamos urgentes de inmobiliarias**](https://github.com/CienciadeDatos2026/LabIntegrador/blob/main/situaciones/07-reclamos-urgentes-de-inmobiliarias.md), del área de **Cuentas y retención**. El proyecto busca ayudar a detectar y priorizar los reclamos que necesitan atención, para que el equipo pueda responder a tiempo y cuidar la relación con las inmobiliarias.

## 🗂️ Fuente de datos

La fuente es el **paquete de datos de Properati** provisto para el Laboratorio Integrador. Cada integrante debe descargarlo y ubicarlo localmente en `data/raw/ProperatiData/`.

> Los datos internos incluidos en el paquete son ficticios. La carpeta `data/` está excluida de Git.

## 🧭 Estructura del repositorio

```text
.
├── data/                                  # Datos locales, excluidos de Git
│   ├── raw/ProperatiData/                 # Paquete original de fuentes
│   ├── bronze/                            # Datos ingeridos · Entrega 1
│   ├── silver/                            # Datos limpios e integrados · Entrega 1
│   └── gold/                              # Datos listos para análisis · Entrega 1
├── notebooks/                             # Exploración y análisis por entrega
│   ├── E0-exploracion/
│   ├── E1-ingenieria-datos/               # 00 preparación, 01 Bronze, 02 Silver, 03 Gold, 04 pipeline completo
│   ├── E2-features-modelos/
│   ├── E3-nlp/
│   ├── E4-text-to-sql-rag/
│   └── E5-agentes/
├── src/                                    # Código reutilizable del proyecto
│   ├── medallion/                        # Ingeniería de datos · Entrega 1
│   │   ├── pipeline.py                  # Orquesta Bronze → Silver → Gold
│   │   ├── bronze/                      # Lectura y carga de fuentes originales
│   │   │   ├── reclamos.py, inmobiliarias.py, consultas.py
│   │   │   ├── integridad.py            # Comparación opcional de recargas
│   │   │   └── pipeline.py              # Coordina Bronze
│   │   ├── silver/                      # Limpieza, integración y cuarentena
│   │   │   ├── reclamos.py, inmobiliarias.py, consultas.py
│   │   │   ├── calidad.py               # Reglas y métricas compartidas
│   │   │   └── pipeline.py              # Coordina Silver
│   │   └── gold/pipeline.py             # Dimensiones y hechos
│   ├── features/
│   ├── models/
│   ├── nlp/
│   ├── rag/
│   └── agents/
├── .gitignore                              # Excluye datos locales y archivos temporales
├── docs/                                   # Documentación de capas
│   ├── bronze/
│   ├── silver/                              # Esquemas, reglas y cuarentenas
│   ├── gold/                                # Modelo dimensional y linaje
│   └── arquitectura_medallion.md            # Flujo, decisiones y escalabilidad/costos
├── ficha.md                                # Ficha del equipo · Entrega 0
└── README.md                               # Presentación del proyecto
```

## 🚀 Para empezar

1. Cloná el repositorio y abrilo en VS Code.
2. Descargá el paquete de datos de Properati y colocá sus fuentes en `data/raw/ProperatiData/`. Esa carpeta no se sube a Git.
3. Configurá la extensión de Databricks con el workspace del equipo y esperá que termine la sincronización.
4. Para ejecutar toda la Entrega 1 de una vez, usá `notebooks/E1-ingenieria-datos/04_pipeline_completo.py`. También podés ejecutar `01_bronze.py`, `02_silver.py` o `03_gold.py` por separado al trabajar sobre una capa. La guía de E1 explica parámetros y resultados.

Los requisitos, parámetros y pasos de ejecución se detallan en la [guía de E1](notebooks/E1-ingenieria-datos/README.md). La [arquitectura Medallion](docs/arquitectura_medallion.md) describe el flujo y sus límites; la [guía Silver](docs/silver/README.md), el [modelo Gold](docs/gold/modelo_gold.md) y el [linaje Gold](docs/gold/linaje_gold.md) detallan contratos, relaciones y procedencia.
