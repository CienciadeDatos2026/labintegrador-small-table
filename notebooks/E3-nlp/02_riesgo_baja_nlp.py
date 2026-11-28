# Databricks notebook source
# MAGIC %md
# MAGIC # 02 · Reclamos como variables para priorizar riesgo de baja
# MAGIC
# MAGIC Queremos saber si leer los reclamos ayuda a elegir a qué inmobiliarias llamar primero. Comparamos el Random Forest de E2 con dos versiones que suman texto. Usamos reclamos de los últimos 90 días para ordenar cuentas según el riesgo de baja en los próximos 30 días.
# MAGIC
# MAGIC Al correr este notebook se ejecutan primero `00_adquisicion_limpieza` y `01_preprocesamiento_representaciones`.

# COMMAND ----------
# MAGIC %md
# MAGIC ## 1. Configurar la comparación
# MAGIC
# MAGIC Indicamos dónde están las tablas Silver, hasta qué fecha tenemos datos y cuántos días reservamos para validar. También fijamos cuántas cuentas priorizamos por día. Dejamos el horizonte de baja en 30 días y la ventana de texto en 90.

# COMMAND ----------


import time

from pyspark.sql import functions as F
from pyspark.sql.window import Window
from pyspark.ml import Pipeline
from pyspark.ml.classification import RandomForestClassifier
from pyspark.ml.feature import Imputer, VectorAssembler
from pyspark.ml.functions import vector_to_array

dbutils.widgets.text("e3_catalogo", "", "Catálogo de E1 (vacío: actual)")
dbutils.widgets.text("e3_fecha_fin_observacion", "2026-07-31", "Fin de observación YYYY-MM-DD")
dbutils.widgets.text("e3_horizonte_dias", "30", "Horizonte de baja")
dbutils.widgets.text("e3_dias_validacion", "30", "Días de validación")
dbutils.widgets.text("e3_k_priorizacion", "10", "Cuentas priorizadas por día")
dbutils.widgets.text("e3_ventana_texto_dias", "90", "Ventana de reclamos en días")

catalogo = dbutils.widgets.get("e3_catalogo").strip() or spark.catalog.currentCatalog()
fecha_fin = dbutils.widgets.get("e3_fecha_fin_observacion").strip()
horizonte = int(dbutils.widgets.get("e3_horizonte_dias"))
dias_validacion = int(dbutils.widgets.get("e3_dias_validacion"))
k = int(dbutils.widgets.get("e3_k_priorizacion"))
ventana_texto = int(dbutils.widgets.get("e3_ventana_texto_dias"))

if not fecha_fin:
    raise ValueError("Ingresar una fecha fin de observación comprobada; no usar una fecha inferida.")
if horizonte != 30 or ventana_texto != 90 or k <= 0:
    raise ValueError("La comparación E3 requiere horizonte de 30 días, ventana textual de 90 días y k positivo.")

print(f"Catálogo: {catalogo}")
print(f"Fin de observación: {fecha_fin}")
print(f"Ventana de reclamos: {ventana_texto} días")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 2. Preparar el texto
# MAGIC
# MAGIC Ejecutamos los notebooks anteriores con `%run`. Así quedan disponibles los datos de E2 y las dos versiones que agregan información de los reclamos.

# COMMAND ----------
# MAGIC %run ./01_preprocesamiento_representaciones

# COMMAND ----------
# MAGIC %md
# MAGIC ## 3. Confirmar la partición y cargar las métricas
# MAGIC
# MAGIC Mostramos las fechas y la cantidad de filas de entrenamiento y validación para poder compararlas con E2. También cargamos la misma función que usamos en E2 para calcular las métricas.

# COMMAND ----------
from models.models import metrics_at_k

print("Partición temporal de E2:", split_info)
print("Variables tabulares E2:", ", ".join(FEATURES))
print("Fechas entrenamiento:", train_base.agg(F.min("corte").alias("desde"), F.max("corte").alias("hasta")).first().asDict())
print("Fechas validación:", validation_base.agg(F.min("corte").alias("desde"), F.max("corte").alias("hasta")).first().asDict())
print("Filas entrenamiento / validación:", train_base.count(), validation_base.count())

