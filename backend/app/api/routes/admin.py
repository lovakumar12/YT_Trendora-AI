"""Admin endpoints for Groq model routing configuration and API usage/quota monitoring."""

from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_current_workspace
from app.core.config import get_settings
from app.core.model_registry import get_active_models, upsert_active_models
from app.db.models import GroqUsageLog, QuotaUsage, User, Workspace
from app.db.session import get_db
from app.schemas.analytics import (
    ModelRegistryOut,
    ModelRegistryUpdateRequest,
    UsageSummaryOut,
)
from app.services.groq_service import GroqService, GroqServiceError

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


@router.get("/models", response_model=ModelRegistryOut)
def get_model_registry(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    active = get_active_models(db)
    available: list[str] = []
    if get_settings().groq_api_key:
        try:
            available = GroqService().list_available_models()
        except GroqServiceError:
            available = []

    return ModelRegistryOut(
        fast_model=active.fast_model,
        reasoning_model=active.reasoning_model,
        transcription_model=active.transcription_model,
        available_models=available,
    )


@router.put("/models", response_model=ModelRegistryOut)
def update_model_registry(
    payload: ModelRegistryUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cfg = upsert_active_models(
        db,
        fast_model=payload.fast_model,
        reasoning_model=payload.reasoning_model,
        transcription_model=payload.transcription_model,
        updated_by=current_user.id,
    )
    return ModelRegistryOut(
        fast_model=cfg.fast_model,
        reasoning_model=cfg.reasoning_model,
        transcription_model=cfg.transcription_model,
        available_models=[],
    )


@router.get("/usage", response_model=UsageSummaryOut)
def get_usage_dashboard(
    workspace: Workspace = Depends(get_current_workspace),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    since = datetime.now(timezone.utc) - timedelta(hours=24)

    groq_reqs = db.scalar(
        select(func.count(GroqUsageLog.id)).where(
            GroqUsageLog.workspace_id == workspace.id,
            GroqUsageLog.recorded_at >= since,
        )
    )
    groq_tokens = db.scalar(
        select(func.coalesce(func.sum(GroqUsageLog.total_tokens), 0)).where(
            GroqUsageLog.workspace_id == workspace.id,
            GroqUsageLog.recorded_at >= since,
        )
    )
    groq_cost = db.scalar(
        select(func.coalesce(func.sum(GroqUsageLog.estimated_cost_usd), 0.0)).where(
            GroqUsageLog.workspace_id == workspace.id,
            GroqUsageLog.recorded_at >= since,
        )
    )
    yt_units = db.scalar(
        select(func.coalesce(func.sum(QuotaUsage.units_cost), 0)).where(
            QuotaUsage.recorded_at >= since
        )
    )

    recent_logs = db.scalars(
        select(GroqUsageLog)
        .where(GroqUsageLog.workspace_id == workspace.id)
        .order_by(GroqUsageLog.recorded_at.desc())
        .limit(50)
    ).all()

    return UsageSummaryOut(
        groq_requests_24h=int(groq_reqs or 0),
        groq_tokens_24h=int(groq_tokens or 0),
        groq_estimated_cost_24h_usd=round(float(groq_cost or 0.0), 6),
        youtube_quota_units_24h=int(yt_units or 0),
        youtube_daily_quota_limit=settings.youtube_daily_quota_limit,
        recent_groq_logs=[
            {
                "id": str(log.id),
                "task_type": log.task_type,
                "model_id": log.model_id,
                "http_status": log.http_status,
                "input_tokens": log.input_tokens,
                "output_tokens": log.output_tokens,
                "duration_ms": log.duration_ms,
                "estimated_cost_usd": log.estimated_cost_usd,
                "rate_limit_remaining_requests": log.rate_limit_remaining_requests,
                "rate_limit_remaining_tokens": log.rate_limit_remaining_tokens,
                "error_message": log.error_message,
                "recorded_at": log.recorded_at.isoformat(),
            }
            for log in recent_logs
        ],
    )
