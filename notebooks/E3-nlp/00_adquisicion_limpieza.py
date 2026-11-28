# Databricks notebook source
# MAGIC %md
# MAGIC ## 00 · Adquisición y limpieza de reclamos
# MAGIC
# MAGIC Elegimos los reclamos de Soporte porque las inmobiliarias explican ahí qué problemas tienen con el portal. En este notebook leemos esos mensajes desde Silver y los preparamos para el análisis.

# COMMAND ----------
# MAGIC %md
# MAGIC ## 1. Leer y perfilar la fuente
# MAGIC
# MAGIC Leímos `silver.reclamos` y comprobamos que tenga el identificador del reclamo, la inmobiliaria, la fecha y el texto. Mostramos cuántos reclamos hay, qué fechas cubren y si encontramos textos vacíos o señales de que algunos caracteres se leyeron mal.

# COMMAND ----------
from pyspark.sql import functions as F

catalogo = globals().get("catalogo") or spark.catalog.currentCatalog()
tabla_reclamos = f"`{catalogo.replace('`', '``')}`.silver.reclamos"
reclamos_origen = spark.table(tabla_reclamos)
columnas_requeridas = {"id_reclamo", "id_inmobiliaria", "fecha", "texto"}
faltantes = columnas_requeridas - set(reclamos_origen.columns)
if faltantes:
    raise ValueError(f"Faltan columnas requeridas en silver.reclamos: {sorted(faltantes)}")

perfil_fuente = reclamos_origen.agg(
    F.count("*").alias("filas_silver"),
    F.countDistinct("id_reclamo").alias("reclamos_distintos"),
    F.countDistinct("id_inmobiliaria").alias("inmobiliarias_distintas"),
    F.min(F.to_date("fecha")).alias("primera_fecha"),
    F.max(F.to_date("fecha")).alias("ultima_fecha"),
    F.sum(F.when(F.col("texto").isNull() | (F.trim(F.col("texto")) == ""), 1).otherwise(0)).alias("textos_vacios"),
    F.sum(F.when(F.col("texto").cast("string").contains("\uFFFD"), 1).otherwise(0)).alias("filas_con_caracter_reemplazo"),
    F.sum(F.when(F.col("texto").cast("string").rlike(r"(Ã.|Â.|â€)"), 1).otherwise(0)).alias("filas_con_mojibake_aparente"),
)
display(perfil_fuente)
perfil_fuente_row = perfil_fuente.first()
if (perfil_fuente_row["filas_con_caracter_reemplazo"] or 0) > 0 or (perfil_fuente_row["filas_con_mojibake_aparente"] or 0) > 0:
    raise ValueError(
        "Silver muestra caracteres de reemplazo o mojibake; detener E3 y revisar la decodificación en el origen antes de analizar texto."
    )

# COMMAND ----------
# MAGIC %md
# MAGIC ## 2. Normalizar Unicode y enmascarar datos personales
# MAGIC
# MAGIC Primero aplicamos Unicode NFC para que una letra con tilde quede escrita de la misma forma aunque venga guardada de maneras distintas. Después usamos patrones para ocultar correos, teléfonos, enlaces y posibles nombres. Mostramos cuántas filas coinciden con cada patrón y revisamos si todavía aparecen coincidencias de correos, teléfonos o nombres. Los patrones de nombres se pueden equivocar.
# MAGIC
# MAGIC Preparamos dos versiones. Usamos `texto_mascarado` para mostrar ejemplos y `texto_modelo` para el análisis. En esta última pasamos las letras a minúscula y quitamos las tildes y los marcadores de enmascarado. En ambas ordenamos los espacios.

# COMMAND ----------

import unicodedata


@F.udf(returnType="string")
def normalizar_unicode(texto):
    if texto is None:
        return None
    return unicodedata.normalize("NFC", texto)


EMAIL_RE = r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"
PHONE_RE = r"(?<!\w)(?:\+?\d[\s().-]*){8,15}(?!\w)"
URL_RE = r"(?i)\b(?:https?://|www\.)\S+"
NAME_CONTEXT_RE = (
    r"(?i)(\b(?:soy|me llamo|mi nombre es|hablé con|hable con|me atendió|me atendio|"
    r"atendido por|atendida por|respondió|respondio|contacté con|contacte con|contacté a|contacte a|"
    r"asesor(?:a)?|ejecutivo(?:a)?|sr\.?|sra\.?|señor|señora|hola|estimad[oa]|"
    r"buen dia|buenos dias|buenas tardes|buenas noches)[\s,:-]+)"
    r"[A-ZÁÉÍÓÚÜÑ][a-záéíóúüñ]+(?:\s+[A-ZÁÉÍÓÚÜÑ][a-záéíóúüñ]+){0,2}"
)

