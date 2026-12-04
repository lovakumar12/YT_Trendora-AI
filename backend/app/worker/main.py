"""Render Background Worker entrypoint polling PostgreSQL job queue."""

from __future__ import annotations

import logging
import signal
import sys
import time

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.worker.pipeline import AnalysisPipeline
from app.worker.queue import claim_next_job, default_worker_id

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("yt_insight_worker")


def run_worker_loop() -> None:
    settings = get_settings()
    worker_id = default_worker_id()
    pipeline = AnalysisPipeline()
    running = True

    def _handle_signal(signum, _frame):
        nonlocal running
        logger.info("Received signal %s; shutting down gracefully after current job.", signum)
        running = False

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    logger.info("YouTube Insight AI Worker started (worker_id=%s)", worker_id)

    while running:
        try:
            with SessionLocal() as db:
                job = claim_next_job(db, worker_id=worker_id)
                if job is None:
                    time.sleep(settings.worker_poll_interval_seconds)
                    continue
                logger.info("Claimed job %s (analysis=%s, attempt=%s)", job.id, job.analysis_id, job.attempts)
                pipeline.run_job(db, job)
                logger.info("Finished processing job %s (status=%s)", job.id, job.status)
        except Exception as exc:
            logger.exception("Worker loop error: %s", exc)
            time.sleep(settings.worker_poll_interval_seconds)

    logger.info("Worker stopped.")


if __name__ == "__main__":
    run_worker_loop()
    sys.exit(0)