# COMMAND ----------
# MAGIC %md
# MAGIC ## 4. Línea base: Random Forest de E2 sin texto
# MAGIC
# MAGIC Volvimos a entrenar el Random Forest con las siete variables de E2. Aprendimos las medianas en entrenamiento para completar valores faltantes y ordenamos las cuentas de validación por puntaje. Guardamos los resultados como referencia para medir qué aporta el texto.

# COMMAND ----------

def crear_rf_pipeline(columnas_adicionales=()):
    columnas_entrada = list(FEATURES) + list(columnas_adicionales)
    columnas_imputadas = [f"_e3_imp_{i}" for i, _ in enumerate(columnas_entrada)]
    return Pipeline(stages=[
        Imputer(inputCols=columnas_entrada, outputCols=columnas_imputadas, strategy="median"),
        VectorAssembler(inputCols=columnas_imputadas, outputCol="features", handleInvalid="error"),
        RandomForestClassifier(
            featuresCol="features", labelCol="label_baja_30d",
            numTrees=80, maxDepth=6, minInstancesPerNode=5, seed=42,
        ),
    ])


def puntuar_modelo(modelo, datos, nombre):
    predicciones = modelo.transform(datos).withColumn(
        "score_modelo", vector_to_array("probability")[1]
    )
    metricas, diario, top = metrics_at_k(predicciones, "score_modelo", k=k)
    return {
        "nombre": nombre, "model": modelo, "predictions": predicciones,
        "metrics": metricas, "daily": diario, "top_k": top,
    }


inicio_base = time.perf_counter()
modelo_e2_sin_texto = crear_rf_pipeline().fit(train_base)
base_e2 = puntuar_modelo(modelo_e2_sin_texto, validation_base, "Random Forest E2, sin texto")
segundos_e2 = time.perf_counter() - inicio_base
metricas_base = base_e2["metrics"]

print(f"Ajuste y evaluación del Random Forest de E2: {segundos_e2:.1f} s")
display(spark.createDataFrame([{
    "metodo": "Random Forest E2, sin texto",
    "precision_at_10_macro": metricas_base["precision_at_k_macro"],
    "recall_at_10_macro": metricas_base["recall_at_k_macro"],
    "dias_evaluados": metricas_base["dias_evaluados"],
    "positivos_en_cortes": metricas_base["positivos_en_cortes"],
}]))

# COMMAND ----------
# MAGIC %md
# MAGIC ## 5. Entrenar con reglas de texto y variables de E2
# MAGIC
# MAGIC Entrenamos otro Random Forest con las siete variables de E2 y los cinco indicadores de temas. Evaluamos la lista que genera en validación con las mismas métricas.

# COMMAND ----------

inicio_reglas = time.perf_counter()
modelo_reglas = crear_rf_pipeline(features_tema).fit(train_texto)
resultado_reglas = puntuar_modelo(modelo_reglas, validation_texto, "Random Forest E2 + reglas")
segundos_reglas = time.perf_counter() - inicio_reglas
print(f"Ajuste y evaluación de reglas: {segundos_reglas:.1f} s")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 6. Entrenar con TF-IDF y las variables de E2
# MAGIC
# MAGIC Entrenamos el Random Forest con las siete variables de E2 y el vector TF-IDF. Calculamos las métricas en las mismas fechas de validación e incluimos el tiempo de preparar TF-IDF en el tiempo de esta variante.

# COMMAND ----------
columnas_imputadas_tfidf = [f"_e3_tfidf_imp_{i}" for i, _ in enumerate(FEATURES)]

pipeline_tfidf = Pipeline(stages=[
    Imputer(inputCols=list(FEATURES), outputCols=columnas_imputadas_tfidf, strategy="median"),
    VectorAssembler(
        inputCols=columnas_imputadas_tfidf + ["_tfidf"],
        outputCol="features", handleInvalid="error",
    ),
    RandomForestClassifier(
        featuresCol="features", labelCol="label_baja_30d",
        numTrees=80, maxDepth=6, minInstancesPerNode=5, seed=42,
    ),
])

