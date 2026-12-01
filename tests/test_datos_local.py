"""Pruebas unitarias de la capa de datos local SQLite Gold para el Agente E5."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from src.agents.datos_local import ProveedorDatosGold, exportar_gold_a_sqlite
from src.text_to_sql.seguridad import validar_sql


class _DFStub:
    def __init__(self, columns: list[str], rows: list[dict]) -> None:
        self.columns = columns
        self._rows = rows

    def toLocalIterator(self):  # noqa: N802
        return iter(self._rows)


class _SparkExportStub:
    def __init__(self, tablas: dict[str, tuple[list[str], list[dict]]]) -> None:
        self._tablas = tablas

    def table(self, nombre_completo: str) -> _DFStub:
        nombre = nombre_completo.replace("`", "").split(".")[-1]
        cols, rows = self._tablas[nombre]
        return _DFStub(cols, rows)


class TestDatosLocalGold(unittest.TestCase):
    def setUp(self) -> None:
        self.datos = ProveedorDatosGold(catalogo="workspace", forzar_demo=True)

    def test_construye_esquema_gold_y_ejecuta_q01_validada(self) -> None:
        sql_q01 = """
        SELECT i.razon_social, i.plan, i.tarifa_mensual_ars, COUNT(r.id_reclamo) AS abiertos
        FROM workspace.gold.fact_reclamo r
        JOIN workspace.gold.dim_inmobiliaria i ON r.inmobiliaria_sk = i.inmobiliaria_sk
        WHERE i.es_actual = true AND i.fecha_baja IS NULL AND r.fecha_resolucion_sk IS NULL
        GROUP BY i.inmobiliaria_sk, i.razon_social, i.plan, i.tarifa_mensual_ars
        ORDER BY abiertos DESC, i.tarifa_mensual_ars DESC
        LIMIT 10
        """
        val = validar_sql(sql_q01, catalogo="workspace")
        self.assertTrue(val.valido)

        cols, filas = self.datos.ejecutar_sql(val.sql_seguro or "")
        self.assertEqual(len(filas), 5)
        self.assertIn("razon_social", cols)
        self.assertEqual(filas[0]["plan"], "Premium")

    def test_carga_chunks_protocolo_y_reclamos_con_metadata(self) -> None:
        proto = self.datos.cargar_chunks_protocolo()
        reclamos = self.datos.cargar_chunks_reclamos()
        self.assertEqual(len(proto), 10)
        self.assertGreaterEqual(len(reclamos), 15)
        planes_proto = " ".join(c.texto for c in proto)
        self.assertIn("Premium", planes_proto)
        self.assertIn("Profesional", planes_proto)
        self.assertIn("Básico", planes_proto)
        self.assertTrue(all("id_inmobiliaria" in c.metadata for c in reclamos))

    def test_valores_ejemplo_incluye_planes_reales_gold(self) -> None:
        valores = self.datos.obtener_valores_ejemplo()
        planes = set(valores["valores_distintos"]["dim_inmobiliaria.plan"])
        self.assertEqual(planes, {"Básico", "Premium", "Profesional"})

    def test_exportar_gold_a_sqlite_normaliza_decimal_y_crea_snapshot_real(self) -> None:
        tablas = {
            "dim_canal": (["canal_sk", "canal"], [{"canal_sk": 1, "canal": "email"}]),
            "dim_categoria_reclamo": (["categoria_sk", "categoria"], [{"categoria_sk": 1, "categoria": "facturacion"}]),
            "dim_prioridad": (["prioridad_sk", "prioridad_asignada"], [{"prioridad_sk": 1, "prioridad_asignada": "alta"}]),
            "dim_fecha": (
                ["fecha_sk", "fecha", "anio", "trimestre", "mes_numero", "mes_nombre", "dia_mes", "dia_semana_numero", "dia_semana_nombre", "semana_iso", "es_fin_de_semana"],
                [{"fecha_sk": 1, "fecha": date(2026, 7, 31), "anio": 2026, "trimestre": 3, "mes_numero": 7, "mes_nombre": "julio", "dia_mes": 31, "dia_semana_numero": 5, "dia_semana_nombre": "viernes", "semana_iso": 31, "es_fin_de_semana": False}],
            ),
            "dim_inmobiliaria": (
                ["inmobiliaria_sk", "id_inmobiliaria", "razon_social", "cuit", "provincia", "zona", "plan", "tarifa_mensual_ars", "fecha_alta", "fecha_baja", "es_actual"],
                [{"inmobiliaria_sk": 1, "id_inmobiliaria": "INM-999", "razon_social": "Real Export SA", "cuit": "30111222334", "provincia": "Capital Federal", "zona": "Palermo", "plan": "Premium", "tarifa_mensual_ars": Decimal("330000.00"), "fecha_alta": date(2024, 1, 1), "fecha_baja": None, "es_actual": True}],
            ),
            "fact_reclamo": (
                ["id_reclamo", "inmobiliaria_sk", "fecha_reclamo_sk", "fecha_resolucion_sk", "canal_sk", "categoria_sk", "prioridad_sk", "dias_hasta_resolucion", "texto"],
                [{"id_reclamo": "RC-999", "inmobiliaria_sk": 1, "fecha_reclamo_sk": 1, "fecha_resolucion_sk": None, "canal_sk": 1, "categoria_sk": 1, "prioridad_sk": 1, "dias_hasta_resolucion": None, "texto": "Reclamo real exportado"}],
            ),
            "fact_consulta": (
                ["sistema_origen", "id_consulta", "inmobiliaria_sk", "fecha_consulta_sk", "fecha_derivacion_sk", "fecha_primera_respuesta_sk", "canal_sk", "id_aviso", "id_usuario", "id_asesor", "sector_derivado", "fecha_hora_consulta", "fecha_hora_derivacion", "fecha_hora_primera_respuesta", "segundos_hasta_primera_respuesta"],
                [],
            ),
            "corpus_protocolo_retencion": (
                ["chunk_id", "fuente", "tipo", "version", "vigencia", "fecha", "seccion", "texto"],
                [{"chunk_id": "proto_v2_01", "fuente": "protocolo_retencion.md", "tipo": "politica", "version": "v2.0", "vigencia": "vigente", "fecha": "2026-06-01", "seccion": "1. Objetivo", "texto": "Regla vigente"}],
            ),
        }
        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp) / "gold_real.sqlite"
            exportar_gold_a_sqlite(_SparkExportStub(tablas), catalogo="workspace", ruta_salida=destino)
            prov = ProveedorDatosGold(catalogo="workspace", ruta_sqlite=destino, usar_demo_si_falta=False)
            resumen = prov.resumen_datos()
            self.assertEqual(resumen["modo"], "sqlite_exportado")
            self.assertTrue(resumen["es_dataset_completo"])
            self.assertEqual(resumen["conteos"]["dim_inmobiliaria"], 1)
            _, filas = prov.ejecutar_sql("SELECT razon_social, tarifa_mensual_ars FROM workspace.gold.dim_inmobiliaria LIMIT 5")
            self.assertEqual(filas[0]["tarifa_mensual_ars"], 330000.0)
            if prov._conn is not None:
                prov._conn.close()


if __name__ == "__main__":
    unittest.main()
