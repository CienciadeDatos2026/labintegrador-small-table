"""Construcción del modelo dimensional Gold a partir de las tablas Silver."""

from pyspark.sql import Window, functions as F


def _identificador(nombre):
    return "`" + nombre.replace("`", "``") + "`"


def _tabla(catalogo_sql, esquema, nombre):
    return f"{catalogo_sql}.{_identificador(esquema)}.{_identificador(nombre)}"


def _validar_catalogo(spark, catalogo):
    catalogo = catalogo.strip()
    if not catalogo or any(c in catalogo for c in ("/", "\\")):
        raise ValueError("Indicá un catálogo válido.")
    if catalogo.lower() in {"system", "samples", "hive_metastore"}:
        raise ValueError("Elegí un catálogo de trabajo de Unity Catalog.")
    disponibles = {fila[0] for fila in spark.sql("SHOW CATALOGS").collect()}
    if catalogo not in disponibles:
        raise ValueError(f"El catálogo {catalogo!r} no está disponible.")
    catalogo_sql = _identificador(catalogo)
    esquemas = {fila[0] for fila in spark.sql(f"SHOW SCHEMAS IN {catalogo_sql}").collect()}
    if "silver" not in esquemas or "gold" not in esquemas:
        raise ValueError(
            f"El catálogo {catalogo!r} debe tener los esquemas silver y gold. "
            "Ejecutá 00_preparar_entorno.py una sola vez si todavía no existen."
        )
    return catalogo_sql


def _tabla_existe(spark, catalogo_sql, esquema, nombre):
    filas = spark.sql(
        f"SHOW TABLES IN {catalogo_sql}.{_identificador(esquema)} "
        f"LIKE '{nombre.replace(chr(39), chr(39) * 2)}'"
    ).collect()
    return any(fila["tableName"] == nombre for fila in filas)


def _clave_natural(columnas):
    return F.sha2(
        F.to_json(F.struct(*[F.col(nombre) for nombre in columnas]), {"ignoreNullFields": "false"}),
        256,
    )


def _validar_claves_surrogadas(spark, tabla_destino, clave_surrogada):
    metricas = spark.table(tabla_destino).agg(
        F.count("*").alias("filas"),
        F.countDistinct(clave_surrogada).alias("claves_distintas"),
        F.min(clave_surrogada).alias("minimo"),
        F.max(clave_surrogada).alias("maximo"),
    ).first()
    if metricas["filas"] == 0:
        return
    if (
        metricas["filas"] != metricas["claves_distintas"]
        or metricas["minimo"] != 1
        or metricas["maximo"] != metricas["filas"]
    ):
        raise ValueError(
            f"Las claves {clave_surrogada} de {tabla_destino} deben ser únicas "
            "y consecutivas desde 1."
        )


