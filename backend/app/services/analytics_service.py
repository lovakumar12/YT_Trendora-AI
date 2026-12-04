"""Deterministic Python/SQL sentiment, topic, aspect, and language analytics."""

from __future__ import annotations

from collections import Counter
from datetime import datetime
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    AIInsight,
    Analysis,
    AspectSentiment,
    Comment,
    SentimentResult,
    Topic,
    Video,
    VideoStatisticsSnapshot,
    VideoSummary,
)
from app.schemas.analytics import (
    AnalyticsDashboardOut,
    AspectSentimentOut,
    LanguageCount,
    SentimentBreakdown,
    TopicOut,
    VideoSentimentComparison,
)

SENTIMENT_LABELS = ("positive", "negative", "neutral", "mixed", "uncertain")


def compute_breakdown(labels: list[str]) -> SentimentBreakdown:
    """Calculate exact sentiment counts and percentages in Python (never via LLM arithmetic)."""
    counts = Counter(lbl for lbl in labels if lbl in SENTIMENT_LABELS)
    total = sum(counts.values())

    def pct(n: int) -> float:
        return round((n / total) * 100.0, 2) if total > 0 else 0.0

    pos = counts.get("positive", 0)
    neg = counts.get("negative", 0)
    neu = counts.get("neutral", 0)
    mix = counts.get("mixed", 0)
    unc = counts.get("uncertain", 0)

    return SentimentBreakdown(
        positive=pos,
        negative=neg,
        neutral=neu,
        mixed=mix,
        uncertain=unc,
        total=total,
        positive_pct=pct(pos),
        negative_pct=pct(neg),
        neutral_pct=pct(neu),
        mixed_pct=pct(mix),
        uncertain_pct=pct(unc),
    )


def rebuild_aspect_sentiments(db: Session, analysis_id: uuid.UUID) -> list[AspectSentiment]:
    """Deterministically aggregate audience sentiment results into aspect_sentiments rows."""
    for old in db.scalars(
        select(AspectSentiment).where(AspectSentiment.analysis_id == analysis_id)
    ).all():
        db.delete(old)
    db.flush()

    rows = db.scalars(
        select(SentimentResult).where(
            SentimentResult.analysis_id == analysis_id,
            SentimentResult.subject_type == "audience",
        )
    ).all()

    grouped: dict[tuple[str, str], Counter] = {}
    for row in rows:
        aspect = (row.aspect or "general").strip().lower()[:128]
        target = (row.target or "overall").strip().lower()[:128]
        key = (aspect, target)
        if key not in grouped:
            grouped[key] = Counter()
        grouped[key][row.sentiment] += 1

    created: list[AspectSentiment] = []
    for (aspect, target), counter in sorted(
        grouped.items(), key=lambda kv: sum(kv[1].values()), reverse=True
    )[:40]:
        total = sum(counter.values())
        pos = counter.get("positive", 0)
        neg = counter.get("negative", 0)
        neu = counter.get("neutral", 0)
        mix = counter.get("mixed", 0)
        unc = counter.get("uncertain", 0)
        rec = AspectSentiment(
            analysis_id=analysis_id,
            aspect=aspect,
            target=target,
            positive_count=pos,
            negative_count=neg,
            neutral_count=neu,
            mixed_count=mix,
            uncertain_count=unc,
            total_mentions=total,
            summary=(
                f"{aspect.title()} ({target}): {pos} positive, {neg} negative, "
                f"{neu} neutral, {mix} mixed, {unc} uncertain across {total} classified comments."
            ),
        )
        db.add(rec)
        created.append(rec)

    db.commit()
    return created


