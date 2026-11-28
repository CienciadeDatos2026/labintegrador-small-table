# Databricks notebook source
# MAGIC %md
# MAGIC ## 01 · Preprocesamiento y representaciones de los reclamos
# MAGIC
# MAGIC Juntamos los reclamos por inmobiliaria y fecha de corte. Después convertimos los mensajes en números de dos maneras, con reglas por tema y con TF-IDF.

# COMMAND ----------
# MAGIC %md
# MAGIC ## 1. Cargar los reclamos limpios
# MAGIC
# MAGIC Ejecutamos `00_adquisicion_limpieza` con `%run` para tener los reclamos limpios disponibles en este notebook.

# COMMAND ----------
# MAGIC %run ./00_adquisicion_limpieza

# COMMAND ----------
# MAGIC %md
# MAGIC ## 2. Reconstruir el panel de E2
# MAGIC
# MAGIC Volvimos a armar el panel de E2. Cada fila representa una inmobiliaria en una fecha de corte y tiene las variables de E2 y una etiqueta que indica si la cuenta se dio de baja en los 30 días siguientes.

# COMMAND ----------

from pathlib import Path
import sys
import time
import unicodedata

from pyspark.sql.window import Window
from pyspark.ml import Pipeline
from pyspark.ml.feature import CountVectorizer, IDF, NGram, RegexTokenizer, StopWordsRemover

fecha_fin = globals().get("fecha_fin", "2026-07-31")
horizonte = globals().get("horizonte", 30)
dias_validacion = globals().get("dias_validacion", 30)
ventana_texto = globals().get("ventana_texto", 90)

inicio = Path.cwd()
for candidato in (inicio, *inicio.parents):
    if (candidato / "src" / "features" / "features.py").is_file():
        ruta_src = str(candidato / "src")
        if ruta_src not in sys.path:
            sys.path.insert(0, ruta_src)
        break
else:
    raise FileNotFoundError("No se encuentra src/features/features.py; revisar la sincronización en Databricks.")

from features.features import FEATURES, build_daily_panel
from models.models import temporal_split

panel, diagnostico = build_daily_panel(
    spark, catalogo, observation_end=fecha_fin, horizon_days=horizonte
)
print("Diagnóstico del panel E2:", diagnostico)
if diagnostico.get("fin_observacion_inferido"):
    raise ValueError("La fecha de observación quedó inferida; completar e3_fecha_fin_observacion.")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 3. Crear el texto disponible en cada corte
# MAGIC
# MAGIC Para cada cuenta juntamos los reclamos de los últimos 90 días, incluido el día del corte. Dentro de esa ventana usamos una sola copia de cada texto idéntico, aunque el conteo conserva los reclamos distintos. Si la cuenta no tiene texto, conservamos su fila con texto vacío.
# MAGIC
# MAGIC Antes de explorar los mensajes, separamos las fechas de entrenamiento y validación con la misma función que usamos en E2.

# COMMAND ----------

panel_alias = panel.select("id_inmobiliaria", "corte").alias("p")
reclamos_alias = reclamos_texto.alias("r")
ventana_cond = (
    (F.col("p.id_inmobiliaria") == F.col("r.id_inmobiliaria"))
    & (F.col("r.fecha_reclamo") >= F.date_sub(F.col("p.corte"), ventana_texto - 1))
    & (F.col("r.fecha_reclamo") <= F.col("p.corte"))
)

textos_por_corte = (
    panel_alias.join(reclamos_alias, ventana_cond, "left")
    .groupBy(F.col("p.id_inmobiliaria").alias("id_inmobiliaria"), F.col("p.corte").alias("corte"))
    .agg(
        F.array_join(F.sort_array(F.collect_set(F.col("r.texto_mascarado"))), " ").alias("texto_90d_mostrable"),
        F.sort_array(F.collect_set(F.col("r.texto_modelo"))).alias("mensajes_90d_modelo"),
        F.countDistinct(F.col("r.id_reclamo")).alias("reclamos_con_texto_90d"),
    )
    .withColumn("texto_90d_modelo", F.array_join("mensajes_90d_modelo", " "))
)

