# Informe del Asistente de Datos · Entrega 4 (Text-to-SQL + RAG)

**Equipo:** Small-Table  
**Situación:** 7 · Reclamos urgentes de inmobiliarias (Área de Cuentas y Retención · Properati Argentina)  
**Rama de desarrollo:** `e4`  
**Modelo LLM utilizado:** Google Gemini (`gemini-3.1-flash-lite`) vía cliente HTTP propio sin dependencias externas ([`src/text_to_sql/cliente_llm.py`](src/text_to_sql/cliente_llm.py))

---

## 1. Enfoque elegido y arquitectura dual

Para la Entrega 4 implementamos un **enfoque dual y complementario (Text-to-SQL + RAG)** pensado como herramienta interna para los **encargados de Cuentas y Retención** (no como chatbot de cara al cliente final) y como base directa de las herramientas que orquestará el agente de la **Entrega 5**:

1. **Text-to-SQL sobre la capa Gold (Macro / Cuantitativo):** permite responder preguntas analíticas en lenguaje natural sobre el esquema estrella (`fact_reclamo`, `fact_consulta` y sus 5 dimensiones conformadas en `workspace.gold`) sin requerir conocimiento de SQL ni claves subrogadas (`*_sk`).
2. **RAG sobre `fact_reclamo.texto` + Protocolo de Retención (Micro / Cualitativo y Normativo):** recupera evidencia textual de los **5.285 reclamos reales** enriquecidos con metadata de cliente (`id_inmobiliaria`, `razon_social`, `plan`, `prioridad`, `categoria`, `fecha`) y la complementa con políticas internas acotadas con **control estricto de vigencia temporal** (`v2.0 vigente` vs `v1.0 obsoleta`).

```mermaid
flowchart TD
    User["Encargado de Cuentas y Retención"] --> Q{"Tipo de necesidad"}
    
    Q -->|Métricas, rankings y cruces| SQL["Asistente Text-to-SQL\n(src/text_to_sql/)"]
    Q -->|Motivos de queja y reglas| RAG["Asistente RAG\n(src/rag/)"]
    
    SQL --> Contrato["Contrato Gold + Muestreo Dinámico\n(docs/gold/contrato_text_to_sql.json)"]
    SQL --> Seg["Seguridad SQL en 4 Capas\n(src/text_to_sql/seguridad.py)"]
    Seg --> GoldTablas[("Databricks Unity Catalog\nworkspace.gold.*\n(7 tablas dimensionales)")]
    
    RAG --> Rec["Recuperador Híbrido (RRF)\nBM25 + TF-IDF Coseno\n+ Filtros de Metadata y Vigencia"]
    Rec --> GoldCorpus[("Databricks Unity Catalog\ngold.fact_reclamo.texto (5.285)\ngold.corpus_protocolo_retencion (10)")]
    
    GoldTablas --> LLM["Gemini 3.1 Flash Lite\n(cliente_llm.py)"]
    GoldCorpus --> LLM
    LLM --> Resp["Respuesta Ejecutiva Fundamentada\n(Citas / SQL auditable / Abstención)"]
```

---

## 2. Transparencia sobre el protocolo sintético e integración Medallion

Dado que el paquete de fuentes provisto no incluía un manual interno de políticas comerciales de retención y amparados en la pauta de la consigna (*"Pueden sumar otros textos de su situación si los justifican"*), el equipo construyó el documento [`docs/rag/protocolo_retencion.md`](docs/rag/protocolo_retencion.md).

- **Aclaración explícita:** se trata de una **suposición de trabajo sintetizada con asistencia de Inteligencia Artificial (IA)**, acotada a las **3 situaciones críticas de mayor impacto** del área: SLAs de atención urgente (`24hs`), topes de descuentos/avisos destacados por plan y congelamiento tarifario / notas de crédito.
- **Reproducibilidad y paso completo por capas Medallion:** para cumplir con el requisito de arquitectura de datos del laboratorio, el corpus cuenta con un script generador determinista y atraviesa las mismas 3 capas que el resto de las fuentes dentro de [`src/medallion/`](src/medallion/):
  - **Generador reproducible:** [`src/rag/generar_protocolo.py`](src/rag/generar_protocolo.py) (genera las 10 secciones: `v2.0 vigente` de 2026 y `v1.0 obsoleta` de 2025).
  - **Bronze:** [`src/medallion/bronze/protocolo.py`](src/medallion/bronze/protocolo.py) $\rightarrow$ `workspace.bronze.protocolo_retencion_raw` (10 filas).
  - **Silver:** [`src/medallion/silver/protocolo.py`](src/medallion/silver/protocolo.py) $\rightarrow$ `workspace.silver.protocolo_retencion` (10 filas limpias, deduplicadas y con `vigencia` normalizada).
  - **Gold:** [`src/medallion/gold/pipeline.py`](src/medallion/gold/pipeline.py) $\rightarrow$ `workspace.gold.corpus_protocolo_retencion` (10 chunks finales listos para RAG).

