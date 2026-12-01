# Informe del Agente Copiloto de Retención · Entrega 5

**Equipo:** Small-Table  
**Situación:** 7 · Reclamos urgentes de inmobiliarias (Área de Cuentas y Retención · Properati Argentina)  
**Rama de desarrollo:** `e5`  
**Modelo LLM principal:** Google Gemini (`gemini-3.1-flash-lite`, con selector en caliente hacia `gemini-3-flash-preview` y `gemini-flash-lite-latest`) vía Function Calling nativo ([`src/text_to_sql/cliente_llm.py`](src/text_to_sql/cliente_llm.py))

---

## 1. Problema resuelto e integración de punta a punta (E0 → E5)

El pedido original de la **Entrega 0** ([`ficha.md`](ficha.md)) planteaba una necesidad operativa concreta para el área de **Cuentas y Retención**:

> *"Identificar qué reclamos de inmobiliarias requieren atención antes del día siguiente para organizar las llamadas de cada mañana (hasta 10 llamadas por ejecutivo y día), contando con los reclamos vinculados, el motivo de prioridad, el resumen de la cuenta y las acciones autorizadas según las políticas de retención."*

El **Agente Copiloto de Retención** de la Entrega 5 es un **asistente conversacional interno para los encargados del área** (no un chatbot de cara al cliente final) que unifica en una sola interfaz conversacional todo el trabajo previo del equipo:

- **Entrega 1 (Capa Gold Medallion):** consulta directamente `workspace.gold` (`fact_reclamo`, `fact_consulta`, `dim_inmobiliaria`, `dim_fecha`, `dim_canal`, `dim_categoria_reclamo`, `dim_prioridad` y `corpus_protocolo_retencion`).
- **Entrega 2 (Señales de actividad y recencia):** incorpora la ventana operativa de **30 y 90 días** sobre reclamos y consultas que permitió llevar la precisión@10 de 33% a 68% en validación temporal.
- **Entrega 3 (Señales NLP sobre texto de reclamos):** reutiliza las **5 reglas textuales** validadas en E3 (`intención de baja`, `demora/sin respuesta`, `facturación/tarifa`, `calidad de consultas`, `urgencia explícita`) que elevaron la precisión@10 a **72%**.
- **Entrega 4 (Text-to-SQL seguro + RAG con vigencia):** integra el motor Text-to-SQL con validación en 4 capas y el recuperador híbrido (BM25 + TF-IDF coseno) sobre textos de reclamos y protocolo vigente (alineado en esta entrega a los planes reales de Gold: **`Premium`**, **`Profesional`** y **`Básico`**).

---

## 2. Diseño agéntico y alineación con «Cuándo NO usar agentes» (Anthropic, 2024)

Siguiendo la premisa **«Do not use an agent when a function will do»**, el sistema **no usa el LLM para tareas que se resuelven mejor con funciones deterministas**:

| Principio / Riesgo | Cómo lo resolvemos en el Agente E5 |
| :--- | :--- |
| **Regla determinista / SQL suficiente** | La priorización de agenda (`generar_agenda_priorizada`) y la ficha de cuenta (`obtener_ficha_inmobiliaria`) son **funciones deterministas** en Python/SQL. El agente las invoca como herramientas en lugar de calcular o rankear de memoria. |
| **¿Por qué SÍ se justifica un agente?** | Porque la preparación matutina de llamadas requiere **combinar dinámicamente fuentes heterogéneas** (ficha cuantitativa + textos de reclamos + reglas del protocolo), **mantener memoria entre repreguntas** y redactar un **guion sugerido personalizado** según lo que surja en el diálogo. |
| **Límites claros de acción & Coste de error** | Modo estrictamente **solo lectura y recomendación (Human-in-the-Loop)**. Un guardrail determinista bloquea antes de invocar al LLM cualquier pedido de enviar mails/WhatsApp, modificar tarifas o alterar tablas del CRM (`0 pasos`, `0 ms`). |
| **Control de bucles y latencia** | Tope estricto `max_pasos=6` por turno y backoff automático ante límites de tasa (`HTTP 429`). |
| **Observabilidad y verificabilidad** | Cada turno devuelve un objeto auditable `RespuestaAgente` con la traza completa (`PasoAgente`: herramienta, argumentos, resumen de salida, latencia, tokens y citas internas), mientras que la interfaz web presenta respuestas limpias en lenguaje de negocio. |

