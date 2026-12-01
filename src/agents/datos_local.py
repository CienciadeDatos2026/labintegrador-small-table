"""Capa de acceso unificada a datos Gold para el Agente E5 (Databricks Spark o SQLite local).

Permite que el Agente Copiloto de Retención y su chatbot web funcionen:
1. En Databricks (conectado en vivo a `<catalogo>.gold.*` vía Spark).
2. En local usando un snapshot exportado `data/gold/gold_local.sqlite` (si existe).
3. En local 100% offline con una base Gold SQLite reproducible y realista que refleja
   exactamente el esquema dimensional Gold de Properati (`dim_*`, `fact_*`, `corpus_protocolo_retencion`),
   incluyendo los planes reales (`Premium`, `Profesional`, `Básico`) y señales NLP de E3.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
import threading
from typing import Any

from src.rag.corpus import Chunk, cargar_reclamos_desde_registros
from src.rag.generar_protocolo import generar_registros_protocolo
from src.text_to_sql.asistente import EjecutorSQL

RAIZ_REPO = Path(__file__).resolve().parents[2]
RUTA_SQLITE_DEFECTO = RAIZ_REPO / "data" / "gold" / "gold_local.sqlite"

_DIAS_ES = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_MESES_ES = (
    "",
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)

_TABLAS_GOLD = (
    "dim_canal",
    "dim_categoria_reclamo",
    "dim_prioridad",
    "dim_fecha",
    "dim_inmobiliaria",
    "fact_reclamo",
    "fact_consulta",
    "corpus_protocolo_retencion",
)


def _adaptar_spark_sql_a_sqlite(sql: str, catalogo: str = "workspace") -> str:
    """Traduce consultas Spark SQL validadas sobre `<catalogo>.gold.<tabla>` a SQLite."""
    cat_esc = re.escape(catalogo.strip().strip("`"))
    patron = re.compile(
        rf"`?{cat_esc}`?\s*\.\s*`?gold`?\s*\.\s*`?([a-zA-Z_][a-zA-Z0-9_]*)`?",
        re.IGNORECASE,
    )
    adaptado = patron.sub(r"\1", sql)
    # Compatibilidad menor entre Spark SQL y SQLite
    adaptado = re.sub(r"\bTRUE\b", "1", adaptado, flags=re.IGNORECASE)
    adaptado = re.sub(r"\bFALSE\b", "0", adaptado, flags=re.IGNORECASE)
    adaptado = re.sub(r"\bILIKE\b", "LIKE", adaptado, flags=re.IGNORECASE)
    adaptado = re.sub(r"\bNVL\s*\(", "IFNULL(", adaptado, flags=re.IGNORECASE)
    adaptado = re.sub(r"\bAS\s+STRING\b", "AS TEXT", adaptado, flags=re.IGNORECASE)
    adaptado = re.sub(r"\bAS\s+DOUBLE\b", "AS REAL", adaptado, flags=re.IGNORECASE)
    return adaptado


def _crear_indices_sqlite(conn: sqlite3.Connection) -> None:
    """Crea índices sobre claves foráneas y filtros frecuentes si las columnas existen."""
    indices = [
        ("idx_dim_inm_id_actual", "dim_inmobiliaria", ("id_inmobiliaria", "es_actual")),
        ("idx_dim_inm_plan_actual", "dim_inmobiliaria", ("plan", "es_actual", "fecha_baja")),
        ("idx_dim_fecha_fecha", "dim_fecha", ("fecha",)),
        ("idx_fact_rec_inm", "fact_reclamo", ("inmobiliaria_sk", "fecha_reclamo_sk")),
        ("idx_fact_rec_res", "fact_reclamo", ("fecha_resolucion_sk",)),
        ("idx_fact_rec_cat", "fact_reclamo", ("categoria_sk",)),
        ("idx_fact_cons_inm", "fact_consulta", ("inmobiliaria_sk", "fecha_consulta_sk")),
        ("idx_fact_cons_asesor", "fact_consulta", ("id_asesor", "fecha_primera_respuesta_sk")),
    ]
    for nombre_idx, tabla, columnas in indices:
        info = conn.execute(f'PRAGMA table_info("{tabla}")').fetchall()
        existentes = {fila[1] for fila in info}
        if all(col in existentes for col in columnas):
            cols_sql = ", ".join(f'"{c}"' for c in columnas)
            conn.execute(f'CREATE INDEX IF NOT EXISTS "{nombre_idx}" ON "{tabla}" ({cols_sql})')


def _tipo_sqlite_desde_spark(campo_spark: Any) -> str:
    """Mapea un StructField de PySpark a su tipo SQLite equivalente."""
    tipo = getattr(campo_spark, "dataType", None)
    nombre_tipo = type(tipo).__name__.lower() if tipo is not None else ""
    simple = tipo.simpleString().lower() if hasattr(tipo, "simpleString") else ""
    ref = f"{nombre_tipo} {simple}"
    if any(t in ref for t in ("int", "long", "short", "byte", "bool")):
        return "INTEGER"
    if any(t in ref for t in ("double", "float", "decimal")):
        return "REAL"
    return "TEXT"


def _normalizar_valor_sqlite(valor: Any) -> Any:
    """Convierte tipos de Spark (Decimal, bool, date/datetime) a tipos nativos de SQLite."""
    if valor is None:
        return None
    if isinstance(valor, bool):
        return int(valor)
    if isinstance(valor, Decimal):
        return float(valor)
    if hasattr(valor, "isoformat"):
        return str(valor.isoformat())
    return valor


def _crear_esquema_sqlite(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS dim_canal (
            canal_sk INTEGER PRIMARY KEY,
            canal TEXT
        );
        CREATE TABLE IF NOT EXISTS dim_categoria_reclamo (
            categoria_sk INTEGER PRIMARY KEY,
            categoria TEXT
        );
        CREATE TABLE IF NOT EXISTS dim_prioridad (
            prioridad_sk INTEGER PRIMARY KEY,
            prioridad_asignada TEXT
        );
        CREATE TABLE IF NOT EXISTS dim_fecha (
            fecha_sk INTEGER PRIMARY KEY,
            fecha TEXT NOT NULL,
            anio INTEGER,
            trimestre INTEGER,
            mes_numero INTEGER,
            mes_nombre TEXT,
            dia_mes INTEGER,
            dia_semana_numero INTEGER,
            dia_semana_nombre TEXT,
            es_fin_de_semana INTEGER
        );
        CREATE TABLE IF NOT EXISTS dim_inmobiliaria (
            inmobiliaria_sk INTEGER PRIMARY KEY,
            id_inmobiliaria TEXT NOT NULL,
            razon_social TEXT,
            cuit TEXT,
            provincia TEXT,
            zona TEXT,
            plan TEXT,
            tarifa_mensual_ars REAL,
            fecha_alta TEXT,
            fecha_baja TEXT,
            es_actual INTEGER
        );
        CREATE TABLE IF NOT EXISTS fact_reclamo (
            id_reclamo TEXT PRIMARY KEY,
            inmobiliaria_sk INTEGER,
            fecha_reclamo_sk INTEGER,
            fecha_resolucion_sk INTEGER,
            canal_sk INTEGER,
            categoria_sk INTEGER,
            prioridad_sk INTEGER,
            dias_hasta_resolucion INTEGER,
            texto TEXT
        );
        CREATE TABLE IF NOT EXISTS fact_consulta (
            sistema_origen TEXT,
            id_consulta TEXT,
            inmobiliaria_sk INTEGER,
            fecha_consulta_sk INTEGER,
            fecha_derivacion_sk INTEGER,
            fecha_primera_respuesta_sk INTEGER,
            canal_sk INTEGER,
            id_aviso TEXT,
            id_usuario TEXT,
            id_asesor TEXT,
            sector_derivado TEXT,
            fecha_hora_consulta TEXT,
            fecha_hora_derivacion TEXT,
            fecha_hora_primera_respuesta TEXT,
            segundos_hasta_primera_respuesta INTEGER,
            PRIMARY KEY (sistema_origen, id_consulta)
        );
        CREATE TABLE IF NOT EXISTS corpus_protocolo_retencion (
            chunk_id TEXT PRIMARY KEY,
            fuente TEXT,
            tipo TEXT,
            version TEXT,
            vigencia TEXT,
            fecha TEXT,
            seccion TEXT,
            texto TEXT
        );
        """
    )