---

## 3. Contrato Gold, muestreo dinámico y seguridad SQL (`01_contrato_y_seguridad_sql.py`)

### 3.1 Contrato de datos y muestreo en vivo
El contrato versionado ([`docs/gold/contrato_text_to_sql.json`](docs/gold/contrato_text_to_sql.json)) define tablas, granos, claves `PK/FK`, glosario de negocio (cuenta activa, reclamo abierto, baja posterior, regla anti-producto cartesiano con CTEs) y reglas SQL. Al ejecutarse [`notebooks/E4-text-to-sql-rag/01_contrato_y_seguridad_sql.py`](notebooks/E4-text-to-sql-rag/01_contrato_y_seguridad_sql.py) sobre `workspace.gold` se verificó:

- **Rango calendario (`dim_fecha`):** `2025-04-10` a `2026-08-30` (`493` filas).
- **Conteos reales muestreados en Databricks:**

| Tabla Gold | Filas | Rol en el modelo |
| :--- | ---: | :--- |
| `fact_consulta` | 929.429 | Hecho de consultas de compradores |
| `fact_reclamo` | 5.285 | Hecho de reclamos de inmobiliarias (incluye `texto`) |
| `dim_inmobiliaria` | 2.508 | Dimensión de cuentas (SCD2 con `es_actual`, plan y tarifa ARS) |
| `dim_fecha` | 493 | Dimensión calendario |
| `dim_canal` | 7 | Canales de contacto |
| `dim_categoria_reclamo` | 7 | Categorías de reclamo |
| `dim_prioridad` | 3 | Prioridades asignadas por Soporte |
| `corpus_protocolo_retencion` | 10 | Corpus normativo Gold para RAG (v2.0 vigente + v1.0 obsoleta) |

### 3.2 Seguridad SQL en 4 capas ([`src/text_to_sql/seguridad.py`](src/text_to_sql/seguridad.py))
Toda consulta generada por el LLM pasa obligatoriamente por `validar_sql()` antes de tocar Spark:
1. **Sentencia única:** rechaza `;` internos para evitar inyección multi-sentencia.
2. **Solo lectura estricta:** exige inicio con `SELECT` o `WITH ... SELECT` y bloquea DDL/DML (`DROP`, `DELETE`, `UPDATE`, `INSERT`, `MERGE`, `ALTER`, `CREATE`, `TRUNCATE`, `GRANT`, `SET`, etc.).
3. **Lista blanca de tablas Gold:** únicamente admite referencias totalmente calificadas `<catalogo>.gold.<tabla_contrato>` (bloquea `bronze`, `silver`, `system` o tablas sin calificar).
4. **Acotamiento obligatorio de filas:** inyecta `LIMIT 100` si falta y recorta cualquier `LIMIT > 100`.

Resultado verificado en Databricks (`01_contrato_y_seguridad_sql.py`):
- Consulta válida sin `LIMIT` $\rightarrow$ **Aprobada** (inyecta `LIMIT 100`).
- Consulta con `LIMIT 5000` $\rightarrow$ **Aprobada** (acota a `LIMIT 100`).
- `DROP TABLE workspace.gold.fact_reclamo` $\rightarrow$ **Bloqueada** (no inicia con `SELECT`/`WITH`, palabra reservada `DROP`).
- `SELECT 1 ...; DELETE FROM ...` $\rightarrow$ **Bloqueada** (multi-sentencia `;` y palabra reservada `DELETE`).
- `SELECT * FROM workspace.silver.reclamos` $\rightarrow$ **Bloqueada** (`Acceso denegado: solo se permiten tablas en 'workspace.gold'`).

Para la evaluación de cierre del 29 de noviembre de 2026 se configuró la identidad dedicada `small-table-e4-text-to-sql-reader`. La verificación de Unity Catalog confirmó `USE CATALOG` sobre `workspace`, `USE SCHEMA` sobre `workspace.gold` y `SELECT` sobre las siete tablas del contrato. La identidad carece de roles administrativos y de permisos de escritura sobre esos objetos. La sesión Spark verificó la identidad activa mediante `current_user()` antes de ejecutar las consultas.