train_base, validation_base, split_info = temporal_split(
    panel, horizon_days=horizonte, validation_days=dias_validacion
)
print("Partición temporal reservada antes de explorar texto:", split_info)
if train_base is None or validation_base is None:
    raise ValueError(f"No se puede comparar E3 con E2: {split_info}")

def adjuntar_texto(datos):
    return datos.join(textos_por_corte, ["id_inmobiliaria", "corte"], "left").fillna({
        "texto_90d_mostrable": "",
        "texto_90d_modelo": "",
        "reclamos_con_texto_90d": 0,
    })


train_texto = adjuntar_texto(train_base)
validation_texto = adjuntar_texto(validation_base)

# COMMAND ----------
# MAGIC %md
# MAGIC ## 4. Mostrar los textos que realmente entran al análisis
# MAGIC
# MAGIC Mostramos hasta cuatro ejemplos de entrenamiento por grupo, según si la cuenta se dio de baja o siguió activa durante los 30 días siguientes. Cada fila incluye el corte, cuántos reclamos aportaron texto y un extracto con los datos detectados enmascarados.

# COMMAND ----------

ejemplos_texto = (
    train_texto
    .filter(F.length(F.trim("texto_90d_mostrable")) > 0)
    .withColumn("_orden", F.xxhash64("id_inmobiliaria", "corte"))
    .withColumn(
        "_ejemplo_n",
        F.row_number().over(Window.partitionBy("label_baja_30d").orderBy("_orden", "id_inmobiliaria", "corte")),
    )
    .filter(F.col("_ejemplo_n") <= 4)
    .select(
        "corte", "id_inmobiliaria", "label_baja_30d", "reclamos_con_texto_90d",
        F.substring("texto_90d_mostrable", 1, 1200).alias("texto_reclamos_90d_enmascarado"),
    )
    .orderBy("label_baja_30d", "corte", "id_inmobiliaria")
)
display(ejemplos_texto)

# COMMAND ----------
# MAGIC %md
# MAGIC ## 5. Convertir temas en indicadores
# MAGIC
# MAGIC Buscamos expresiones relacionadas con baja, facturación o tarifas, consultas, demoras de Soporte y urgencia. Creamos una columna por tema. Ponemos `1` si aparece alguna expresión del tema y `0` si no aparece. Aplicamos las mismas reglas en entrenamiento y validación.

# COMMAND ----------
patrones_tema = {
    "menciona_intencion_baja": r"\b(baja|cancel\w*|dar(me|nos|se)? de baja|dejar el portal|no seguir)\b",
    "menciona_facturacion_tarifa": r"\b(factur\w*|factura|cobro|cobrar|tarifa|precio|plan)\b",
    "menciona_calidad_consultas": r"\b(consult\w*|contacto\w*|lead\w*|prospect\w*|datos de contacto|no sirven)\b",
    "menciona_demora_soporte": r"\b(sin respuesta|no respond\w*|no contest\w*|demora|tardan|hace dias|llevo dias|semana sin)\b",
    "menciona_urgencia_explicita": r"\b(urgente|hoy|inmediato|a la brevedad|antes de manana)\b",
}


features_tema = list(patrones_tema)

def agregar_reglas(datos):
    for nombre_feature, patron in patrones_tema.items():
        datos = datos.withColumn(
            nombre_feature,
            F.when(F.col("texto_90d_modelo").rlike(patron), 1.0).otherwise(0.0),
        )
    return datos


train_texto = agregar_reglas(train_texto)
validation_texto = agregar_reglas(validation_texto)

# COMMAND ----------
# MAGIC %md
# MAGIC ## 6. Explorar la disponibilidad y longitud del texto
# MAGIC
# MAGIC En entrenamiento, comparamos cuántas filas tienen texto y qué tan largos son los mensajes agrupados, según si después hubo una baja. Mostramos el promedio y la mediana de la longitud. Una fila sin texto cuenta como cero caracteres.

# COMMAND ----------

panel_texto_reglas = (
    train_texto
    .withColumn("texto_chars_90d", F.length("texto_90d_modelo"))
    .withColumn("resultado_30d", F.when(F.col("label_baja_30d") == 1, "baja_en_30d").otherwise("sin_baja_en_30d"))
)

