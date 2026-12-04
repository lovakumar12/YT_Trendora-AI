"""Health check endpoint for Render readiness & liveness probes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.model_registry import get_active_models
from app.db.session import get_db

router = APIRouter(tags=["health"])


@router.api_route("/", methods=["GET", "HEAD"])
def root():
    return {"service": "YouTube Insight AI", "status": "ok", "health": "/health", "docs": "/docs"}


@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database unavailable: {exc}",
        ) from exc

    settings = get_settings()
    models = get_active_models(db)
    return {
        "status": "ok",
        "environment": settings.app_env,
        "ai_provider": "groqcloud",
        "embedded_worker_enabled": settings.embedded_worker_enabled,
        "models": {
            "fast": models.fast_model,
            "reasoning": models.reasoning_model,
            "transcription": models.transcription_model,
        },
        "groq_configured": bool(settings.groq_api_key),
        "youtube_configured": bool(settings.youtube_api_key),
    }
