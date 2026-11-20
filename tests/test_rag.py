"""Pruebas unitarias para el módulo RAG (chunking, vigencia, metadata, Recall@k y abstención)."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

from src.rag.asistente_rag import AsistenteRAG, FRASE_ABSTENCION, evaluar_recall_at_k
from src.rag.corpus import cargar_reclamos_desde_registros, chunkear_protocolo_markdown
from src.rag.generar_protocolo import generar_registros_protocolo
from src.rag.recuperador import RecuperadorBM25, RecuperadorHibrido, RecuperadorTFIDF
from src.text_to_sql.cliente_llm import RespuestaLLM

RAIZ = Path(__file__).resolve().parents[1]


class _LLMStubRAG:
    def __init__(self, respuesta: str) -> None:
        self._respuesta = respuesta

    def generar(self, prompt_usuario: str, **_kwargs) -> RespuestaLLM:
        return RespuestaLLM(texto=self._respuesta, modelo="stub-rag", proveedor="stub")


class TestModuloRAG(unittest.TestCase):
    def setUp(self) -> None:
        self.chunks_proto = chunkear_protocolo_markdown()
        self.chunks_reclamos = cargar_reclamos_desde_registros(
            [
                {
                    "id_reclamo": "RC-90001",
                    "id_inmobiliaria": 104,
                    "razon_social": "Inmobiliaria Norte SA",
                    "plan": "Oro",
                    "prioridad_asignada": "alta",
                    "categoria": "facturacion",
                    "fecha_reclamo": "2026-03-10",
                    "texto": "Nos cobraron dos veces la factura mensual de marzo y nadie responde.",
                },
                {
                    "id_reclamo": "RC-90002",
                    "id_inmobiliaria": 205,
                    "razon_social": "Propiedades Sur SRL",
                    "plan": "Bronce",
                    "prioridad_asignada": "baja",
                    "categoria": "tecnico",
                    "fecha_reclamo": "2026-03-11",
                    "texto": "No puedo subir las fotos nuevas en el portal web.",
                },
            ]
        )
        self.todos_chunks = self.chunks_proto + self.chunks_reclamos

    def test_chunking_separa_vigente_y_obsoleta(self) -> None:
        vigencias = {c.metadata["vigencia"] for c in self.chunks_proto}
        self.assertEqual(vigencias, {"vigente", "obsoleta"})
        obsoletos = [c for c in self.chunks_proto if c.metadata["vigencia"] == "obsoleta"]
        self.assertTrue(len(obsoletos) >= 2)
        self.assertTrue(all(c.metadata["version"] == "v1.0" for c in obsoletos))

    def test_filtro_vigencia_evita_politica_derogada(self) -> None:
        rec = RecuperadorHibrido(self.todos_chunks)
        res = rec.buscar(
            "plazo maximo SLA reclamo urgente",
            k=3,
            filtros={"tipo": "politica", "vigencia": "vigente"},
        )
        self.assertTrue(res)
        self.assertTrue(all(r.chunk.metadata["vigencia"] == "vigente" for r in res))
        self.assertIn("24 horas", res[0].chunk.texto.lower())

    def test_filtro_metadata_por_inmobiliaria_y_plan(self) -> None:
        rec = RecuperadorBM25(self.todos_chunks)
        res = rec.buscar(
            "factura cobro",
            k=3,
            filtros={"tipo": "reclamo", "id_inmobiliaria": 104, "plan": "Oro"},
        )
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0].chunk.metadata["id_reclamo"], "RC-90001")

    def test_evaluacion_recall_en_benchmark_rag(self) -> None:
        bench = json.loads((RAIZ / "docs" / "e4" / "preguntas_rag.json").read_text(encoding="utf-8"))
        for cls in (RecuperadorBM25, RecuperadorTFIDF, RecuperadorHibrido):
            rec = cls(self.todos_chunks)
            metricas = evaluar_recall_at_k(rec, bench["preguntas"], k=3)
            self.assertEqual(metricas["total_evaluadas"], 10)
            self.assertGreaterEqual(
                metricas["recall_at_k"],
                0.9,
                f"Recall@3 bajo para {cls.__name__}: {metricas}",
            )

    def test_abstencion_en_pregunta_fuera_de_dominio(self) -> None:
        rec = RecuperadorHibrido(self.todos_chunks)
        asistente = AsistenteRAG(
            recuperador=rec,
            cliente_llm=_LLMStubRAG(FRASE_ABSTENCION),
            umbral_minimo_score=0.01,
        )
        resp = asistente.responder(
            "¿Cuál es el impuesto municipal para campos rurales en Uruguay?"
        )
        self.assertTrue(resp.abstencion)
        self.assertEqual(resp.citas, [])

    def test_generador_protocolo_reproducible_con_vigencias(self) -> None:
        registros = generar_registros_protocolo()
        self.assertGreaterEqual(len(registros), 10)
        estados = {r["estado_raw"] for r in registros}
        self.assertEqual(estados, {"VIGENTE", "OBSOLETA"})
        self.assertTrue(all(len(r["texto_crudo"]) > 40 for r in registros))


if __name__ == "__main__":
    unittest.main()