resumen_longitud = (
    panel_texto_reglas.groupBy("resultado_30d")
    .agg(
        F.count("*").alias("observaciones_inmobiliaria_corte"),
        F.sum(F.when(F.col("texto_chars_90d") > 0, 1).otherwise(0)).alias("con_texto"),
        F.round(F.avg("texto_chars_90d"), 1).alias("largo_medio_caracteres"),
        F.expr("percentile_approx(texto_chars_90d, 0.5)").alias("mediana_caracteres"),
        F.round(F.avg("reclamos_con_texto_90d"), 3).alias("reclamos_textuales_90d_promedio"),
    ).orderBy("resultado_30d")
)
display(resumen_longitud)

# COMMAND ----------
# MAGIC %md
# MAGIC ### 6.1. Contar palabras frecuentes por grupo
# MAGIC
# MAGIC Separamos el texto en palabras y quitamos palabras comunes del español. Mostramos las 15 palabras más frecuentes de cada grupo en entrenamiento. Contamos cada aparición, así que un reclamo puede sumar más de una vez si aparece en varias ventanas diarias.

# COMMAND ----------

def quitar_tildes(palabra):
    return "".join(
        caracter for caracter in unicodedata.normalize("NFD", palabra.lower())
        if unicodedata.category(caracter) != "Mn"
    )


stopwords_es = {quitar_tildes(p) for p in StopWordsRemover.loadDefaultStopWords("spanish")}
stopwords_es.update({"properati", "portal", "hola", "buenos", "dias", "buenas", "saludos"})
tokens = RegexTokenizer(
    inputCol="texto_90d_modelo", outputCol="_tokens", pattern=r"\W+", minTokenLength=3, gaps=True,
).transform(panel_texto_reglas)
tokens = StopWordsRemover(
    inputCol="_tokens", outputCol="_tokens_utiles", stopWords=sorted(stopwords_es)
).transform(tokens)

frecuencias = (
    tokens.select("resultado_30d", F.explode("_tokens_utiles").alias("termino"))
    .filter(F.length("termino") >= 3)
    .groupBy("resultado_30d", "termino").count()
)
orden_terminos = Window.partitionBy("resultado_30d").orderBy(F.desc("count"), F.asc("termino"))
terminos_frecuentes = (
    frecuencias.withColumn("_n", F.row_number().over(orden_terminos))
    .filter(F.col("_n") <= 15)
    .select("resultado_30d", "termino", F.col("count").alias("frecuencia_en_ventanas"))
    .orderBy("resultado_30d", F.desc("frecuencia_en_ventanas"), "termino")
)
display(terminos_frecuentes)

# COMMAND ----------
# MAGIC %md
# MAGIC ### 6.2. Buscar expresiones frecuentes por grupo
# MAGIC
# MAGIC Buscamos pares de palabras consecutivas dentro de cada reclamo. Descartamos los pares hechos solo de palabras comunes y conservamos «no» y «sin» porque cambian el sentido. Cada expresión cuenta una sola vez por inmobiliaria y corte. Mostramos las 15 más frecuentes de cada grupo y qué porcentaje de todas las filas de ese grupo las menciona.

# COMMAND ----------

mensajes_entrenamiento = panel_texto_reglas.select(
    "resultado_30d", "id_inmobiliaria", "corte",
    F.explode("mensajes_90d_modelo").alias("_mensaje"),
)
palabras_mensaje = RegexTokenizer(
    inputCol="_mensaje", outputCol="_palabras", pattern=r"\p{L}+", gaps=False,
).transform(mensajes_entrenamiento)
pares_mensaje = NGram(n=2, inputCol="_palabras", outputCol="_pares").transform(palabras_mensaje)

