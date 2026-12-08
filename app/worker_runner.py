"""In-process queue poller; shares the API's SQLite volume and lifecycle."""
from __future__ import annotations

import logging
import os
import threading
import time
from collections.abc import Callable

from app.worker import process_one

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("youtube_autopilot.worker")


def poll_interval(raw: str | None = None) -> int:
    """Bound idle polling to avoid tight loops or excessively slow recovery."""
    value = raw if raw is not None else os.getenv("WORKER_POLL_SECONDS", "5")
    try:
        seconds = int(value)
    except (TypeError, ValueError):
        # A malformed Railway variable must not kill the worker at startup.
        seconds = 5
    return max(1, min(seconds, 60))


def run_loop(stop_event: threading.Event, process: Callable = process_one,
             idle_seconds: int | None = None) -> None:
    """Poll until shutdown; Event.wait makes idle and failure waits interruptible."""
    # Apply the same bounds to explicit overrides used by tests and operators;
    # negative values otherwise create a hot loop and huge values delay recovery.
    delay = poll_interval(str(idle_seconds)) if idle_seconds is not None else poll_interval()
    while not stop_event.is_set():
        try:
            result = process(os.getenv("WORKER_ID", "railway-api-worker"))
            if result is None:
                stop_event.wait(delay)
            else:
                logger.info("Job %s finished with status %s",
                            result["job_id"], result["status"])
        except Exception:
            # Provider errors can contain request metadata; never log their text.
            logger.error("Worker job failed; retrying after %s seconds", delay)
            stop_event.wait(delay)


def run_forever() -> None:
    """Standalone compatibility entry point."""
    run_loop(threading.Event())


if __name__ == "__main__":
    run_forever()
