"""FastAPI application entrypoint for YouTube Insight AI."""

from contextlib import asynccontextmanager
import logging
import threading
import time

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import admin, analyses, analytics, auth, chat, health, reports, videos
from app.core.config import get_settings
from app.db.models import AnalysisJob
from app.db.session import SessionLocal
from app.worker.pipeline import AnalysisPipeline
from app.worker.queue import claim_next_job, default_worker_id
from sqlalchemy import update

logger = logging.getLogger("yt_insight_api")


def _reclaim_orphaned_embedded_jobs() -> None:
    """Re-queue any embedded-worker jobs left in 'running' if the Render container restarted."""
    try:
        with SessionLocal() as db:
            db.execute(
                update(AnalysisJob)
                .where(
                    AnalysisJob.status == "running",
                    AnalysisJob.worker_id.like("embedded-%"),
                )
                .values(status="pending", worker_id=None, lease_expires_at=None)
            )
            db.commit()
    except Exception as exc:
        logger.warning("Could not reclaim orphaned embedded jobs on startup: %s", exc)


def _embedded_worker_loop(stop_event: threading.Event) -> None:
    settings = get_settings()
    worker_id = f"embedded-{default_worker_id()}"
    pipeline = AnalysisPipeline()
    _reclaim_orphaned_embedded_jobs()
    logger.info("Embedded PostgreSQL worker started (worker_id=%s)", worker_id)

    while not stop_event.is_set():
        try:
            with SessionLocal() as db:
                job = claim_next_job(db, worker_id=worker_id)
                if job is None:
                    stop_event.wait(settings.worker_poll_interval_seconds)
                    continue
                logger.info(
                    "Embedded worker claimed job %s (analysis=%s, attempt=%s)",
                    job.id,
                    job.analysis_id,
                    job.attempts,
                )
                pipeline.run_job(db, job)
        except Exception as exc:
            logger.exception("Embedded worker loop error: %s", exc)
            stop_event.wait(settings.worker_poll_interval_seconds)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    stop_event = threading.Event()
    worker_thread: threading.Thread | None = None

    if settings.embedded_worker_enabled:
        worker_thread = threading.Thread(
            target=_embedded_worker_loop,
            args=(stop_event,),
            name="embedded-pg-worker",
            daemon=True,
        )
        worker_thread.start()

    try:
        yield
    finally:
        if worker_thread is not None:
            stop_event.set()
            worker_thread.join(timeout=5.0)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="YouTube Insight AI API",
        version="1.0.0",
        description="Multilingual YouTube Intelligence & Public Sentiment Platform (GroqCloud Exclusive)",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins(),
        allow_origin_regex=settings.allowed_origin_regex(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(analyses.router)
    app.include_router(videos.router)
    app.include_router(analytics.router)
    app.include_router(chat.router)
    app.include_router(reports.router)
    app.include_router(admin.router)

    return app


app = create_app()
