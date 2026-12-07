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



def test_successful_result_is_persisted_as_json(monkeypatch, tmp_path):
    setup_database(monkeypatch, tmp_path)
    with db.connect() as conn:
        conn.execute("INSERT INTO jobs(topic) VALUES ('sonuç')")
    job = claim_next_job("worker-result")
    result = {"video": {"path": "/data/job-1.mp4"}, "draft": {"title": "Deneme"}}
    assert finish_job(job["id"], "worker-result", True, result=result)
    with db.connect() as conn:
        row = conn.execute("SELECT result_json FROM jobs WHERE id=?", (job["id"],)).fetchone()
    import json
    assert json.loads(row["result_json"]) == result


def test_transient_failure_is_requeued_and_eventually_dead_lettered(monkeypatch, tmp_path):
    setup_database(monkeypatch, tmp_path)
    with db.connect() as conn:
        conn.execute("INSERT INTO jobs(topic) VALUES ('yeniden deneme')")
    first = claim_next_job("worker-a")
    assert finish_job(first["id"], "worker-a", False, "secret provider response") is True
    with db.connect() as conn:
        row = conn.execute("SELECT status, error, attempts FROM jobs WHERE id=?", (first["id"],)).fetchone()
    assert row["status"] == "queued"
    assert row["attempts"] == 1
    assert "secret" not in row["error"]
    second = claim_next_job("worker-b")
    assert finish_job(second["id"], "worker-b", False, "another secret") is True
    third = claim_next_job("worker-c")
    assert finish_job(third["id"], "worker-c", False, "last secret") is True
    with db.connect() as conn:
        row = conn.execute("SELECT status, error, attempts FROM jobs WHERE id=?", (first["id"],)).fetchone()
    assert row["status"] == "failed"
    assert row["attempts"] == 3
    assert row["error"] == "Maksimum deneme sayısı aşıldı."


def test_expired_final_attempt_is_dead_lettered_not_reclaimed(monkeypatch, tmp_path):
    setup_database(monkeypatch, tmp_path)
    with db.connect() as conn:
        conn.execute("INSERT INTO jobs(topic) VALUES ('abandoned final attempt')")
    job = claim_next_job("worker-final")
    expired = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    with db.connect() as conn:
        conn.execute(
            "UPDATE jobs SET attempts=3, lease_until=? WHERE id=?",
            (expired, job["id"]),
        )
    assert claim_next_job("worker-recovery") is None
    with db.connect() as conn:
        row = conn.execute(
            "SELECT status, worker_id, lease_until, error FROM jobs WHERE id=?",
            (job["id"],),
        ).fetchone()
    assert row["status"] == "failed"
    assert row["worker_id"] is None
    assert row["lease_until"] is None
    assert row["error"] == "Maksimum deneme sayısı aşıldı."



def test_expired_worker_cannot_finish_even_before_reclaim(monkeypatch, tmp_path):
    setup_database(monkeypatch, tmp_path)
    with db.connect() as conn:
        conn.execute("INSERT INTO jobs(topic) VALUES ('expired ownership')")
    job = claim_next_job("worker-old", lease_seconds=10)
    expired = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    with db.connect() as conn:
        conn.execute("UPDATE jobs SET lease_until=? WHERE id=?", (expired, job["id"]))

    # Expiry itself revokes ownership; a replacement worker need not have
    # claimed the row yet for the old worker's late result to be rejected.
    assert finish_job(job["id"], "worker-old", True, result={"video": "stale"}) is False
    replacement = claim_next_job("worker-new", lease_seconds=30)
    assert replacement["id"] == job["id"]
    assert replacement["worker_id"] == "worker-new"
    assert replacement["attempts"] == 2
