"""SQLite-backed durable worker queue with atomic claims and expiring leases."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from app.db import connect


def claim_next_job(worker_id: str, lease_seconds: int = 300) -> dict | None:
    """Atomically claim the oldest queued or expired job; safe across workers."""
    if not worker_id.strip():
        raise ValueError("worker_id boş olamaz")
    if not 10 <= lease_seconds <= 3600:
        raise ValueError("lease_seconds 10-3600 arasında olmalı")
    now = datetime.now(timezone.utc)
    lease_until = (now + timedelta(seconds=lease_seconds)).isoformat()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            """SELECT id FROM jobs
               WHERE status='queued'
                  OR (status='processing' AND lease_until IS NOT NULL AND lease_until < ?)
               ORDER BY created_at, id LIMIT 1""",
            (now.isoformat(),),
        ).fetchone()
        if row is None:
            return None
        job_id = row["id"]
        db.execute(
            """UPDATE jobs SET status='processing', worker_id=?, lease_until=?,
               attempts=attempts+1, updated_at=CURRENT_TIMESTAMP, error=NULL
               WHERE id=?""",
            (worker_id, lease_until, job_id),
        )
        claimed = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return dict(claimed)


def finish_job(
    job_id: int,
    worker_id: str,
    success: bool,
    error: str | None = None,
    result: dict | None = None,
    max_attempts: int = 3,
) -> bool:
    """Finish a lease; transient failures return to queue, capped at max_attempts."""
    if not 1 <= max_attempts <= 10:
        raise ValueError("max_attempts 1-10 arasında olmalı")
    with connect() as db:
        row = db.execute(
            "SELECT attempts FROM jobs WHERE id=? AND status='processing' AND worker_id=?",
            (job_id, worker_id),
        ).fetchone()
        if row is None:
            return False
        if success:
            status = "completed"
            safe_error = None
            result_json = json.dumps(result, ensure_ascii=False) if result is not None else None
        else:
            status = "queued" if row["attempts"] < max_attempts else "failed"
            # Never persist provider response text, request metadata, or credentials.
            safe_error = "İşlem başarısız; yeniden denenecek." if status == "queued" else "Maksimum deneme sayısı aşıldı."
            result_json = None
        cursor = db.execute(
            """UPDATE jobs SET status=?, lease_until=NULL, worker_id=NULL,
               error=?, result_json=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=? AND status='processing' AND worker_id=?""",
            (status, safe_error, result_json, job_id, worker_id),
        )
        return cursor.rowcount == 1
