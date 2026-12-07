import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.config import settings


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Open a short-lived SQLite connection and always release its file handle."""
    path = Path(settings.database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout=30000")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db() -> None:
    with connect() as db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                error TEXT,
                worker_id TEXT,
                lease_until TEXT,
                attempts INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        # Forward-only migration for databases created by earlier releases.
        columns = {row["name"] for row in db.execute("PRAGMA table_info(jobs)")}
        for name, definition in (
            ("worker_id", "TEXT"),
            ("lease_until", "TEXT"),
            ("attempts", "INTEGER NOT NULL DEFAULT 0"),
            ("audience", "TEXT NOT NULL DEFAULT 'Genel izleyici'"),
            ("target_seconds", "INTEGER NOT NULL DEFAULT 45"),
            ("result_json", "TEXT"),
        ):
            if name not in columns:
                db.execute(f"ALTER TABLE jobs ADD COLUMN {name} {definition}")
        db.execute("CREATE INDEX IF NOT EXISTS idx_jobs_queue ON jobs(status, created_at, id)")

        db.execute("""
            CREATE TABLE IF NOT EXISTS generation_requests (
                idempotency_key TEXT PRIMARY KEY,
                job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
