"""Tests for PostgreSQL job queue transactions, lease expiry recovery, and retries."""

from datetime import datetime, timedelta, timezone

from app.db.models import Analysis, AnalysisJob, User, Workspace
from app.worker.queue import (
    claim_next_job,
    mark_job_completed,
    mark_job_failed_or_retry,
)


def test_worker_queue_claim_lease_recovery_and_retry(db_session):
    user = User(email="w@example.com", full_name="Worker Tester", hashed_password="x")
    db_session.add(user)
    db_session.flush()
    ws = Workspace(owner_id=user.id, name="WS", slug="ws-w")
    db_session.add(ws)
    db_session.flush()
    analysis = Analysis(workspace_id=ws.id, created_by=user.id, title="Queue Test", max_videos=10)
    db_session.add(analysis)
    db_session.flush()

    job = AnalysisJob(
        analysis_id=analysis.id,
        job_type="run_full_pipeline",
        status="pending",
        idempotency_key=f"test:{analysis.id}",
        max_attempts=2,
    )
    db_session.add(job)
    db_session.commit()

    claimed = claim_next_job(db_session, worker_id="worker-1", lease_seconds=60)
    assert claimed is not None
    assert claimed.status == "running"
    assert claimed.attempts == 1

    # While lease is active, another worker cannot steal it
    assert claim_next_job(db_session, worker_id="worker-2") is None

    # Simulate worker-1 crash -> expired lease is safely recovered by worker-2
    claimed.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
    db_session.commit()

    recovered = claim_next_job(db_session, worker_id="worker-2", lease_seconds=60)
    assert recovered is not None
    assert recovered.worker_id == "worker-2"
    assert recovered.attempts == 2

    # Failure when attempts == max_attempts marks both job and analysis failed
    mark_job_failed_or_retry(db_session, recovered, "Model unavailable", retryable=True)
    assert recovered.status == "failed"
    assert analysis.status == "failed"

    # Reset and mark completed
    recovered.status = "running"
    mark_job_completed(db_session, recovered)
    assert recovered.status == "completed"
