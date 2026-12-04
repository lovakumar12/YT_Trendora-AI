"""Video explorer, comments browser, transcript viewer, and authorized Groq Whisper upload."""

import uuid
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_owned_analysis
from app.core.config import get_settings
from app.db.models import (
    Analysis,
    Comment,
    SentimentResult,
    Transcript,
    TranscriptSegment,
    Video,
    VideoStatisticsSnapshot,
    VideoSummary,
)
from app.db.session import get_db
from app.schemas.analysis import (
    CommentOut,
    TranscriptDetailOut,
    TranscriptSegmentOut,
    VideoOut,
)
from app.services.embedding_service import EmbeddingService, detect_language_code
from app.services.transcript_service import TranscriptService

router = APIRouter(prefix="/api/v1/analyses/{analysis_id}", tags=["videos"])

MAX_MEDIA_UPLOAD_BYTES = 25 * 1024 * 1024  # Groq Whisper standard 25MB limit


@router.get("/videos", response_model=list[VideoOut])
def list_videos(
    analysis: Analysis = Depends(get_owned_analysis),
    db: Session = Depends(get_db),
):
    videos = db.scalars(
        select(Video).where(Video.analysis_id == analysis.id).order_by(Video.created_at.asc())
    ).all()

    summaries = {
        s.video_id: s
        for s in db.scalars(
            select(VideoSummary).where(VideoSummary.analysis_id == analysis.id)
        ).all()
    }
    transcripts = {
        t.video_id: t
        for t in db.scalars(
            select(Transcript).where(Transcript.analysis_id == analysis.id)
        ).all()
    }

    output: list[VideoOut] = []
    for v in videos:
        snap = db.scalar(
            select(VideoStatisticsSnapshot)
            .where(VideoStatisticsSnapshot.video_id == v.id)
            .order_by(VideoStatisticsSnapshot.captured_at.desc())
            .limit(1)
        )
        t = transcripts.get(v.id)
        s = summaries.get(v.id)
        output.append(
            VideoOut(
                id=v.id,
                youtube_video_id=v.youtube_video_id,
                url=v.url,
                title=v.title,
                description=v.description,
                channel_title=v.channel_title,
                published_at=v.published_at,
                duration_seconds=v.duration_seconds,
                default_language=v.default_language,
                thumbnail_url=v.thumbnail_url,
                caption_available=v.caption_available,
                comments_disabled=v.comments_disabled,
                view_count=snap.view_count if snap else None,
                like_count=snap.like_count if snap else None,
                comment_count=snap.comment_count if snap else None,
                transcript_status=t.status if t else None,
                transcript_source=t.source if t else None,
                main_topic=s.main_topic if s else None,
                summary=s.summary if s else None,
                creator_sentiment=s.creator_sentiment if s else None,
            )
        )
    return output


@router.get("/videos/{video_id}/transcript", response_model=TranscriptDetailOut)
def get_video_transcript(
    video_id: uuid.UUID,
    analysis: Analysis = Depends(get_owned_analysis),
    db: Session = Depends(get_db),
):
    video = db.scalar(
        select(Video).where(Video.id == video_id, Video.analysis_id == analysis.id)
    )
    if video is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video not found.")

    transcript = db.scalar(select(Transcript).where(Transcript.video_id == video.id))
    if transcript is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Transcript record not yet created."
        )

    segments = db.scalars(
        select(TranscriptSegment)
        .where(TranscriptSegment.transcript_id == transcript.id)
        .order_by(TranscriptSegment.segment_index.asc())
    ).all()

    return TranscriptDetailOut(
        id=transcript.id,
        video_id=transcript.video_id,
        language=transcript.language,
        source=transcript.source,
        status=transcript.status,
        model_used=transcript.model_used,
        full_text=transcript.full_text,
        error_detail=transcript.error_detail,
        segments=[TranscriptSegmentOut.model_validate(seg) for seg in segments],
    )


