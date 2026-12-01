# Ficha del equipo · Laboratorio Integrador · E0–E5

| Equipo | Situación | Área |
| --- | --- | --- |
| Small-Table | 7 · Reclamos urgentes de inmobiliarias | Cuentas y Retención |

## E0 · Pedido y alcance

Cuentas y Retención necesita identificar qué reclamos requieren atención antes del día siguiente para decidir a qué inmobiliarias llamar cada mañana. La capacidad prevista es de hasta diez llamadas por ejecutivo y día. Para preparar cada contacto, el área necesita los reclamos vinculados, el motivo de prioridad, el resumen de la cuenta y las acciones contempladas por el protocolo de retención.

El alcance abarca a las inmobiliarias clientes de Properati en todo el país. El paquete del laboratorio contiene datos ficticios que representan la operación de la empresa. El proyecto trabaja con tres fuentes internas, vinculadas por `id_inmobiliaria`.

| Fuente | Aporte al proyecto |
| --- | --- |
| Reclamos de Soporte | Canal, categoría, prioridad asignada, fechas y texto libre para detectar señales de riesgo y preparar el contacto. |
| CRM de inmobiliarias | Altas y bajas, provincia, plan y tarifa para identificar cuentas activas, medir bajas posteriores al corte y preparar la ficha de cada cuenta. |
| Consultas de compradores | Volumen y recencia de actividad. Los diez CSV cubren de octubre de 2025 a julio de 2026 y vienen en dos esquemas de origen. |

La evaluación del ranking usa la baja registrada en los 30 días posteriores al corte como resultado observable. La definición operativa de urgencia para el día siguiente requiere validación con el área. Los datos permiten estudiar asociaciones entre los reclamos, la actividad y las bajas.

## E1 · Ingeniería de datos

Implementamos en Databricks un pipeline Medallion con tablas Delta y Unity Catalog. **Bronze** conserva los registros de origen y verifica conteos e idempotencia de las recargas. **Silver** normaliza tipos y fechas, unifica los dos esquemas de consultas, aplica las reglas de duplicados de cada fuente y envía anomalías a cuarentena con sus motivos. También conserva el texto de reclamos y las versiones observadas de las cuentas. **Gold** publica los hechos `fact_reclamo` y `fact_consulta` y las dimensiones que permiten consultar ambos.

La base Gold usada en el cierre contiene **2.508 inmobiliarias, 5.285 reclamos y 929.429 consultas**. El plan y la tarifa relacionados con cada hecho corresponden a la versión actual conocida de la cuenta, ya que la fuente carece de fechas efectivas de esos cambios.

[Guía de E1](notebooks/E1-ingenieria-datos/README.md) · [Arquitectura Medallion](docs/arquitectura_medallion.md) · [Modelo Gold](docs/gold/modelo_gold.md)

## E2 · Variables y ranking de riesgo de baja

La unidad de análisis es una inmobiliaria activa en una fecha de corte. Construimos siete variables en Silver a partir del volumen y la recencia de reclamos y consultas, con ventanas de 30 y 90 días, y la antigüedad de la cuenta. Las variables se calculan con lo disponible al corte y la baja registrada en los 30 días siguientes se usa como etiqueta.

En la validación temporal del **2 de junio al 1 de julio de 2026**, el Random Forest mejoró el ranking general de hasta diez cuentas por día respecto de la regla de reclamos recientes y la regresión logística simple. La precisión@10 mide la proporción de cuentas priorizadas que se dio de baja dentro del horizonte. El recall@10 mide la proporción de bajas que quedó en la agenda. Ambas métricas se promedian por día.

| Modelo | Precisión@10 | Recall@10 |
| --- | ---: | ---: |
| Regla de reclamos recientes y regresión logística simple, cada una | 33,00 % | 12,53 % |
| Random Forest con variables tabulares | **68,00 %** | **25,32 %** |

[Ficha de E2](notebooks/E2-features-modelos/ficha.md) · [Registro de experimentos](notebooks/E2-features-modelos/experimentos.md)

## E3 · Texto de reclamos

Procesamos **5.285 reclamos de 1.931 inmobiliarias**. Para cada cuenta y corte reunimos el texto de los últimos 90 días, normalizamos los mensajes, enmascaramos datos de contacto y posibles nombres y deduplicamos los textos idénticos dentro de la ventana. La comparación incluyó también a las cuentas sin reclamos en ese período.

Sobre la misma validación temporal de E2, comparamos el Random Forest tabular con dos variantes. Una agregó reglas para intención de baja, facturación o tarifas, consultas, demoras de Soporte y urgencia. La otra agregó TF-IDF, con un vocabulario ajustado solo en entrenamiento.