def _persistir_dimension(
    spark,
    miembros,
    tabla_destino,
    clave_surrogada,
    columnas_clave,
    columnas_orden,
    catalogo_sql,
):
    """Asigna SK secuenciales, conserva las existentes y agrega miembros nuevos."""
    miembros = miembros.dropDuplicates(columnas_clave)
    clave_interna = "_clave_natural_gold"
    miembros_clave = miembros.withColumn(clave_interna, _clave_natural(columnas_clave))
    orden_determinista = list(dict.fromkeys([*columnas_orden, *columnas_clave]))

    nombre_tabla = tabla_destino.rsplit(".", 1)[1].strip("`")
    if _tabla_existe(spark, catalogo_sql, "gold", nombre_tabla):
        existentes = spark.table(tabla_destino)
        if clave_surrogada not in existentes.columns or any(
            nombre not in existentes.columns for nombre in columnas_clave
        ):
            raise ValueError(
                f"La tabla {tabla_destino} ya existe con un esquema incompatible. "
                "Revisá Gold antes de reemplazarla."
            )
        existentes_clave = existentes.withColumn(
            clave_interna, _clave_natural(columnas_clave)
        )
        maximo = existentes.agg(F.max(clave_surrogada).alias("maximo")).first()["maximo"] or 0
        mapa_claves = existentes_clave.select(clave_interna, clave_surrogada)
        nuevos = miembros_clave.join(mapa_claves, on=clave_interna, how="left")
        ventana = Window.orderBy(*[
            F.col(nombre).asc_nulls_first() for nombre in orden_determinista
        ])
        existentes_actualizados = nuevos.filter(F.col(clave_surrogada).isNotNull())
        sin_clave = nuevos.filter(F.col(clave_surrogada).isNull()).drop(clave_surrogada)
        asignados = sin_clave.withColumn(
            clave_surrogada,
            (F.row_number().over(ventana) + F.lit(maximo)).cast("long"),
        )
        columnas_publicas = [clave_surrogada, *miembros.columns]
        actuales = existentes_actualizados.select(*columnas_publicas).unionByName(
            asignados.select(*columnas_publicas)
        )
        claves_actuales = miembros_clave.select(clave_interna).distinct()
        retirados = (
            existentes_clave.join(claves_actuales, on=clave_interna, how="left_anti")
            .select(*columnas_publicas)
        )
        resultado = actuales.unionByName(retirados)
    else:
        ventana = Window.orderBy(*[
            F.col(nombre).asc_nulls_first() for nombre in orden_determinista
        ])
        resultado = miembros_clave.withColumn(
            clave_surrogada, F.row_number().over(ventana).cast("long")
        ).select(clave_surrogada, *miembros.columns)

    (
        resultado.write.format("delta")
        .mode("overwrite")
        .option("overwriteSchema", "true")
        .saveAsTable(tabla_destino)
    )
    _validar_claves_surrogadas(spark, tabla_destino, clave_surrogada)
    return spark.table(tabla_destino)


def _miembros_fecha(spark, fuentes):
    fechas = None
    for dataframe, columnas in fuentes:
        for columna in columnas:
            una_fecha = dataframe.select(F.to_date(F.col(columna)).alias("fecha"))
            fechas = una_fecha if fechas is None else fechas.unionByName(una_fecha)
    fechas = fechas.filter(F.col("fecha").isNotNull()).distinct()
    mes = F.month("fecha")
    dia_semana_iso = F.pmod(F.dayofweek("fecha") + F.lit(5), F.lit(7)) + F.lit(1)
    nombres_meses = [
        "enero", "febrero", "marzo", "abril", "mayo", "junio",
        "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
    ]
    nombres_dias = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
    expresion_mes = F.when(mes == 1, nombres_meses[0])
    for numero, nombre in enumerate(nombres_meses[1:], start=2):
        expresion_mes = expresion_mes.when(mes == numero, nombre)
    expresion_dia = F.when(dia_semana_iso == 1, nombres_dias[0])
    for numero, nombre in enumerate(nombres_dias[1:], start=2):
        expresion_dia = expresion_dia.when(dia_semana_iso == numero, nombre)
    return fechas.select(
        "fecha",
        F.year("fecha").cast("short").alias("anio"),
        F.quarter("fecha").cast("byte").alias("trimestre"),
        mes.cast("byte").alias("mes_numero"),
        expresion_mes.alias("mes_nombre"),
        F.weekofyear("fecha").cast("byte").alias("semana_iso"),
        F.dayofmonth("fecha").cast("byte").alias("dia_mes"),
        dia_semana_iso.cast("byte").alias("dia_semana_numero"),
        expresion_dia.alias("dia_semana_nombre"),
        (dia_semana_iso >= 6).alias("es_fin_de_semana"),
    )


def _exigir_unicidad(df, columnas, nombre):
    duplicados = (
        df.groupBy(*columnas).count().filter(F.col("count") > 1).limit(1).count()
    )
    if duplicados:
        raise ValueError(
            f"No se puede construir {nombre}: la granularidad esperada no es única "
            f"por {', '.join(columnas)}. Revisá Silver."
        )


