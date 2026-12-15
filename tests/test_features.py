from datetime import UTC, datetime, timedelta, timezone

from app.features import RISK_FEATURES, compute_features, is_bot
from app.ingest import FileChange, RawCommit

IST = timezone(timedelta(hours=5, minutes=30))


def commit(sha, when, files, name="Asha", email="asha@example.com", msg="update", parents=("p",)):
    return RawCommit(sha=sha, parents=list(parents), author_name=name, author_email=email,
                     date=when, subject=msg, files=[FileChange(p, a, d) for p, a, d in files])


def test_offhours_uses_author_local_time():
    # 21:00 UTC = 02:30 IST → off-hours for the author, even though UTC says evening
    c = commit("a" * 40, datetime(2026, 1, 5, 2, 30, tzinfo=IST), [("src/x.py", 3, 1)])
    f = compute_features([c])[0]
    assert f.hour_local == 2 and f.offhours == 1 and f.tz_offset_minutes == 330


def test_history_features_only_look_backwards():
    t0 = datetime(2026, 1, 1, 12, tzinfo=UTC)
    c1 = commit("1" * 40, t0, [("src/a.py", 10, 0)], name="A", email="a@x.com")
    c2 = commit("2" * 40, t0 + timedelta(days=2), [("src/a.py", 5, 2), ("docs/b.md", 1, 0)],
                name="B", email="b@x.com", msg="fix crash in parser")
    f1, f2 = compute_features([c1, c2])
    assert (f1.exp, f1.ndev, f1.nuc) == (0, 0, 0)
    assert (f2.exp, f2.ndev, f2.nuc) == (0, 1, 1)
    assert f2.nf == 2 and f2.ns == 2 and f2.is_fix == 1
    assert abs(f2.age_days - 2.0) < 1e-6
    assert abs(f2.interval_hours - 48.0) < 1e-6
    assert 0 < f2.entropy <= 1


def test_negative_age_is_clipped():
    t0 = datetime(2026, 1, 10, tzinfo=UTC)
    c1 = commit("1" * 40, t0, [("a.py", 1, 0)])
    c2 = commit("2" * 40, t0 - timedelta(days=3), [("a.py", 1, 0)])  # rebased, older date
    assert compute_features([c1, c2])[1].age_days == 0


def test_same_person_two_emails_is_one_author():
    t = datetime(2026, 1, 1, tzinfo=UTC)
    c1 = commit("1" * 40, t, [("a.py", 1, 0)], name="Rishita", email="r@college.edu")
    c2 = commit("2" * 40, t, [("a.py", 1, 0)], name="Rishita", email="r@gmail.com")
    f1, f2 = compute_features([c1, c2])
    assert f1.author_id == f2.author_id and f2.exp == 1


def test_bots_and_vector_shape():
    assert is_bot("dependabot[bot]", "x@y.z")
    t = datetime(2026, 1, 1, tzinfo=UTC)
    f = compute_features([commit("1" * 40, t, [("a.py", 1, 0)])])[0]
    assert len(f.risk_vector()) == len(RISK_FEATURES)
