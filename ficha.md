# Ficha del equipo · Entrega 0

> **Borrador inicial.** Resume lo que entendimos del pedido y lo observado al explorar algunas fuentes. Las hipótesis y decisiones todavía pendientes están marcadas como tales, no son conclusiones del análisis.

## 1. Equipo

**Nombre del equipo:** Small-Table, **Situación:** 7 · Reclamos urgentes de inmobiliarias, **Área:** Cuentas y retención

## 2. El pedido, con nuestras palabras

La responsable de Cuentas y Retención necesita que el equipo pueda identificar qué reclamos de inmobiliarias requieren atención antes del día siguiente, para organizar las llamadas de cada mañana. Hoy los reclamos se mezclan con muchos otros y pueden atenderse tarde. El área teme que algunas inmobiliarias se den de baja antes de recibir respuesta. Tenemos que comprobar con los datos qué señales sirven para priorizar, sin asumir que una demora causa una baja.

## 3. El problema de datos

**Primera formulación:** proponer una forma de priorizar reclamos y cuentas para ayudar al equipo a decidir a quién contactar primero. La propuesta debe considerar tanto la información del reclamo como la de la inmobiliaria y distinguir una señal de riesgo de una urgencia comprobada.

**Unidad de análisis (una fila es…):** para explorar, un reclamo. Para la agenda diaria, probablemente haya que reunir varios reclamos y señales en una vista por inmobiliaria. Esta decisión queda pendiente de validar con el área.

**Qué queremos estimar o encontrar:** qué características de los reclamos y de las cuentas aparecen asociadas con bajas posteriores, si la prioridad asignada por Soporte coincide con señales de urgencia y qué información ayudaría a ordenar una agenda diaria.

**Cómo sabremos que funciona (métrica):** todavía no hay una definición confiable de “urgente” que permita medir aciertos. Como propuesta inicial, evaluar si las primeras cuentas de una agenda limitada (hasta 10 llamadas por ejecutivo y día, según el escenario) incluyen una proporción útil de bajas futuras o reclamos que el área confirme como urgentes. También registrar falsas alarmas y bajas no detectadas. Hay que acordar con el área el horizonte temporal, las etiquetas y el costo de cada error antes de fijar una métrica definitiva.

**Qué resultado le serviría a quien lo pidió:** una propuesta inicial sería una agenda priorizada de hasta 10 cuentas por ejecutivo, con los reclamos vinculados, el motivo de prioridad y un resumen de la cuenta que permita preparar la llamada.

## 4. Alcance

Tomamos como alcance inicial a **todas las inmobiliarias clientes del país**, tal como indica la situación. Empezaremos por los reclamos y la información de las cuentas, porque son las fuentes más directas para investigar la priorización y la retención. La base contiene otras tablas y exploraremos si aportan señales útiles. No asumimos todavía que haya que incorporarlas todas. El catálogo público de avisos y fuentes externas quedan fuera del primer recorte, salvo que una pregunta concreta justifique incluirlos.

## 5. Fuentes

| Fuente | Para qué la necesitamos | Cómo se lee / qué observamos | Problemas que ya vimos o falta revisar |
| --- | --- | --- | --- |
| `data/raw/reclamos.csv` | Fuente principal para estudiar reclamos, su canal, categoría, texto, prioridad asignada y tiempos de resolución, vincularlos con cuentas mediante `id_inmobiliaria`. | CSV leído con pandas. Vimos 5.285 filas y estas columnas: `id_reclamo`, `id_inmobiliaria`, `fecha`, `canal`, `categoria`, `texto`, `prioridad_asignada`, `fecha_resolucion`. | La prioridad la asigna quien atiende y no equivale necesariamente a urgencia. El texto es libre. Falta revisar cobertura temporal, nulos, duplicados y consistencia de fechas. |
| `data/raw/crm_properati.sqlite` · tabla `inmobiliarias` | Aportar contexto de las cuentas (plan, tarifa, altas y bajas) y permitir estudiar su relación con los reclamos. | Base SQLite. La tabla incluye `id_inmobiliaria`, `plan`, `tarifa_mensual_ars`, `fecha_alta` y `fecha_baja`, entre otros campos. Los 5.285 reclamos explorados tienen un `id_inmobiliaria` que coincide con una cuenta de esta tabla. | El contexto de la organización advierte que las tablas no tienen claves foráneas formales. Aunque el vínculo entre reclamos y cuentas coincide para los registros revisados, falta revisar tipos, fechas, duplicados y qué significa exactamente una baja en la exportación. |
| `data/raw/consultas/` | Fuente auxiliar por evaluar: podría aportar contexto de actividad de las cuentas o del CRM, si resulta pertinente para las preguntas de retención. | Diez CSV mensuales de octubre de 2025 a julio de 2026. Tres archivos antiguos se leyeron como Windows-1252 y siete como UTF-8. | Los nombres de columnas cambian entre los archivos antiguos y los más recientes, el contexto indica que hubo un cambio de sistema en enero de 2026. Falta armonizar esquemas y confirmar si esta fuente agrega valor a la priorización. |

