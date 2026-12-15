"""The full pipeline: clone → read history → features → predictions → result."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable
from datetime import UTC

import numpy as np

from . import commit_types, config, forecast, ingest, llm, music, risk
from .features import compute_features
from .github_url import parse_repo_url
from .schemas import AnalysisResult

Progress = Callable[[str, float], None]


def _complexity(feats) -> list[float]:
    """0-1 rank of log(churn) + spread, relative to this repo."""
    if not feats:
        return []
    raw = np.array([np.log1p(f.churn) + 0.5 * np.log1p(f.nf) + f.entropy for f in feats])
    ranks = raw.argsort().argsort()
    return list(ranks / max(1, len(raw) - 1))


def analyze(repo_url: str, max_commits: int | None, include_mood: bool,
            progress: Progress = lambda s, p: None) -> AnalysisResult:
    owner, repo = parse_repo_url(repo_url)
    n = min(max_commits or config.DEFAULT_MAX_COMMITS, config.HARD_MAX_COMMITS)

    progress("cloning repository", 0.05)
    path = ingest.clone_or_update(owner, repo)
    head = ingest.head_sha(path)

    cache_file = config.RESULT_CACHE_DIR / f"{owner}__{repo}__{head[:12]}__{n}__{int(include_mood)}.json"
    if cache_file.exists():
        progress("loaded from cache", 1.0)
        return AnalysisResult.model_validate_json(cache_file.read_text())

    progress("reading history", 0.3)
    raw = ingest.read_commits(path, max_commits=n)
    if not raw:
        raise ValueError("This repository has no commits.")
    total = ingest.count_commits(path)

    progress("computing features", 0.45)
    feats = compute_features(raw)

    progress("classifying commits", 0.6)
    typed = commit_types.classify([f.message for f in feats], [f.is_merge for f in feats])
    types = [t for t, _ in typed]

    progress("scoring risk", 0.7)
    risks = risk.score_commits(feats)
    complexity = _complexity(feats)

    moods: list[str | None] = [None] * len(feats)
    if include_mood:
        progress("asking Gemini for moods", 0.8)
        moods = llm.moods_for([f.message for f in feats])

    progress("forecasting", 0.9)
    fc = forecast.forecast(feats)
    authors = music.author_profiles(feats, types)
    key = music.repo_key(owner, repo, types, feats)
    info = risk.model_info()

    commits = []
    for f, (t, src), r, cx, mood in zip(feats, typed, risks, complexity, moods, strict=True):
        commits.append({
            "sha": f.sha,
            "short_sha": f.sha[:7],
            "message": f.message,
            "author_id": f.author_id,
            "author_name": f.author_name,
            "date_utc": _iso_utc(f.timestamp),
            "hour_local": f.hour_local,
            "tz_offset_minutes": f.tz_offset_minutes,
            "additions": f.la,
            "deletions": f.ld,
            "churn": f.churn,
            "files_changed": f.nf,
            "polyglot_index": f.polyglot_index,
            "is_merge": f.is_merge,
            "is_bot": f.is_bot,
            "is_fix": bool(f.is_fix),
            "offhours": bool(f.offhours),
            "interval_hours": None if f.interval_hours is None else round(f.interval_hours, 2),
            "complexity_score": round(float(cx), 4),
            "commit_type": t,
            "commit_type_source": src,
            "risk": r,
            "mood": mood,
        })

    result = AnalysisResult.model_validate({
        "repo": {"owner": owner, "name": repo, "head_sha": head, "total_commits": total,
                 "analyzed_commits": len(commits), "key": key},
        "commits": commits,
        "authors": authors,
        "type_breakdown": dict(Counter(types)),
        "forecast": fc,
        "bus_factor": forecast.bus_factor(feats),
        "models": {
            "risk_model": info["kind"],
            "risk_trained": info["trained"],
            "risk_metrics": info["metrics"],
            "commit_type_model": commit_types.model_name(),
        },
    })
    cache_file.write_text(result.model_dump_json())
    progress("done", 1.0)
    return result


def _iso_utc(ts: float) -> str:
    from datetime import datetime
    return datetime.fromtimestamp(ts, tz=UTC).isoformat().replace("+00:00", "Z")


if __name__ == "__main__":  # quick manual check: python -m app.analysis owner/repo
    import sys
    res = analyze(sys.argv[1], 200, False, lambda s, p: print(f"[{p:.0%}] {s}"))
    print(json.dumps(res.model_dump()["repo"], indent=2))
    top = sorted(res.commits, key=lambda c: -c.risk.score)[:5]
    for c in top:
        print(f"{c.risk.score:.2f} {c.short_sha} {c.commit_type:8} {c.message[:60]}  {c.risk.reasons}")
