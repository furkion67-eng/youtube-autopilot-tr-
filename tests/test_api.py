from fastapi.testclient import TestClient

from app.main import app


def test_health():
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_create_and_read_job(monkeypatch):
    monkeypatch.setattr("app.main.settings.api_token", "test-api-token")
    headers = {"Authorization": "Bearer test-api-token"}
    with TestClient(app) as client:
        created = client.post("/api/jobs", json={"topic": "Türkçe teknoloji gündemi"}, headers=headers)
        assert created.status_code == 201
        job_id = created.json()["id"]
        fetched = client.get(f"/api/jobs/{job_id}", headers=headers)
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


def test_readiness_reports_presence_only_and_keeps_public_publish_opt_in(monkeypatch, tmp_path):
    from app.main import readiness

    client_file = tmp_path / "oauth-client.json"
    client_file.write_text('{"installed":{}}')
    token_file = tmp_path / "oauth-token.json"
    token_file.write_text('{"token":"do-not-return"}')
    monkeypatch.setattr("app.main.settings.api_token", "test-api-token")
    monkeypatch.setenv("MODEL_API_KEY", "test-model-secret")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-tts-secret")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "voice-id")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRETS", str(client_file))
    monkeypatch.setenv("YOUTUBE_TOKEN_FILE", str(token_file))
    monkeypatch.delenv("ALLOW_PUBLIC_PUBLISH", raising=False)
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/" + name)

    result = readiness()
    serialized = str(result)
    assert result["status"] == "ready"
    assert result["checks"]["api_authentication"] is True
    assert result["checks"]["public_publish_opt_in"] is False
    assert "test-model-secret" not in serialized
    assert "test-tts-secret" not in serialized
    assert "do-not-return" not in serialized


def test_readiness_marks_missing_providers(monkeypatch):
    from app.main import readiness

    from app.main import settings
    monkeypatch.setattr(settings, "api_token", "")
    for name in ("MODEL_API_KEY", "ELEVENLABS_API_KEY", "ELEVENLABS_VOICE_ID",
                 "YOUTUBE_CLIENT_SECRETS", "YOUTUBE_TOKEN_FILE", "ALLOW_PUBLIC_PUBLISH"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr("shutil.which", lambda name: None)
    result = readiness()
    assert result["status"] == "needs_configuration"
    assert result["checks"]["api_authentication"] is False
    assert result["checks"]["model_provider"] is False
    assert result["checks"]["turkish_tts"] is False
    assert result["checks"]["ffmpeg"] is False


def test_job_endpoints_reject_missing_or_invalid_token(monkeypatch):
    monkeypatch.setattr("app.main.settings.api_token", "expected-token")
    with TestClient(app) as client:
        create = client.post("/api/jobs", json={"topic": "Gizli konu"})
        listing = client.get("/api/jobs")
        invalid = client.get("/api/jobs", headers={"Authorization": "Bearer wrong-token"})
    assert create.status_code == 401
    assert listing.status_code == 401
    assert invalid.status_code == 401


def test_job_endpoints_accept_valid_bearer_token(monkeypatch):
    monkeypatch.setattr("app.main.settings.api_token", "expected-token")
    headers = {"Authorization": "Bearer expected-token"}
    with TestClient(app) as client:
        response = client.post("/api/jobs", json={"topic": "Yetkili istek"}, headers=headers)
    assert response.status_code == 201
