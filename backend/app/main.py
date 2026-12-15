"""CommitPulse API.

Run locally:
    cd backend
    python -m venv .venv && source .venv/bin/activate   # Windows: .venv\\Scripts\\activate
    pip install -r requirements.txt
    uvicorn app.main:app --reload --port 8000
Docs: http://localhost:8000/docs
"""

import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from . import commit_types, config, jobs, risk
from .github_url import InvalidRepoUrl, parse_repo_url
from .schemas import AnalyzeRequest, JobCreated, JobStatus

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="CommitPulse API", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/api/health")
def health() -> dict:
    info = risk.model_info()
    return {
        "status": "ok",
        "risk_model": info["kind"],
        "commit_type_model": commit_types.model_name(),
        "gemini_enabled": bool(config.GEMINI_API_KEY),
    }


@app.post("/api/analyze", response_model=JobCreated, status_code=202)
def start_analysis(req: AnalyzeRequest) -> JobCreated:
    try:
        parse_repo_url(req.repo_url)  # reject bad input before queueing
    except InvalidRepoUrl as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return JobCreated(job_id=jobs.submit(req))


@app.get("/api/jobs/{job_id}", response_model=JobStatus)
def job_status(job_id: str) -> JobStatus:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Unknown or expired job id.")
    return job
