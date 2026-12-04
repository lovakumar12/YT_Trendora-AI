"""Configurable GroqCloud model registry backed by PostgreSQL + env defaults."""

from dataclasses import dataclass
import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import ModelConfig

DEFAULT_CONFIG_KEY = "default"


@dataclass(frozen=True)
class ActiveModels:
    fast_model: str
    reasoning_model: str
    transcription_model: str


def get_active_models(db: Session | None = None) -> ActiveModels:
    """Return active Groq model IDs from DB config or fallback to environment defaults."""
    settings = get_settings()
    if db is not None:
        cfg = db.scalar(select(ModelConfig).where(ModelConfig.config_key == DEFAULT_CONFIG_KEY))
        if cfg is not None:
            return ActiveModels(
                fast_model=cfg.fast_model,
                reasoning_model=cfg.reasoning_model,
                transcription_model=cfg.transcription_model,
            )

    return ActiveModels(
        fast_model=settings.groq_fast_model,
        reasoning_model=settings.groq_reasoning_model,
        transcription_model=settings.groq_transcription_model,
    )


def upsert_active_models(
    db: Session,
    *,
    fast_model: str,
    reasoning_model: str,
    transcription_model: str,
    updated_by: uuid.UUID | None = None,
) -> ModelConfig:
    """Persist updated Groq model routing configuration without code changes."""
    cfg = db.scalar(select(ModelConfig).where(ModelConfig.config_key == DEFAULT_CONFIG_KEY))
    if cfg is None:
        cfg = ModelConfig(
            config_key=DEFAULT_CONFIG_KEY,
            fast_model=fast_model.strip(),
            reasoning_model=reasoning_model.strip(),
            transcription_model=transcription_model.strip(),
            updated_by=updated_by,
        )
        db.add(cfg)
    else:
        cfg.fast_model = fast_model.strip()
        cfg.reasoning_model = reasoning_model.strip()
        cfg.transcription_model = transcription_model.strip()
        cfg.updated_by = updated_by

    db.commit()
    db.refresh(cfg)
    return cfg