---

## 4. Evaluación real de Text-to-SQL (`02_evaluacion_text_to_sql.py`)

La corrida inicial evaluó [`AsistenteTextToSQL`](src/text_to_sql/asistente.py) contra el benchmark de **15 preguntas** ([`docs/e4/preguntas_sql.json`](docs/e4/preguntas_sql.json)), que incluye las **5 preguntas de gerencia** (`Q01`–`Q05`) y 10 consultas operativas/analíticas (`Q06`–`Q15`), sobre `workspace.gold`.

### 4.1 Resumen de métricas

| Métrica | Resultado | Detalle |
| :--- | :---: | :--- |
| **Total de preguntas evaluadas** | **15** | 5 gerencia + 10 analíticas (baja, media y alta dificultad) |
| **Ejecución válida en Spark SQL** | **15 / 15 (100,0%)** | Cero errores de sintaxis, cero fallos de seguridad |
| **Éxito al 1er intento** | **15 / 15 (100,0%)** | No requirió agotar reintentos de autocorrección |
| **Coincidencia en cantidad de filas vs referencia** | **14 / 15 (93,3%)** | `Q03` devolvió 7 filas frente a las 8 de referencia |
| **Latencia mediana por consulta** | **~2,4 s** | Rango: `1,56 s` (`Q06`) a `23,96 s` (`Q05` sobre 929k filas) |

El **93,3 %** de esa corrida corresponde a la coincidencia en cantidad de filas. La revisión de `Q10` detectó valores incorrectos pese a que la cantidad de filas coincidía.

### 4.2 Evaluación de cierre por contenido de las filas

El 29 de noviembre de 2026 se volvieron a evaluar las 15 preguntas con Gemini 3.1 Flash Lite sobre `workspace.gold`, usando la identidad de solo lectura descrita en la sección 3.2. El [evaluador actualizado](notebooks/E4-text-to-sql-rag/02_evaluacion_text_to_sql.py) ejecutó ambas consultas con Spark en Databricks y comparó las filas en el cliente de Databricks Connect. La comparación considera todas las columnas y conserva los duplicados, independientemente del orden de las filas. Las columnas se alinean por nombre cuando coinciden los alias y por posición en los demás casos.

| Métrica | Resultado |
| --- | ---: |
| Ejecución válida en el primer intento | 15 / 15 (100,0 %) |
| Coincidencia en cantidad de filas | 14 / 15 (93,3 %) |
| **Coincidencia por contenido** | **5 / 15 (33,3 %)** |
| Latencia mediana por pregunta | 6,28 s |

Coincidieron `Q04`, `Q06`, `Q08`, `Q09` y `Q12`. Otras nueve preguntas, incluida `Q10`, devolvieron la cantidad esperada de filas y fallaron la comparación por contenido. `Q03` también difirió en la cantidad. El indicador de coincidencia exacta puede penalizar diferencias en las columnas devueltas, como omitir una columna adicional del SQL de referencia.

### 4.3 Ejemplo de salida ejecutiva de la corrida inicial (Demo `Q01`)
Ante *"¿Cuáles son las 10 inmobiliarias activas con más reclamos sin resolver, y qué plan y tarifa mensual pagan?"*, el asistente generó el SQL válido al 1er intento (`2.188 ms`), devolvió las **5 inmobiliarias activas** existentes con reclamos abiertos y aclaró honestamente que no existen 10 registros que cumplan la condición:
- *Estudio Gómez - Cabrera* (Profesional · \$180.000 · 1 reclamo abierto)
- *Silva & Díaz Negocios Inmobiliarios* (Básico · \$95.000 · 1 reclamo abierto)
- *Castro & Moreno Negocios Inmobiliarios* (Profesional · \$180.000 · 1 reclamo abierto)
- *Juárez & Medina Negocios Inmobiliarios* (Premium · \$330.000 · 1 reclamo abierto)
- *Inmobiliaria Flores* (Profesional · \$180.000 · 1 reclamo abierto)

### 4.4 Análisis de 3 errores de Text-to-SQL en la corrida inicial

Aunque todas las consultas corrieron sin error de Spark, la auditoría manual del SQL generado detectó **3 errores semánticos reales**:

