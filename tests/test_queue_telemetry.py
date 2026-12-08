from app import db
from app.queue import claim_next_job, finish_job, queue_stats


def test_queue_stats_are_aggregated_and_do_not_expose_payloads(monkeypatch, tmp_path):
    monkeypatch.setattr(db.settings, "database_path", str(tmp_path / "stats.sqlite3"))
    db.init_db()
    with db.connect() as conn:
        conn.execute("INSERT INTO jobs(topic) VALUES ('özel konu')")
        conn.execute("INSERT INTO jobs(topic) VALUES ('başka konu')")
        conn.execute("INSERT INTO jobs(topic) VALUES ('tamamlanan')")
    claimed = claim_next_job("stats-worker")
    assert finish_job(claimed["id"], "stats-worker", True, result={"secret": "never expose"}) is True

    stats = queue_stats()

    assert stats["counts"] == {"queued": 2, "processing": 0, "completed": 1, "failed": 0}
    assert stats["total"] == 3
    assert isinstance(stats["oldest_queued_seconds"], int)
    assert "özel konu" not in str(stats)
    assert "secret" not in str(stats)
