"""Commit risk: how likely is this commit to introduce a bug?

If ml/models/risk.joblib exists (made by ml/train_risk.py) we use the trained
model and explain each score with per-feature contributions (SHAP values for
LightGBM, coefficient × value for logistic regression).

Until then we use a HAND-SET heuristic so the app still works. The UI must say
which one is active — never present the heuristic as a trained prediction.
"""

from __future__ import annotations

import math
from functools import lru_cache

import joblib
import numpy as np

from . import config
from .features import RISK_FEATURES, CommitFeatures

# (text when the value is HIGH for this repo, text when it is LOW).
# A contribution can push risk up for either reason, so we pick the text by
# comparing the commit's value with the repo median.
REASONS = {
    "la": ("many lines added", "very few lines added"),
    "ld": ("many lines deleted", "very few lines deleted"),
    "lt_log": ("touches large files", "touches small files"),
    "nf": ("touches many files", "touches very few files"),
    "nd": ("spread across many directories", "confined to one directory"),
    "ns": ("spans several subsystems", "confined to one subsystem"),
    "entropy": ("change scattered evenly across files", "change concentrated in one file"),
    "ndev": ("files have many previous authors", "files have few previous authors"),
    "age_days": ("touches long-untouched code", "touches recently changed code"),
    "nuc": ("files change very often", "files rarely change"),
    "exp": ("author has many earlier commits", "author has few earlier commits"),
    "rexp": ("author very active recently", "author has little recent activity"),
    "sexp": ("author knows this part of the code", "author is new to this part of the code"),
    "is_fix": ("is itself a bug fix", "is not a bug fix"),
    "offhours": ("made between midnight and 6 AM (author's time)", "made in daytime"),
    "weekend": ("made on a weekend", "made on a weekday"),
    "msg_len": ("long commit message", "very short / vague message"),
}

# Heuristic weights on log1p(feature). Positive = riskier. Rough, literature-inspired.
_HEURISTIC = {
    "la": 0.35, "ld": 0.10, "nf": 0.45, "nd": 0.15, "ns": 0.30, "entropy": 0.6,
    "ndev": 0.35, "nuc": 0.05, "exp": -0.25, "sexp": -0.15, "is_fix": 0.5,
    "offhours": 0.3, "weekend": 0.1, "msg_len": -0.2,
}
_HEURISTIC_BIAS = -2.6


@lru_cache(maxsize=1)
def _load_model():
    path = config.MODEL_DIR / "risk.joblib"
    if not path.exists():
        return None
    art = joblib.load(path)
    if art.get("features") != RISK_FEATURES:
        # Features changed since training — retrain instead of silently mis-scoring.
        return None
    return art


def model_info() -> dict:
    art = _load_model()
    if art is None:
        return {"kind": "heuristic", "trained": False, "metrics": {}}
    return {"kind": art["kind"], "trained": True, "metrics": art.get("metrics", {})}


def _level(score: float, thresholds: tuple[float, float]) -> str:
    med, high = thresholds
    return "high" if score >= high else "medium" if score >= med else "low"


def score_commits(feats: list[CommitFeatures]) -> list[dict]:
    """Return [{score, level, reasons}] in the same order as feats."""
    if not feats:
        return []
    X = np.array([f.risk_vector() for f in feats], dtype=float)
    art = _load_model()

    if art is None:
        contribs = np.zeros_like(X)
        for j, name in enumerate(RISK_FEATURES):
            w = _HEURISTIC.get(name, 0.0)
            col = X[:, j]
            if name == "msg_len":
                col = np.clip(col, 0, 72) / 12  # short messages → small value → less negative
            contribs[:, j] = w * np.log1p(np.maximum(col, 0))
        logits = contribs.sum(axis=1) + _HEURISTIC_BIAS
        scores = 1 / (1 + np.exp(-logits))
        thresholds = (0.35, 0.6)
    else:
        model = art["model"]
        scores = model.predict_proba(X)[:, 1]
        if art["kind"] == "lightgbm":
            contribs = model.predict(X, pred_contrib=True)[:, :-1]  # last col = bias
        else:  # sklearn Pipeline(log1p → scaler → logreg)
            contribs = model[:-1].transform(X) * model[-1].coef_[0]
        thresholds = tuple(art.get("thresholds", (0.35, 0.6)))

    medians = np.median(X, axis=0)
    out = []
    for i, f in enumerate(feats):
        order = np.argsort(-contribs[i])
        reasons = []
        for j in order[:3]:
            if contribs[i, j] <= 0.05:
                break
            high, low = REASONS[RISK_FEATURES[j]]
            reasons.append(high if X[i, j] > medians[j] else low)
        s = float(scores[i])
        if f.is_merge or f.is_bot:
            s = min(s, 0.2)  # merges/bots are not scored as authored changes
        out.append({
            "score": round(s, 4) if math.isfinite(s) else 0.0,
            "level": _level(s, thresholds),
            "reasons": reasons,
        })
    return out
