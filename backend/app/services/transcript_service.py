"""Multilingual transcript acquisition following strict authorization & compliance rules."""

from __future__ import annotations

from typing import Any, BinaryIO
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import NoTranscriptFound, TranscriptsDisabled

from app.db.models import Transcript, TranscriptSegment, Video, Workspace
from app.services.groq_service import GroqService


class TranscriptService:
    """
    Transcript acquisition priority:
    1. Authorized available captions (e.g., creator-supplied / OAuth-authorized tracks).
    2. Other permitted transcript source (only if workspace policy enables public caption fetch).
    3. User-authorized media upload.
    4. Groq Whisper transcription (invoked ONLY on authorized user-provided media).
    Never fabricates transcripts.
    """

    def __init__(self, groq_service: GroqService | None = None):
        self.groq = groq_service or GroqService()

    def process_video_transcript(
        self,
        *,
        db: Session,
        video: Video,
        workspace: Workspace,
        target_languages: list[str],
        authorized_caption_segments: list[dict[str, Any]] | None = None,
    ) -> Transcript:
        existing = db.scalar(select(Transcript).where(Transcript.video_id == video.id))
        if existing is not None and existing.status == "completed":
            return existing

        # Priority 1: Explicitly authorized captions provided by owner/OAuth
        if authorized_caption_segments:
            return self._save_segments(
                db=db,
                video=video,
                segments=authorized_caption_segments,
                language=video.default_language or (target_languages[0] if target_languages else "en"),
                source="authorized_captions",
                status="completed",
                model_used=None,
            )

        # Priority 2: Workspace-policy permitted public captions
        if workspace.allow_public_caption_fetch and video.caption_available:
            fetched = self._try_fetch_permitted_public_captions(
                video.youtube_video_id, target_languages
            )
            if fetched is not None:
                segs, lang = fetched
                return self._save_segments(
                    db=db,
                    video=video,
                    segments=segs,
                    language=lang,
                    source="permitted_public_captions",
                    status="completed",
                    model_used=None,
                )

        # Otherwise record metadata_only / unavailable status cleanly without fabricating.
        transcript = existing or Transcript(
            video_id=video.id,
            analysis_id=video.analysis_id,
            full_text="",
            language=video.default_language or "unknown",
            source="metadata_only",
            status="unavailable",
            error_detail=(
                "Captions require owner OAuth or workspace public-caption policy, or upload authorized media for Groq Whisper."
            ),
        )
        if existing is None:
            db.add(transcript)
        else:
            transcript.status = "unavailable"
            transcript.source = "metadata_only"
        db.commit()
        db.refresh(transcript)
        return transcript

    def transcribe_authorized_media(
        self,
        *,
        db: Session,
        video: Video,
        file_tuple: tuple[str, BinaryIO | bytes, str],
        language: str | None = None,
    ) -> Transcript:
        """Priority 3 & 4: User-authorized media upload transcribed exclusively via Groq Whisper."""
        payload, model_used = self.groq.transcribe_audio(
            file_tuple=file_tuple,
            language=language,
            db=db,
            analysis_id=video.analysis_id,
            workspace_id=video.analysis.workspace_id if video.analysis else None,
        )
        raw_segments = payload.get("segments") or []
        segments: list[dict[str, Any]] = []
        if raw_segments:
            for idx, seg in enumerate(raw_segments):
                segments.append(
                    {
                        "index": idx,
                        "start": float(seg.get("start", 0.0)),
                        "end": float(seg.get("end", 0.0)),
                        "text": str(seg.get("text", "")).strip(),
                    }
                )
        elif payload.get("text"):
            segments.append({"index": 0, "start": 0.0, "end": 0.0, "text": payload["text"].strip()})

        detected_lang = payload.get("language") or language or "unknown"
        return self._save_segments(
            db=db,
            video=video,
            segments=segments,
            language=detected_lang,
            source="user_upload_whisper",
            status="completed",
            model_used=model_used,
        )

    def _try_fetch_permitted_public_captions(
        self, youtube_video_id: str, target_languages: list[str]
    ) -> tuple[list[dict[str, Any]], str] | None:
        langs = list(dict.fromkeys([*target_languages, "en", "hi", "te"]))
        try:
            api = YouTubeTranscriptApi()
            fetched = api.fetch(youtube_video_id, languages=langs)
            segments = [
                {
                    "index": idx,
                    "start": float(item.start),
                    "end": float(item.start) + float(item.duration),
                    "text": str(item.text).strip(),
                }
                for idx, item in enumerate(fetched)
                if str(item.text).strip()
            ]
            detected = getattr(fetched, "language_code", None) or (langs[0] if langs else "unknown")
            return segments, detected
        except (TranscriptsDisabled, NoTranscriptFound):
            return None
        except Exception:
            return None

    def _save_segments(
        self,
        *,
        db: Session,
        video: Video,
        segments: list[dict[str, Any]],
        language: str,
        source: str,
        status: str,
        model_used: str | None,
    ) -> Transcript:
        existing = db.scalar(select(Transcript).where(Transcript.video_id == video.id))
        if existing is not None:
            for seg in list(existing.segments):
                db.delete(seg)
            transcript = existing
        else:
            transcript = Transcript(video_id=video.id, analysis_id=video.analysis_id, source=source)
            db.add(transcript)

        full_text = " ".join(s.get("text", "").strip() for s in segments if s.get("text", "").strip())
        transcript.full_text = full_text
        transcript.language = language
        transcript.source = source
        transcript.status = status
        transcript.model_used = model_used
        transcript.error_detail = None
        db.flush()

        for idx, seg in enumerate(segments):
            txt = str(seg.get("text", "")).strip()
            if not txt:
                continue
            db.add(
                TranscriptSegment(
                    transcript_id=transcript.id,
                    analysis_id=video.analysis_id,
                    video_id=video.id,
                    segment_index=int(seg.get("index", idx)),
                    start_seconds=float(seg.get("start", 0.0)),
                    end_seconds=float(seg.get("end", 0.0)),
                    text=txt,
                    detected_language=language,
                )
            )
        db.commit()
        db.refresh(transcript)
        return transcript