inicio_tfidf = time.perf_counter()
modelo_tfidf = pipeline_tfidf.fit(train_tfidf)
resultado_tfidf = puntuar_modelo(modelo_tfidf, validation_tfidf, "Random Forest E2 + TF-IDF")
segundos_tfidf = segundos_representacion_tfidf + (time.perf_counter() - inicio_tfidf)
print(f"Ajuste y evaluación TF-IDF: {segundos_tfidf:.1f} s")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 7. Comparar con E2 usando la misma partición y métricas
# MAGIC
# MAGIC Comparamos las tres listas diarias. `precision@10` dice qué parte de las diez cuentas elegidas terminó dándose de baja. `recall@10` dice qué parte de las bajas quedó entre esas diez cuentas. Mostramos la diferencia frente a E2 en puntos porcentuales y elegimos la variante con texto de mayor recall para revisar sus casos.

# COMMAND ----------

resultados = {
    "E2 · sin texto": {"metrics": metricas_base, "segundos": segundos_e2},
    "E2 + reglas": {"metrics": resultado_reglas["metrics"], "segundos": segundos_reglas},
    "E2 + TF-IDF": {"metrics": resultado_tfidf["metrics"], "segundos": segundos_tfidf},
}

filas_comparacion = []
for nombre, resultado in resultados.items():
    m = resultado["metrics"]
    p = float(m["precision_at_k_macro"])
    r = float(m["recall_at_k_macro"])
    filas_comparacion.append({
        "representacion": nombre,
        "precision_at_10_macro": p,
        "precision_delta_pp_vs_e2": 0.0 if nombre == "E2 · sin texto" else 100.0 * (p - float(metricas_base["precision_at_k_macro"])),
        "recall_at_10_macro": r,
        "recall_delta_pp_vs_e2": 0.0 if nombre == "E2 · sin texto" else 100.0 * (r - float(metricas_base["recall_at_k_macro"])),
        "dias_evaluados": m["dias_evaluados"],
        "positivos_en_cortes": m["positivos_en_cortes"],
        "segundos_ajuste_y_evaluacion": round(resultado["segundos"], 1),
    })
display(spark.createDataFrame(filas_comparacion).orderBy(F.desc("recall_at_10_macro")))

mejor_texto_nombre = max(
    ["E2 + reglas", "E2 + TF-IDF"],
    key=lambda nombre: resultados[nombre]["metrics"]["recall_at_k_macro"] or -1,
)
mejor_texto = resultado_reglas if mejor_texto_nombre == "E2 + reglas" else resultado_tfidf
print(f"Representación textual elegida para revisar errores (por recall@{k}): {mejor_texto_nombre}")
print("La elección aplica a este bloque temporal; una diferencia pequeña no prueba estabilidad ni causalidad.")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 8. Casos donde el texto ayudó o confundió el ranking
# MAGIC
# MAGIC Buscamos cuentas que quedaron fuera de las primeras diez en E2 y entraron al sumar texto. Si después se dieron de baja, el cambio ayudó a detectarlas. Si siguieron activas durante el horizonte evaluado, fueron falsas alarmas. Si no encontramos falsas alarmas nuevas, mostramos otras de la lista con texto.
# MAGIC
# MAGIC Mostramos hasta cinco casos por grupo con sus puestos, puntajes y un extracto enmascarado. Los ejemplos ayudan a ver qué escribió cada cuenta y cómo cambió su puesto.

# COMMAND ----------

def agregar_puesto(df, score_col, puesto_col):
    w = Window.partitionBy("corte").orderBy(
        F.col(score_col).desc(), F.col("reclamos_30d").desc(), F.col("id_inmobiliaria").asc()
    )
    return df.withColumn(puesto_col, F.row_number().over(w))


base_rank = agregar_puesto(base_e2["predictions"], "score_modelo", "puesto_e2").select(
    "id_inmobiliaria", "corte", "label_baja_30d", "puesto_e2", F.col("score_modelo").alias("score_e2")
)
texto_rank = agregar_puesto(mejor_texto["predictions"], "score_modelo", "puesto_texto").select(
    "id_inmobiliaria", "corte", "label_baja_30d", "puesto_texto", F.col("score_modelo").alias("score_texto"),
    "texto_90d_mostrable", "reclamos_30d", *features_tema
)
comparacion_puestos = base_rank.join(texto_rank, ["id_inmobiliaria", "corte", "label_baja_30d"], "inner")