| Modelo | Precisión@10 | Recall@10 |
| --- | ---: | ---: |
| Random Forest de E2 | 68,00 % | 25,32 % |
| Random Forest + reglas de texto | **72,00 %** | **26,63 %** |
| Random Forest + TF-IDF | 70,67 % | 26,50 % |

Las reglas lograron **4 puntos porcentuales más de precisión@10 y 12 aciertos adicionales** respecto de E2 a lo largo de los 30 cortes de validación.

[Ficha de E3](notebooks/E3-nlp/ficha.md) · [Informe y reproducción de E3](notebooks/E3-nlp/README.md)

## E4 · Asistente de datos con Text-to-SQL y RAG

- **Text-to-SQL.** Convierte preguntas de negocio en consultas sobre el contrato Gold, valida el SQL en cuatro capas y usa una identidad dedicada de solo lectura en Databricks. La evaluación de cierre obtuvo **15/15 consultas válidas al primer intento, 14/15 con la cantidad esperada de filas y 5/15 con coincidencia por contenido** frente a las consultas de referencia. El conjunto incluye cinco preguntas de gerencia y diez preguntas adicionales. [Preguntas y SQL de referencia](docs/e4/preguntas_sql.json)
- **RAG.** Recupera textos de reclamos y pasajes del protocolo mediante BM25 y TF-IDF, con metadatos de cuenta y filtros de vigencia. El protocolo fue elaborado por el equipo con asistencia de IA como material sintético del laboratorio. Tiene una versión histórica (`v1.0`, 2025) y una vigente para el escenario (`v2.0`, 2026). La recuperación híbrida alcanzó **recall@3 de 1,00** en las diez preguntas con evidencia esperada. El conjunto incluye además dos preguntas para evaluar abstención. [Preguntas de RAG](docs/e4/preguntas_rag.json) · [Protocolo de retención](docs/rag/protocolo_retencion.md)

[Ficha y ejecución de E4](notebooks/E4-text-to-sql-rag/ficha.md) · [Informe del asistente](asistente.md)

## E5 · Agente Copiloto de Retención

El copiloto reúne los datos de Gold, las señales de actividad y de texto de E2 y E3, y las herramientas de consulta de E4. Está pensado para que el equipo de Cuentas y Retención pueda armar la agenda, revisar una cuenta y preparar una llamada en una misma conversación.

| Herramienta | Función |
| --- | --- |
| Agenda priorizada | Ordena cuentas activas con reglas reproducibles, considerando reclamos abiertos, actividad de los últimos 90 días y señales de texto. Devuelve hasta diez cuentas por defecto. |
| Ficha de inmobiliaria | Reúne datos de la cuenta, plan, tarifa, historial de reclamos y consultas, y alertas de texto. |
| Consulta SQL sobre Gold | Responde preguntas cuantitativas mediante el asistente validado en E4. |
| Búsqueda de reclamos | Recupera textos pertinentes a la consulta y a la cuenta. |
| Consulta de protocolo | Recupera reglas de retención vigentes para los planes Premium, Profesional y Básico. |

Gemini elige y encadena estas herramientas, conserva el contexto de las repreguntas y tiene un máximo de seis pasos por turno. La agenda y la ficha se calculan con funciones deterministas. El agente opera en **solo lectura**, con un control previo que bloquea pedidos de envío de mensajes o de modificación del CRM. La traza registra las herramientas y las citas internas. El guion de llamada es opcional y se genera cuando el ejecutivo lo pide directamente o acepta el ofrecimiento en el chat.

El informe registra **10/10 casos aprobados tanto en SQLite local como en Databricks**, con pruebas de selección de herramientas, memoria, vigencia, bloqueos y abstención. Se puede reproducir la demo y la evaluación en el notebook o levantar el chatbot desde la raíz con `python iniciar_chatbot.py`. La guía del repositorio detalla cómo conectar la base Gold.

[Ficha de E5](notebooks/E5-agentes/ficha.md) · [Informe del agente](agente.md) · [Casos de evaluación](docs/e5/casos_agente.json) · [Notebook de Databricks](notebooks/E5-agentes/01_evaluacion_agente.py) · [Guía del chatbot](README.md#-levantar-el-agente-chatbot-web-en-local)

## Alcance de los resultados

E2 y E3 miden la capacidad de priorizar bajas en una agenda experimental. E4 y E5 evalúan el comportamiento de las herramientas y del copiloto sobre casos definidos. Queda por medir con Cuentas y Retención el efecto de las llamadas sobre la retención, cómo se reparte la agenda entre ejecutivos y el costo de las falsas alarmas y las bajas omitidas.