src_texto = reclamos_origen.select(
    F.col("id_reclamo").cast("string").alias("id_reclamo"),
    F.col("id_inmobiliaria").cast("string").alias("id_inmobiliaria"),
    F.to_date("fecha").alias("fecha_reclamo"),
    F.coalesce(F.col("texto").cast("string"), F.lit("")).alias("texto_original"),
).filter(
    F.col("id_reclamo").isNotNull()
    & F.col("id_inmobiliaria").isNotNull()
    & F.col("fecha_reclamo").isNotNull()
)

texto = F.col("texto_nfc")
src_texto = (
    src_texto
    .withColumn("texto_nfc", normalizar_unicode(F.col("texto_original")))
    .withColumn("detecta_email", texto.rlike(EMAIL_RE))
    .withColumn("detecta_telefono", texto.rlike(PHONE_RE))
    .withColumn("detecta_nombre_contextual", texto.rlike(NAME_CONTEXT_RE))
    .withColumn("detecta_url", texto.rlike(URL_RE))
    .withColumn("texto_mascarado", F.regexp_replace(texto, EMAIL_RE, " [EMAIL] "))
    .withColumn("texto_mascarado", F.regexp_replace("texto_mascarado", PHONE_RE, " [TELEFONO] "))
    .withColumn("texto_mascarado", F.regexp_replace("texto_mascarado", URL_RE, " [URL] "))
    .withColumn("texto_mascarado", F.regexp_replace("texto_mascarado", NAME_CONTEXT_RE, "$1[NOMBRE]"))
    .withColumn("texto_mascarado", F.regexp_replace("texto_mascarado", r"[\r\n\t]+", " "))
    .withColumn("texto_mascarado", F.trim(F.regexp_replace("texto_mascarado", r"\s+", " ")))
    .withColumn("texto_modelo", F.lower(F.col("texto_mascarado")))
    .withColumn("texto_modelo", F.translate("texto_modelo", "áéíóúüñ", "aeiouun"))
    .withColumn("texto_modelo", F.regexp_replace("texto_modelo", r"\[(email|telefono|url|nombre)\]", " "))
    .withColumn("texto_modelo", F.trim(F.regexp_replace("texto_modelo", r"\s+", " ")))
)

resumen_privacidad = src_texto.agg(
    F.count("*").alias("filas_revisadas"),
    F.sum(F.col("detecta_email").cast("int")).alias("filas_con_email_enmascarado"),
    F.sum(F.col("detecta_telefono").cast("int")).alias("filas_con_telefono_enmascarado"),
    F.sum(F.col("detecta_nombre_contextual").cast("int")).alias("filas_con_candidato_nombre_enmascarado"),
    F.sum(F.col("detecta_url").cast("int")).alias("filas_con_url_enmascarada"),
    F.sum(F.when(F.col("texto_mascarado").rlike(EMAIL_RE), 1).otherwise(0)).alias("filas_con_email_residual"),
    F.sum(F.when(F.col("texto_mascarado").rlike(PHONE_RE), 1).otherwise(0)).alias("filas_con_telefono_residual"),
    F.sum(F.when(F.col("texto_mascarado").rlike(NAME_CONTEXT_RE), 1).otherwise(0)).alias("filas_con_candidato_nombre_residual"),
)
display(resumen_privacidad)
privacidad_row = resumen_privacidad.first()
residuales = [
    "filas_con_email_residual",
    "filas_con_telefono_residual",
    "filas_con_candidato_nombre_residual",
]
if any((privacidad_row[c] or 0) > 0 for c in residuales):
    raise ValueError(
        "Quedaron patrones de datos personales después del enmascarado. Detener E3 y revisar las reglas antes de mostrar o modelar textos."
    )

# COMMAND ----------
# MAGIC %md
# MAGIC ## 3. Entregar los reclamos limpios
# MAGIC
# MAGIC Nos quedamos con los reclamos que todavía tienen texto después de la limpieza. Mostramos cuántos son y cuántos textos distintos quedaron. El siguiente notebook usa estos reclamos junto con su inmobiliaria y su fecha.

# COMMAND ----------

reclamos_texto = src_texto.filter(F.col("texto_modelo") != "").select(
    "id_reclamo", "id_inmobiliaria", "fecha_reclamo", "texto_mascarado", "texto_modelo"
)
display(reclamos_texto.agg(
    F.count("*").alias("reclamos_con_texto_utilizable"),
    F.countDistinct("texto_modelo").alias("textos_normalizados_distintos"),
))
