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
│   ├── E1-ingenieria-datos/               # 00 preparación, 01 Bronze, 02 Silver, 03 Gold
│   ├── E2-features-modelos/
│   ├── E3-nlp/
│   ├── E4-text-to-sql-rag/
│   └── E5-agentes/
├── src/                                    # Código reutilizable del proyecto
│   ├── medallion/                        # Ingeniería de datos · Entrega 1
│   │   ├── bronze/                      # Lectura y carga de fuentes originales
│   │   │   ├── reclamos.py              # Ingesta de reclamos.csv
│   │   │   ├── inmobiliarias.py         # Ingesta de inmobiliarias desde SQLite
│   │   │   ├── consultas.py             # Ingesta de consultas por período
│   │   │   ├── integridad.py            # Conteos y comparación de recargas
│   │   │   └── pipeline.py              # Coordina las cargas de Bronze
│   │   ├── silver/                      # Limpieza, integración y cuarentena
│   │   │   ├── reclamos.py              # Tipado y validación de reclamos
│   │   │   ├── inmobiliarias.py         # Validación e historial SCD tipo 2
│   │   │   ├── consultas.py             # Armonización y control de consultas
│   │   │   ├── calidad.py               # Reglas y métricas compartidas
│   │   │   └── pipeline.py              # Coordina Silver
│   │   └── gold/                        # Modelo dimensional para análisis
│   │       └── pipeline.py              # Dimensiones conformadas y hechos
│   ├── features/
│   ├── models/
│   ├── nlp/
│   ├── rag/
│   └── agents/
├── .gitignore                              # Excluye datos locales y archivos temporales
├── docs/                                   # Documentación de capas
│   ├── bronze/
│   ├── silver/
│   └── gold/modelo_gold.md                 # Esquema y relaciones dimensionales
├── ficha.md                                # Ficha del equipo · Entrega 0
└── README.md                               # Presentación del proyecto
```

## 🚀 Para empezar

1. Cloná el repositorio y abrilo en VS Code.
2. Descargá el paquete de datos de Properati y colocá sus fuentes en `data/raw/ProperatiData/`. Esa carpeta no se sube a Git.
3. Configurá la extensión de Databricks con el workspace del equipo y esperá que termine la sincronización.
4. Para ejecutar la Entrega 1, usá los notebooks en orden: `01_bronze.py`, `02_silver.py` y `03_gold.py`.

Los requisitos, parámetros y pasos de ejecución se detallan en la [guía de E1](notebooks/E1-ingenieria-datos/README.md). El [modelo Gold](docs/gold/modelo_gold.md) explica sus tablas y relaciones.
