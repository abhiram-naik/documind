"""SQLite persistence for documents, page texts, chunks and evaluation runs.

The search indexes live in memory and are rebuilt from these tables at startup (a few ms per
thousand chunks), so SQLite is the single source of truth.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    source TEXT NOT NULL,          -- 'sample' or 'upload'
    sha256 TEXT NOT NULL UNIQUE,
    pages INTEGER NOT NULL,
    chunks INTEGER NOT NULL,
    size_bytes INTEGER NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS pages (
    doc_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page INTEGER NOT NULL,
    text TEXT NOT NULL,
    PRIMARY KEY (doc_id, page)
);
CREATE TABLE IF NOT EXISTS chunks (
    id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    text TEXT NOT NULL,
    start_char INTEGER NOT NULL,
    end_char INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS chunks_doc ON chunks(doc_id);
CREATE TABLE IF NOT EXISTS eval_runs (
    id TEXT PRIMARY KEY,
    created_at REAL NOT NULL,
    result TEXT NOT NULL
);
"""


@dataclass
class Document:
    id: str
    name: str
    kind: str
    source: str
    sha256: str
    pages: int
    chunks: int
    size_bytes: int
    created_at: float

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("sha256")
        return d


@dataclass
class ChunkRow:
    id: str
    doc_id: str
    page: int
    ordinal: int
    text: str
    start: int
    end: int


class Store:
    def __init__(self, path: Path | str):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.executescript(SCHEMA)
        self._lock = threading.Lock()

    def close(self) -> None:
        self._db.close()

    # ---- documents ----
    def add_document(self, doc: Document, pages: list[str], chunks: list[ChunkRow]) -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?)",
                (doc.id, doc.name, doc.kind, doc.source, doc.sha256, doc.pages, doc.chunks, doc.size_bytes,
                 doc.created_at),
            )
            self._db.executemany(
                "INSERT INTO pages VALUES (?,?,?)", [(doc.id, i, t) for i, t in enumerate(pages, start=1)]
            )
            self._db.executemany(
                "INSERT INTO chunks VALUES (?,?,?,?,?,?,?)",
                [(c.id, c.doc_id, c.page, c.ordinal, c.text, c.start, c.end) for c in chunks],
            )

    def delete_document(self, doc_id: str) -> bool:
        with self._lock, self._db:
            return self._db.execute("DELETE FROM documents WHERE id = ?", (doc_id,)).rowcount > 0

    def documents(self) -> list[Document]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM documents ORDER BY source DESC, created_at").fetchall()
        return [Document(*r) for r in rows]

    def document(self, doc_id: str) -> Document | None:
        with self._lock:
            r = self._db.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        return Document(*r) if r else None

    def by_sha(self, sha: str) -> Document | None:
        with self._lock:
            r = self._db.execute("SELECT * FROM documents WHERE sha256 = ?", (sha,)).fetchone()
        return Document(*r) if r else None

    def page_text(self, doc_id: str, page: int) -> str | None:
        with self._lock:
            r = self._db.execute("SELECT text FROM pages WHERE doc_id = ? AND page = ?", (doc_id, page)).fetchone()
        return r[0] if r else None

    def chunks(self, doc_id: str | None = None) -> list[ChunkRow]:
        q = "SELECT * FROM chunks" + (" WHERE doc_id = ?" if doc_id else "") + " ORDER BY doc_id, ordinal"
        with self._lock:
            rows = self._db.execute(q, (doc_id,) if doc_id else ()).fetchall()
        return [ChunkRow(*r) for r in rows]

    # ---- evaluation runs ----
    def save_eval(self, run_id: str, result: dict) -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO eval_runs VALUES (?,?,?)", (run_id, time.time(), json.dumps(result))
            )
            # Keep the 20 most recent runs.
            self._db.execute(
                "DELETE FROM eval_runs WHERE id NOT IN (SELECT id FROM eval_runs ORDER BY created_at DESC LIMIT 20)"
            )

    def latest_evals(self, limit: int = 10) -> list[dict]:
        with self._lock:
            rows = self._db.execute(
                "SELECT result FROM eval_runs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [json.loads(r[0]) for r in rows]