palabras_comunes = sorted(stopwords_es - {"no", "sin", "nunca", "tampoco"})
pares_por_corte = (
    pares_mensaje.select(
        "resultado_30d", "id_inmobiliaria", "corte",
        F.explode("_pares").alias("expresion"),
    )
    .filter(
        ~F.split("expresion", " ")[0].isin(palabras_comunes)
        | ~F.split("expresion", " ")[1].isin(palabras_comunes)
    )
    .distinct()
)
orden_expresiones = Window.partitionBy("resultado_30d").orderBy(
    F.desc("ventanas_con_expresion"), F.asc("expresion")
)
expresiones_frecuentes = (
    pares_por_corte.groupBy("resultado_30d", "expresion")
    .agg(F.count("*").alias("ventanas_con_expresion"))
    .withColumn("puesto", F.row_number().over(orden_expresiones))
    .filter(F.col("puesto") <= 15)
    .join(resumen_longitud.select("resultado_30d", "observaciones_inmobiliaria_corte"), "resultado_30d")
    .withColumn(
        "porcentaje_del_grupo",
        F.round(100.0 * F.col("ventanas_con_expresion") / F.col("observaciones_inmobiliaria_corte"), 2),
    )
    .select("resultado_30d", "puesto", "expresion", "ventanas_con_expresion", "porcentaje_del_grupo")
    .orderBy("resultado_30d", "puesto")
)
display(expresiones_frecuentes)

# COMMAND ----------
# MAGIC %md
# MAGIC ### 6.3. Comparar temas por grupo y por mes
# MAGIC
# MAGIC Calculamos qué proporción de las filas de entrenamiento menciona cada tema. Primero comparamos las filas con baja y sin baja. Después mostramos cómo cambian las menciones y la proporción de bajas según el mes de corte.

# COMMAND ----------

temas_por_clase = panel_texto_reglas.groupBy("resultado_30d").agg(
    *[F.round(F.avg(F.col(c)), 4).alias(c) for c in features_tema]
).orderBy("resultado_30d")
display(temas_por_clase)

tendencia_mensual = (
    panel_texto_reglas.withColumn("mes_corte", F.date_format("corte", "yyyy-MM"))
    .groupBy("mes_corte")
    .agg(
        F.count("*").alias("observaciones_inmobiliaria_corte"),
        F.round(F.avg(F.col("label_baja_30d")), 4).alias("proporcion_baja_30d"),
        *[F.round(F.avg(F.col(c)), 4).alias(c) for c in features_tema],
    ).orderBy("mes_corte")
)
display(tendencia_mensual)

# COMMAND ----------
# MAGIC %md
# MAGIC ## 7. Construir los vectores TF-IDF
# MAGIC
# MAGIC Aprendimos un vocabulario de hasta 1.000 palabras con los textos de entrenamiento. Cada palabra recibe un peso según cuánto aparece en la ventana de la cuenta y qué tan común es en entrenamiento. Usamos el mismo vocabulario y los mismos pesos aprendidos para preparar validación. Al final mostramos una parte del vocabulario.

# COMMAND ----------

inicio_representacion_tfidf = time.perf_counter()
stopwords_tfidf = sorted(stopwords_es | {"email", "telefono", "url", "nombre"})
pipeline_representacion_tfidf = Pipeline(stages=[
    RegexTokenizer(
        inputCol="texto_90d_modelo", outputCol="_tokens_crudos",
        pattern=r"\W+", minTokenLength=3, gaps=True,
    ),
    StopWordsRemover(inputCol="_tokens_crudos", outputCol="_tokens_tfidf", stopWords=stopwords_tfidf),
    CountVectorizer(
        inputCol="_tokens_tfidf", outputCol="_tf",
        vocabSize=1000, minDF=5.0, maxDF=0.95,
    ),
    IDF(inputCol="_tf", outputCol="_tfidf"),
])
representacion_tfidf = pipeline_representacion_tfidf.fit(train_texto)
train_tfidf = representacion_tfidf.transform(train_texto)
validation_tfidf = representacion_tfidf.transform(validation_texto)
segundos_representacion_tfidf = time.perf_counter() - inicio_representacion_tfidf

cv_model = next(s for s in representacion_tfidf.stages if s.__class__.__name__ == "CountVectorizerModel")
terminos_vocabulario = cv_model.vocabulary[:50]
print("Primeros términos del vocabulario TF-IDF (ordenados por frecuencia en entrenamiento):")
display(spark.createDataFrame([(i + 1, t) for i, t in enumerate(terminos_vocabulario)], ["orden", "termino"]))
