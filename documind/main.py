"""FastAPI app: JSON API under /api, and the built React UI at /.

Run with:  uvicorn documind.main:create_app --factory
"""

from __future__ import annotations

import logging
import secrets
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__
from .answer.claude import ClaudeAnswerError
from .config import Settings, get_settings
from .evaluation import run_eval
from .ingest import SUPPORTED_TYPES
from .jobs import QueueFull
from .ratelimit import RateLimiter
from .service import DocuMind

log = logging.getLogger("documind")


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    mode: Literal["demo", "live"] = "demo"
    retrieval: Literal["hybrid", "bm25", "vector"] = "hybrid"
    top_k: int = Field(default=5, ge=1, le=10)
    doc_ids: list[str] | None = None
    access_code: str | None = None


class EvalRequest(BaseModel):
    answer_mode: Literal["demo", "live"] = "demo"
    top_k: int = Field(default=5, ge=1, le=10)
    access_code: str | None = None


def create_app(settings: Settings | None = None, service: DocuMind | None = None) -> FastAPI:
    settings = settings or get_settings()
    dm = service or DocuMind(settings)
    limiter = RateLimiter(settings.ask_rate_per_min)

    def start_eval(answer_mode: str = "demo", top_k: int = 5):
        def work(job):
            result = run_eval(dm, k=top_k, answer_mode=answer_mode,
                              progress=lambda p, note: job.update("evaluating", p))
            dm.store.save_eval(result["id"], result)
            return {"eval_id": result["id"]}

        return dm.jobs.submit("eval", f"Evaluation ({answer_mode})", work)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if settings.load_samples:
            await run_in_threadpool(dm.load_samples)
        if settings.run_eval_on_start and not dm.store.latest_evals(1):
            start_eval()
        yield
        dm.close()

    app = FastAPI(title="DocuMind", version=__version__, docs_url="/api/docs", openapi_url="/api/openapi.json",
                  lifespan=lifespan)
    app.state.dm = dm

    def check_live(access_code: str | None) -> None:
        if not settings.live_enabled:
            raise HTTPException(
                400, "Live mode is not configured on this server (no ANTHROPIC_API_KEY). Use demo mode."
            )
        if settings.live_access_code and not secrets.compare_digest(
            (access_code or "").encode(), settings.live_access_code.encode()
        ):
            raise HTTPException(403, "Live mode on this server needs a valid access code.")

    @app.get("/api/health")
    def health():
        return {"status": "ok", "version": __version__}

    @app.get("/api/config")
    def config():
        return {
            "version": __version__,
            "live_enabled": settings.live_enabled,
            "live_needs_code": bool(settings.live_access_code),
            "model": settings.model,
            "uploads_enabled": settings.allow_uploads,
            "max_upload_mb": settings.max_upload_mb,
            "accepted_types": sorted(SUPPORTED_TYPES),
            "top_k": settings.top_k,
        }

    @app.get("/api/stats")
    def stats():
        return dm.stats()

    # ---------- documents ----------
    @app.get("/api/documents")
    def list_documents():
        return [d.to_dict() for d in dm.store.documents()]

    @app.post("/api/documents", status_code=202)
    async def upload(file: UploadFile = File(...)):
        if not settings.allow_uploads:
            raise HTTPException(403, "Uploads are turned off on this server.")
        name = (file.filename or "upload").replace("/", "_").replace("\\", "_")[:120]
        if not any(name.lower().endswith(ext) for ext in SUPPORTED_TYPES):
            raise HTTPException(415, "Only PDF, TXT and MD files are supported.")
        user_docs = sum(1 for d in dm.store.documents() if d.source == "upload")
        if user_docs >= settings.max_user_documents:
            raise HTTPException(409, "The library is full. Delete a document first.")
        limit = settings.max_upload_mb * 1024 * 1024
        data = await file.read(limit + 1)
        if len(data) > limit:
            raise HTTPException(413, f"File is larger than {settings.max_upload_mb} MB.")
        if not data:
            raise HTTPException(400, "The file is empty.")
        try:
            job = dm.submit_upload(name, data)
        except QueueFull as exc:
            raise HTTPException(429, str(exc)) from exc
        return job.to_dict()

    @app.delete("/api/documents/{doc_id}")
    def delete_document(doc_id: str):
        doc = dm.store.document(doc_id)
        if not doc:
            raise HTTPException(404, "No such document.")
        if doc.source == "sample":
            raise HTTPException(403, "Sample documents can't be deleted.")
        dm.delete(doc_id)
        return {"deleted": doc_id}

    @app.get("/api/documents/{doc_id}/pages/{page}")
    def page(doc_id: str, page: int):
        doc = dm.store.document(doc_id)
        text = dm.store.page_text(doc_id, page) if doc else None
        if text is None:
            raise HTTPException(404, "No such page.")
        return {"doc_id": doc_id, "doc_name": doc.name, "page": page, "pages": doc.pages, "text": text}

    # ---------- jobs ----------
    @app.get("/api/jobs")
    def jobs(kind: str | None = None):
        return [j.to_dict() for j in dm.jobs.recent(kind)]

    @app.get("/api/jobs/{job_id}")
    def job(job_id: str):
        j = dm.jobs.get(job_id)
        if not j:
            raise HTTPException(404, "No such job.")
        return j.to_dict()

    # ---------- question answering ----------
    @app.post("/api/ask")
    def ask(req: AskRequest, request: Request):
        client = request.client.host if request.client else "unknown"
        if not limiter.allow(client):
            raise HTTPException(429, "Too many questions in the last minute. Please wait a moment.")
        if req.mode == "live":
            check_live(req.access_code)
        try:
            return dm.ask(req.question.strip(), mode=req.mode, retrieval=req.retrieval, top_k=req.top_k,
                          doc_ids=req.doc_ids)
        except ClaudeAnswerError as exc:
            raise HTTPException(502, str(exc)) from exc

    # ---------- evaluation ----------
    @app.post("/api/evals", status_code=202)
    def start_evaluation(req: EvalRequest):
        if req.answer_mode == "live":
            check_live(req.access_code)
        if any(j.status in ("queued", "running") for j in dm.jobs.recent("eval")):
            raise HTTPException(409, "An evaluation is already running.")
        try:
            return start_eval(req.answer_mode, req.top_k).to_dict()
        except QueueFull as exc:
            raise HTTPException(429, str(exc)) from exc

    @app.get("/api/evals")
    def list_evals():
        return [
            {k: e[k] for k in ("id", "created_at", "duration_s", "answer_mode", "k", "n_questions")}
            | {"hybrid": e["modes"].get("hybrid", {}).get("metrics")}
            for e in dm.store.latest_evals(10)
        ]

    @app.get("/api/evals/latest")
    def latest_eval():
        evals = dm.store.latest_evals(1)
        if not evals:
            raise HTTPException(404, "No evaluation has run yet.")
        return evals[0]

    # ---------- React UI ----------
    static = settings.static_dir
    if (static / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            if path.startswith("api/"):
                raise HTTPException(404)
            candidate = (static / path).resolve()
            if path and candidate.is_file() and static.resolve() in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(static / "index.html")

    return app

