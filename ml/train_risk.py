"""Train and evaluate the commit-risk model.

    python ml/train_risk.py

Split: inside EACH repo, commits are ordered by time → first 70% train,
next 15% validation, last 15% test. A random split would leak the future.
Censored commits (newest 180 days of each repo) are dropped: their bugs may
simply not have been found yet.

Compared models:
  - baseline_churn : score = lines added + deleted (the "big commits are risky" rule)
  - logreg         : log1p → standardise → logistic regression (class-balanced)
  - lightgbm       : gradient-boosted trees (class-balanced)

Metrics (on the TEST split):
  - ROC-AUC, PR-AUC (PR-AUC is the honest one when positives are rare)
  - recall@20%commits : share of bug-inducing commits caught by reviewing the riskiest 20% of commits
  - recall@20%LOC     : same, but the review budget is 20% of changed lines (effort-aware)

Writes ml/models/risk.joblib (best model by validation PR-AUC) and
ml/reports/risk_report.md + risk_feature_importance.png.
"""

from __future__ import annotations

import json

import joblib
import lightgbm as lgb
import matplotlib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from app.features import RISK_FEATURES
from common import DATASET_DIR, MODEL_DIR, REPORT_DIR

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

SEED = 42


def time_split(df: pd.DataFrame) -> pd.Series:
    """Label each row train/val/test by its position in its own repo's timeline."""
    out = pd.Series("train", index=df.index)
    for _, g in df.groupby("repo"):
        g = g.sort_values("timestamp")
        n = len(g)
        out.loc[g.index[int(n * 0.70):int(n * 0.85)]] = "val"
        out.loc[g.index[int(n * 0.85):]] = "test"
    return out


def recall_at_effort(y: np.ndarray, score: np.ndarray, effort: np.ndarray, budget: float = 0.2) -> float:
    if y.sum() == 0:
        return float("nan")
    order = np.argsort(-score)
    cum = np.cumsum(effort[order]) / max(effort.sum(), 1e-9)
    reviewed = order[cum <= budget]
    return float(y[reviewed].sum() / y.sum())


def evaluate(y, score, churn) -> dict[str, float]:
    return {
        "roc_auc": float(roc_auc_score(y, score)),
        "pr_auc": float(average_precision_score(y, score)),
        "positive_rate": float(y.mean()),
        "recall_at_20pct_commits": recall_at_effort(y, score, np.ones_like(score)),
        "recall_at_20pct_loc": recall_at_effort(y, score, np.maximum(churn, 1)),
    }


def main() -> None:
    df = pd.read_csv(DATASET_DIR / "risk_dataset.csv.gz")
    df = df[(df.censored == 0) & (~df.is_merge) & (~df.is_bot)].copy()
    df["split"] = time_split(df)
    print(f"{len(df)} usable commits from {df.repo.nunique()} repos; "
          f"positive rate {df.bug_inducing.mean():.1%}")
    print(df.split.value_counts().to_string())

    X = {s: df.loc[df.split == s, RISK_FEATURES].to_numpy(float) for s in ("train", "val", "test")}
    y = {s: df.loc[df.split == s, "bug_inducing"].to_numpy(int) for s in ("train", "val", "test")}
    churn = {s: (df.loc[df.split == s, "la"] + df.loc[df.split == s, "ld"]).to_numpy(float)
             for s in ("train", "val", "test")}

    models = {
        "logreg": Pipeline([
            ("log", FunctionTransformer(np.log1p)),
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(class_weight="balanced", max_iter=2000)),
        ]),
        "lightgbm": lgb.LGBMClassifier(
            n_estimators=400, learning_rate=0.03, num_leaves=31, min_child_samples=40,
            subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
            class_weight="balanced", random_state=SEED, verbose=-1,
        ),
    }

    results = {"baseline_churn": {
        "val": evaluate(y["val"], churn["val"], churn["val"]),
        "test": evaluate(y["test"], churn["test"], churn["test"]),
    }}
    for name, model in models.items():
        model.fit(X["train"], y["train"])
        results[name] = {
            s: evaluate(y[s], model.predict_proba(X[s])[:, 1], churn[s]) for s in ("val", "test")
        }

    best = max(models, key=lambda m: results[m]["val"]["pr_auc"])
    model = models[best]
    val_scores = model.predict_proba(X["val"])[:, 1]
    thresholds = (float(np.quantile(val_scores, 0.70)), float(np.quantile(val_scores, 0.90)))

    joblib.dump({
        "kind": best,
        "model": model,
        "features": RISK_FEATURES,
        "thresholds": thresholds,  # medium = top 30%, high = top 10% of validation scores
        "metrics": {k: round(v, 4) for k, v in results[best]["test"].items()},
        "trained_on": sorted(df.repo.unique()),
    }, MODEL_DIR / "risk.joblib")

    # ---- report ----
    lines = ["# Commit risk model — evaluation", "",
             f"Data: {len(df)} commits, {df.repo.nunique()} repos, positive rate {df.bug_inducing.mean():.1%}. "
             "Per-repo time split 70/15/15. Labels from SZZ.", "",
             "| model | split | ROC-AUC | PR-AUC | recall@20% commits | recall@20% LOC |",
             "|---|---|---|---|---|---|"]
    for name, r in results.items():
        for s in ("val", "test"):
            m = r[s]
            lines.append(f"| {name}{' ✅' if name == best else ''} | {s} | {m['roc_auc']:.3f} | {m['pr_auc']:.3f} | "
                         f"{m['recall_at_20pct_commits']:.3f} | {m['recall_at_20pct_loc']:.3f} |")
    lines += ["", f"Selected **{best}** (highest validation PR-AUC). "
              f"PR-AUC of a random model = positive rate ≈ {y['test'].mean():.3f}."]

    if best == "lightgbm":
        contrib = model.predict(X["test"], pred_contrib=True)[:, :-1]
        importance = np.abs(contrib).mean(axis=0)
    else:
        importance = np.abs(model[:-1].transform(X["test"]) * model[-1].coef_[0]).mean(axis=0)
    order = np.argsort(importance)
    plt.figure(figsize=(6, 5))
    plt.barh([RISK_FEATURES[i] for i in order], importance[order], color="#10b981")
    plt.xlabel("mean |contribution| (test set)")
    plt.title(f"What drives the risk score ({best})")
    plt.tight_layout()
    plt.savefig(REPORT_DIR / "risk_feature_importance.png", dpi=150)
    lines += ["", "![feature importance](risk_feature_importance.png)"]

    (REPORT_DIR / "risk_report.md").write_text("\n".join(lines) + "\n")
    (REPORT_DIR / "risk_metrics.json").write_text(json.dumps(results, indent=2))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
