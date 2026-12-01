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
│   ├── text_to_sql/                      # Asistente Text-to-SQL seguro (4 capas) · Entrega 4
│   ├── rag/                              # RAG híbrido sobre reclamos y protocolo · Entrega 4
│   └── agents/                           # Agente Copiloto de Retención + chatbot web · Entrega 5
├── .env.example                            # Plantilla de variables de entorno (copiar a .env)
├── .gitignore                              # Excluye datos locales, .env y archivos temporales
├── docs/                                   # Documentación de capas y benchmarks
│   ├── bronze/
│   ├── silver/                              # Esquemas, reglas y cuarentenas
│   ├── gold/                                # Modelo dimensional, linaje y contrato SQL
│   ├── e4/                                  # Benchmarks SQL y RAG (Entrega 4)
│   ├── e5/                                  # Benchmark de 10 casos del agente (Entrega 5)
│   └── arquitectura_medallion.md            # Flujo, decisiones y escalabilidad/costos
├── iniciar_chatbot.py                      # Script de inicio rápido del chatbot web local
├── asistente.md                            # Informe de Entrega 4 (Text-to-SQL + RAG)
├── agente.md                               # Informe de Entrega 5 (Agente Copiloto)
├── ficha.md                                # Ficha del equipo (E0–E5)
└── README.md                               # Presentación del proyecto
```

## 🚀 Para empezar

1. Cloná el repositorio y abrilo en VS Code.
2. Descargá el paquete de datos de Properati y colocá sus fuentes en `data/raw/ProperatiData/`. Esa carpeta no se sube a Git.
3. Configurá la extensión de Databricks con el workspace del equipo y esperá que termine la sincronización.
4. Para ejecutar toda la Entrega 1 de una vez, usá `notebooks/E1-ingenieria-datos/04_pipeline_completo.py`. También podés ejecutar `01_bronze.py`, `02_silver.py` o `03_gold.py` por separado al trabajar sobre una capa. La guía de E1 explica parámetros y resultados.

Los requisitos, parámetros y pasos de ejecución se detallan en la [guía de E1](notebooks/E1-ingenieria-datos/README.md). La [arquitectura Medallion](docs/arquitectura_medallion.md) describe el flujo y sus límites; la [guía Silver](docs/silver/README.md), el [modelo Gold](docs/gold/modelo_gold.md) y el [linaje Gold](docs/gold/linaje_gold.md) detallan contratos, relaciones y procedencia.

## 🤖 Levantar el Agente (Chatbot Web) en local

El Agente Copiloto de Retención (Entrega 5) puede correrse **100 % en local** sin Databricks y **sin instalar dependencias externas**: solo necesitás **Python 3.10+** y una **API key gratuita de Google Gemini** (el chatbot trae incorporada una base SQLite reproducible con el esquema Gold y el protocolo vigente).

### 1. Cómo conseguir tu propia API key gratuita de Google (Gemini)

1. Entrá a **[Google AI Studio — API Keys](https://aistudio.google.com/apikey)** e iniciá sesión con cualquier cuenta de Google.
2. Hacé clic en **Create API key** (si te pide elegir o crear un proyecto de Google Cloud, aceptá crear uno por defecto).
3. Copiá la clave generada (empieza con `AIza...`).
4. Configurala localmente (cada integrante usa su propia clave):
   - **Opción A (automática):** al ejecutar `python iniciar_chatbot.py` por primera vez, si no tenés `.env`, el propio script te pide pegar la clave y la guarda en `.env`.
   - **Opción B (manual):** copiá `.env.example` como `.env` en la raíz del proyecto y reemplazá `tu_api_key_de_gemini_aqui` por tu clave:
     ```env
     LLM_PROVIDER=gemini
     GEMINI_API_KEY=AIza...tu_clave_aqui...
     GEMINI_MODEL=gemini-3.1-flash-lite
     ```

> 🔒 **Seguridad:** el archivo `.env` figura en `.gitignore` y **nunca** debe subirse a Git ni compartirse públicamente.

### 2. Ejecutar el chatbot

Desde la raíz del repositorio, corré un único comando:

```bash
python iniciar_chatbot.py
```

El servidor se levanta en `http://127.0.0.1:8000` y abre automáticamente el chat en tu navegador. Opciones útiles:

- Cambiar de puerto: `python iniciar_chatbot.py --port 8080`
- Iniciar sin abrir navegador automáticamente: `python iniciar_chatbot.py --no-browser`
- Correr las pruebas automatizadas del repositorio: `python -m unittest discover -s tests`

Para el detalle técnico y las evaluaciones en Databricks, consultá [asistente.md](asistente.md) (Entrega 4) y [agente.md](agente.md) (Entrega 5).
