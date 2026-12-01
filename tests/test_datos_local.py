"""Pruebas unitarias de la capa de datos local SQLite Gold para el Agente E5."""

from __future__ import annotations

import unittest

from src.agents.datos_local import ProveedorDatosGold
from src.text_to_sql.seguridad import validar_sql


class TestDatosLocalGold(unittest.TestCase):
    def setUp(self) -> None:
        self.datos = ProveedorDatosGold(catalogo="workspace")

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


if __name__ == "__main__":
    unittest.main()