def _escribir_hecho(df, tabla_destino, columnas_clave, nombre):
    _exigir_unicidad(df, columnas_clave, nombre)
    (
        df.write.format("delta")
        .mode("overwrite")
        .option("overwriteSchema", "true")
        .saveAsTable(tabla_destino)
    )


def ejecutar_gold(spark, catalogo):
    """Construye dimensiones conformadas y hechos de reclamos y consultas.

    Las tablas se reconstruyen desde Silver. Las claves ya asignadas a miembros
    existentes se conservan; los miembros nuevos reciben MAX(SK) + 1 en adelante.
    """
    catalogo_sql = _validar_catalogo(spark, catalogo)
    silver_reclamos = spark.table(_tabla(catalogo_sql, "silver", "reclamos"))
    silver_inmobiliarias = spark.table(_tabla(catalogo_sql, "silver", "inmobiliarias"))
    silver_consultas = spark.table(_tabla(catalogo_sql, "silver", "consultas"))

    # Dimensiones descriptivas pequeñas, compartidas por los dos hechos cuando aplica.
    canales_reclamos = silver_reclamos.select(F.lower(F.trim("canal")).alias("canal"))
    canales_consultas = silver_consultas.select(F.lower(F.trim("canal")).alias("canal"))
    miembros_canal = (
        canales_reclamos.unionByName(canales_consultas)
        .filter(F.col("canal").isNotNull() & (F.col("canal") != ""))
        .distinct()
    )
    dim_canal = _persistir_dimension(
        spark, miembros_canal, _tabla(catalogo_sql, "gold", "dim_canal"),
        "canal_sk", ["canal"], ["canal"], catalogo_sql,
    )

    miembros_categoria = (
        silver_reclamos.select(F.trim("categoria").alias("categoria"))
        .filter(F.col("categoria").isNotNull() & (F.col("categoria") != ""))
        .distinct()
    )
    dim_categoria = _persistir_dimension(
        spark, miembros_categoria, _tabla(catalogo_sql, "gold", "dim_categoria_reclamo"),
        "categoria_sk", ["categoria"], ["categoria"], catalogo_sql,
    )

    miembros_prioridad = (
        silver_reclamos.select(F.trim("prioridad_asignada").alias("prioridad_asignada"))
        .filter(F.col("prioridad_asignada").isNotNull() & (F.col("prioridad_asignada") != ""))
        .distinct()
    )
    dim_prioridad = _persistir_dimension(
        spark, miembros_prioridad, _tabla(catalogo_sql, "gold", "dim_prioridad"),
        "prioridad_sk", ["prioridad_asignada"], ["prioridad_asignada"], catalogo_sql,
    )

    versiones_inmobiliarias = silver_inmobiliarias.select(
        F.col("id_inmobiliaria").cast("string").alias("id_inmobiliaria"),
        F.col("razon_social").cast("string").alias("razon_social"),
        F.col("cuit").cast("string").alias("cuit"),
        F.col("provincia").cast("string").alias("provincia"),
        F.col("zona").cast("string").alias("zona"),
        F.col("plan").cast("string").alias("plan"),
        F.col("tarifa_mensual_ars").cast("decimal(18,2)").alias("tarifa_mensual_ars"),
        F.to_date("fecha_alta").alias("fecha_alta"),
        F.to_date("fecha_baja").alias("fecha_baja"),
        (F.col("es_actual") == 1).alias("es_actual"),
        F.col("_fecha_procesamiento_silver").cast("timestamp").alias("version_observada_en"),
    ).filter(F.col("id_inmobiliaria").isNotNull() & (F.col("id_inmobiliaria") != ""))
    dim_inmobiliaria = _persistir_dimension(
        spark,
        versiones_inmobiliarias,
        _tabla(catalogo_sql, "gold", "dim_inmobiliaria"),
        "inmobiliaria_sk",
        [
            "id_inmobiliaria", "version_observada_en", "razon_social", "cuit",
            "provincia", "zona", "plan", "tarifa_mensual_ars", "fecha_alta", "fecha_baja",
        ],
        ["id_inmobiliaria", "version_observada_en", "fecha_alta"],
        catalogo_sql,
    )

    fuentes_fecha = [
        (silver_reclamos, ["fecha", "fecha_resolucion"]),
        (silver_consultas, ["fecha", "fecha_derivacion", "fecha_primera_respuesta"]),
    ]
    dim_fecha = _persistir_dimension(
        spark,
        _miembros_fecha(spark, fuentes_fecha),
        _tabla(catalogo_sql, "gold", "dim_fecha"),
        "fecha_sk", ["fecha"], ["fecha"], catalogo_sql,
    )

    # Hechos enlazan la versión actual de la cuenta: los datos no informan
    # cuándo fueron efectivos los cambios de plan/tarifa observados entre cargas.
    inmobiliarias_actuales = (
        dim_inmobiliaria.filter(F.col("es_actual"))
        .select("id_inmobiliaria", "inmobiliaria_sk")
    )
    _exigir_unicidad(
        inmobiliarias_actuales, ["id_inmobiliaria"], "dim_inmobiliaria actual"
    )
    canales = dim_canal.select("canal_sk", "canal")
    fechas = dim_fecha.select("fecha_sk", "fecha")

    reclamos = silver_reclamos.alias("r")
    hecho_reclamo = (
        reclamos
        .join(
            inmobiliarias_actuales.alias("i"),
            F.col("r.id_inmobiliaria") == F.col("i.id_inmobiliaria"),
            "left",
        )
        .join(canales.alias("c"), F.lower(F.trim(F.col("r.canal"))) == F.col("c.canal"), "left")
        .join(fechas.alias("fr"), F.col("r.fecha") == F.col("fr.fecha"), "left")
        .join(fechas.alias("fs"), F.col("r.fecha_resolucion") == F.col("fs.fecha"), "left")
        .join(
            dim_categoria.select("categoria_sk", "categoria").alias("cat"),
            F.trim(F.col("r.categoria")) == F.col("cat.categoria"),
            "left",
        )
        .join(
            dim_prioridad.select("prioridad_sk", "prioridad_asignada").alias("p"),
            F.trim(F.col("r.prioridad_asignada")) == F.col("p.prioridad_asignada"),
            "left",
        )
        .select(
            F.col("r.id_reclamo").cast("string").alias("id_reclamo"),
            F.col("i.inmobiliaria_sk").cast("long").alias("inmobiliaria_sk"),
            F.col("fr.fecha_sk").cast("long").alias("fecha_reclamo_sk"),
            F.col("fs.fecha_sk").cast("long").alias("fecha_resolucion_sk"),
            F.col("c.canal_sk").cast("long").alias("canal_sk"),
            F.col("cat.categoria_sk").cast("long").alias("categoria_sk"),
            F.col("p.prioridad_sk").cast("long").alias("prioridad_sk"),
            F.col("r.texto").cast("string").alias("texto"),
            F.datediff(F.col("r.fecha_resolucion"), F.col("r.fecha")).cast("int")
            .alias("dias_hasta_resolucion"),
        )
    )
    _escribir_hecho(
        hecho_reclamo, _tabla(catalogo_sql, "gold", "fact_reclamo"),
        ["id_reclamo"], "fact_reclamo",
    )

    consultas = silver_consultas.alias("q")
    dim_fecha_consulta = fechas.alias("fc")
    hecho_consulta = (
        consultas
        .join(
            inmobiliarias_actuales.alias("i"),
            F.col("q.id_inmobiliaria") == F.col("i.id_inmobiliaria"),
            "left",
        )
        .join(canales.alias("c"), F.lower(F.trim(F.col("q.canal"))) == F.col("c.canal"), "left")
        .join(dim_fecha_consulta, F.to_date(F.col("q.fecha_hora")) == F.col("fc.fecha"), "left")
        .join(
            fechas.alias("fd"), F.to_date(F.col("q.fecha_derivacion")) == F.col("fd.fecha"), "left"
        )
        .join(
            fechas.alias("fr"), F.to_date(F.col("q.fecha_primera_respuesta")) == F.col("fr.fecha"), "left"
        )
        .select(
            F.col("q.sistema_origen").cast("string").alias("sistema_origen"),
            F.col("q.id_consulta").cast("string").alias("id_consulta"),
            F.col("i.inmobiliaria_sk").cast("long").alias("inmobiliaria_sk"),
            F.col("fc.fecha_sk").cast("long").alias("fecha_consulta_sk"),
            F.col("fd.fecha_sk").cast("long").alias("fecha_derivacion_sk"),
            F.col("fr.fecha_sk").cast("long").alias("fecha_primera_respuesta_sk"),
            F.col("c.canal_sk").cast("long").alias("canal_sk"),
            F.col("q.id_aviso").cast("string").alias("id_aviso"),
            F.col("q.id_usuario").cast("string").alias("id_usuario"),
            F.col("q.id_asesor").cast("string").alias("id_asesor"),
            F.col("q.sector_derivado").cast("string").alias("sector_derivado"),
            F.col("q.fecha_hora").cast("timestamp").alias("fecha_hora_consulta"),
            F.col("q.fecha_derivacion").cast("timestamp").alias("fecha_hora_derivacion"),
            F.col("q.fecha_primera_respuesta").cast("timestamp").alias("fecha_hora_primera_respuesta"),
            F.when(
                F.col("q.fecha_primera_respuesta").isNotNull(),
                F.unix_timestamp(F.col("q.fecha_primera_respuesta"))
                - F.unix_timestamp(F.col("q.fecha_hora")),
            ).cast("long").alias("segundos_hasta_primera_respuesta"),
        )
    )
    _escribir_hecho(
        hecho_consulta,
        _tabla(catalogo_sql, "gold", "fact_consulta"),
        ["sistema_origen", "id_consulta"],
        "fact_consulta",
    )

    filas_corpus_protocolo = 0
    if _tabla_existe(spark, catalogo_sql, "silver", "protocolo_retencion"):
        tabla_gold_proto = _tabla(catalogo_sql, "gold", "corpus_protocolo_retencion")
        tabla_silver_proto = _tabla(catalogo_sql, "silver", "protocolo_retencion")
        spark.sql(
            f"""
            CREATE OR REPLACE TABLE {tabla_gold_proto} AS
            SELECT
                id_documento AS chunk_id,
                fuente,
                'politica' AS tipo,
                version,
                vigencia,
                CAST(fecha_publicacion AS STRING) AS fecha,
                seccion,
                texto_limpio AS texto
            FROM {tabla_silver_proto}
            ORDER BY version DESC, chunk_id ASC
            """
        )
        filas_corpus_protocolo = spark.table(tabla_gold_proto).count()

    filas_sin_inmobiliaria_reclamo = hecho_reclamo.filter(F.col("inmobiliaria_sk").isNull()).count()
    filas_sin_inmobiliaria_consulta = hecho_consulta.filter(F.col("inmobiliaria_sk").isNull()).count()
    return [{
        "estado": "OK",
        "catalogo": catalogo_sql.strip("`"),
        "dimensiones": 5,
        "filas_dim_canal": dim_canal.count(),
        "filas_dim_categoria_reclamo": dim_categoria.count(),
        "filas_dim_prioridad": dim_prioridad.count(),
        "filas_dim_inmobiliaria": dim_inmobiliaria.count(),
        "filas_dim_fecha": dim_fecha.count(),
        "filas_fact_reclamo": spark.table(_tabla(catalogo_sql, "gold", "fact_reclamo")).count(),
        "filas_fact_consulta": spark.table(_tabla(catalogo_sql, "gold", "fact_consulta")).count(),
        "filas_corpus_protocolo_retencion": filas_corpus_protocolo,
        "reclamos_sin_fk_inmobiliaria": filas_sin_inmobiliaria_reclamo,
        "consultas_sin_fk_inmobiliaria": filas_sin_inmobiliaria_consulta,
    }]
