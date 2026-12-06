"""Long-running poller for a dedicated Railway worker service.

Set the Railway worker service start command to: python -m app.worker_runner
Attach the same /app/data volume used by the API service.
"""
from __future__ import annotations

import logging
import os
import time

from app.worker import process_one

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("youtube_autopilot.worker")


def poll_interval(raw: str | None = None) -> int:
    """Bound idle polling to avoid tight loops or excessively slow recovery."""
    return max(1, min(int(raw if raw is not None else os.getenv("WORKER_POLL_SECONDS", "5")), 60))


def run_forever() -> None:
    worker_id = os.getenv("WORKER_ID", "railway-render-worker")
    idle_seconds = poll_interval()
    logger.info("Worker started; polling durable queue")
    while True:
        try:
            result = process_one(worker_id)
            if result is None:
                time.sleep(idle_seconds)
            else:
                logger.info("Job %s finished with status %s",
                            result["job_id"], result["status"])
        except Exception:
            # Never print provider exception text or tracebacks: responses can
            # contain request metadata. Back off to avoid a hot failure loop.
            logger.error("Worker job failed; retrying after %s seconds", idle_seconds)
            time.sleep(idle_seconds)


if __name__ == "__main__":
    run_forever()