ayudo = (
    comparacion_puestos.filter(
        (F.col("label_baja_30d") == 1) & (F.col("puesto_e2") > k) & (F.col("puesto_texto") <= k)
    )
    .withColumn("mejora_puesto", F.col("puesto_e2") - F.col("puesto_texto"))
    .withColumn("_rn", F.row_number().over(Window.partitionBy("id_inmobiliaria").orderBy(F.desc("mejora_puesto"), F.asc("corte"))))
    .filter(F.col("_rn") == 1)
    .select("corte", "id_inmobiliaria", "puesto_e2", "puesto_texto", "score_e2", "score_texto", "reclamos_30d", *features_tema,
            F.substring("texto_90d_mostrable", 1, 1200).alias("texto_90d_enmascarado"))
    .orderBy("puesto_texto", "corte")
)

falsas_nuevas = (
    comparacion_puestos.filter(
        (F.col("label_baja_30d") == 0) & (F.col("puesto_e2") > k) & (F.col("puesto_texto") <= k)
    )
    .withColumn("mejora_puesto", F.col("puesto_e2") - F.col("puesto_texto"))
    .withColumn("_rn", F.row_number().over(Window.partitionBy("id_inmobiliaria").orderBy(F.desc("mejora_puesto"), F.asc("corte"))))
    .filter(F.col("_rn") == 1)
)

if falsas_nuevas.limit(1).count() == 0:
    print("No hubo falsas alarmas nuevas promovidas desde fuera del top 10 por la representación elegida.")
    posibles_confusiones = (
        comparacion_puestos.filter((F.col("label_baja_30d") == 0) & (F.col("puesto_texto") <= k))
        .withColumn("_rn", F.row_number().over(Window.partitionBy("id_inmobiliaria").orderBy(F.asc("corte"))))
        .filter(F.col("_rn") == 1)
    )
else:
    posibles_confusiones = falsas_nuevas

columnas_casos = [
    "corte", "id_inmobiliaria", "puesto_e2", "puesto_texto", "score_e2", "score_texto", "reclamos_30d",
    *features_tema, F.substring("texto_90d_mostrable", 1, 1200).alias("texto_90d_enmascarado"),
]
posibles_confusiones = posibles_confusiones.select(*columnas_casos).orderBy("puesto_texto", "corte")

print("Casos donde el texto promovió una baja futura al top 10:")
if ayudo.limit(1).count() == 0:
    print("No se encontraron casos de ayuda en esta validación; no se inventan ejemplos.")
else:
    display(ayudo.limit(5))

print("Casos de posible confusión de la representación textual:")
if posibles_confusiones.limit(1).count() == 0:
    print("No hubo cuentas sin baja dentro del top 10 textual en las fechas evaluadas.")
else:
    display(posibles_confusiones.limit(5))

# COMMAND ----------
# MAGIC %md
# MAGIC ## 9. Resumen de esta corrida
# MAGIC
# MAGIC Mostramos las métricas de E2 y de la variante con texto elegida, cuánto cambiaron en puntos porcentuales y qué fechas usamos para validar. Así podemos contar cuánto aportó el texto en esta corrida.

# COMMAND ----------

base_p = float(metricas_base["precision_at_k_macro"])
base_r = float(metricas_base["recall_at_k_macro"])
mejor_p = float(mejor_texto["metrics"]["precision_at_k_macro"])
mejor_r = float(mejor_texto["metrics"]["recall_at_k_macro"])
print(f"Referencia E2 sin texto: precision@{k}={base_p:.4f}; recall@{k}={base_r:.4f}.")
print(
    f"Mejor representación textual ({mejor_texto_nombre}): "
    f"precision@{k}={mejor_p:.4f} ({(mejor_p-base_p)*100:+.2f} pp); "
    f"recall@{k}={mejor_r:.4f} ({(mejor_r-base_r)*100:+.2f} pp)."
)
print("Validación usada:", split_info)
print("No se usó un LLM externo; no hay costo de inferencia de LLM que estimar.")
