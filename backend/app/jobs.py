"""Tiny in-memory background job runner.

Cloning a big repo can take a minute, which is too long for one HTTP request.
POST /api/analyze starts a job; the frontend polls GET /api/jobs/{id}.

Limitation (fine for a portfolio project): jobs live in memory, so they vanish
on restart and don't work across several server processes. The upgrade path is
Redis + RQ/Celery — see docs/ROADMAP.md.
"""

from __future__ import annotations

import logging
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

from .analysis import analyze
from .github_url import InvalidRepoUrl
from .ingest import GitError
from .schemas import AnalyzeRequest, JobStatus

log = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=2)
_jobs: dict[str, JobStatus] = {}
_lock = threading.Lock()
_MAX_JOBS = 200


def submit(req: AnalyzeRequest) -> str:
    job_id = uuid.uuid4().hex[:12]
    with _lock:
        if len(_jobs) >= _MAX_JOBS:  # drop the oldest finished jobs
            for k in [k for k, j in _jobs.items() if j.status in ("done", "error")][: _MAX_JOBS // 2]:
                _jobs.pop(k, None)
        _jobs[job_id] = JobStatus(job_id=job_id, status="queued", stage="queued", progress=0)
    _executor.submit(_run, job_id, req)
    return job_id


def get(job_id: str) -> JobStatus | None:
    with _lock:
        return _jobs.get(job_id)


def _update(job_id: str, **changes) -> None:
    with _lock:
        _jobs[job_id] = _jobs[job_id].model_copy(update=changes)


def _run(job_id: str, req: AnalyzeRequest) -> None:
    _update(job_id, status="running", stage="starting", progress=0.01)
    try:
        result = analyze(
            req.repo_url, req.max_commits, req.include_mood,
            progress=lambda stage, p: _update(job_id, stage=stage, progress=p),
        )
        _update(job_id, status="done", stage="done", progress=1.0, result=result)
    except (InvalidRepoUrl, ValueError) as e:
        _update(job_id, status="error", error=str(e))
    except GitError as e:
        _update(job_id, status="error",
                error=f"Could not read the repository ({e}). Is it public and spelled correctly?")
    except Exception:  # noqa: BLE001
        log.exception("analysis failed")
        _update(job_id, status="error", error="Unexpected server error — check the backend logs.")