**Fuente externa:** por ahora no identificamos una fuente externa necesaria. Primero evaluaremos si las fuentes internas permiten responder el pedido.

## 6. Preguntas que todavía no sabemos responder

- ¿Qué significa operacionalmente que un reclamo “no puede esperar al día siguiente”? ¿Quién puede confirmar esa etiqueta y con qué evidencia?
- ¿Qué resultado contará como una baja y qué horizonte después del reclamo se considerará para buscar señales?
- ¿La agenda se arma por reclamo o por inmobiliaria? Si una cuenta tiene varios reclamos, ¿cómo se combinan?
- ¿Cómo se reparte la capacidad real de llamadas entre ejecutivos? El escenario menciona diez buenas llamadas por ejecutivo y día.
- ¿Qué información debe ver el ejecutivo para preparar una llamada y qué acciones puede ofrecer según las políticas de retención?
- ¿Las fechas disponibles tienen suficiente detalle para medir el tiempo de resolución y ordenar eventos sin ambigüedad?
- ¿Qué columnas o códigos cambiaron en `consultas/` con el cambio de sistema y conviene integrarlos?

## 7. Forma de trabajo

**Ramas y revisión:** trabajaremos directamente sobre `master`. Crearemos una rama solo cuando una tarea lo requiera. Antes de integrar cambios hechos en una rama, los revisará al menos otro integrante.

**Dónde y cómo se reúnen:** pendiente de acordar por el equipo.

**Cómo se reparten las tareas:** pendiente de acordar. Una opción es repartir la revisión de fuentes y preguntas entre los cuatro integrantes y revisar en conjunto la definición del problema y la ficha.

## 8. Riesgos

| Riesgo | Qué haríamos |
| --- | --- |
| Confundir la prioridad que asignó Soporte con la urgencia real. | Tratarla como una señal más y acordar con el área una definición o evidencia independiente de urgencia. |
| Afirmar que la demora causa las bajas solo porque aparece antes de ellas. | Formularlo como asociación y respetar el orden temporal, evitar conclusiones causales sin un diseño que las sustente. |
| Tener información posterior al momento en que se habría generado la agenda. | Definir una fecha de corte por evaluación y excluir datos futuros para evitar filtración de información. |
| Cambios de nombres, codificación o significado entre archivos mensuales. | Documentar el esquema por archivo, armonizarlo de forma explícita y conservar el origen de cada dato. |
| Que reclamos y cuentas no se puedan vincular o haya valores inconsistentes. | Validar claves, duplicados y registros sin correspondencia antes de integrar fuentes. |
| Definir una métrica sin conocer el costo de falsas alarmas y bajas no detectadas. | Validar con Cuentas y Retención cómo prioriza y qué errores son más costosos antes de elegir el criterio final. |


## 9. Asistente de datos · Entrega 4 (Text-to-SQL y RAG)

### Enfoque elegido y justificación (Enfoque Dual)

Para la Entrega 4 implementamos un **enfoque dual y complementario (Text-to-SQL + RAG)**, diseñado no solo para responder las necesidades analíticas y cualitativas actuales de Cuentas y Retención, sino también para sentar las bases de las dos herramientas principales que integrará el agente autónomo de la **Entrega 5**:

1. **Text-to-SQL sobre la Capa Gold (Datos Estructurados):**
   - **Objetivo:** Permitir a los ejecutivos y líderes de retención formular consultas analíticas en lenguaje natural sobre el modelo dimensional estrella (`fact_reclamo`, `fact_consulta` y sus 5 dimensiones conformadas en Databricks Unity Catalog) sin requerir conocimiento de SQL, claves subrogadas (`*_sk`) ni sintaxis de uniones.
   - **Valor para el negocio:** Responde preguntas cuantitativas operativas: cuentas activas en riesgo de baja, reclamos sin resolver, demoras de atención según prioridad, categorías críticas asociadas a bajas y rendimiento de asesores.

