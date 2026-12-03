"""Application service: wires storage, the search engine, the answer writers and the workers."""

from __future__ import annotations

import hashlib
import logging
import time
import uuid
from pathlib import Path
from typing import Any

from .answer import NOT_FOUND, Answer
from .answer.claude import ClaudeAnswerer
from .answer.extractive import answer_extractive
from .cache import TTLCache
from .config import Settings
from .engine import Hit, RetrievalMode, SearchEngine
from .ingest import SUPPORTED_TYPES, IngestError, chunk_pages, clean_pages, extract_pages
from .jobs import Job, JobManager
from .retrieval.embedder import HashingEmbedder
from .store import ChunkRow, Document, Store

log = logging.getLogger("documind")

SAMPLES_DIR = Path(__file__).resolve().parent / "samples"
SAMPLE_NAMES = {
    "helios-sla": "Helios Cloud SLA.pdf",
    "consensus-notes": "Replication and Consensus Notes.pdf",
    "northwind-handbook": "Northwind Labs Employee Handbook.pdf",
}


class DocuMind:
    def __init__(self, settings: Settings, answerer: Any | None = None):
        self.settings = settings
        self.store = Store(settings.data_dir / "documind.sqlite3")
        self.engine = SearchEngine(HashingEmbedder(settings.embedding_dim))
        self.cache = TTLCache(settings.cache_size, settings.cache_ttl_s)
        self.jobs = JobManager(settings.ingest_workers, settings.max_pending_jobs)
        self._claude = answerer
        self.started_at = time.time()
        self._load_index()

    # ---------- startup ----------
    def _load_index(self) -> None:
        t0 = time.perf_counter()
        rows = self.store.chunks()
        self.engine.add(rows)
        log.info("index rebuilt from SQLite: %d chunks in %.0f ms", len(rows), 1000 * (time.perf_counter() - t0))

    def load_samples(self) -> None:
        for slug, name in SAMPLE_NAMES.items():
            data = (SAMPLES_DIR / "docs" / f"{slug}.pdf").read_bytes()
            self.ingest(name, data, source="sample", doc_id=f"sample-{slug}")

    # ---------- ingestion ----------
    def ingest(self, name: str, data: bytes, source: str = "upload", doc_id: str | None = None,
               job: Job | None = None) -> Document:
        def step(stage: str, progress: float, note: str | None = None) -> None:
            if job:
                job.update(stage, progress, note)

        sha = hashlib.sha256(data).hexdigest()
        existing = self.store.by_sha(sha)
        if existing:
            step("done", 1.0, "identical file is already in the library")
            return existing
        kind = SUPPORTED_TYPES.get(Path(name).suffix.lower())
        if not kind:
            raise IngestError("only PDF, TXT and MD files are supported")

        t0 = time.perf_counter()
        step("parsing", 0.1)
        raw_pages = extract_pages(data, kind, self.settings.max_pages)
        pages = clean_pages(raw_pages)
        if not any(p.strip() for p in pages):
            raise IngestError("no text found (is this a scanned PDF? OCR is not supported)")
        step("chunking", 0.4, f"parsed {len(pages)} pages in {1000 * (time.perf_counter() - t0):.0f} ms")

        doc_id = doc_id or uuid.uuid4().hex[:10]
        parts = chunk_pages(pages, self.settings.chunk_words, self.settings.chunk_overlap_sentences)
        rows = [ChunkRow(f"{doc_id}:{c.ordinal}", doc_id, c.page, c.ordinal, c.text, c.start, c.end) for c in parts]
        step("indexing", 0.6, f"{len(rows)} chunks of about {self.settings.chunk_words} words")

        doc = Document(doc_id, name, kind, source, sha, len(pages), len(rows), len(data), time.time())
        self.store.add_document(doc, pages, rows)
        embed_s = self.engine.add(rows)
        step("ready", 1.0, f"embedded and indexed in {1000 * embed_s:.0f} ms")
        log.info("ingested %s: %d pages, %d chunks", name, len(pages), len(rows))
        return doc

    def submit_upload(self, name: str, data: bytes) -> Job:
        return self.jobs.submit("ingest", name, lambda job: self.ingest(name, data, job=job).to_dict())

    def delete(self, doc_id: str) -> bool:
        if not self.store.delete_document(doc_id):
            return False
        self.engine.remove_document(doc_id)
        return True

    def doc_names(self) -> dict[str, str]:
        return {d.id: d.name for d in self.store.documents()}

    # ---------- question answering ----------
    def claude(self) -> ClaudeAnswerer:
        if self._claude is None:
            self._claude = ClaudeAnswerer(self.settings.model, self.settings.effort)
        return self._claude

    def ask(self, question: str, mode: str = "demo", retrieval: RetrievalMode = "hybrid", top_k: int | None = None,
            doc_ids: list[str] | None = None, use_cache: bool = True) -> dict:
        top_k = top_k or self.settings.top_k
        key = (" ".join(question.lower().split()), mode, retrieval, top_k,
               tuple(sorted(doc_ids)) if doc_ids is not None else None, self.engine.version)
        if use_cache and (hit := self.cache.get(key)) is not None:
            return {**hit, "cached": True}

        t0 = time.perf_counter()
        hits = self.engine.search(question, k=top_k, mode=retrieval, doc_ids=doc_ids)
        t1 = time.perf_counter()
        names = self.doc_names()
        if not hits:
            ans = Answer(NOT_FOUND, found=False)
        elif mode == "live":
            ans = self.claude().answer(question, hits, names)
        else:
            ans = answer_extractive(question, hits, self.engine.bm25.idf)
        t2 = time.perf_counter()

        result = {
            "question": question,
            "answer": ans.text,
            "found": ans.found,
            "mode": mode,
            "model": ans.model,
            "retrieval": retrieval,
            "citations": [self._hit_dict(n, hits[n - 1], names) for n in ans.cited],
            "sources": [self._hit_dict(i, h, names) for i, h in enumerate(hits, start=1)],
            "timings_ms": {
                "retrieve": round(1000 * (t1 - t0), 2),
                "generate": round(1000 * (t2 - t1), 2),
                "total": round(1000 * (t2 - t0), 2),
            },
            "usage": {"input_tokens": ans.input_tokens, "output_tokens": ans.output_tokens},
            "cached": False,
        }
        if use_cache:
            self.cache.set(key, result)
        return result

    @staticmethod
    def _hit_dict(n: int, h: Hit, names: dict[str, str]) -> dict:
        c = h.chunk
        return {
            "n": n,
            "chunk_id": c.id,
            "doc_id": c.doc_id,
            "doc_name": names.get(c.doc_id, c.doc_id),
            "page": c.page,
            "text": c.text,
            "start": c.start,
            "end": c.end,
            "score": round(h.score, 5),
            "bm25_rank": h.bm25_rank,
            "bm25_score": None if h.bm25_score is None else round(h.bm25_score, 3),
            "vector_rank": h.vector_rank,
            "vector_score": None if h.vector_score is None else round(h.vector_score, 4),
        }

    def stats(self) -> dict:
        docs = self.store.documents()
        return {
            "index": self.engine.stats(),
            "cache": self.cache.stats(),
            "documents": len(docs),
            "pages": sum(d.pages for d in docs),
            "uptime_s": round(time.time() - self.started_at),
        }

    def close(self) -> None:
        self.jobs.shutdown()
        self.store.close()
