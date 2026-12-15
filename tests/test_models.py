from datetime import UTC, datetime, timedelta

from app import commit_types, forecast, risk
from app.features import compute_features
from app.ingest import FileChange, RawCommit


def test_conventional_prefix_wins():
    out = commit_types.classify(["feat(ui): add dark mode", "Merge pull request #1", "fixes crash"],
                                [False, True, False])
    assert out[0] == ("feat", "conventional")
    assert out[1] == ("merge", "merge")


def test_rules():
    assert commit_types.rule_type("Refactor parser into modules") == "refactor"
    assert commit_types.rule_type("Update README") == "docs"


def test_ses_and_dormancy():
    assert forecast.ses_forecast([0, 0, 0]) == [0.0] * forecast.HORIZON_WEEKS
    assert forecast.ses_forecast([4, 4, 4])[0] == 4.0


def test_risk_scores_are_probabilities():
    t = datetime(2026, 1, 1, tzinfo=UTC)
    raw = [RawCommit(sha=str(i) * 40, parents=["p"], author_name="A", author_email="a@x",
                     date=t + timedelta(hours=i), subject="change",
                     files=[FileChange(f"src/f{j}.py", 10 * i, i) for j in range(i + 1)])
           for i in range(1, 6)]
    scores = risk.score_commits(compute_features(raw))
    assert all(0 <= s["score"] <= 1 and s["level"] in {"low", "medium", "high"} for s in scores)
