"""Regresiones de la comparación de resultados de Text-to-SQL."""

from decimal import Decimal
import unittest

from src.text_to_sql.evaluacion import coinciden_resultados


class TestEvaluacionTextToSQL(unittest.TestCase):
    def test_detecta_conteos_incorrectos_con_la_misma_cantidad_de_filas(self) -> None:
        columnas = ["es_fin_de_semana", "total_consultas"]
        referencia = [
            {"es_fin_de_semana": False, "total_consultas": 100},
            {"es_fin_de_semana": True, "total_consultas": 20},
        ]
        generadas = [
            {"es_fin_de_semana": False, "total_consultas": 90},
            {"es_fin_de_semana": True, "total_consultas": 17},
        ]
        self.assertFalse(coinciden_resultados(columnas, referencia, columnas, generadas))

    def test_acepta_filas_y_columnas_reordenadas_con_numeros_equivalentes(self) -> None:
        self.assertTrue(coinciden_resultados(
            ["canal", "promedio"],
            [{"canal": "web", "promedio": Decimal("2.40")}, {"canal": "mail", "promedio": None}],
            ["promedio", "CANAL"],
            [{"CANAL": "mail", "promedio": None}, {"CANAL": "web", "promedio": 2.4}],
        ))

    def test_acepta_alias_alternativo_por_posicion(self) -> None:
        self.assertTrue(coinciden_resultados(["total"], [{"total": 10}], ["n"], [{"n": 10}]))

    def test_conserva_las_multiplicidades(self) -> None:
        self.assertFalse(coinciden_resultados(
            ["total"], [{"total": 1}, {"total": 2}],
            ["total"], [{"total": 1}, {"total": 1}],
        ))

    def test_booleano_y_numero_son_distintos(self) -> None:
        self.assertFalse(coinciden_resultados(
            ["resultado"], [{"resultado": True}], ["resultado"], [{"resultado": 1}],
        ))

    def test_rechaza_resultados_con_una_estructura_inesperada(self) -> None:
        self.assertFalse(coinciden_resultados(
            ["resultado"], [{"resultado": 1}], ["resultado"], [{"resultado": [1]}],
        ))
