"""Commit type: feat / fix / refactor / docs / test / chore / perf / style / merge / other.

1. If the message follows Conventional Commits ("feat(ui): ..."), trust the prefix.
2. Else, if a trained classifier exists (ml/train_classifier.py), use it.
3. Else, fall back to keyword rules.
"""

from __future__ import annotations

import re
from functools import lru_cache

import joblib

from . import config

COMMIT_TYPES = ["feat", "fix", "refactor", "docs", "test", "chore", "perf", "style", "merge", "other"]

CONVENTIONAL = re.compile(
    r"^(feat|feature|fix|bugfix|hotfix|docs?|style|refactor|perf|test|tests|build|ci|chore|revert)"
    r"(\([^)]*\))?!?:\s*\S",
    re.I,
)
_ALIASES = {
    "feature": "feat", "bugfix": "fix", "hotfix": "fix", "doc": "docs", "tests": "test",
    "build": "chore", "ci": "chore", "revert": "fix",
}

_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("merge", re.compile(r"^merge\b", re.I)),
    ("fix", re.compile(r"\b(fix(e[sd])?|bug|hotfix|crash|broken|regression|revert)\b", re.I)),
    ("refactor", re.compile(r"\b(refactor\w*|clean ?up|rename[sd]?|restructur\w*|simplif\w*|reorgani[sz]\w*|extract(ed)?)\b", re.I)),
    ("docs", re.compile(r"\b(docs?|documentation|readme|typos?|comments?|changelog)\b", re.I)),
    ("test", re.compile(r"\b(tests?|testing|spec|coverage|unit ?test)\b", re.I)),
    ("perf", re.compile(r"\b(perf|performance|speed ?up|faster|optimi[sz]\w*|cache)\b", re.I)),
    ("style", re.compile(r"\b(format(ting)?|lint(ing)?|prettier|whitespace|style)\b", re.I)),
    ("chore", re.compile(r"\b(bump|deps?|dependenc\w*|upgrade|version|release|ci|workflow|build|config|gitignore)\b", re.I)),
    ("feat", re.compile(r"\b(add(s|ed)?|implement\w*|introduc\w*|support|feature|new|create[sd]?|enable[sd]?)\b", re.I)),
]


def conventional_type(message: str) -> str | None:
    m = CONVENTIONAL.match(message.strip())
    if not m:
        return None
    t = m.group(1).lower()
    return _ALIASES.get(t, t)


def rule_type(message: str) -> str:
    for label, pattern in _RULES:
        if pattern.search(message):
            return label
    return "other"


@lru_cache(maxsize=1)
def _load_model():
    path = config.MODEL_DIR / "commit_type.joblib"
    if not path.exists():
        return None
    return joblib.load(path)  # {"pipeline": sklearn Pipeline, "labels": [...], "metrics": {...}}


def model_name() -> str:
    return "tfidf_logreg" if _load_model() else "keyword_rules"


def classify(messages: list[str], is_merge: list[bool]) -> list[tuple[str, str]]:
    """Return (type, source) per message. source ∈ conventional | model | rules | merge."""
    artifact = _load_model()
    results: list[tuple[str, str] | None] = []
    to_predict: list[int] = []
    for i, (msg, merge) in enumerate(zip(messages, is_merge, strict=True)):
        if merge:
            results.append(("merge", "merge"))
        elif (t := conventional_type(msg)) is not None:
            results.append((t, "conventional"))
        elif artifact is None:
            results.append((rule_type(msg), "rules"))
        else:
            results.append(None)
            to_predict.append(i)
    if to_predict:
        preds = artifact["pipeline"].predict([messages[i] for i in to_predict])
        for i, p in zip(to_predict, preds, strict=True):
            results[i] = (str(p), "model")
    return [r for r in results if r is not None]