def _poblar_datos_demo_realistas(conn: sqlite3.Connection) -> None:
    """Puebla la base SQLite local con el mismo esquema Gold y casos reales de Properati."""
    canales = [
        (1, "email"), (2, "telefono"), (3, "whatsapp"), (4, "web"),
        (5, "portal"), (6, "chat"), (7, "formulario"),
    ]
    conn.executemany("INSERT OR REPLACE INTO dim_canal VALUES (?, ?)", canales)

    categorias = [
        (1, "facturacion"), (2, "soporte_tecnico"), (3, "calidad_consultas"),
        (4, "visibilidad_avisos"), (5, "plan_tarifa"), (6, "baja_cuenta"), (7, "general"),
    ]
    conn.executemany("INSERT OR REPLACE INTO dim_categoria_reclamo VALUES (?, ?)", categorias)

    prioridades = [(1, "alta"), (2, "media"), (3, "baja")]
    conn.executemany("INSERT OR REPLACE INTO dim_prioridad VALUES (?, ?)", prioridades)

    # Calendario completo 2025-10-01 a 2026-07-31 (cubre el corte de Properati)
    inicio = date(2025, 10, 1)
    fin = date(2026, 7, 31)
    fechas_map: dict[str, int] = {}
    filas_fecha = []
    actual = inicio
    sk = 1
    while actual <= fin:
        iso = actual.isoformat()
        fechas_map[iso] = sk
        dow = actual.weekday()
        filas_fecha.append(
            (
                sk,
                iso,
                actual.year,
                (actual.month - 1) // 3 + 1,
                actual.month,
                _MESES_ES[actual.month],
                actual.day,
                dow + 1,
                _DIAS_ES[dow],
                1 if dow >= 5 else 0,
            )
        )
        actual += timedelta(days=1)
        sk += 1
    conn.executemany(
        "INSERT OR REPLACE INTO dim_fecha VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        filas_fecha,
    )

    # Inmobiliarias reales observadas en Databricks Q01 + muestra representativa activa/baja
    inmobiliarias = [
        # Las 5 activas con reclamos abiertos verificadas en Q01 de Databricks
        (1, "INM-104", "Juárez & Medina Negocios Inmobiliarios", "30714582910", "Capital Federal", "Palermo", "Premium", 330000.0, "2022-05-10", None, 1),
        (2, "INM-108", "Estudio Gómez - Cabrera", "30715223419", "Buenos Aires", "San Isidro", "Profesional", 180000.0, "2023-02-14", None, 1),
        (3, "INM-112", "Castro & Moreno Negocios Inmobiliarios", "30716334521", "Córdoba", "Córdoba", "Profesional", 180000.0, "2023-08-01", None, 1),
        (4, "INM-119", "Inmobiliaria Flores", "30717445632", "Santa Fe", "Rosario", "Profesional", 180000.0, "2024-01-20", None, 1),
        (5, "INM-125", "Silva & Díaz Negocios Inmobiliarios", "30718556743", "Mendoza", "Mendoza", "Básico", 95000.0, "2024-06-15", None, 1),
        # Más cuentas activas con distintos niveles de riesgo/reclamos recientes
        (6, "INM-131", "Propiedades del Sur SA", "30719667854", "Buenos Aires", "La Plata", "Premium", 330000.0, "2021-11-05", None, 1),
        (7, "INM-142", "Inmobiliaria Belgrano Norte", "30710778965", "Capital Federal", "Belgrano", "Premium", 330000.0, "2022-09-12", None, 1),
        (8, "INM-156", "Torres & Asociados Bienes Raíces", "30711889076", "Córdoba", "Villa Carlos Paz", "Profesional", 180000.0, "2023-11-18", None, 1),
        (9, "INM-163", "Alvarez Propiedades", "30712990187", "Chaco", "Resistencia", "Básico", 95000.0, "2024-03-04", None, 1),
        (10, "INM-174", "Litoral Inmuebles SRL", "30713101298", "Corrientes", "Corrientes", "Profesional", 180000.0, "2023-04-22", None, 1),
        (11, "INM-188", "Patagonia Hábitat", "30714212309", "Neuquén", "Neuquén", "Premium", 330000.0, "2022-01-30", None, 1),
        (12, "INM-195", "Vega Inmobiliaria", "30715323410", "Buenos Aires", "Tigre", "Básico", 95000.0, "2025-01-10", None, 1),
        # Cuentas dadas de baja luego de reclamos (para análisis de churn Q03/Q12)
        (13, "INM-201", "Costa Urbana Propiedades", "30716434521", "Buenos Aires", "Mar del Plata", "Premium", 330000.0, "2022-07-01", "2026-06-20", 1),
        (14, "INM-208", "Norte Realty Group", "30717545632", "Capital Federal", "Recoleta", "Profesional", 180000.0, "2023-05-12", "2026-06-15", 1),
        (15, "INM-215", "Pampa Inmuebles", "30718656743", "Córdoba", "Río Cuarto", "Básico", 95000.0, "2024-02-08", "2026-07-05", 1),
    ]
    conn.executemany(
        "INSERT OR REPLACE INTO dim_inmobiliaria VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        inmobiliarias,
    )

    def fsk(iso: str | None) -> int | None:
        return fechas_map[iso] if iso is not None else None

    # Reclamos realistas con señales NLP de E3 (intención de baja, sin respuesta, facturación, urgencia, consultas)
    reclamos = [
        # INM-104 (Premium, 1 abierto + 2 recientes -> altísimo riesgo!)
        ("RC-105251", 1, fsk("2026-07-28"), None, 1, 1, 1, None,
         "Urgente: recibimos factura tipo B cuando necesitamos factura tipo A y llevamos dias sin respuesta. Si no lo resuelven hoy vamos a dar de baja el servicio."),
        ("RC-105110", 1, fsk("2026-07-15"), fsk("2026-07-21"), 2, 3, 1, 6,
         "Bajaron mucho las consultas y los leads llegan con datos de contacto que no sirven. Necesitamos revision a la brevedad."),
        ("RC-104980", 1, fsk("2026-06-25"), fsk("2026-07-01"), 3, 4, 2, 6,
         "Varios avisos destacados dejaron de aparecer en la primera pagina de Palermo."),
        # INM-108 (Profesional, 1 abierto + 1 reciente)
        ("RC-105040", 2, fsk("2026-07-27"), None, 1, 1, 1, None,
         "Falta claridad sobre el ultimo aumento aplicado a la tarifa de la suscripcion. Llevo dias sin respuesta y estoy evaluando cancelar el plan."),
        ("RC-104912", 2, fsk("2026-07-05"), fsk("2026-07-10"), 4, 2, 2, 5,
         "Al editar el precio de un departamento el aviso tarda horas en actualizarse."),
        # INM-112 (Profesional, 1 abierto + 1 reciente)
        ("RC-105032", 3, fsk("2026-07-26"), None, 3, 2, 2, None,
         "Los avisos se duplican al momento de editarlos desde el panel web y no contestan nuestros tickets desde la semana pasada."),
        ("RC-104890", 3, fsk("2026-07-02"), fsk("2026-07-04"), 2, 3, 2, 2,
         "Consultamos por caida de contactos en propiedades de alquiler en Cordoba."),
        # INM-119 (Profesional, 1 abierto)
        ("RC-105057", 4, fsk("2026-07-25"), None, 1, 4, 2, None,
         "Nuestros avisos destacados en Rosario perdieron visibilidad y se duplican al editar las fotos."),
        # INM-125 (Básico, 1 abierto)
        ("RC-105088", 5, fsk("2026-07-29"), None, 4, 2, 3, None,
         "No puedo subir fotos nuevas en un aviso de venta, necesito ayuda antes de manana."),
        # INM-131 (Premium, cerrados recientes con señal fuerte de baja y sin respuesta -> E3)
        ("RC-105210", 6, fsk("2026-07-24"), fsk("2026-07-30"), 2, 6, 1, 6,
         "Queremos cancelar el plan porque pagamos tarifa Premium y hace una semana sin respuesta de soporte por la integracion de avisos."),
        ("RC-105140", 6, fsk("2026-07-10"), fsk("2026-07-14"), 1, 1, 1, 4,
         "Nos cobraron un recargo incorrecto en la factura mensual."),
        # INM-142 (Premium, reclamos por calidad de consultas)
        ("RC-105190", 7, fsk("2026-07-22"), fsk("2026-07-25"), 3, 3, 1, 3,
         "Urgente: casi no recibimos consultas este mes y los pocos prospectos no responden. Estamos evaluando dejar el portal."),
        # INM-156 (Profesional)
        ("RC-105015", 8, fsk("2026-07-18"), fsk("2026-07-20"), 1, 5, 2, 2,
         "Consultamos opciones para ajustar la tarifa mensual por temporada baja."),
        # INM-163 (Básico)
        ("RC-104850", 9, fsk("2026-06-14"), fsk("2026-06-16"), 4, 7, 3, 2,
         "Consulta general sobre como ordenar las fotos de portada."),
        # INM-174 (Profesional)
        ("RC-105175", 10, fsk("2026-07-20"), fsk("2026-07-26"), 2, 1, 2, 6,
         "Demora en acreditar una nota de credito por error de cobro en julio."),
        # INM-188 (Premium, sin reclamos recientes graves)
        ("RC-104610", 11, fsk("2026-05-10"), fsk("2026-05-11"), 1, 7, 3, 1,
         "Solicitud de alta de un nuevo asesor en el CRM."),
        # Cuentas que se dieron de baja después de reclamar
        ("RC-104701", 13, fsk("2026-06-05"), fsk("2026-06-12"), 1, 1, 1, 7,
         "Aumento desmedido de tarifa y sin respuesta de cuentas, procedemos a dar de baja la cuenta."),
        ("RC-104720", 14, fsk("2026-06-02"), fsk("2026-06-09"), 2, 3, 1, 7,
         "Muy pocas consultas en Recoleta y demora constante de soporte, decidimos no seguir."),
        ("RC-104810", 15, fsk("2026-06-22"), fsk("2026-06-28"), 3, 1, 2, 6,
         "Error repetido de facturacion mensual sin solucion, solicitamos cancelar."),
    ]
    conn.executemany(
        "INSERT OR REPLACE INTO fact_reclamo VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        reclamos,
    )

    # Consultas de compradores representativas (2025 y 2026, con respondidas y sin responder)
    consultas = []
    asesores = ["AS-01", "AS-02", "AS-03", "AS-04", "AS-05"]
    sectores = ["ventas", "alquileres", "comercial", "atencion_cliente", "obras"]
    idx_q = 1
    for inmob_sk in range(1, 16):
        # Cuentas en riesgo tienen menos consultas en julio 2026
        n_julio = 2 if inmob_sk in (1, 2, 6, 7) else 10
        for d in range(n_julio):
            dia = date(2026, 7, 1 + (d * 2) % 28)
            sin_resp = (idx_q % 4 == 0)
            segs = None if sin_resp else (1800 + (idx_q % 9) * 1800)
            f_resp = None if sin_resp else dia.isoformat()
            consultas.append(
                (
                    "sistema_2026",
                    f"Q-2026-{idx_q:05d}",
                    inmob_sk,
                    fsk(dia.isoformat()),
                    fsk(dia.isoformat()),
                    fsk(f_resp),
                    (idx_q % 4) + 1,
                    f"AV-{inmob_sk:03d}-{d:02d}",
                    f"USR-{idx_q:04d}",
                    asesores[idx_q % len(asesores)],
                    sectores[idx_q % len(sectores)],
                    f"{dia.isoformat()} 10:00:00",
                    f"{dia.isoformat()} 10:05:00",
                    None if sin_resp else f"{dia.isoformat()} 12:00:00",
                    segs,
                )
            )
            idx_q += 1
        # Consultas históricas en 2025 para comparar sistema_2025 vs sistema_2026
        for d in range(3):
            dia = date(2025, 11, 5 + d * 7)
            sin_resp = (idx_q % 3 == 0)
            segs = None if sin_resp else (3600 + (idx_q % 6) * 1800)
            f_resp = None if sin_resp else dia.isoformat()
            consultas.append(
                (
                    "sistema_2025",
                    f"Q-2025-{idx_q:05d}",
                    inmob_sk,
                    fsk(dia.isoformat()),
                    fsk(dia.isoformat()),
                    fsk(f_resp),
                    (idx_q % 4) + 1,
                    f"AV-{inmob_sk:03d}-H{d}",
                    f"USR-H{idx_q:04d}",
                    asesores[idx_q % len(asesores)],
                    sectores[idx_q % len(sectores)],
                    f"{dia.isoformat()} 11:00:00",
                    f"{dia.isoformat()} 11:10:00",
                    None if sin_resp else f"{dia.isoformat()} 14:00:00",
                    segs,
                )
            )
            idx_q += 1
    conn.executemany(
        "INSERT OR REPLACE INTO fact_consulta VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        consultas,
    )

    # Protocolo de retención (exactamente el mismo generador Medallion)
    for reg in generar_registros_protocolo():
        vigencia = "obsoleta" if "OBSOLET" in reg["estado_raw"].upper() or reg["version_raw"] == "v1.0" else "vigente"
        conn.execute(
            "INSERT OR REPLACE INTO corpus_protocolo_retencion VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                reg["id_documento"],
                reg["fuente"],
                "politica",
                reg["version_raw"].lower(),
                vigencia,
                reg["fecha_publicacion"],
                reg["seccion"],
                reg["texto_crudo"],
            ),
        )
    conn.commit()