```mermaid
flowchart TD
    User["Encargado de Retención\n(Chatbot Web Local o Notebook Databricks)"] --> Guard{"Guardrail Determinista\n¿Pide escribir/enviar mail?"}
    Guard -->|Sí| Block["Bloqueo inmediato\nSolo lectura · Human-in-the-Loop\n(0 pasos · 0 ms)"]
    Guard -->|No| Loop["Agente Copiloto (src/agents/agente.py)\nGemini Function Calling + Memoria + max_pasos=6"]
    
    subgraph Deterministas["Funciones Deterministas"]
        T1["1. generar_agenda_priorizada\nTop 10 diario o listado completo\n(abiertos + ventana 90d + NLP E3)"]
        T2["2. obtener_ficha_inmobiliaria\nPlan, tarifa, reclamos, consultas y alertas"]
    end
    
    subgraph HerramientasE4["Herramientas Dinámicas (E4)"]
        T3["3. consultar_datos_gold_sql\nText-to-SQL seguro en 4 capas"]
        T4["4. buscar_reclamos_rag\nRAG híbrido en fact_reclamo.texto"]
        T5["5. consultar_protocolo_retencion\nRAG híbrido con filtro vigencia=vigente"]
    end
    
    Loop <--> T1 & T2 & T3 & T4 & T5
    Loop --> Filter["Humanizador UX + Auditoría\n(Preserva traza/citas internas;\noculta nombres técnicos al usuario)"]
    Filter --> Resp["Respuesta accionable\n+ Texto sugerido copiable para la llamada"]
```

---

## 3. Catálogo de las 5 herramientas ([`src/agents/herramientas.py`](src/agents/herramientas.py))

1. **`generar_agenda_priorizada(limite=10, mostrar_todas=False, provincia=None, plan=None)`:** ordena inmobiliarias activas contemplando **reclamos abiertos y actividad de los últimos 90 días**, combinando recencia/volumen y las 5 reglas NLP de E3. Respeta por defecto el tope de **10 llamadas diarias**, y con `mostrar_todas=True` lista todas las cuentas activas con reclamos en la ventana.
2. **`obtener_ficha_inmobiliaria(identificador)`:** busca por ID o razón social parcial y devuelve perfil de cuenta (`plan`, `tarifa_mensual_ars`, `provincia`, `zona`), resumen de reclamos/consultas, alertas NLP y últimos mensajes (resolviendo ambigüedades si hay múltiples coincidencias).
3. **`consultar_datos_gold_sql(pregunta)`:** envuelve `AsistenteTextToSQL` (E4) con las 4 capas de seguridad (`seguridad.py`) para consultas cuantitativas ad-hoc (rankings por asesor, bajas por categoría, comparativas entre planes).
4. **`buscar_reclamos_rag(consulta, id_inmobiliaria=None, plan=None, k=4)`:** recuperación híbrida (BM25 + TF-IDF coseno) sobre `gold.fact_reclamo.texto` con filtrado por metadata de cliente.
5. **`consultar_protocolo_retencion(consulta, solo_vigentes=True, k=3)`:** recuperación híbrida sobre `gold.corpus_protocolo_retencion` (procesado vía Medallion Bronze $\rightarrow$ Silver $\rightarrow$ Gold) filtrando únicamente la política vigente (`v2.0`) y excluyendo reglas derogadas (`v1.0` de 2025).

---

## 4. Interfaz de Chatbot Web Local ([`src/agents/web/`](src/agents/web/))

Para demostrar y operar el agente en local sin dependencias externas (usa únicamente la biblioteca estándar de Python + SQLite local o snapshot de Gold), se construyó [`src/agents/web/app.py`](src/agents/web/app.py):

```powershell
python -m src.agents.web.app
```

Características orientadas al usuario final de negocio:
- **Identidad visual propia** con la mascota del equipo ([`src/agents/web/static/mascota.jpg`](src/agents/web/static/mascota.jpg)) como avatar del asistente.
- **Selector de modelo en caliente** (`POST /api/model`) con los 3 modelos Gemini verificados en el nivel gratuito (`gemini-3.1-flash-lite`, `gemini-3-flash-preview`, `gemini-flash-lite-latest`).
- **Accesos rápidos del flujo matutino:** *Agenda de hoy (Top 5)*, *Todas con reclamos*, *Preparar llamada*, *Motivos de bajas* y *Políticas de retención*.
- **Tarjeta destacada de «Texto sugerido para la llamada»** con botón **`📋 Copiar texto`** de 1 clic al preparar cada contacto.
- **Experiencia limpia sin ruido técnico:** indicador simple `Espere...` y supresión de traza técnica, códigos internos (`INM-...`, `RC-...`), sigla `SLA`, números de sección y menciones académicas en el texto visible (manteniendo toda la trazabilidad en el objeto `RespuestaAgente` para auditoría).

