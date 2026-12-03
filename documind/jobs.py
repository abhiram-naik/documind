"""Background worker pool for slow work (document ingestion, evaluation runs).

The HTTP request only enqueues a job and returns its id; the UI polls /api/jobs/{id} for the
current stage and progress. A bounded backlog turns overload into a clean 429 instead of an
ever-growing queue.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from typing import Any

log = logging.getLogger("documind.jobs")


class QueueFull(Exception):
    pass


@dataclass
class Job:
    id: str
    kind: str
    label: str
    status: str = "queued"  # queued -> running -> done | failed
    stage: str = "queued"
    progress: float = 0.0
    error: str | None = None
    result: Any = None
    created_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    log: list[str] = field(default_factory=list)

    def update(self, stage: str, progress: float, note: str | None = None) -> None:
        self.stage, self.progress = stage, max(self.progress, min(progress, 1.0))
        if note:
            self.log.append(note)

    def to_dict(self) -> dict:
        return asdict(self)


class JobManager:
    def __init__(self, workers: int = 2, max_pending: int = 8, keep: int = 200):
        self._pool = ThreadPoolExecutor(max_workers=max(1, workers), thread_name_prefix="worker")
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self.max_pending, self.keep = max_pending, keep

    def submit(self, kind: str, label: str, fn: Callable[[Job], Any]) -> Job:
        with self._lock:
            pending = sum(1 for j in self._jobs.values() if j.status in ("queued", "running"))
            if pending >= self.max_pending:
                raise QueueFull("the server is busy processing other jobs; try again shortly")
            job = Job(id=uuid.uuid4().hex[:12], kind=kind, label=label)
            self._jobs[job.id] = job
            self._trim()
        self._pool.submit(self._run, job, fn)
        return job

    def _run(self, job: Job, fn: Callable[[Job], Any]) -> None:
        job.status, job.stage = "running", "starting"
        try:
            job.result = fn(job)
            job.status, job.stage, job.progress = "done", "done", 1.0
        except Exception as exc:  # report every failure to the UI, never crash the worker
            log.warning("job %s (%s) failed: %s", job.id, job.kind, exc)
            job.status, job.stage = "failed", "failed"
            job.error = str(exc) or exc.__class__.__name__
        finally:
            job.finished_at = time.time()

    def _trim(self) -> None:
        done = [j for j in self._jobs.values() if j.status in ("done", "failed")]
        for j in sorted(done, key=lambda j: j.created_at)[: max(0, len(self._jobs) - self.keep)]:
            del self._jobs[j.id]

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def recent(self, kind: str | None = None, limit: int = 20) -> list[Job]:
        jobs = [j for j in self._jobs.values() if kind is None or j.kind == kind]
        return sorted(jobs, key=lambda j: j.created_at, reverse=True)[:limit]

    def wait_idle(self, timeout: float = 30) -> None:
        """Block until no job is queued or running (used by tests and the startup eval)."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            if not any(j.status in ("queued", "running") for j in self._jobs.values()):
                return
            time.sleep(0.02)
        raise TimeoutError("jobs still running")

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
