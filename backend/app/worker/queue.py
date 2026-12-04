"""PostgreSQL-backed job queue using SELECT ... FOR UPDATE SKIP LOCKED, leases, and recovery."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import os
import socket
import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Analysis, AnalysisJob


def default_worker_id() -> str:
    return f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:6]}"


def claim_next_job(
    db: Session,
    *,
    worker_id: str,
    lease_seconds: int | None = None,
) -> AnalysisJob | None:
    """
    Atomically claim one pending, retry_scheduled, or lease-expired running job.
    Uses SELECT ... FOR UPDATE SKIP LOCKED on PostgreSQL for multi-worker concurrency safety.
    """
    settings = get_settings()
    lease_ttl = lease_seconds or settings.worker_lease_seconds
    now = datetime.now(timezone.utc)

    stmt = (
        select(AnalysisJob)
        .where(
            AnalysisJob.available_at <= now,
            or_(
                AnalysisJob.status.in_(["pending", "retry_scheduled"]),
                (AnalysisJob.status == "running") & (AnalysisJob.lease_expires_at < now),
            ),
        )
        .order_by(AnalysisJob.priority.asc(), AnalysisJob.created_at.asc())
        .limit(1)
    )

    dialect = db.bind.dialect.name if db.bind is not None else "sqlite"
    if dialect == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)

    job = db.scalar(stmt)
    if job is None:
        return None

    job.status = "running"
    job.worker_id = worker_id
    job.attempts = (job.attempts or 0) + 1
    job.started_at = job.started_at or now
    job.lease_expires_at = now + timedelta(seconds=lease_ttl)
    db.commit()
    db.refresh(job)
    return job


def renew_job_lease(db: Session, job: AnalysisJob, lease_seconds: int | None = None) -> None:
    settings = get_settings()
    lease_ttl = lease_seconds or settings.worker_lease_seconds
    job.lease_expires_at = datetime.now(timezone.utc) + timedelta(seconds=lease_ttl)
    db.commit()


def mark_job_completed(db: Session, job: AnalysisJob) -> None:
    now = datetime.now(timezone.utc)
    job.status = "completed"
    job.finished_at = now
    job.lease_expires_at = None
    job.last_error = None
    db.commit()


def mark_job_failed_or_retry(
    db: Session,
    job: AnalysisJob,
    error_message: str,
    *,
    retryable: bool = True,
) -> None:
    now = datetime.now(timezone.utc)
    job.last_error = error_message[:2000]
    job.lease_expires_at = None

    if retryable and job.attempts < job.max_attempts:
        backoff_seconds = min(300, 10 * (2 ** (job.attempts - 1)))
        job.status = "retry_scheduled"
        job.available_at = now + timedelta(seconds=backoff_seconds)
    else:
        job.status = "failed"
        job.finished_at = now
        analysis = db.get(Analysis, job.analysis_id)
        if analysis is not None:
            analysis.status = "failed"
            analysis.error_message = error_message[:2000]

    db.commit()
