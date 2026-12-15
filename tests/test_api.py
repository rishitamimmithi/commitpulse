from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_bad_url_rejected_before_queueing():
    r = client.post("/api/analyze", json={"repo_url": "https://gitlab.com/a/b"})
    assert r.status_code == 400


def test_unknown_job():
    assert client.get("/api/jobs/nope").status_code == 404