class ProveedorDatosGold:
    """Abstracción unificada para consultar Gold en Spark (Databricks) o SQLite local."""

    def __init__(
        self,
        *,
        catalogo: str = "workspace",
        spark: Any | None = None,
        ruta_sqlite: str | Path | None = None,
        usar_demo_si_falta: bool = True,
        forzar_demo: bool = False,
    ) -> None:
        self.catalogo = catalogo.strip() or "workspace"
        self.spark = spark
        self._conn: sqlite3.Connection | None = None
        self._sql_lock = threading.Lock()
        self._cache_valores_ejemplo: dict[str, Any] | None = None

        if spark is not None and not forzar_demo:
            self.modo = "databricks_spark"
            self.origen_descripcion = f"Databricks Unity Catalog ({self.catalogo}.gold)"
        else:
            ruta = Path(ruta_sqlite) if ruta_sqlite is not None else RUTA_SQLITE_DEFECTO
            if not forzar_demo and ruta.is_file():
                self._conn = sqlite3.connect(str(ruta), check_same_thread=False)
                self._conn.row_factory = sqlite3.Row
                # Optimizaciones de solo lectura para consultas rápidas sobre snapshot Gold local
                self._conn.execute("PRAGMA temp_store = MEMORY")
                self._conn.execute("PRAGMA cache_size = -64000")
                self._conn.execute("PRAGMA mmap_size = 268435456")
                self.modo = "sqlite_exportado"
                self.origen_descripcion = f"Snapshot local Gold ({ruta.name})"
            elif usar_demo_si_falta:
                self._conn = sqlite3.connect(":memory:", check_same_thread=False)
                self._conn.row_factory = sqlite3.Row
                _crear_esquema_sqlite(self._conn)
                _poblar_datos_demo_realistas(self._conn)
                self.modo = "sqlite_local_demo"
                self.origen_descripcion = "Muestra de prueba offline (15 cuentas · sin snapshot real)"
            else:
                raise FileNotFoundError(f"No se encontró la base local SQLite: {ruta}")

    def resumen_datos(self) -> dict[str, Any]:
        """Devuelve conteos básicos de las tablas Gold conectadas."""
        tablas = ("dim_inmobiliaria", "fact_reclamo", "fact_consulta", "corpus_protocolo_retencion")

        def _contar(tabla: str) -> tuple[str, int]:
            _, filas = self.ejecutar_sql(f"SELECT COUNT(*) AS n FROM {self.catalogo}.gold.{tabla}")
            return tabla, int(filas[0]["n"]) if filas else 0

        if self.spark is not None:
            with ThreadPoolExecutor(max_workers=len(tablas)) as pool:
                conteos = dict(pool.map(_contar, tablas))
        else:
            conteos = dict(_contar(t) for t in tablas)

        return {
            "modo": self.modo,
            "origen": self.origen_descripcion,
            "es_dataset_completo": self.modo in {"databricks_spark", "sqlite_exportado"},
            "conteos": conteos,
        }

    def ejecutar_sql(self, sql: str) -> tuple[list[str], list[dict[str, Any]]]:
        """Ejecuta una consulta de solo lectura y devuelve (columnas, filas_dict)."""
        if self.spark is not None:
            df = self.spark.sql(sql)
            return list(df.columns), [r.asDict(recursive=True) for r in df.collect()]

        assert self._conn is not None
        sql_sqlite = _adaptar_spark_sql_a_sqlite(sql, catalogo=self.catalogo)
        with self._sql_lock:
            cur = self._conn.execute(sql_sqlite)
            columnas = [desc[0] for desc in (cur.description or [])]
            filas = [dict(fila) for fila in cur.fetchall()]
        return columnas, filas

    def crear_ejecutor_sql(self) -> EjecutorSQL:
        """Devuelve un callable compatible con `AsistenteTextToSQL`."""
        return self.ejecutar_sql

    def cargar_chunks_protocolo(self) -> list[Chunk]:
        """Carga los chunks del protocolo desde Gold (`corpus_protocolo_retencion`)."""
        _, filas = self.ejecutar_sql(
            f"""
            SELECT chunk_id, fuente, tipo, version, vigencia, fecha, seccion, texto
            FROM {self.catalogo}.gold.corpus_protocolo_retencion
            ORDER BY chunk_id ASC
            """
        )
        return [
            Chunk(
                chunk_id=str(f["chunk_id"]),
                texto=str(f["texto"]),
                metadata={
                    "fuente": str(f["fuente"]),
                    "tipo": str(f["tipo"]),
                    "version": str(f["version"]),
                    "vigencia": str(f["vigencia"]),
                    "fecha": str(f["fecha"]),
                    "seccion": str(f["seccion"]),
                },
            )
            for f in filas
        ]

    def cargar_chunks_reclamos(self, limite: int | None = None) -> list[Chunk]:
        """Carga reclamos con metadata de cliente desde Gold (`fact_reclamo` + dimensiones)."""
        clausula_limit = f"LIMIT {int(limite)}" if limite is not None else ""
        _, filas = self.ejecutar_sql(
            f"""
            SELECT
                r.id_reclamo,
                r.texto,
                i.id_inmobiliaria,
                i.razon_social,
                COALESCE(i.plan, 'sin_plan') AS plan,
                COALESCE(p.prioridad_asignada, 'sin_prioridad') AS prioridad_asignada,
                COALESCE(c.categoria, 'sin_categoria') AS categoria,
                CAST(f.fecha AS TEXT) AS fecha_reclamo
            FROM {self.catalogo}.gold.fact_reclamo r
            JOIN {self.catalogo}.gold.dim_inmobiliaria i
              ON r.inmobiliaria_sk = i.inmobiliaria_sk AND i.es_actual = true
            LEFT JOIN {self.catalogo}.gold.dim_prioridad p
              ON r.prioridad_sk = p.prioridad_sk
            LEFT JOIN {self.catalogo}.gold.dim_categoria_reclamo c
              ON r.categoria_sk = c.categoria_sk
            LEFT JOIN {self.catalogo}.gold.dim_fecha f
              ON r.fecha_reclamo_sk = f.fecha_sk
            WHERE r.texto IS NOT NULL AND TRIM(r.texto) <> ''
            ORDER BY f.fecha DESC, r.id_reclamo ASC
            {clausula_limit}
            """.replace("CAST(f.fecha AS TEXT)", "CAST(f.fecha AS STRING)" if self.spark is not None else "CAST(f.fecha AS TEXT)")
        )
        return cargar_reclamos_desde_registros(filas)

    def obtener_valores_ejemplo(self) -> dict[str, Any]:
        """Devuelve valores distintos y conteos Gold (cacheados en memoria) para Text-to-SQL."""
        if self._cache_valores_ejemplo is not None:
            return self._cache_valores_ejemplo

        tablas_contar = [t for t in _TABLAS_GOLD if t != "corpus_protocolo_retencion"]
        pares = [
            ("dim_inmobiliaria", "plan"),
            ("dim_inmobiliaria", "provincia"),
            ("dim_prioridad", "prioridad_asignada"),
            ("dim_categoria_reclamo", "categoria"),
            ("dim_canal", "canal"),
            ("fact_consulta", "sistema_origen"),
        ]

        def _contar(tabla: str) -> tuple[str, int]:
            _, filas = self.ejecutar_sql(f"SELECT COUNT(*) AS n FROM {self.catalogo}.gold.{tabla}")
            return tabla, int(filas[0]["n"]) if filas else 0

        def _distintos(par: tuple[str, str]) -> tuple[str, list[str]]:
            tabla, col = par
            _, rows = self.ejecutar_sql(
                f"SELECT DISTINCT {col} AS v FROM {self.catalogo}.gold.{tabla} "
                f"WHERE {col} IS NOT NULL ORDER BY v LIMIT 20"
            )
            return f"{tabla}.{col}", [str(r["v"]) for r in rows]

        def _rango_fechas() -> dict[str, str | None]:
            _, rf = self.ejecutar_sql(
                f"SELECT MIN(fecha) AS min_f, MAX(fecha) AS max_f FROM {self.catalogo}.gold.dim_fecha"
            )
            return {"min": str(rf[0]["min_f"]), "max": str(rf[0]["max_f"])} if rf else {"min": None, "max": None}

        if self.spark is not None:
            with ThreadPoolExecutor(max_workers=6) as pool:
                fut_rango = pool.submit(_rango_fechas)
                futs_conteos = [pool.submit(_contar, t) for t in tablas_contar]
                futs_valores = [pool.submit(_distintos, p) for p in pares]
                rango = fut_rango.result()
                conteos = dict(f.result() for f in futs_conteos)
                valores = dict(f.result() for f in futs_valores)
        else:
            conteos = dict(_contar(t) for t in tablas_contar)
            rango = _rango_fechas()
            valores = dict(_distintos(p) for p in pares)

        self._cache_valores_ejemplo = {
            "catalogo": self.catalogo,
            "valores_distintos": valores,
            "rango_fechas": rango,
            "conteos": conteos,
        }
        return self._cache_valores_ejemplo


