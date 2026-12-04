"""Schemas for deterministic analytics, AI RAG chat, reports, and admin usage."""

from datetime import datetime
from typing import Any
import uuid
from pydantic import BaseModel, Field


class SentimentBreakdown(BaseModel):
    positive: int = 0
    negative: int = 0
    neutral: int = 0
    mixed: int = 0
    uncertain: int = 0
    total: int = 0
    positive_pct: float = 0.0
    negative_pct: float = 0.0
    neutral_pct: float = 0.0
    mixed_pct: float = 0.0
    uncertain_pct: float = 0.0


class VideoSentimentComparison(BaseModel):
    video_id: uuid.UUID
    youtube_video_id: str
    title: str
    channel_title: str | None
    creator_sentiment: str | None
    audience_breakdown: SentimentBreakdown


class LanguageCount(BaseModel):
    language: str
    count: int
    percentage: float


class TopicOut(BaseModel):
    id: uuid.UUID
    topic: str
    description: str
    frequency: int
    sentiment_distribution: dict[str, Any]
    representative_evidence: list[dict[str, Any]]

    model_config = {"from_attributes": True}


class AspectSentimentOut(BaseModel):
    id: uuid.UUID
    aspect: str
    target: str
    positive_count: int
    negative_count: int
    neutral_count: int
    mixed_count: int
    uncertain_count: int
    total_mentions: int
    summary: str

    model_config = {"from_attributes": True}


class AnalyticsDashboardOut(BaseModel):
    analysis_id: uuid.UUID
    title: str
    domain_preset: str
    sample_size_videos: int
    sample_size_comments: int
    classification_denominator_audience: int
    classification_denominator_creator: int
    collection_timestamp: datetime | None
    methodology_note: str
    creator_sentiment: SentimentBreakdown
    audience_sentiment: SentimentBreakdown
    language_distribution: list[LanguageCount]
    topics: list[TopicOut]
    aspects: list[AspectSentimentOut]
    video_comparisons: list[VideoSentimentComparison]
    ai_insight: dict[str, Any] | None = None


class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)


class CitationOut(BaseModel):
    source_type: str
    video_id: str | None = None
    video_title: str | None = None
    video_url: str | None = None
    timestamp_seconds: float | None = None
    comment_id: str | None = None
    excerpt: str


class ChatMessageOut(BaseModel):
    id: uuid.UUID
    role: str
    content: str
    citations: list[dict[str, Any]]
    model_used: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatResponse(BaseModel):
    answer: str
    model_used: str
    citations: list[CitationOut]
    retrieved_count: int


class ReportOut(BaseModel):
    id: uuid.UUID
    analysis_id: uuid.UUID
    format: str
    filename: str
    content_type: str
    size_bytes: int
    created_at: datetime

    model_config = {"from_attributes": True}


class ModelRegistryOut(BaseModel):
    fast_model: str
    reasoning_model: str
    transcription_model: str
    available_models: list[str] = Field(default_factory=list)


class ModelRegistryUpdateRequest(BaseModel):
    fast_model: str = Field(min_length=2, max_length=128)
    reasoning_model: str = Field(min_length=2, max_length=128)
    transcription_model: str = Field(min_length=2, max_length=128)


class UsageSummaryOut(BaseModel):
    groq_requests_24h: int
    groq_tokens_24h: int
    groq_estimated_cost_24h_usd: float
    youtube_quota_units_24h: int
    youtube_daily_quota_limit: int
    recent_groq_logs: list[dict[str, Any]]
