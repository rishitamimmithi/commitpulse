"""Activity forecast, dormancy risk and bus factor.

Baseline method: simple exponential smoothing of weekly commit counts, then a
Poisson model for "zero commits in the next 4 weeks". ml/evaluate_forecast.py
backtests this against a naive baseline — improve it there first, then port it.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta

from .features import CommitFeatures

HORIZON_WEEKS = 4


def _week_start(ts: float) -> datetime:
    d = datetime.fromtimestamp(ts, tz=UTC)
    return (d - timedelta(days=d.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)


def weekly_counts(feats: list[CommitFeatures], now: datetime | None = None) -> list[tuple[datetime, int]]:
    """Commits per ISO week, gaps filled with 0, up to `now` (default: today)."""
    if not feats:
        return []
    counts = Counter(_week_start(f.timestamp) for f in feats if not f.is_bot)
    start = min(counts) if counts else _week_start(feats[0].timestamp)
    end = _week_start((now or datetime.now(UTC)).timestamp())
    end = max(end, max(counts) if counts else start)
    weeks, w = [], start
    while w <= end:
        weeks.append((w, counts.get(w, 0)))
        w += timedelta(weeks=1)
    return weeks


def ses_forecast(series: list[int], alpha: float = 0.35, horizon: int = HORIZON_WEEKS) -> list[float]:
    """Simple exponential smoothing — flat forecast at the smoothed level."""
    if not series:
        return [0.0] * horizon
    level = float(series[0])
    for y in series[1:]:
        level = alpha * y + (1 - alpha) * level
    return [max(0.0, level)] * horizon


def forecast(feats: list[CommitFeatures]) -> dict:
    weeks = weekly_counts(feats)
    series = [c for _, c in weeks]
    preds = ses_forecast(series)
    last = weeks[-1][0] if weeks else _week_start(datetime.now(UTC).timestamp())
    next_weeks = [
        {"week": (last + timedelta(weeks=i + 1)).date().isoformat(), "expected": round(p, 2)}
        for i, p in enumerate(preds)
    ]
    dormancy = math.exp(-sum(preds))  # P(0 commits in horizon) under Poisson
    return {
        "method": "simple_exponential_smoothing + poisson",
        "weekly_history": [{"week": w.date().isoformat(), "commits": c} for w, c in weeks[-52:]],
        "next_weeks": next_weeks,
        "dormancy_risk": round(dormancy, 4),
        "history_weeks_used": len(series),
    }


def bus_factor(feats: list[CommitFeatures]) -> int:
    """Smallest number of authors whose departure orphans >50% of files.

    Each file's 'owner' is the author who touched it most. Simplified version of
    the truck-factor algorithm by Avelino et al. (2016).
    """
    touches: dict[str, Counter] = defaultdict(Counter)
    for f in feats:
        if f.is_bot or f.is_merge:
            continue
        for p in f.files:
            touches[p][f.author_id] += 1
    if not touches:
        return 0
    owners = Counter(c.most_common(1)[0][0] for c in touches.values())
    total, covered = len(touches), 0
    for k, (_, n) in enumerate(owners.most_common(), start=1):
        covered += n
        if covered > total / 2:
            return k
    return len(owners)