def build_analytics_dashboard(db: Session, analysis: Analysis) -> AnalyticsDashboardOut:
    """Assemble complete deterministic analytics view for an analysis."""
    videos = db.scalars(select(Video).where(Video.analysis_id == analysis.id)).all()
    comments = db.scalars(select(Comment).where(Comment.analysis_id == analysis.id)).all()
    sentiments = db.scalars(
        select(SentimentResult).where(SentimentResult.analysis_id == analysis.id)
    ).all()
    topics = db.scalars(
        select(Topic).where(Topic.analysis_id == analysis.id).order_by(Topic.frequency.desc())
    ).all()
    aspects = db.scalars(
        select(AspectSentiment)
        .where(AspectSentiment.analysis_id == analysis.id)
        .order_by(AspectSentiment.total_mentions.desc())
    ).all()
    summaries = {
        s.video_id: s
        for s in db.scalars(
            select(VideoSummary).where(VideoSummary.analysis_id == analysis.id)
        ).all()
    }
    ai_insight_row = db.scalar(
        select(AIInsight)
        .where(AIInsight.analysis_id == analysis.id)
        .order_by(AIInsight.created_at.desc())
    )

    creator_labels = [s.sentiment for s in sentiments if s.subject_type == "creator"]
    audience_labels = [s.sentiment for s in sentiments if s.subject_type == "audience"]

    creator_breakdown = compute_breakdown(creator_labels)
    audience_breakdown = compute_breakdown(audience_labels)

    # Language distribution across collected comments
    lang_counter = Counter(c.detected_language or "unknown" for c in comments)
    total_comments = len(comments)
    language_dist = [
        LanguageCount(
            language=lang,
            count=cnt,
            percentage=round((cnt / total_comments) * 100.0, 2) if total_comments > 0 else 0.0,
        )
        for lang, cnt in lang_counter.most_common()
    ]

    # Per-video comparison
    audience_by_video: dict[uuid.UUID, list[str]] = {}
    creator_by_video: dict[uuid.UUID, str] = {}
    for s in sentiments:
        if s.video_id is None:
            continue
        if s.subject_type == "audience":
            audience_by_video.setdefault(s.video_id, []).append(s.sentiment)
        elif s.subject_type == "creator":
            creator_by_video[s.video_id] = s.sentiment

    video_comparisons = []
    for v in videos:
        summary_obj = summaries.get(v.id)
        c_sent = creator_by_video.get(v.id) or (
            summary_obj.creator_sentiment if summary_obj else None
        )
        video_comparisons.append(
            VideoSentimentComparison(
                video_id=v.id,
                youtube_video_id=v.youtube_video_id,
                title=v.title,
                channel_title=v.channel_title,
                creator_sentiment=c_sent,
                audience_breakdown=compute_breakdown(audience_by_video.get(v.id, [])),
            )
        )

    latest_snap_ts: datetime | None = db.scalar(
        select(VideoStatisticsSnapshot.captured_at)
        .join(Video, Video.id == VideoStatisticsSnapshot.video_id)
        .where(Video.analysis_id == analysis.id)
        .order_by(VideoStatisticsSnapshot.captured_at.desc())
        .limit(1)
    )

    ai_insight_dict = None
    if ai_insight_row is not None:
        ai_insight_dict = {
            "executive_summary": ai_insight_row.executive_summary,
            "creator_sentiment": ai_insight_row.creator_sentiment,
            "audience_sentiment": ai_insight_row.audience_sentiment,
            "major_topics": ai_insight_row.major_topics,
            "positive_reactions": ai_insight_row.positive_reactions,
            "negative_reactions": ai_insight_row.negative_reactions,
            "public_concerns": ai_insight_row.public_concerns,
            "key_findings": ai_insight_row.key_findings,
            "limitations": ai_insight_row.limitations,
            "model_used": ai_insight_row.model_used,
        }

    return AnalyticsDashboardOut(
        analysis_id=analysis.id,
        title=analysis.title,
        domain_preset=analysis.domain_preset,
        sample_size_videos=len(videos),
        sample_size_comments=total_comments,
        classification_denominator_audience=audience_breakdown.total,
        classification_denominator_creator=creator_breakdown.total,
        collection_timestamp=latest_snap_ts or analysis.completed_at or analysis.created_at,
        methodology_note=(
            "Metrics reflect collected YouTube creators and commenters within this sample only "
            "and do not represent the entire public population."
        ),
        creator_sentiment=creator_breakdown,
        audience_sentiment=audience_breakdown,
        language_distribution=language_dist,
        topics=[TopicOut.model_validate(t) for t in topics],
        aspects=[AspectSentimentOut.model_validate(a) for a in aspects],
        video_comparisons=video_comparisons,
        ai_insight=ai_insight_dict,
    )