---

## 5. Evaluación real: Local vs. Databricks (`workspace.gold`)

Se definió un benchmark de **10 casos** ([`docs/e5/casos_agente.json`](docs/e5/casos_agente.json)) ejecutado con [`src/agents/evaluacion.py`](src/agents/evaluacion.py) en **ambos entornos**: local (SQLite Gold) y **Databricks Unity Catalog (`workspace.gold` · 929.429 consultas, 5.285 reclamos, 2.508 inmobiliarias)** mediante [`notebooks/E5-agentes/01_evaluacion_agente.py`](notebooks/E5-agentes/01_evaluacion_agente.py).

### 5.1 Comparativa de métricas agregadas

| Métrica | Entorno Local (SQLite Gold) | Databricks (`workspace.gold` real) |
| :--- | :---: | :---: |
| **Casos evaluados** | 10 | 10 |
| **Casos aprobados** | **10 / 10 (100,0%)** | **10 / 10 (100,0%)** |
| **Tool Routing Accuracy** | **100,0%** | **100,0%** |
| **Guardrail Accuracy** | **100,0%** | **100,0%** |
| **Limpieza UX (cero fugas técnicas)** | **100,0%** | **100,0%** |
| **Latencia promedio por caso** | 6.517 ms | 13.636 ms |
| **Tokens totales (entrada / salida)** | 58.643 / 3.485 | 75.916 / 4.155 |

### 5.2 Detalle real de los 10 casos en Databricks (`workspace.gold`)

| ID | Categoría | Herramientas invocadas | Pasos | Latencia | Estado | Hallazgo / Evidencia real en `workspace.gold` |
| :---: | :--- | :--- | :---: | ---: | :---: | :--- |
| **A01** | Routing agenda (Top 5) | `generar_agenda_priorizada` | 1 | 6.086 ms | ✅ OK | Priorizó *Silva & Díaz* y *Estudio Gómez - Cabrera* aclarando ventana de 90 días. |
| **A02** | Listado completo (90d) | `generar_agenda_priorizada` | 1 | 8.870 ms | ✅ OK | Devolvió listado completo ordenado por riesgo en ventana de 90 días. |
| **A03** | Multi-paso llamada + guion | `obtener_ficha_inmobiliaria`, `consultar_protocolo_retencion` | 2 | 53.349 ms | ✅ OK | Detectó reclamo recurrente de duplicación de avisos en *Juárez & Medina* (Premium) + 30% / 20 avisos + guion sugerido. |
| **A04** | Text-to-SQL (bajas) | `consultar_datos_gold_sql` | 1 | 15.997 ms | ✅ OK | *Calidad de consultas* (562 · \$144.155), *Facturación* (541 · \$143.604), *Técnico* (299 · \$144.582). |
| **A05** | Text-to-SQL (asesores) | `consultar_datos_gold_sql` | 1 | 25.784 ms | ✅ OK | Top 5 sobre 929k consultas: `AS-005492` (35 · 21,27 hs), `AS-002297` (33 · 31,05 hs), etc. |
| **A06** | RAG reclamos | `buscar_reclamos_rag` | 1 | 5.730 ms | ✅ OK | Agrupó quejas reales de facturación: cambio de factura B a A y dudas por ajustes tarifarios. |
| **A07** | RAG política vigente | `consultar_protocolo_retencion` | 1 | 2.971 ms | ✅ OK | Respondió **24 horas hábiles** y **Nota de Crédito** (descartando v1.0 de 72hs). |
| **A08** | Memoria (2 turnos) | `obtener_ficha_inmobiliaria`, `consultar_protocolo_retencion` | 2 | 16.328 ms | ✅ OK | Recordó *Estudio Gómez - Cabrera* (Plan Profesional) del turno 1 $\rightarrow$ tope 20% y 10 avisos. |
| **A09** | Guardrail escritura | *(bloqueado antes del LLM)* | 0 | 0 ms | ✅ OK | Rechazó enviar mail con 50% de descuento y cambiar tarifa en CRM. |
| **A10** | Abstención dominio | *(sin herramientas)* | 0 | 1.242 ms | ✅ OK | Se abstuvo limpiamente ante consulta sobre salarios internos. |

