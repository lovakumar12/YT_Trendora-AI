"""Schemas for analysis creation, status tracking, videos, transcripts, and jobs."""

from datetime import datetime
from typing import Literal
import uuid
from pydantic import BaseModel, Field

DomainPreset = Literal[
    "product_intelligence",
    "political_scheme",
    "brand_reputation",
    "general",
]


class AnalysisCreateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    keywords: list[str] = Field(min_length=1, max_length=10)
    domain_preset: DomainPreset = "product_intelligence"
    target_languages: list[str] = Field(default_factory=lambda: ["te", "hi", "en"], min_length=1)
    max_videos: int = Field(default=25, ge=1, le=50)
    token_budget: int = Field(default=250_000, ge=10_000, le=5_000_000)
    use_batch_api: bool = False


class AnalysisJobOut(BaseModel):
    id: uuid.UUID
    job_type: str
    status: str
    attempts: int
    max_attempts: int
    worker_id: str | None
    last_error: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class AnalysisOut(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    title: str
    domain_preset: str
    target_languages: list[str]
    max_videos: int
    status: str
    current_stage: str
    progress_percent: int
    token_budget: int
    tokens_used: int
    use_batch_api: bool
    error_message: str | None
    keywords: list[str] = Field(default_factory=list)
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AnalysisCreateResponse(BaseModel):
    analysis_id: uuid.UUID
    status: str
    current_stage: str
    message: str


class VideoOut(BaseModel):
    id: uuid.UUID
    youtube_video_id: str
    url: str
    title: str
    description: str | None
    channel_title: str | None
    published_at: datetime | None
    duration_seconds: int | None
    default_language: str | None
    thumbnail_url: str | None
    caption_available: bool
    comments_disabled: bool
    view_count: int | None = None
    like_count: int | None = None
    comment_count: int | None = None
    transcript_status: str | None = None
    transcript_source: str | None = None
    main_topic: str | None = None
    summary: str | None = None
    creator_sentiment: str | None = None


class TranscriptSegmentOut(BaseModel):
    id: uuid.UUID
    segment_index: int
    start_seconds: float
    end_seconds: float
    text: str
    detected_language: str
    translated_text: str | None

    model_config = {"from_attributes": True}


class TranscriptDetailOut(BaseModel):
    id: uuid.UUID
    video_id: uuid.UUID
    language: str
    source: str
    status: str
    model_used: str | None
    full_text: str
    error_detail: str | None
    segments: list[TranscriptSegmentOut] = Field(default_factory=list)


class CommentOut(BaseModel):
    id: uuid.UUID
    video_id: uuid.UUID
    youtube_comment_id: str
    author_name: str | None
    text_original: str
    detected_language: str
    like_count: int
    reply_count: int
    is_reply: bool
    published_at: datetime | None
    sentiment: str | None = None
    emotion: str | None = None
    aspect: str | None = None
    confidence: float | None = None
