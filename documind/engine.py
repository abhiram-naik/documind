"""The search engine: keeps the BM25 index and the vector index in step and answers searches.

All mutations bump ``version``; the answer cache includes the version in its key, so adding or
deleting a document can never serve a stale cached answer.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Literal

from .retrieval.bm25 import BM25Index
from .retrieval.embedder import Embedder
from .retrieval.fusion import Fused, rrf
from .retrieval.vector import VectorIndex
from .store import ChunkRow
from .text import tokenize

RetrievalMode = Literal["hybrid", "bm25", "vector"]


@dataclass
class Hit:
    chunk: ChunkRow
    score: float
    bm25_rank: int | None
    bm25_score: float | None
    vector_rank: int | None
    vector_score: float | None


class SearchEngine:
    def __init__(self, embedder: Embedder, candidate_depth: int = 50):
        self.embedder = embedder
        self.depth = candidate_depth
        self.bm25 = BM25Index()
        self.vectors = VectorIndex(embedder.dim)
        self.chunks: dict[str, ChunkRow] = {}
        self.by_doc: dict[str, list[str]] = {}
        self.version = 0
        self._lock = threading.RLock()

    def add(self, chunks: list[ChunkRow]) -> float:
        """Index chunks; returns seconds spent embedding (shown in the job log)."""
        if not chunks:
            return 0.0
        t0 = time.perf_counter()
        vecs = self.embedder.embed([c.text for c in chunks])
        embed_s = time.perf_counter() - t0
        terms = [tokenize(c.text) for c in chunks]
        with self._lock:
            for c, t in zip(chunks, terms, strict=True):
                self.bm25.add(c.id, t)
                self.chunks[c.id] = c
                self.by_doc.setdefault(c.doc_id, []).append(c.id)
            self.vectors.add([c.id for c in chunks], vecs)
            self.version += 1
        return embed_s

    def remove_document(self, doc_id: str) -> None:
        with self._lock:
            ids = self.by_doc.pop(doc_id, [])
            for cid in ids:
                self.bm25.remove(cid)
                self.chunks.pop(cid, None)
            self.vectors.remove(ids)
            self.version += 1

    def _allowed(self, doc_ids: list[str] | None) -> list[str] | None:
        if doc_ids is None:
            return None
        return [cid for d in doc_ids for cid in self.by_doc.get(d, [])]

    def search(self, query: str, k: int = 5, mode: RetrievalMode = "hybrid",
               doc_ids: list[str] | None = None) -> list[Hit]:
        with self._lock:
            allowed = self._allowed(doc_ids)
            if allowed is not None and not allowed:
                return []
            bm, vec = [], []
            if mode in ("hybrid", "bm25"):
                bm = self.bm25.search(tokenize(query), k=self.depth, allowed=allowed)
            if mode in ("hybrid", "vector"):
                vec = self.vectors.search(self.embedder.embed([query])[0], k=self.depth, allowed=allowed)
            if mode == "hybrid":
                fused = rrf(bm, vec)
            elif mode == "bm25":
                fused = [Fused(c, s, bm25_rank=i, bm25_score=s) for i, (c, s) in enumerate(bm, 1)]
            else:
                fused = [Fused(c, s, vector_rank=i, vector_score=s) for i, (c, s) in enumerate(vec, 1)]
            return [
                Hit(self.chunks[f.chunk_id], f.score, f.bm25_rank, f.bm25_score, f.vector_rank, f.vector_score)
                for f in fused[:k]
            ]

    def stats(self) -> dict:
        with self._lock:
            return {
                "chunks": len(self.chunks),
                "documents": len(self.by_doc),
                "vocabulary": len(self.bm25.postings),
                "avg_chunk_terms": round(self.bm25.avg_len, 1),
                "embedding": f"{self.embedder.name} ({self.embedder.dim}-d)",
                "index_version": self.version,
            }
