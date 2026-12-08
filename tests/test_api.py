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


def test_health_degrades_when_queue_worker_is_disabled(monkeypatch):
    monkeypatch.setenv("WORKER_ENABLED", "false")
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 503
    assert response.json()["checks"]["worker"] == "error"


def test_health_reports_storage_checks(monkeypatch, tmp_path):
    persistent_output = tmp_path / "persistent-output"
    persistent_output.mkdir()
    monkeypatch.setenv("OUTPUT_DIR", str(persistent_output))
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(tmp_path))
    monkeypatch.setattr("app.main.settings.database_path", str(tmp_path / "autopilot.sqlite3"))
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["checks"] == {"database": "ok", "output_storage": "ok", "worker": "ok"}


def test_health_rejects_writable_but_ephemeral_storage(monkeypatch, tmp_path):
    mount = tmp_path / "volume"
    mount.mkdir()
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(mount))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "ephemeral-output"))
    monkeypatch.setattr("app.main.settings.database_path", str(tmp_path / "ephemeral.sqlite3"))
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 503
    assert response.json()["checks"]["database"] == "error"
    assert response.json()["checks"]["output_storage"] == "error"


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
    persistent_output = tmp_path / "output"
    persistent_output.mkdir()
    monkeypatch.setenv("OUTPUT_DIR", str(persistent_output))
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(tmp_path))
    monkeypatch.setattr("app.main.settings.database_path", str(tmp_path / "autopilot.sqlite3"))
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
    assert result["checks"]["output_storage_persistent"] is True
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


def test_readiness_requires_output_inside_persistent_volume(monkeypatch, tmp_path):
    from app.main import readiness

    outside = tmp_path / "ephemeral-output"
    outside.mkdir()
    monkeypatch.setenv("OUTPUT_DIR", str(outside))
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(tmp_path / "volume"))
    monkeypatch.setattr("app.main.settings.api_token", "test-api-token")
    monkeypatch.setenv("MODEL_API_KEY", "configured")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "configured")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "voice")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRETS", str(tmp_path / "client.json"))
    monkeypatch.setenv("YOUTUBE_TOKEN_FILE", str(tmp_path / "token.json"))
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/" + name)

    result = readiness()
    assert result["checks"]["output_storage_persistent"] is False
    assert result["status"] == "needs_configuration"


def test_readiness_accepts_output_inside_persistent_volume(monkeypatch, tmp_path):
    from app.main import readiness

    volume = tmp_path / "volume"
    output = volume / "output"
    output.mkdir(parents=True)
    client = volume / "client.json"
    client.write_text("{}")
    token = volume / "token.json"
    token.write_text("{}")
    monkeypatch.setenv("OUTPUT_DIR", str(output))
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(volume))
    monkeypatch.setattr("app.main.settings.database_path", str(volume / "autopilot.sqlite3"))
    monkeypatch.setattr("app.main.settings.api_token", "test-api-token")
    monkeypatch.setenv("MODEL_API_KEY", "configured")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "configured")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "voice")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRETS", str(client))
    monkeypatch.setenv("YOUTUBE_TOKEN_FILE", str(token))
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/" + name)

    result = readiness()
    assert result["checks"]["output_storage_persistent"] is True
    assert result["status"] == "ready"


def test_create_short_is_idempotent_for_retries(monkeypatch):
    monkeypatch.setattr("app.main.settings.api_token", "test-api-token")
    headers = {
        "Authorization": "Bearer test-api-token",
        "Idempotency-Key": "request-12345",
    }
    with TestClient(app) as client:
        first = client.post("/api/create", json={"topic": "Yapay zekâ gündemi"}, headers=headers)
        retry = client.post("/api/create", json={"topic": "Yapay zekâ gündemi"}, headers=headers)
        jobs = client.get("/api/jobs", headers={"Authorization": "Bearer test-api-token"})
    assert first.status_code == retry.status_code == 202
    assert first.json()["job_id"] == retry.json()["job_id"]
    assert first.json()["replayed"] is False
    assert retry.json()["replayed"] is True
    assert sum(1 for job in jobs.json() if job["topic"] == "Yapay zekâ gündemi") == 1


def test_create_short_rejects_malformed_idempotency_key(monkeypatch):
    monkeypatch.setattr("app.main.settings.api_token", "test-api-token")
    headers = {"Authorization": "Bearer test-api-token", "Idempotency-Key": "bad key"}
    with TestClient(app) as client:
        response = client.post("/api/create", json={"topic": "Yapay zekâ gündemi"}, headers=headers)
    assert response.status_code == 422


def test_readiness_rejects_oauth_client_outside_persistent_volume(monkeypatch, tmp_path):
    from app.main import readiness, settings

    volume = tmp_path / "volume"
    volume.mkdir()
    output = volume / "output"
    output.mkdir()
    token = volume / "token.json"
    token.write_text("{}")
    client = tmp_path / "oauth-client.json"
    client.write_text("{}")
    monkeypatch.setenv("OUTPUT_DIR", str(output))
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(volume))
    monkeypatch.setattr(settings, "database_path", str(volume / "autopilot.sqlite3"))
    monkeypatch.setattr(settings, "api_token", "test-api-token")
    monkeypatch.setenv("MODEL_API_KEY", "configured")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "configured")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "voice")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRETS", str(client))
    monkeypatch.setenv("YOUTUBE_TOKEN_FILE", str(token))
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/" + name)

    result = readiness()
    assert result["checks"]["youtube_oauth_client_file"] is True
    assert result["checks"]["youtube_oauth_client_file_persistent"] is False
    assert result["status"] == "needs_configuration"


def test_browser_dashboard_is_served_without_exposing_credentials():
    with TestClient(app) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert "YouTube Autopilot TR" in response.text
    assert "API_TOKEN" in response.text
    assert "sessionStorage" not in response.text
    assert "/api/create" in response.text
    assert response.headers["content-type"].startswith("text/html")



def test_readiness_returns_safe_actionable_setup_steps(monkeypatch, tmp_path):
    from app.main import readiness, settings

    monkeypatch.setattr(settings, "api_token", "")
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "ephemeral.sqlite3"))
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(tmp_path / "volume"))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "output"))
    for name in ("MODEL_API_KEY", "ELEVENLABS_API_KEY", "ELEVENLABS_VOICE_ID",
                 "YOUTUBE_CLIENT_SECRETS", "YOUTUBE_TOKEN_FILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr("shutil.which", lambda name: None)

    result = readiness()
    services = {step["service"] for step in result["missing_steps"]}
    assert result["status"] == "needs_configuration"
    assert {"API authentication", "LLM provider", "ElevenLabs Turkish TTS",
            "FFmpeg", "Google YouTube OAuth",
            "Google channel authorization", "Railway persistent storage"} <= services
    assert all(step["action"] for step in result["missing_steps"])
    assert "API_KEY=" not in str(result)


def test_worker_health_requires_a_live_thread():
    from app.main import _worker_is_healthy

    class LiveThread:
        def is_alive(self):
            return True

    class DeadThread:
        def is_alive(self):
            return False

    assert _worker_is_healthy(True, LiveThread()) is True
    assert _worker_is_healthy(True, DeadThread()) is False
    assert _worker_is_healthy(False, LiveThread()) is False
    assert _worker_is_healthy(True, None) is False