2. **RAG sobre Reclamos y Protocolo de Retención (Datos No Estructurados y Normativos):**
   - **Objetivo:** Recuperar semánticamente evidencia cualitativa de los textos de reclamos (`fact_reclamo.texto`, 5.285 registros) y contrastarla contra la normativa interna y acuerdos de nivel de servicio (SLAs) para guiar la acción del ejecutivo en las llamadas de retención.
   - **Justificación metodológica y nota sobre datos sintéticos con IA:**
     - El paquete original provisto para el laboratorio contenía tablas estructuradas y el campo de texto libre de reclamos, pero carecía de manuales normativos de retención con control de versiones.
     - Amparados en la pauta de la consigna (*"Pueden sumar otros textos de su situación si los justifican"*), el equipo construyó el documento normativo [`docs/rag/protocolo_retencion.md`](docs/rag/protocolo_retencion.md) junto con su script generador reproducible ([`src/rag/generar_protocolo.py`](src/rag/generar_protocolo.py)) y lo integró en el pipeline Medallion (`src/medallion/` $\rightarrow$ `bronze.protocolo_retencion_raw` $\rightarrow$ `silver.protocolo_retencion` $\rightarrow$ `gold.corpus_protocolo_retencion`).
     - **Aclaración explícita:** Este protocolo interno es una **suposición de trabajo sintetizada con asistencia de Inteligencia Artificial (IA)** por el equipo *Small-Table*. Incorpora dos versiones con control de vigencia temporal: **v1.0 (2025, Obsoleta/Derogada)** y **v2.0 (2026, Vigente)**.
     - **Utilidad técnica:** Permite evaluar rigurosamente la capacidad del sistema RAG para filtrar por vigencia temporal (no aplicar SLAs ni descuentos derogados de 2025), responder sobre límites de bonificaciones por plan (Oro hasta 30%, Plata hasta 20%) y preparar al futuro agente de la Entrega 5 para recomendar cursos de acción comerciales concretos durante la preparación de la agenda matutina de llamadas.
   - **Resultados y evaluación:** El detalle de arquitectura, métricas reales en Databricks y análisis de errores está documentado en [`asistente.md`](asistente.md).

### Conjunto de preguntas de prueba · Text-to-SQL (15 preguntas)

**Las 5 preguntas de la gerencia (`Q01`–`Q05`):**

1. **Q01:** ¿Cuáles son las 10 inmobiliarias activas con más reclamos sin resolver, y qué plan y tarifa mensual pagan?
2. **Q02:** ¿Cuál es la demora promedio en días para resolver un reclamo según la prioridad asignada por Soporte y cuántos reclamos siguen abiertos en cada prioridad?
3. **Q03:** ¿Qué categorías de reclamo concentran más casos en inmobiliarias que se dieron de baja después del reclamo, y cuál es la tarifa mensual promedio de esas cuentas?
4. **Q04:** Para cada plan de inmobiliaria, ¿cuántas cuentas activas hay, cuántos reclamos abiertos acumulan y cuántas consultas de compradores recibieron?
5. **Q05:** ¿Qué 10 asesores tienen más consultas sin responder y cuál es el tiempo promedio hasta la primera respuesta (en horas) en las que sí respondieron?

**Preguntas operativas y analíticas adicionales (`Q06`–`Q15`, con SQL de referencia en [`docs/e4/preguntas_sql.json`](docs/e4/preguntas_sql.json)):**

6. **Q06:** ¿Cuántos reclamos abiertos (sin resolver) existen en total?
7. **Q07:** ¿Cuántos reclamos ingresaron por mes durante 2026?
8. **Q08:** ¿Cuántos reclamos ingresaron por cada canal y qué porcentaje ya fue resuelto?
9. **Q09:** ¿Cuáles son las 5 provincias con mayor cantidad de reclamos abiertos?
10. **Q10:** ¿Cuántas consultas ingresaron en fin de semana frente a días de semana, y cuál fue el tiempo promedio hasta la primera respuesta en horas en cada grupo?
11. **Q11:** ¿Cuántas consultas registró `sistema_2025` versus `sistema_2026`, y qué porcentaje quedó sin responder en cada sistema?
12. **Q12:** ¿Cuántas inmobiliarias distintas dadas de baja habían tenido al menos un reclamo antes de su fecha de baja?
13. **Q13:** ¿Cuáles son los sectores derivados con más consultas y cuál es su tiempo promedio hasta la primera respuesta en horas?
14. **Q14:** ¿Cuál es la tarifa mensual promedio de las inmobiliarias activas que tienen al menos un reclamo abierto frente a las activas que no tienen reclamos abiertos?
15. **Q15:** ¿Qué mes y año registró la mayor cantidad de consultas sin responder?

### Conjunto de preguntas de prueba · RAG (12 preguntas)

Definidas con ground truth, filtros de vigencia y expectativas en [`docs/e4/preguntas_rag.json`](docs/e4/preguntas_rag.json):

**10 preguntas con respuesta en el corpus (`R01`–`R10`):**