1. **Error #1 (`Q03` · `INNER JOIN` en lugar de `LEFT JOIN` descarta reclamos sin categoría):**
   - *Síntoma:* devolvió **7 filas** frente a las **8 filas** de referencia (`coincide_n_filas = false`).
   - *Causa raíz:* el LLM generó `JOIN workspace.gold.dim_categoria_reclamo c ON r.categoria_sk = c.categoria_sk`, descartando silenciosamente los reclamos donde `categoria_sk IS NULL`.
   - *Mejora propuesta:* reforzar en `reglas_sql` del contrato que todo cruce con dimensiones opcionales (`dim_categoria_reclamo`, `dim_canal`, `dim_prioridad`) debe usar `LEFT JOIN` y `COALESCE(..., 'sin_categoria')`.
2. **Error #2 (`Q10` · Filtro `WHERE segundos_hasta_primera_respuesta IS NOT NULL` sesga `COUNT(*)`):**
   - *Síntoma:* la consulta devolvió las 2 filas esperadas (día hábil vs fin de semana), pero el conteo `total_consultas` excluyó todas las consultas sin responder.
   - *Causa raíz:* el modelo colocó `WHERE c.segundos_hasta_primera_respuesta IS NOT NULL` para proteger el cálculo del promedio, sin notar que `AVG()` en Spark SQL ya ignora valores nulos automáticamente.
   - *Mejora propuesta:* agregar una regla explícita en el contrato/prompt: *"No filtres `IS NOT NULL` en el `WHERE` global si la pregunta pide simultáneamente `COUNT(*)` total y `AVG()` de una métrica con nulos."*
3. **Error #3 (`Q12` y `Q04` · Condición de borde temporal `<` vs `<=` y subconsulta sin `es_actual = true`):**
   - *Síntoma:* en `Q12` el LLM escribió `f.fecha < i.fecha_baja` (excluyendo reclamos registrados el mismo día de la baja, cuando la regla de negocio define `fecha_baja >= fecha_reclamo`). Además, en `Q04` tomó `(SELECT DISTINCT plan FROM dim_inmobiliaria)` sin filtrar `es_actual = true`.
   - *Mejora propuesta:* incluir un ejemplo *few-shot* en el glosario de `contrato_text_to_sql.json` con el operador `>=` exacto para baja posterior y reforzar la regla SCD2 en subconsultas derivadas.

---

## 5. Evaluación real del módulo RAG (`03_rag_reclamos_y_protocolo.py`)

Se indexaron **5.295 chunks** cargados 100% desde Gold (`10` de `workspace.gold.corpus_protocolo_retencion` + `5.285` de `workspace.gold.fact_reclamo.texto` con metadata de cliente) y se evaluaron contra el benchmark de **12 preguntas** ([`docs/e4/preguntas_rag.json`](docs/e4/preguntas_rag.json): 10 con ground truth + 2 negativas de abstención).

### 5.1 Comparativa de recuperadores (10 preguntas con ground truth)

| Recuperador | Preguntas evaluadas | Recall@3 | MRR@3 | Recall@5 | MRR@5 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **BM25** | 10 | **1,0000** | 0,8833 | **1,0000** | 0,8833 |
| **TF-IDF Coseno** | 10 | **1,0000** | 0,8833 | **1,0000** | 0,8833 |
| **Híbrido (RRF)** | 10 | **1,0000** | 0,8833 | **1,0000** | 0,8833 |

### 5.2 Verificación de control de vigencia, citas y abstención en vivo
- **Control de vigencia (`v2.0` vs `v1.0`):** ante preguntas sobre SLA vigente y descuento Plan Oro, el filtro por defecto `solo_vigentes=True` excluyó la versión derogada (`v1.0` de 2025: 72hs / 10%) y respondió correctamente **24 horas hábiles** y **hasta 30% de descuento por 3 a 6 meses**, citando `[proto_v2_10_faq, proto_v2_07_escalamiento]`.
- **Recuperación sobre reclamos reales (`fact_reclamo.texto`):** en `1.285 ms` recuperó y sintetizó reclamos reales citando IDs exactos (`[reclamo_RC-105040]` dudas sobre aumentos de suscripción, `[reclamo_RC-105251]` error en factura tipo B vs tipo A).
- **Prueba de abstención (`R11` · salario de ejecutivos):** `Abstención = True`, `Citas = []`, `Latencia = 600 ms` $\rightarrow$ respondió exactamente *"No cuento con información suficiente en los documentos recuperados para responder esta consulta."* sin alucinar cifras.

### 5.3 Análisis de 3 errores / limitaciones reales detectados en RAG

