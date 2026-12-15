"""Train the commit-type classifier.

    python ml/train_classifier.py

Weak supervision: messages written in Conventional Commits style ("fix(api): ...")
label themselves. We STRIP the prefix before training — otherwise the model just
learns to read "fix:" and the score is meaningless.

Split by REPOSITORY (GroupShuffleSplit), so the test score tells you how well it
works on a repo it has never seen — which is exactly how the app uses it.

Writes ml/models/commit_type.joblib and ml/reports/classifier_report.md.
"""

from __future__ import annotations

import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, f1_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import FeatureUnion, Pipeline

from app.commit_types import CONVENTIONAL, rule_type
from common import DATASET_DIR, MODEL_DIR, REPORT_DIR

KEEP = {"feat", "fix", "refactor", "docs", "test", "chore", "perf", "style"}
MIN_PER_CLASS = 30


def strip_prefix(msg: str) -> str:
    m = CONVENTIONAL.match(msg)
    return msg[m.end() - 1:].strip() if m else msg  # end()-1 keeps the first content char


def main() -> None:
    df = pd.read_csv(DATASET_DIR / "messages_dataset.csv.gz")
    df = df[df.conventional_type.isin(KEEP)].copy()
    df["text"] = df.message.astype(str).map(strip_prefix)
    df = df[df.text.str.len() > 3]
    counts = df.conventional_type.value_counts()
    df = df[df.conventional_type.isin(counts[counts >= MIN_PER_CLASS].index)]
    print(f"{len(df)} labelled messages from {df.repo.nunique()} repos")
    print(df.conventional_type.value_counts().to_string())
    if df.repo.nunique() < 2:
        raise SystemExit("Need labelled messages from at least 2 repos — add Conventional-Commit repos to ml/repos.txt")

    split = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=42)
    tr, te = next(split.split(df, groups=df.repo))
    train, test = df.iloc[tr], df.iloc[te]

    pipe = Pipeline([
        ("features", FeatureUnion([
            ("words", TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True,
                                      token_pattern=r"(?u)\b\w[\w.-]*\b")),
            ("chars", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=3, sublinear_tf=True)),
        ])),
        ("clf", LogisticRegression(max_iter=3000, class_weight="balanced")),
    ])
    pipe.fit(train.text, train.conventional_type)
    pred = pipe.predict(test.text)
    rules = test.text.map(rule_type)

    f1_model = f1_score(test.conventional_type, pred, average="macro")
    f1_rules = f1_score(test.conventional_type, rules, average="macro")
    report = classification_report(test.conventional_type, pred, digits=3)

    joblib.dump({"pipeline": pipe, "labels": sorted(df.conventional_type.unique()),
                 "metrics": {"macro_f1": round(f1_model, 4), "macro_f1_rules": round(f1_rules, 4)}},
                MODEL_DIR / "commit_type.joblib")

    text = "\n".join([
        "# Commit-type classifier — evaluation", "",
        f"Train repos: {sorted(train.repo.unique())}",
        f"Test repos (never seen in training): {sorted(test.repo.unique())}", "",
        f"- Macro-F1, TF-IDF + logistic regression: **{f1_model:.3f}**",
        f"- Macro-F1, keyword rules baseline: {f1_rules:.3f}", "",
        "```", report, "```",
    ])
    (REPORT_DIR / "classifier_report.md").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
