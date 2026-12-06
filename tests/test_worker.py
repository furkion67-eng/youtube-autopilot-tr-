from app import db
from app import worker


def setup_database(monkeypatch, tmp_path):
    monkeypatch.setattr(db.settings, "database_path", str(tmp_path / "worker.sqlite3"))
    db.init_db()


def test_worker_processes_queued_job_without_publishing(monkeypatch, tmp_path):
    setup_database(monkeypatch, tmp_path)
    with db.connect() as conn:
        conn.execute("INSERT INTO jobs(topic) VALUES ('Bilim gündemi')")
    monkeypatch.setattr(worker, "generate_content", lambda topic: {
        "title": "Bilim", "narration": "Türkçe anlatım metni", "scenes": ["Sahne"]
    })
    monkeypatch.setattr(worker, "render_video", lambda *args: {
        "path": "/tmp/job-1.mp4", "bytes": 1234, "aspect": "9:16"
    })
    result = worker.process_one("test-worker")
    assert result["status"] == "completed"
    assert result["video"]["bytes"] == 1234
    with db.connect() as conn:
        row = conn.execute("SELECT status, worker_id FROM jobs WHERE id=1").fetchone()
    assert row["status"] == "completed"
    assert row["worker_id"] is None


def test_worker_records_provider_failure(monkeypatch, tmp_path):
    setup_database(monkeypatch, tmp_path)
    with db.connect() as conn:
        conn.execute("INSERT INTO jobs(topic) VALUES ('Eksik API anahtarı')")
    def fail(_topic):
        raise RuntimeError("MODEL_API_KEY yapılandırılmamış.")
    monkeypatch.setattr(worker, "generate_content", fail)
    import pytest
    with pytest.raises(RuntimeError, match="MODEL_API_KEY"):
        worker.process_one("test-worker")
    with db.connect() as conn:
        row = conn.execute("SELECT status, error FROM jobs WHERE id=1").fetchone()
    assert row["status"] == "failed"
    assert row["error"] == "RuntimeError: sağlayıcı işlemi başarısız"
    assert "MODEL_API_KEY" not in row["error"]