@router.post("/videos/{video_id}/transcribe", response_model=TranscriptDetailOut)
async def upload_authorized_media_for_whisper(
    video_id: uuid.UUID,
    file: UploadFile = File(...),
    language: str | None = Form(default=None),
    authorized_confirmation: bool = Form(default=False),
    analysis: Analysis = Depends(get_owned_analysis),
    db: Session = Depends(get_db),
):
    """
    Transcribe user-authorized audio/video file via Groq Whisper.
    Stateless: reads bytes into memory without writing permanent files on Render disk.
    """
    if not authorized_confirmation:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You must confirm you have authorization/rights to transcribe this media.",
        )

    video = db.scalar(
        select(Video).where(Video.id == video_id, Video.analysis_id == analysis.id)
    )
    if video is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video not found.")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(raw_bytes) > MAX_MEDIA_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Audio/video file exceeds 25 MB Groq Whisper upload limit.",
        )

    service = TranscriptService()
    transcript = service.transcribe_authorized_media(
        db=db,
        video=video,
        file_tuple=(
            file.filename or "audio.mp3",
            raw_bytes,
            file.content_type or "audio/mpeg",
        ),
        language=language,
    )

    # Embed newly created transcript segments locally for pgvector RAG
    segments = db.scalars(
        select(TranscriptSegment)
        .where(TranscriptSegment.transcript_id == transcript.id)
        .order_by(TranscriptSegment.segment_index.asc())
    ).all()
    if segments:
        settings = get_settings()
        embedder = EmbeddingService()
        vectors = embedder.embed_texts([seg.text for seg in segments])
        for seg, vec in zip(segments, vectors):
            seg.detected_language = detect_language_code(seg.text)
            seg.embedding = vec
            seg.embedding_model_version = settings.embedding_model_version
        db.commit()

    return TranscriptDetailOut(
        id=transcript.id,
        video_id=transcript.video_id,
        language=transcript.language,
        source=transcript.source,
        status=transcript.status,
        model_used=transcript.model_used,
        full_text=transcript.full_text,
        error_detail=transcript.error_detail,
        segments=[TranscriptSegmentOut.model_validate(seg) for seg in segments],
    )


@router.get("/comments", response_model=list[CommentOut])
def list_comments(
    analysis: Analysis = Depends(get_owned_analysis),
    video_id: uuid.UUID | None = Query(default=None),
    language: str | None = Query(default=None),
    sentiment: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    stmt = select(Comment).where(Comment.analysis_id == analysis.id)
    if video_id is not None:
        stmt = stmt.where(Comment.video_id == video_id)
    if language:
        stmt = stmt.where(Comment.detected_language == language)

    comments = db.scalars(
        stmt.order_by(Comment.like_count.desc(), Comment.created_at.asc())
        .offset(offset)
        .limit(limit)
    ).all()

    sent_map = {
        s.comment_id: s
        for s in db.scalars(
            select(SentimentResult).where(
                SentimentResult.analysis_id == analysis.id,
                SentimentResult.subject_type == "audience",
                SentimentResult.comment_id.is_not(None),
            )
        ).all()
    }

    items: list[CommentOut] = []
    for c in comments:
        sr = sent_map.get(c.id)
        if sentiment and (sr is None or sr.sentiment != sentiment):
            continue
        items.append(
            CommentOut(
                id=c.id,
                video_id=c.video_id,
                youtube_comment_id=c.youtube_comment_id,
                author_name=c.author_name,
                text_original=c.text_original,
                detected_language=c.detected_language,
                like_count=c.like_count,
                reply_count=c.reply_count,
                is_reply=c.is_reply,
                published_at=c.published_at,
                sentiment=sr.sentiment if sr else None,
                emotion=sr.emotion if sr else None,
                aspect=sr.aspect if sr else None,
                confidence=sr.confidence if sr else None,
            )
        )
    return items
