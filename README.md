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
│   ├── medallion/                          # Ingeniería de datos · Entrega 1
│   │   ├── bronze/                        # Lectura y carga de fuentes originales
│   │   │   ├── reclamos.py
│   │   │   ├── inmobiliarias.py
│   │   │   ├── consultas.py
│   │   │   ├── integridad.py
│   │   │   └── pipeline.py                # Coordina la carga de Bronze
│   │   ├── silver/                        # Reservada para limpieza e integración
│   │   └── gold/                          # Reservada para datos de análisis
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

1. Descargá el paquete de datos de Properati.
2. Colocalo en `data/raw/ProperatiData/`.

Las instrucciones de instalación y ejecución se completarán cuando definamos el entorno del proyecto.
