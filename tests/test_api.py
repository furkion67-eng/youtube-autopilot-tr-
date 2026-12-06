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
