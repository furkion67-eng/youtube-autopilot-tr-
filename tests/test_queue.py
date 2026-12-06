from datetime import datetime, timedelta, timezone

from app import db
from app.queue import claim_next_job, finish_job


def setup_database(monkeypatch, tmp_path):
    monkeypatch.setattr(db.settings, "database_path", str(tmp_path / "queue.sqlite3"))
    db.init_db()


def test_claim_is_atomic_and_finish_requires_owner(monkeypatch, tmp_path):
    setup_database(monkeypatch, tmp_path)
    with db.connect() as conn:
        conn.execute("INSERT INTO jobs(topic) VALUES ('test topic')")
    job = claim_next_job("worker-a", lease_seconds=30)
    assert job["status"] == "processing"
    assert job["attempts"] == 1
    assert claim_next_job("worker-b") is None
    assert finish_job(job["id"], "worker-b", True) is False
    assert finish_job(job["id"], "worker-a", True) is True


def test_expired_lease_can_be_reclaimed(monkeypatch, tmp_path):
    setup_database(monkeypatch, tmp_path)
    with db.connect() as conn:
        conn.execute("INSERT INTO jobs(topic) VALUES ('recoverable')")
    first = claim_next_job("worker-a", lease_seconds=10)
    expired = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    with db.connect() as conn:
        conn.execute("UPDATE jobs SET lease_until=? WHERE id=?", (expired, first["id"]))
    second = claim_next_job("worker-b", lease_seconds=30)
    assert second["id"] == first["id"]
    assert second["worker_id"] == "worker-b"
    assert second["attempts"] == 2
    assert finish_job(first["id"], "worker-a", True) is False


def test_claim_validates_worker_and_lease(monkeypatch, tmp_path):
    setup_database(monkeypatch, tmp_path)
    import pytest
    with pytest.raises(ValueError):
        claim_next_job("")
    with pytest.raises(ValueError):
        claim_next_job("worker", lease_seconds=2)
