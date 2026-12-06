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


def finish_job(job_id: int, worker_id: str, success: bool, error: str | None = None, result: dict | None = None) -> bool:
    """Complete only a job still leased by this worker (prevents stale workers)."""
    status = "completed" if success else "failed"
    with connect() as db:
        cursor = db.execute(
            """UPDATE jobs SET status=?, lease_until=NULL, worker_id=NULL,
               error=?, result_json=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=? AND status='processing' AND worker_id=?""",
            (status, (error or "")[:1000] or None,
             json.dumps(result, ensure_ascii=False) if success and result is not None else None,
             job_id, worker_id),
        )
        return cursor.rowcount == 1
