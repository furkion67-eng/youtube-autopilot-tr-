from app import db
from app import worker


def setup_database(monkeypatch, tmp_path):
    monkeypatch.setattr(db.settings, "database_path", str(tmp_path / "worker.sqlite3"))
    db.init_db()


def test_worker_processes_queued_job_without_publishing(monkeypatch, tmp_path):
    setup_database(monkeypatch, tmp_path)
    with db.connect() as conn:
        conn.execute("INSERT INTO jobs(topic) VALUES ('Bilim gündemi')")
    monkeypatch.setattr(worker, "generate_content", lambda topic, audience, target_seconds: {
        "title": "Bilim", "narration": "Türkçe anlatım metni", "scenes": ["Sahne"]
    })
    monkeypatch.setattr(worker, "render_video", lambda *args: {
        "path": "/tmp/job-1.mp4", "bytes": 1234, "aspect": "9:16"
    })
    result = worker.process_one("test-worker")
    assert result["status"] == "completed"
    assert result["video"]["bytes"] == 1234
    with db.connect() as conn:
        row = conn.execute("SELECT status, worker_id, result_json FROM jobs WHERE id=1").fetchone()
    assert row["status"] == "completed"
    assert row["worker_id"] is None
    import json
    saved = json.loads(row["result_json"])
    assert saved["video"]["path"] == "/tmp/job-1.mp4"
    assert saved["draft"]["title"] == "Bilim"


def test_worker_records_provider_failure_and_requeues(monkeypatch, tmp_path):
    setup_database(monkeypatch, tmp_path)
    with db.connect() as conn:
        conn.execute("INSERT INTO jobs(topic) VALUES ('Eksik API anahtarı')")
    def fail(_topic, _audience, _target_seconds):
        raise RuntimeError("MODEL_API_KEY yapılandırılmamış.")
    monkeypatch.setattr(worker, "generate_content", fail)
    import pytest
    with pytest.raises(RuntimeError, match="MODEL_API_KEY"):
        worker.process_one("test-worker")
    with db.connect() as conn:
        row = conn.execute("SELECT status, error, attempts FROM jobs WHERE id=1").fetchone()
    assert row["status"] == "queued"
    assert row["attempts"] == 1
    assert row["error"] == "İşlem başarısız; yeniden denenecek."
    assert "MODEL_API_KEY" not in row["error"]


def test_worker_uses_persisted_generation_preferences(monkeypatch, tmp_path):
    setup_database(monkeypatch, tmp_path)
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO jobs(topic, audience, target_seconds) VALUES (?, ?, ?)",
            ("Bilim", "Üniversite öğrencileri", 60),
        )
    seen = {}
    def generate(topic, audience, target_seconds):
        seen.update(topic=topic, audience=audience, target_seconds=target_seconds)
        return {"title": "Bilim", "narration": "Yeterince uzun Türkçe anlatım metni.", "scenes": ["Sahne"]}
    monkeypatch.setattr(worker, "generate_content", generate)
    monkeypatch.setattr(worker, "render_video", lambda *args: {"path": "/tmp/x.mp4", "bytes": 10})
    worker.process_one("prefs-worker")
    assert seen == {"topic": "Bilim", "audience": "Üniversite öğrencileri", "target_seconds": 60}
