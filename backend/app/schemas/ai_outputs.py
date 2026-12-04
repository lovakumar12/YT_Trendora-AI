"""Strict Pydantic schemas for GroqCloud structured JSON outputs (Section 8)."""

from typing import Literal
from pydantic import BaseModel, Field

SentimentLabel = Literal["positive", "negative", "neutral", "mixed", "uncertain"]


class SentimentResultSchema(BaseModel):
    """Required structured schema for individual creator or audience sentiment."""

    sentiment: SentimentLabel
    emotion: str = Field(min_length=1, max_length=64)
    language: str = Field(min_length=2, max_length=32)
    aspect: str = Field(min_length=1, max_length=128)
    target: str = Field(min_length=1, max_length=128)
    reason: str = Field(min_length=1, max_length=600)
    confidence: float = Field(ge=0.0, le=1.0)


class IndexedSentimentItem(SentimentResultSchema):
    """Bulk classification output item mapped back to input item index."""

    item_index: int = Field(ge=0)
    needs_reasoning_review: bool = False


class BulkSentimentOutputSchema(BaseModel):
    """Batched response from Groq fast model."""

    results: list[IndexedSentimentItem]


class VideoSummarySchema(BaseModel):
    """Required structured schema for video summaries (Section 8)."""

    main_topic: str = Field(min_length=1, max_length=255)
    summary: str = Field(min_length=1, max_length=4000)
    key_claims: list[str] = Field(default_factory=list)
    benefits: list[str] = Field(default_factory=list)
    drawbacks: list[str] = Field(default_factory=list)
    mentioned_entities: list[str] = Field(default_factory=list)


class TopicEvidenceItem(BaseModel):
    quote: str = Field(min_length=1, max_length=500)
    video_id: str | None = None
    source_type: Literal["comment", "transcript", "video_summary"] = "comment"


class TopicResultSchema(BaseModel):
    """Required structured schema for extracted topics (Section 8)."""

    topic: str = Field(min_length=1, max_length=255)
    description: str = Field(min_length=1, max_length=1000)
    frequency: int = Field(ge=1)
    sentiment_distribution: dict[str, int] = Field(default_factory=dict)
    representative_evidence: list[TopicEvidenceItem] = Field(default_factory=list)


class TopicExtractionBatchSchema(BaseModel):
    topics: list[TopicResultSchema] = Field(default_factory=list)


class SentimentSummaryBlock(BaseModel):
    overall_label: SentimentLabel
    narrative: str = Field(min_length=1, max_length=1500)
    dominant_emotions: list[str] = Field(default_factory=list)


class IntelligenceReportSchema(BaseModel):
    """Required structured schema for executive cross-video intelligence (Section 8)."""

    executive_summary: str = Field(min_length=1, max_length=5000)
    creator_sentiment: SentimentSummaryBlock
    audience_sentiment: SentimentSummaryBlock
    major_topics: list[str] = Field(default_factory=list)
    positive_reactions: list[str] = Field(default_factory=list)
    negative_reactions: list[str] = Field(default_factory=list)
    public_concerns: list[str] = Field(default_factory=list)
    key_findings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
