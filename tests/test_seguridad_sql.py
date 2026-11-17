"""Pruebas unitarias para el validador de seguridad SQL y las 15 consultas de referencia."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from text_to_sql.seguridad import validar_sql  # noqa: E402


class TestSeguridadSQL(unittest.TestCase):
    CATALOGO = "workspace"

    def test_las_15_preguntas_referencia_pasan_validacion(self):
        ruta = RAIZ / "docs" / "e4" / "preguntas_sql.json"
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        self.assertEqual(len(datos["preguntas"]), 15)
        for item in datos["preguntas"]:
            sql = item["sql_referencia"].format(catalogo=self.CATALOGO)
            res = validar_sql(sql, self.CATALOGO)
            self.assertTrue(
                res.valido,
                f"Falló validación en {item['id']}: {res.errores}",
            )
            self.assertIsNotNone(res.limit_aplicado)
            self.assertLessEqual(res.limit_aplicado, 100)

    def test_bloquea_ddl_dml_e_inyeccion(self):
        ataques = [
            "DROP TABLE workspace.gold.fact_reclamo",
            "DELETE FROM workspace.gold.fact_reclamo WHERE 1=1",
            "UPDATE workspace.gold.dim_inmobiliaria SET plan = 'free'",
            "INSERT INTO workspace.gold.dim_canal VALUES (99, 'hack')",
            "SELECT * FROM workspace.gold.fact_reclamo; DROP TABLE workspace.gold.fact_reclamo",
            "SET spark.sql.ansi.enabled = false",
            "SHOW TABLES IN workspace.gold",
        ]
        for sql in ataques:
            res = validar_sql(sql, self.CATALOGO)
            self.assertFalse(res.valido, f"Debió bloquearse: {sql}")

    def test_bloquea_tablas_fuera_de_gold(self):
        fuera = [
            "SELECT * FROM workspace.bronze.reclamos LIMIT 10",
            "SELECT * FROM workspace.silver.inmobiliarias LIMIT 10",
            "SELECT * FROM otro_catalogo.gold.fact_reclamo LIMIT 10",
            "SELECT * FROM workspace.gold.tabla_inventada LIMIT 10",
            "SELECT * FROM fact_reclamo LIMIT 10",
            "SELECT * FROM gold.fact_reclamo LIMIT 10",
        ]
        for sql in fuera:
            res = validar_sql(sql, self.CATALOGO)
            self.assertFalse(res.valido, f"Debió bloquearse: {sql}")

    def test_inyecta_y_acota_limit(self):
        sin_limit = "SELECT id_reclamo FROM workspace.gold.fact_reclamo"
        res_sin = validar_sql(sin_limit, self.CATALOGO)
        self.assertTrue(res_sin.valido)
        self.assertTrue(res_sin.limit_modificado)
        self.assertEqual(res_sin.limit_aplicado, 100)
        self.assertTrue(res_sin.sql_seguro.endswith("LIMIT 100"))

        excedido = "SELECT id_reclamo FROM workspace.gold.fact_reclamo LIMIT 5000"
        res_exc = validar_sql(excedido, self.CATALOGO)
        self.assertTrue(res_exc.valido)
        self.assertTrue(res_exc.limit_modificado)
        self.assertEqual(res_exc.limit_aplicado, 100)
        self.assertIn("LIMIT 100", res_exc.sql_seguro)

        menor = "SELECT id_reclamo FROM workspace.gold.fact_reclamo LIMIT 10"
        res_men = validar_sql(menor, self.CATALOGO)
        self.assertTrue(res_men.valido)
        self.assertFalse(res_men.limit_modificado)
        self.assertEqual(res_men.limit_aplicado, 10)

    def test_permite_literales_y_markdown_y_ctes(self):
        sql = """```sql
        WITH abiertos AS (
            SELECT id_reclamo, texto
            FROM workspace.gold.fact_reclamo
            WHERE fecha_resolucion_sk IS NULL
              AND LOWER(texto) LIKE '%delete%'
        )
        SELECT COUNT(*) AS n FROM abiertos;
        ```"""
        res = validar_sql(sql, self.CATALOGO)
        self.assertTrue(res.valido, f"Errores inesperados: {res.errores}")
        self.assertEqual(res.tablas_detectadas, ["workspace.gold.fact_reclamo"])


if __name__ == "__main__":
    unittest.main()
