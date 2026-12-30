"""Standalone background worker for outgoing webhook deliveries & exponential-backoff retries.

Run via: `python -m app.worker`
"""
from __future__ import annotations

import logging
import signal
import time

from app.config import get_settings
from app.db import SessionLocal, get_engine
from app.logging_config import configure_logging
from app.services.webhooks import process_due_deliveries

log = logging.getLogger("webhook_worker")
_running = True


def _stop(signum, frame) -> None:
    global _running
    _running = False


def run_forever() -> None:
    configure_logging()
    s = get_settings()
    get_engine()
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    log.info("webhook_worker_started", extra={"poll_seconds": s.webhook_worker_poll_seconds})
    while _running:
        try:
            with SessionLocal() as db:
                processed = process_due_deliveries(db, limit=25)
                if processed:
                    log.info("webhook_batch_processed", extra={"count": processed})
        except Exception as exc:
            log.error("webhook_worker_error", extra={"error": f"{type(exc).__name__}: {exc}"})
        time.sleep(s.webhook_worker_poll_seconds)


if __name__ == "__main__":
    run_forever()
