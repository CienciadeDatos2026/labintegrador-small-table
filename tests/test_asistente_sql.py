"""Pruebas unitarias para el orquestador Text-to-SQL y el cargador de .env."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from src.text_to_sql.asistente import AsistenteTextToSQL
from src.text_to_sql.cliente_llm import RespuestaLLM, cargar_env_local


class _ClienteLLMFalso:
    """Stub determinista que devuelve respuestas predefinidas en secuencia."""

    def __init__(self, respuestas: list[str]) -> None:
        self._respuestas = list(respuestas)
        self.llamadas: list[dict[str, str | None]] = []

    def generar(
        self,
        prompt_usuario: str,
        *,
        prompt_sistema: str | None = None,
        temperatura: float = 0.0,
        max_tokens: int = 1024,
    ) -> RespuestaLLM:
        self.llamadas.append({"usuario": prompt_usuario, "sistema": prompt_sistema})
        texto = self._respuestas.pop(0)
        return RespuestaLLM(
            texto=texto,
            modelo="modelo-prueba",
            proveedor="stub",
            latencia_ms=5,
        )


class TestAsistenteTextToSQL(unittest.TestCase):
    def test_exito_primer_intento_con_limit_inyectado(self) -> None:
        llm = _ClienteLLMFalso(
            [
                "```sql\nSELECT COUNT(*) AS total FROM mi_cat.gold.fact_reclamo\n```",
                "Hay 5.285 reclamos registrados en total.",
            ]
        )

        def ejecutor(sql: str) -> tuple[list[str], list[dict[str, int]]]:
            self.assertIn("LIMIT 100", sql)
            return ["total"], [{"total": 5285}]

        asistente = AsistenteTextToSQL(
            catalogo="mi_cat",
            cliente_llm=llm,
            ejecutor_sql=ejecutor,
        )
        res = asistente.consultar("¿Cuántos reclamos hay?")

        self.assertTrue(res.exito)
        self.assertEqual(len(res.intentos), 1)
        self.assertEqual(res.filas, [{"total": 5285}])
        self.assertIn("5.285", res.respuesta_natural or "")

    def test_autocorreccion_tras_error_de_seguridad_y_spark(self) -> None:
        llm = _ClienteLLMFalso(
            [
                # Intento 1: tabla sin catálogo (falla validación de seguridad)
                "SELECT * FROM gold.fact_reclamo",
                # Intento 2: columna inexistente (pasa seguridad, falla en Spark)
                "SELECT columna_mala FROM mi_cat.gold.fact_reclamo LIMIT 5",
                # Intento 3: consulta correcta
                "SELECT id_reclamo FROM mi_cat.gold.fact_reclamo LIMIT 5",
            ]
        )

        def ejecutor(sql: str) -> tuple[list[str], list[dict[str, str]]]:
            if "columna_mala" in sql:
                raise RuntimeError("UNRESOLVED_COLUMN: columna_mala")
            return ["id_reclamo"], [{"id_reclamo": "RC-100001"}]

        asistente = AsistenteTextToSQL(
            catalogo="mi_cat",
            cliente_llm=llm,
            ejecutor_sql=ejecutor,
            max_reintentos=2,
        )
        res = asistente.consultar("Dame 5 reclamos", redactar_respuesta=False)

        self.assertTrue(res.exito)
        self.assertEqual(len(res.intentos), 3)
        self.assertTrue(res.intentos[0].errores_validacion)
        self.assertIn("UNRESOLVED_COLUMN", res.intentos[1].error_ejecucion or "")
        self.assertEqual(res.filas, [{"id_reclamo": "RC-100001"}])

    def test_falla_si_agota_reintentos_por_bloqueo_ddl(self) -> None:
        llm = _ClienteLLMFalso(
            [
                "DROP TABLE mi_cat.gold.fact_reclamo",
                "DELETE FROM mi_cat.gold.fact_reclamo",
            ]
        )

        def ejecutor(_sql: str) -> tuple[list[str], list[dict[str, str]]]:
            raise AssertionError("No debería ejecutarse ninguna sentencia DDL/DML")

        asistente = AsistenteTextToSQL(
            catalogo="mi_cat",
            cliente_llm=llm,
            ejecutor_sql=ejecutor,
            max_reintentos=1,
        )
        res = asistente.consultar("Borrá la tabla de reclamos", redactar_respuesta=False)

        self.assertFalse(res.exito)
        self.assertEqual(len(res.intentos), 2)
        self.assertIsNotNone(res.error_final)

    def test_cargar_env_local_lee_pares_clave_valor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            archivo = Path(tmp) / ".env"
            archivo.write_text(
                "# comentario\nTEST_E4_CLAVE='valor_prueba'\n",
                encoding="utf-8",
            )
            cargadas = cargar_env_local(archivo)
            self.assertEqual(cargadas.get("TEST_E4_CLAVE"), "valor_prueba")


if __name__ == "__main__":
    unittest.main()