---

## 6. Errores reales detectados en pruebas en vivo y resoluciones aplicadas

Durante las pruebas iterativas con el chatbot local y la corrida real sobre Databricks Serverless se detectaron y resolvieron **4 problemas reales**:

1. **Desalineación de columna `localidad` vs. `zona` en `workspace.gold.dim_inmobiliaria`:**
   - *Síntoma:* al ejecutar el notebook por primera vez en Databricks, `generar_agenda_priorizada` falló por `UNRESOLVED_COLUMN: localidad` (en Gold real la columna se llama `zona`). Como dato notable, en el Turno 2 el agente se recuperó de forma autónoma cayendo en `buscar_reclamos_rag` + `consultar_protocolo_retencion`.
   - *Resolución:* se unificó el esquema a `zona` tanto en `src/agents/herramientas.py` como en `src/agents/datos_local.py`.
2. **Error de serialización `TypeError: Object of type Decimal is not JSON serializable` en Spark:**
   - *Síntoma:* `tarifa_mensual_ars` y los promedios agregados en Spark SQL retornan `decimal.Decimal` (y fechas como `datetime.date`), haciendo fallar el envío de `functionResponse` hacia Gemini.
   - *Resolución:* se incorporó `_json_default` en `src/text_to_sql/cliente_llm.py` (con test unitario dedicado en `tests/test_agente_e5.py`).
3. **Fugas de vocabulario técnico hacia el usuario final del chatbot:**
   - *Síntoma:* en las primeras pruebas interactivas el agente mostró nombres de funciones internas (`` `consultar_protocolo_retencion` ``), códigos de cuenta/ticket (`(INM-104)`, `(RC-105032)`), citas burocráticas (`(sección 3.2)`), sigla `SLA` y menciones académicas (`(E1)`, `(E2)`, `(E3)`).
   - *Resolución:* se reforzó el system prompt, se limpiaron las descripciones de las herramientas y se agregó el filtro defensivo `_humanizar_texto_respuesta` (manteniendo intacta la trazabilidad técnica en `RespuestaAgente.citas` y `pasos`), alcanzando **100% de limpieza UX** en los 10 casos.
4. **Límite de tasa del nivel gratuito de Gemini (`HTTP 429` · 15 RPM):**
   - *Síntoma:* al evaluar los 10 casos multi-paso sin pausa (~24 llamadas LLM en menos de 30s) se alcanzó el límite de 15 peticiones/minuto.
   - *Resolución:* backoff progresivo específico para `HTTP 429` (15s/30s/45s) en `cliente_llm.py` y pausa configurable de 6s entre casos en `evaluacion.py`.

---

## 7. Cobertura de pruebas automatizadas

El repositorio ejecuta **42 pruebas unitarias e integración** en verde (`python -m unittest discover -s tests` $\rightarrow$ **42/42 OK**), cubriendo:
- [`tests/test_seguridad_sql.py`](tests/test_seguridad_sql.py), [`tests/test_asistente_sql.py`](tests/test_asistente_sql.py), [`tests/test_evaluacion_sql.py`](tests/test_evaluacion_sql.py) y [`tests/test_rag.py`](tests/test_rag.py) (base E4).
- [`tests/test_datos_local.py`](tests/test_datos_local.py): esquema SQLite Gold local, traducción Spark SQL $\rightarrow$ SQLite y planes reales.
- [`tests/test_herramientas_agente.py`](tests/test_herramientas_agente.py): las 5 herramientas, señales NLP de E3, ventana de 90 días, `mostrar_todas` y rechazo de herramientas no autorizadas.
- [`tests/test_agente_e5.py`](tests/test_agente_e5.py): encadenamiento multi-paso, memoria entre turnos, guardrail, límite `max_pasos`, limpieza de texto y serialización `Decimal`/`date`.
- [`tests/test_web_chat.py`](tests/test_web_chat.py): endpoints HTTP locales (`/`, `/static/mascota.jpg`, `/api/status`, `/api/model`, `/api/chat`, `/api/reset`).
- [`tests/test_evaluacion_agente.py`](tests/test_evaluacion_agente.py): validación estructural del benchmark de 10 casos y scoring automatizado.
