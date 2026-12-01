"""Recuperadores livianos (BM25, TF-IDF coseno e Híbrido RRF) con filtrado por metadata."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import math
import re
import unicodedata
from typing import Any

from .corpus import Chunk

STOPWORDS_ES = {
    "a", "al", "algo", "algunas", "algunos", "ante", "antes", "como", "con",
    "contra", "cual", "cuales", "cuando", "de", "del", "desde", "donde", "dos",
    "el", "ella", "ellas", "ellos", "en", "entre", "era", "es", "esa", "esas",
    "ese", "eso", "esos", "esta", "estaba", "estado", "estan", "estas", "este",
    "esto", "estos", "fue", "ha", "hace", "hacia", "han", "hasta", "hay", "la",
    "las", "le", "les", "lo", "los", "mas", "me", "mi", "mis", "mucho", "muy",
    "ni", "no", "nos", "o", "os", "otra", "otras", "otro", "otros", "para",
    "pero", "por", "porque", "que", "quien", "se", "sea", "segun", "ser", "si",
    "sin", "sobre", "son", "su", "sus", "tambien", "te", "tiene", "todo",
    "todos", "un", "una", "unas", "uno", "unos", "y", "ya",
}

_RE_TOKEN = re.compile(r"[a-z0-9]+")


def tokenizar_es(texto: str) -> list[str]:
    """Normaliza tildes/mayúsculas, extrae tokens alfanuméricos y filtra stopwords."""
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFD", texto.lower())
        if unicodedata.category(c) != "Mn"
    )
    tokens = _RE_TOKEN.findall(sin_tildes)
    return [t for t in tokens if len(t) > 1 and t not in STOPWORDS_ES]


def cumple_filtros(metadata: dict[str, Any], filtros: dict[str, Any] | None) -> bool:
    """Verifica coincidencia exacta (case-insensitive en strings) de metadata."""
    if not filtros:
        return True
    for clave, esperado in filtros.items():
        if esperado is None:
            continue
        actual = metadata.get(clave)
        if actual is None:
            return False
        if isinstance(esperado, (list, tuple, set)):
            esperados_norm = {str(v).strip().lower() for v in esperado}
            if str(actual).strip().lower() not in esperados_norm:
                return False
        elif str(actual).strip().lower() != str(esperado).strip().lower():
            return False
    return True


@dataclass
class ResultadoRecuperacion:
    """Chunk recuperado con puntaje de relevancia y ranking."""

    chunk: Chunk
    score: float
    metodo: str


class RecuperadorBM25:
    """Implementación pura de Okapi BM25 con índice invertido y filtros por metadata."""

    def __init__(
        self,
        chunks: list[Chunk],
        *,
        k1: float = 1.5,
        b: float = 0.75,
        _docs_tokens: list[list[str]] | None = None,
    ) -> None:
        self.chunks = list(chunks)
        self.k1 = k1
        self.b = b
        self._docs_tokens = (
            _docs_tokens if _docs_tokens is not None else [tokenizar_es(c.texto) for c in self.chunks]
        )
        self._frecuencias = [Counter(toks) for toks in self._docs_tokens]
        self._longitudes = [len(toks) for toks in self._docs_tokens]
        self._avgdl = (sum(self._longitudes) / len(self._longitudes)) if self._longitudes else 1.0

        self._postings: dict[str, list[int]] = {}
        for idx, freq in enumerate(self._frecuencias):
            for termino in freq:
                self._postings.setdefault(termino, []).append(idx)

        n_docs = len(self.chunks)
        self._idf: dict[str, float] = {
            t: math.log(1.0 + (n_docs - len(doc_ids) + 0.5) / (len(doc_ids) + 0.5))
            for t, doc_ids in self._postings.items()
        }

    def buscar(
        self,
        consulta: str,
        *,
        k: int = 5,
        filtros: dict[str, Any] | None = None,
    ) -> list[ResultadoRecuperacion]:
        tokens_q = tokenizar_es(consulta)
        if not tokens_q:
            return []

        # Solo evaluar documentos que contengan al menos un término de la consulta
        candidatos: set[int] = set()
        for t in tokens_q:
            postings = self._postings.get(t)
            if postings:
                candidatos.update(postings)
        if not candidatos:
            return []

        resultados: list[ResultadoRecuperacion] = []
        for idx in candidatos:
            chunk = self.chunks[idx]
            if not cumple_filtros(chunk.metadata, filtros):
                continue
            freq = self._frecuencias[idx]
            dl = self._longitudes[idx]
            score = 0.0
            for t in tokens_q:
                tf = freq.get(t, 0)
                if tf == 0:
                    continue
                idf = self._idf.get(t, 0.0)
                denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / self._avgdl))
                score += idf * ((tf * (self.k1 + 1.0)) / denom)
            if score > 0.0:
                resultados.append(ResultadoRecuperacion(chunk=chunk, score=score, metodo="bm25"))

        resultados.sort(key=lambda r: r.score, reverse=True)
        return resultados[:k]


class RecuperadorTFIDF:
    """Recuperador vectorial basado en similitud coseno sobre TF-IDF sublineal con índice invertido."""

    def __init__(
        self,
        chunks: list[Chunk],
        *,
        _docs_tokens: list[list[str]] | None = None,
    ) -> None:
        self.chunks = list(chunks)
        docs_tokens = (
            _docs_tokens if _docs_tokens is not None else [tokenizar_es(c.texto) for c in self.chunks]
        )
        n_docs = len(self.chunks)

        self._postings: dict[str, list[int]] = {}
        conteos: list[Counter[str]] = []
        for idx, toks in enumerate(docs_tokens):
            conteo = Counter(toks)
            conteos.append(conteo)
            for t in conteo:
                self._postings.setdefault(t, []).append(idx)

        self._idf: dict[str, float] = {
            t: math.log((1.0 + n_docs) / (1.0 + len(doc_ids))) + 1.0
            for t, doc_ids in self._postings.items()
        }

        self._vectores: list[dict[str, float]] = []
        self._normas: list[float] = []
        for conteo in conteos:
            vec = {
                t: (1.0 + math.log(tf)) * self._idf[t]
                for t, tf in conteo.items()
                if t in self._idf
            }
            norma = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            self._vectores.append(vec)
            self._normas.append(norma)

    def buscar(
        self,
        consulta: str,
        *,
        k: int = 5,
        filtros: dict[str, Any] | None = None,
    ) -> list[ResultadoRecuperacion]:
        tokens_q = tokenizar_es(consulta)
        if not tokens_q:
            return []
        conteo_q = Counter(tokens_q)
        vec_q = {
            t: (1.0 + math.log(tf)) * self._idf[t]
            for t, tf in conteo_q.items()
            if t in self._idf
        }
        if not vec_q:
            return []
        norma_q = math.sqrt(sum(v * v for v in vec_q.values())) or 1.0

        candidatos: set[int] = set()
        for t in vec_q:
            postings = self._postings.get(t)
            if postings:
                candidatos.update(postings)
        if not candidatos:
            return []

        resultados: list[ResultadoRecuperacion] = []
        for idx in candidatos:
            chunk = self.chunks[idx]
            if not cumple_filtros(chunk.metadata, filtros):
                continue
            vec_d = self._vectores[idx]
            dot = sum(peso_q * vec_d.get(t, 0.0) for t, peso_q in vec_q.items())
            if dot > 0.0:
                coseno = dot / (norma_q * self._normas[idx])
                resultados.append(
                    ResultadoRecuperacion(chunk=chunk, score=coseno, metodo="tfidf")
                )

        resultados.sort(key=lambda r: r.score, reverse=True)
        return resultados[:k]


class RecuperadorHibrido:
    """Combina BM25 + TF-IDF coseno usando Reciprocal Rank Fusion (RRF)."""

    def __init__(self, chunks: list[Chunk], *, k_rrf: int = 60) -> None:
        self.chunks = list(chunks)
        # Tokenizar el corpus una sola vez para ambos índices
        docs_tokens = [tokenizar_es(c.texto) for c in self.chunks]
        self.bm25 = RecuperadorBM25(self.chunks, _docs_tokens=docs_tokens)
        self.tfidf = RecuperadorTFIDF(self.chunks, _docs_tokens=docs_tokens)
        self.k_rrf = k_rrf

    def buscar(
        self,
        consulta: str,
        *,
        k: int = 5,
        filtros: dict[str, Any] | None = None,
    ) -> list[ResultadoRecuperacion]:
        profundidad = max(k * 3, 15)
        res_bm25 = self.bm25.buscar(consulta, k=profundidad, filtros=filtros)
        res_tfidf = self.tfidf.buscar(consulta, k=profundidad, filtros=filtros)

        puntajes: dict[str, float] = {}
        chunks_por_id: dict[str, Chunk] = {}

        for rank, item in enumerate(res_bm25, start=1):
            cid = item.chunk.chunk_id
            chunks_por_id[cid] = item.chunk
            puntajes[cid] = puntajes.get(cid, 0.0) + 1.0 / (self.k_rrf + rank)

        for rank, item in enumerate(res_tfidf, start=1):
            cid = item.chunk.chunk_id
            chunks_por_id[cid] = item.chunk
            puntajes[cid] = puntajes.get(cid, 0.0) + 1.0 / (self.k_rrf + rank)

        combinados = [
            ResultadoRecuperacion(chunk=chunks_por_id[cid], score=sc, metodo="hibrido_rrf")
            for cid, sc in puntajes.items()
        ]
        combinados.sort(key=lambda r: r.score, reverse=True)
        return combinados[:k]
