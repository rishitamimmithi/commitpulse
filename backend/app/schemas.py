"""API contract. frontend/lib/types.ts mirrors these models by hand — change both together
(docs/ROADMAP.md, Phase 5, replaces that with generated types)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class AnalyzeRequest(BaseModel):
    repo_url: str = Field(examples=["https://github.com/rishitamimmithi/TOC"])
    max_commits: int | None = Field(default=None, ge=10, description="Newest N commits to analyse")
    include_mood: bool = False


class Risk(BaseModel):
    score: float
    level: Literal["low", "medium", "high"]
    reasons: list[str]


class Commit(BaseModel):
    sha: str
    short_sha: str
    message: str
    author_id: str
    author_name: str
    date_utc: str
    hour_local: int
    tz_offset_minutes: int
    additions: int
    deletions: int
    churn: int
    files_changed: int
    polyglot_index: int
    is_merge: bool
    is_bot: bool
    is_fix: bool
    offhours: bool
    interval_hours: float | None
    complexity_score: float = Field(description="0-1, relative size/spread of this commit within the repo")
    commit_type: str
    commit_type_source: Literal["conventional", "model", "rules", "merge"]
    risk: Risk
    mood: str | None = None


class Author(BaseModel):
    id: str
    name: str
    commits: int
    share: float
    avg_churn: float
    offhours_ratio: float
    refactor_ratio: float
    fix_ratio: float
    archetype: str
    instrument: str
    dna_vector: list[float]


class RepoKey(BaseModel):
    root: str
    mode: str
    character: str


class WeekCount(BaseModel):
    week: str
    commits: int


class WeekForecast(BaseModel):
    week: str
    expected: float


class Forecast(BaseModel):
    method: str
    weekly_history: list[WeekCount]
    next_weeks: list[WeekForecast]
    dormancy_risk: float
    history_weeks_used: int


class ModelInfo(BaseModel):
    risk_model: str
    risk_trained: bool
    risk_metrics: dict[str, float] = {}
    commit_type_model: str


class RepoInfo(BaseModel):
    owner: str
    name: str
    head_sha: str
    total_commits: int
    analyzed_commits: int
    key: RepoKey


class AnalysisResult(BaseModel):
    repo: RepoInfo
    commits: list[Commit] = Field(description="Oldest → newest")
    authors: list[Author]
    type_breakdown: dict[str, int]
    forecast: Forecast
    bus_factor: int
    models: ModelInfo


class JobCreated(BaseModel):
    job_id: str


class JobStatus(BaseModel):
    job_id: str
    status: Literal["queued", "running", "done", "error"]
    stage: str
    progress: float = Field(ge=0, le=1)
    error: str | None = None
    result: AnalysisResult | None = None
