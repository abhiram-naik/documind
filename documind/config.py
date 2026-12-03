"""Runtime settings, read once from environment variables.

``ANTHROPIC_API_KEY`` is read by the Anthropic SDK itself; we only check whether it is present
to decide whether live mode (answers written by Claude) is available.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # LLM (live mode)
    model: str = field(default_factory=lambda: os.environ.get("DOCUMIND_MODEL", "claude-opus-5-5"))
    effort: str = field(default_factory=lambda: os.environ.get("DOCUMIND_EFFORT", "low"))
    live_enabled: bool = field(default_factory=lambda: bool(os.environ.get("ANTHROPIC_API_KEY")))
    live_access_code: str = field(default_factory=lambda: os.environ.get("LIVE_ACCESS_CODE", ""))

    # Storage: SQLite database holding documents, pages, chunks and evaluation runs.
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("DATA_DIR", str(ROOT / "data"))))
    load_samples: bool = field(default_factory=lambda: _bool("LOAD_SAMPLES", True))
    run_eval_on_start: bool = field(default_factory=lambda: _bool("RUN_EVAL_ON_START", True))

    # Chunking
    chunk_words: int = field(default_factory=lambda: _int("CHUNK_WORDS", 90))
    chunk_overlap_sentences: int = field(default_factory=lambda: _int("CHUNK_OVERLAP_SENTENCES", 1))

    # Retrieval
    top_k: int = field(default_factory=lambda: _int("TOP_K", 5))
    embedding_dim: int = field(default_factory=lambda: _int("EMBEDDING_DIM", 1024))

    # Workers, uploads, caching
    ingest_workers: int = field(default_factory=lambda: _int("INGEST_WORKERS", 2))
    max_pending_jobs: int = field(default_factory=lambda: _int("MAX_PENDING_JOBS", 8))
    allow_uploads: bool = field(default_factory=lambda: _bool("ALLOW_UPLOADS", True))
    max_upload_mb: int = field(default_factory=lambda: _int("MAX_UPLOAD_MB", 8))
    max_pages: int = field(default_factory=lambda: _int("MAX_PAGES", 300))
    max_user_documents: int = field(default_factory=lambda: _int("MAX_USER_DOCUMENTS", 25))
    cache_size: int = field(default_factory=lambda: _int("CACHE_SIZE", 512))
    cache_ttl_s: int = field(default_factory=lambda: _int("CACHE_TTL_S", 3600))
    # Requests per minute per client IP for /api/ask (0 turns the limit off).
    ask_rate_per_min: int = field(default_factory=lambda: _int("ASK_RATE_PER_MIN", 30))

    # Where the built React app lives (served at "/")
    static_dir: Path = field(
        default_factory=lambda: Path(os.environ.get("STATIC_DIR", str(ROOT / "frontend" / "dist")))
    )


def get_settings() -> Settings:
    return Settings()
