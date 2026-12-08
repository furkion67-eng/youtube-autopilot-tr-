"""SQLite-backed durable worker queue with atomic claims and expiring leases."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from app.db import connect


def claim_next_job(worker_id: str, lease_seconds: int = 300, max_attempts: int = 3) -> dict | None:
    """Atomically claim eligible work; abandoned final attempts become dead letters."""
    if not worker_id.strip():
        raise ValueError("worker_id boş olamaz")
    if not 10 <= lease_seconds <= 3600:
        raise ValueError("lease_seconds 10-3600 arasında olmalı")
    if not 1 <= max_attempts <= 10:
        raise ValueError("max_attempts 1-10 arasında olmalı")
    now = datetime.now(timezone.utc)
    lease_until = (now + timedelta(seconds=lease_seconds)).isoformat()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        # A worker may die during its final allowed attempt. Once that lease
        # expires, close the job instead of reclaiming it forever.
        db.execute(
            """UPDATE jobs SET status='failed', worker_id=NULL, lease_until=NULL,
               error='Maksimum deneme sayısı aşıldı.', updated_at=CURRENT_TIMESTAMP
               WHERE status='processing' AND lease_until IS NOT NULL
                 AND lease_until < ? AND attempts >= ?""",
            (now.isoformat(), max_attempts),
        )
        row = db.execute(
            """SELECT id FROM jobs
               WHERE status='queued'
                  OR (status='processing' AND lease_until IS NOT NULL
                      AND lease_until < ? AND attempts < ?)
               ORDER BY created_at, id LIMIT 1""",
            (now.isoformat(), max_attempts),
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
    now = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        # Serialize ownership validation with lease reclamation. Without this
        # write lock, another worker could reclaim an expired lease after the
        # SELECT but before this worker writes its completion result.
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            """SELECT attempts FROM jobs
               WHERE id=? AND status='processing' AND worker_id=?
                 AND lease_until IS NOT NULL AND lease_until > ?""",
            (job_id, worker_id, now),
        ).fetchone()
        if row is None:
            return False
        if success:
            status = "completed"
            safe_error = None
            result_json = json.dumps(result, ensure_ascii=False) if result is not None else None
        else:
            status = "queued" if row["attempts"] < max_attempts else "failed"
            safe_error = "İşlem başarısız; yeniden denenecek." if status == "queued" else "Maksimum deneme sayısı aşıldı."
            result_json = None
        cursor = db.execute(
            """UPDATE jobs SET status=?, lease_until=NULL, worker_id=NULL,
               error=?, result_json=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=? AND status='processing' AND worker_id=?""",
            (status, safe_error, result_json, job_id, worker_id),
        )
        return cursor.rowcount == 1
