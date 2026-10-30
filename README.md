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
│   ├── E1-ingenieria-datos/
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
│   │   ├── silver/                      # Reservada para limpieza e integración
│   │   └── gold/                        # Reservada para datos de análisis
│   ├── features/
│   ├── models/
│   ├── nlp/
│   ├── rag/
│   └── agents/
├── .gitignore                              # Excluye datos locales y archivos temporales
├── ficha.md                                # Ficha del equipo · Entrega 0
└── README.md                               # Presentación del proyecto
```

## 🚀 Para empezar

1. Cloná el repositorio y abrilo en VS Code.
2. Descargá el paquete de datos de Properati y colocá sus fuentes en `data/raw/ProperatiData/`. Esa carpeta no se sube a Git.
3. Configurá la extensión de Databricks con el workspace del equipo y esperá que termine la sincronización.
4. Para ejecutar la Entrega 1, abrí `notebooks/E1-ingenieria-datos/01_bronze.py` y elegí **Databricks → Run File as Workflow**.

Los requisitos y pasos de conexión se detallan en la [guía de E1](notebooks/E1-ingenieria-datos/README.md).
