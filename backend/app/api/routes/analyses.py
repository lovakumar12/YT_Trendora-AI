"""Analysis lifecycle, background job enqueueing, progress polling, and failed job retries."""

import uuid
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_current_workspace, get_owned_analysis
from app.core.config import get_settings
from app.db.models import (
    AIInsight,
    Analysis,
    AnalysisJob,
    AnalysisKeyword,
    AspectSentiment,
    ChatMessage,
    Comment,
    GroqBatch,
    GroqUsageLog,
    QuotaUsage,
    Report,
    SentimentResult,
    Topic,
    Transcript,
    TranscriptSegment,
    User,
    Video,
    VideoStatisticsSnapshot,
    VideoSummary,
    Workspace,
)
from app.db.session import get_db
from app.schemas.analysis import (
    AnalysisCreateRequest,
    AnalysisCreateResponse,
    AnalysisJobOut,
    AnalysisOut,
)

router = APIRouter(prefix="/api/v1/analyses", tags=["analyses"])


def _to_analysis_out(analysis: Analysis, keywords: list[str]) -> AnalysisOut:
    return AnalysisOut(
        id=analysis.id,
        workspace_id=analysis.workspace_id,
        title=analysis.title,
        domain_preset=analysis.domain_preset,
        target_languages=analysis.target_languages,
        max_videos=analysis.max_videos,
        status=analysis.status,
        current_stage=analysis.current_stage,
        progress_percent=analysis.progress_percent,
        token_budget=analysis.token_budget,
        tokens_used=analysis.tokens_used,
        use_batch_api=analysis.use_batch_api,
        error_message=analysis.error_message,
        keywords=keywords,
        started_at=analysis.started_at,
        completed_at=analysis.completed_at,
        created_at=analysis.created_at,
        updated_at=analysis.updated_at,
    )


@router.post("", response_model=AnalysisCreateResponse, status_code=status.HTTP_202_ACCEPTED)
def create_analysis(
    payload: AnalysisCreateRequest,
    current_user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
    db: Session = Depends(get_db),
):
    """Persist analysis and enqueue PostgreSQL background worker job immediately."""
    cleaned_keywords = []
    seen = set()
    for kw in payload.keywords:
        c = kw.strip()
        if c and c.lower() not in seen:
            seen.add(c.lower())
            cleaned_keywords.append(c)
    if not cleaned_keywords:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one non-empty keyword is required.",
        )

    settings = get_settings()
    title = (payload.title or ", ".join(cleaned_keywords))[:255]
    analysis = Analysis(
        workspace_id=workspace.id,
        created_by=current_user.id,
        title=title,
        domain_preset=payload.domain_preset,
        target_languages=payload.target_languages,
        max_videos=min(payload.max_videos, settings.youtube_max_videos_per_analysis),
        status="queued",
        current_stage="queued",
        progress_percent=0,
        token_budget=payload.token_budget,
        use_batch_api=payload.use_batch_api,
    )
    db.add(analysis)
    db.flush()

    for kw in cleaned_keywords:
        db.add(AnalysisKeyword(analysis_id=analysis.id, keyword=kw))

    job = AnalysisJob(
        analysis_id=analysis.id,
        job_type="run_full_pipeline",
        status="pending",
        priority=10,
        idempotency_key=f"analysis:{analysis.id}:run_full_pipeline:v1",
        max_attempts=settings.worker_job_max_attempts,
        payload={"keywords": cleaned_keywords, "domain_preset": payload.domain_preset},
    )
    db.add(job)
    db.commit()

    return AnalysisCreateResponse(
        analysis_id=analysis.id,
        status=analysis.status,
        current_stage=analysis.current_stage,
        message="Analysis queued for background processing.",
    )


@router.get("", response_model=list[AnalysisOut])
def list_analyses(
    workspace: Workspace = Depends(get_current_workspace),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(Analysis)
        .where(Analysis.workspace_id == workspace.id)
        .order_by(Analysis.created_at.desc())
    ).all()
    results = []
    for a in rows:
        kws = [k.keyword for k in a.keywords]
        results.append(_to_analysis_out(a, kws))
    return results


@router.get("/{analysis_id}", response_model=AnalysisOut)
def get_analysis(
    analysis: Analysis = Depends(get_owned_analysis),
):
    return _to_analysis_out(analysis, [k.keyword for k in analysis.keywords])


@router.get("/{analysis_id}/jobs", response_model=list[AnalysisJobOut])
def list_analysis_jobs(
    analysis: Analysis = Depends(get_owned_analysis),
    db: Session = Depends(get_db),
):
    jobs = db.scalars(
        select(AnalysisJob)
        .where(AnalysisJob.analysis_id == analysis.id)
        .order_by(AnalysisJob.created_at.asc())
    ).all()
    return [AnalysisJobOut.model_validate(j) for j in jobs]


@router.post("/{analysis_id}/jobs/{job_id}/retry", response_model=AnalysisJobOut)
def retry_failed_job(
    job_id: uuid.UUID,
    analysis: Analysis = Depends(get_owned_analysis),
    db: Session = Depends(get_db),
):
    job = db.scalar(
        select(AnalysisJob).where(
            AnalysisJob.id == job_id, AnalysisJob.analysis_id == analysis.id
        )
    )
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    if job.status not in ("failed", "retry_scheduled", "running"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Job is '{job.status}'; completed or pending jobs do not need retry.",
        )

    job.status = "pending"
    job.attempts = 0
    job.worker_id = None
    job.lease_expires_at = None
    job.last_error = None
    analysis.status = "queued"
    analysis.error_message = None
    db.commit()
    db.refresh(job)
    return AnalysisJobOut.model_validate(job)


@router.delete("/{analysis_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_analysis(
    analysis: Analysis = Depends(get_owned_analysis),
    db: Session = Depends(get_db),
):
    """Delete an analysis and its collected child records while retaining telemetry logs."""
    analysis_id = analysis.id

    db.execute(
        update(QuotaUsage)
        .where(QuotaUsage.analysis_id == analysis_id)
        .values(analysis_id=None)
    )
    db.execute(
        update(GroqUsageLog)
        .where(GroqUsageLog.analysis_id == analysis_id)
        .values(analysis_id=None)
    )

    video_ids = select(Video.id).where(Video.analysis_id == analysis_id)
    for model_cls in (
        SentimentResult,
        Topic,
        AspectSentiment,
        AIInsight,
        Report,
        ChatMessage,
        GroqBatch,
        TranscriptSegment,
        Transcript,
        Comment,
        VideoSummary,
        AnalysisKeyword,
        AnalysisJob,
    ):
        db.execute(delete(model_cls).where(model_cls.analysis_id == analysis_id))

    db.execute(delete(VideoStatisticsSnapshot).where(VideoStatisticsSnapshot.video_id.in_(video_ids)))
    db.execute(delete(Video).where(Video.analysis_id == analysis_id))
    db.execute(delete(Analysis).where(Analysis.id == analysis_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