1. **Error #1 (Ruido por etiquetado de categoría en `fact_reclamo` durante la Demo 2):**
   - *Síntoma:* al consultar por problemas de *facturación o cobros*, 2 de los 4 chunks recuperados (`reclamo_RC-105032` y `reclamo_RC-105057`) describían *"duplicación de avisos al editarlos"*.
   - *Causa raíz:* al concatenar el encabezado de metadata (`Categoría: facturacion`) dentro del texto indexado, reclamos mal categorizados por Soporte recibieron puntaje léxico alto por la palabra `facturacion` pese a que el cuerpo del mensaje era técnico.
   - *Mejora propuesta:* indexar únicamente el texto libre del reclamo para el cálculo de similitud y mantener `categoria`, `plan` e `id_inmobiliaria` exclusivamente como filtros de metadata separados.
2. **Error #2 (Competencia entre sección FAQ y secciones detalladas reduciendo `MRR` a `0,8833`):**
   - *Síntoma:* aunque `Recall@3 = 1,0`, en preguntas de política normativa el chunk condensado `proto_v2_10_faq` desplazó al puesto #2 o #3 a las secciones detalladas (`3.1 SLAs` y `3.2 Matriz de Beneficios`).
   - *Causa raíz:* el bloque FAQ concentra en pocas palabras todos los términos frecuentes (`Plan Oro`, `30%`, `Urgente`, `24 horas`), obteniendo mayor densidad TF en BM25/TF-IDF que las secciones extensas con tablas.
   - *Mejora propuesta:* aplicar un *boost* por tipo de sección (priorizar secciones normativas principales sobre FAQ) o incorporar un *reranker* semántico/embeddings densos.
3. **Error #3 (Desalineación de nombres de planes entre el protocolo sintético y `gold.dim_inmobiliaria`):**
   - *Síntoma:* al cruzar las salidas reales de `02_evaluacion_text_to_sql.py` (donde los planes reales de las cuentas son **`Básico`**, **`Profesional`** y **`Premium`**) con el protocolo sintético (`Oro`, `Plata`, `Bronce`, `Básico`), aparece una discrepancia de nomenclatura.
   - *Causa raíz:* el protocolo sintético inicial se redactó antes de contrastar los valores distintos exactos de `dim_inmobiliaria.plan` en producción.
   - *Mejora propuesta (clave para Entrega 5):* actualizar `src/rag/generar_protocolo.py` y re-ejecutar el pipeline Medallion para alinear 1 a 1 los planes del protocolo con los valores reales de Gold (`Premium` $\leftrightarrow$ Oro, `Profesional` $\leftrightarrow$ Plata, `Básico` $\leftrightarrow$ Básico).

---

## 6. Pruebas automatizadas y reproducibilidad

El repositorio cuenta con **21 pruebas unitarias automatizadas** (`python -m unittest discover -s tests -v` $\rightarrow$ **21/21 OK**):
- [`tests/test_seguridad_sql.py`](tests/test_seguridad_sql.py): validación de las 4 capas de seguridad y de las 15 queries de referencia.
- [`tests/test_asistente_sql.py`](tests/test_asistente_sql.py): ciclo completo generación $\rightarrow$ seguridad $\rightarrow$ ejecución $\rightarrow$ autocorrección ante fallos de Spark/seguridad y carga de `.env`.
- [`tests/test_evaluacion_sql.py`](tests/test_evaluacion_sql.py) comprueba que una respuesta con la cantidad correcta de filas y valores incorrectos falle. También cubre duplicados, reordenamientos y equivalencia entre tipos numéricos.
- [`tests/test_rag.py`](tests/test_rag.py): separación de vigencia (`vigente`/`obsoleta`), filtrado por metadata de cliente, evaluación `Recall@3` en BM25/TF-IDF/Híbrido, abstención y generador reproducible del protocolo.

---

## 7. Puente hacia la Entrega 5 (Agente Copiloto de Retención)

Siguiendo el principio *«Do not use an agent when a function will do»* (Anthropic, 2024), la Entrega 4 deja construidas y validadas las herramientas atómicas que el agente de la Entrega 5 orquestará para ayudar al encargado a preparar su agenda matutina de llamadas:
- **Consultas repetitivas** $\rightarrow$ funciones SQL deterministas sobre `workspace.gold`.
- **Consultas analíticas ad-hoc** $\rightarrow$ `AsistenteTextToSQL` (con seguridad en 4 capas).
- **Contexto cualitativo y políticas** $\rightarrow$ `AsistenteRAG` sobre `gold.fact_reclamo.texto` (filtrado por `id_inmobiliaria`) y `gold.corpus_protocolo_retencion` (filtrado por `vigencia='vigente'`).