1. **R01 (Política vigente · SLA):** ¿Cuál es el tiempo máximo vigente para el primer contacto ante un reclamo de prioridad Urgente?
2. **R02 (Política vigente · Plan Oro):** ¿Qué descuento máximo y cuántos avisos destacados bonificados puedo ofrecerle a una inmobiliaria del Plan Oro?
3. **R03 (Política vigente · Plan Plata):** ¿Cuáles son los beneficios de retención autorizados para una cuenta del Plan Plata?
4. **R04 (Política vigente · Llamadas):** ¿Cuántas llamadas matutinas de calidad tiene como capacidad diaria cada ejecutivo y en qué orden debe intentar el contacto?
5. **R05 (Política vigente · Facturación):** Si una inmobiliaria reclama por aumentos tarifarios o sobrefacturación, ¿se puede congelar la tarifa o devolver dinero a su cuenta bancaria?
6. **R06 (Política vigente · Escalamiento):** ¿Cuándo debe escalarse un reclamo al Nivel 2 (Coordinador) o al Nivel 3 (Gerencia Comercial)?
7. **R07 (Vigencia histórica · v1.0):** ¿Cuál era el SLA histórico para reclamos urgentes en la versión 1.0 derogada de 2025?
8. **R08 (Vigencia histórica · v1.0):** ¿Qué restricciones de compensación y canales de contacto existían en la política obsoleta v1.0 de 2025?
9. **R09 (Política vigente · Plan Bronce):** ¿Qué beneficio tengo autorizado para una inmobiliaria del Plan Bronce con fallas técnicas reiteradas?
10. **R10 (Reclamos Gold · Semántico):** Buscá reclamos de inmobiliarias que mencionen problemas de facturación, cobros indebidos o errores en la factura.

**2 preguntas negativas para evaluar abstención (`R11`–`R12`):**

11. **R11 (Fuera de corpus):** ¿Cuál es el salario bruto mensual y el bono anual de los ejecutivos de Cuentas y Retención de Properati?
12. **R12 (Fuera de alcance/país):** ¿Qué comisión inmobiliaria y qué impuesto municipal aplica Properati para la venta de campos rurales en Uruguay?


## 10. Agente Copiloto de Retención · Entrega 5

### Solución construida e integración completa (E0 → E5)

Para resolver el problema original de la Entrega 0 —ayudar a los encargados de **Cuentas y Retención** a priorizar sus llamadas matutinas (hasta 10 por ejecutivo y día) y preparar cada contacto— implementamos el **Agente Copiloto de Retención** ([`src/agents/`](src/agents/)), que integra las cuatro entregas anteriores respetando el principio *«Do not use an agent when a function will do»*:

- **Funciones deterministas:** `generar_agenda_priorizada` (ventana operativa de reclamos abiertos + últimos 90 días alineada a E2/E3, con opción `mostrar_todas=True`) y `obtener_ficha_inmobiliaria` (ficha integral + alertas NLP de E3).
- **Herramientas dinámicas de E4:** `consultar_datos_gold_sql` (Text-to-SQL seguro en 4 capas), `buscar_reclamos_rag` (RAG híbrido sobre `gold.fact_reclamo.texto`) y `consultar_protocolo_retencion` (RAG híbrido con control de vigencia sobre `gold.corpus_protocolo_retencion`, ya alineado a los planes reales **`Premium`**, **`Profesional`** y **`Básico`**).
- **Capacidades agénticas y controles:** bucle Function Calling nativo sobre Gemini, memoria conversacional multi-turno, tope `max_pasos=6`, guardrail determinista de **solo lectura / Human-in-the-Loop** (bloquea envío de correos o edición de CRM), observabilidad interna completa y generación de **texto sugerido para la llamada**.
- **Chatbot web local:** disponible mediante `python -m src.agents.web.app` ([`src/agents/web/`](src/agents/web/)) con mascota personalizada, selector de modelos Gemini verificados y lenguaje limpio orientado a usuarios de negocio.

### Evaluación y documentación final

- **Notebook Databricks:** [`notebooks/E5-agentes/01_evaluacion_agente.py`](notebooks/E5-agentes/01_evaluacion_agente.py) evaluado sobre el benchmark de 10 casos ([`docs/e5/casos_agente.json`](docs/e5/casos_agente.json)).
- **Resultados verificados (Local SQLite y Databricks `workspace.gold`):** **10/10 casos aprobados (100%)**, **100% Tool Routing Accuracy**, **100% Guardrail Accuracy**, **100% limpieza UX** y **42/42 pruebas automatizadas en verde**.
- **Informe detallado:** arquitectura, comparativa local vs. Databricks y análisis de los 4 errores reales resueltos en [`agente.md`](agente.md).