def exportar_gold_a_sqlite(
    spark: Any,
    catalogo: str = "workspace",
    ruta_salida: str | Path | None = None,
    tamano_lote: int = 10_000,
) -> Path:
    """Exporta un snapshot completo de `<catalogo>.gold.*` a SQLite indexado para uso local.

    Construye cada tabla SQLite dinámicamente desde el esquema real de Spark (para preservar
    exactamente todas las columnas de `workspace.gold`), escribe primero en almacenamiento
    temporal local (evitando bloqueos FUSE en `/Workspace`) y luego copia el archivo final.
    """
    destino = Path(ruta_salida) if ruta_salida is not None else RUTA_SQLITE_DEFECTO
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.exists():
        destino.unlink()

    cat = catalogo.strip().strip("`")
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_db = Path(tmpdir) / "gold_local.sqlite"
        conn = sqlite3.connect(str(tmp_db))
        conn.execute("PRAGMA journal_mode = MEMORY")
        conn.execute("PRAGMA synchronous = OFF")

        for tabla in _TABLAS_GOLD:
            df = spark.table(f"`{cat}`.`gold`.`{tabla}`")
            cols = list(df.columns)
            if hasattr(df, "schema") and getattr(df.schema, "fields", None):
                defs = ", ".join(
                    f'"{campo.name}" {_tipo_sqlite_desde_spark(campo)}'
                    for campo in df.schema.fields
                )
            else:
                defs = ", ".join(f'"{c}"' for c in cols)

            conn.execute(f'DROP TABLE IF EXISTS "{tabla}"')
            conn.execute(f'CREATE TABLE "{tabla}" ({defs})')

            placeholders = ", ".join("?" for _ in cols)
            col_list = ", ".join(f'"{c}"' for c in cols)
            sql_insert = f'INSERT INTO "{tabla}" ({col_list}) VALUES ({placeholders})'

            iterador = df.toLocalIterator() if hasattr(df, "toLocalIterator") else df.collect()
            lote: list[tuple[Any, ...]] = []
            total_tabla = 0
            for fila in iterador:
                lote.append(tuple(_normalizar_valor_sqlite(fila[c]) for c in cols))
                if len(lote) >= tamano_lote:
                    conn.executemany(sql_insert, lote)
                    total_tabla += len(lote)
                    lote.clear()
            if lote:
                conn.executemany(sql_insert, lote)
                total_tabla += len(lote)
            print(f"  - {tabla}: {total_tabla:,} filas exportadas", flush=True)

        _crear_indices_sqlite(conn)
        conn.commit()
        conn.close()

        shutil.copy2(tmp_db, destino)

    mb = destino.stat().st_size / (1024 * 1024)
    print(f"Archivo SQLite generado: {destino} ({mb:.1f} MB)", flush=True)
    return destino


def crear_sesion_databricks(perfil: str | None = None) -> Any:
    """Crea una sesión Spark Serverless vía `databricks-connect` para consultar Gold en vivo."""
    import os

    from src.text_to_sql.cliente_llm import cargar_env_local

    cargar_env_local(RAIZ_REPO / ".env")

    try:
        from databricks.connect import DatabricksSession  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "No está instalado `databricks-connect` en este entorno de Python. "
            "Usá el entorno virtual `.venv` del proyecto o exportá el snapshot real "
            "a `data/gold/gold_local.sqlite`."
        ) from exc

    host = (os.getenv("DATABRICKS_HOST") or "").strip()
    token = (os.getenv("DATABRICKS_TOKEN") or "").strip()

    builder = DatabricksSession.builder
    if host and token:
        builder = builder.host(host).token(token)
    elif perfil:
        builder = builder.profile(perfil)
    return builder.serverless(True).getOrCreate()
