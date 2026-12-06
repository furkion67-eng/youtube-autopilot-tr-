from fastapi.testclient import TestClient

from app.main import app


def test_health():
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_create_and_read_job():
    with TestClient(app) as client:
        created = client.post("/api/jobs", json={"topic": "Türkçe teknoloji gündemi"})
        assert created.status_code == 201
        job_id = created.json()["id"]
        fetched = client.get(f"/api/jobs/{job_id}")
    assert fetched.status_code == 200
    assert fetched.json()["topic"] == "Türkçe teknoloji gündemi"


def test_health_reports_storage_checks(monkeypatch, tmp_path):
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "persistent-output"))
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["checks"] == {"database": "ok", "output_storage": "ok"}


def test_health_fails_when_output_storage_is_unwritable(monkeypatch, tmp_path):
    # A regular file cannot be used as an output directory.
    blocked = tmp_path / "not-a-directory"
    blocked.write_text("x")
    monkeypatch.setenv("OUTPUT_DIR", str(blocked))
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 503
    assert response.json()["checks"]["output_storage"] == "error"
