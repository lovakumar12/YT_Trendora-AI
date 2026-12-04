"""Official YouTube Data API v3 integration with quota tracking, caching, and deduplication."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import re
from typing import Any
import uuid

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Comment, QuotaUsage, Video, VideoStatisticsSnapshot

ISO_DURATION_RE = re.compile(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$")


def _is_youtube_http_error(exc: Exception) -> tuple[bool, int]:
    """Detect googleapiclient HttpError (or test stand-in) without top-level cryptography import."""
    resp = getattr(exc, "resp", None)
    if resp is not None and hasattr(resp, "status"):
        try:
            return True, int(resp.status)
        except (TypeError, ValueError):
            return True, 500
    return False, 500


class _YouTubeRestHttpError(Exception):
    """Lightweight HTTP error matching googleapiclient HttpError .resp.status contract."""

    def __init__(self, status: int, body: str):
        super().__init__(body)
        self.resp = type("Resp", (), {"status": status})()


class _YouTubeRestEndpoint:
    def __init__(self, resource: str, api_key: str):
        self._resource = resource
        self._api_key = api_key

    def list(self, **params: Any):
        query = {k: v for k, v in params.items() if v is not None}
        query["key"] = self._api_key

        class _Exec:
            def __init__(self, resource: str, q: dict[str, Any]):
                self._resource = resource
                self._q = q

            def execute(self) -> dict[str, Any]:
                url = f"https://www.googleapis.com/youtube/v3/{self._resource}"
                resp = httpx.get(url, params=self._q, timeout=20.0)
                if resp.status_code >= 400:
                    raise _YouTubeRestHttpError(resp.status_code, resp.text)
                return resp.json()

        return _Exec(self._resource, query)


class _HttpxYouTubeClient:
    """Official YouTube Data API v3 REST client used when googleapiclient DLLs are restricted."""

    def __init__(self, api_key: str):
        self._api_key = api_key

    def search(self) -> _YouTubeRestEndpoint:
        return _YouTubeRestEndpoint("search", self._api_key)

    def videos(self) -> _YouTubeRestEndpoint:
        return _YouTubeRestEndpoint("videos", self._api_key)

    def commentThreads(self) -> _YouTubeRestEndpoint:
        return _YouTubeRestEndpoint("commentThreads", self._api_key)


class YouTubeServiceError(Exception):
    """Base error for YouTube Data API operations."""


class YouTubeQuotaExceededError(YouTubeServiceError):
    """Raised when local or remote YouTube API quota is exhausted."""


def parse_iso8601_duration(duration: str | None) -> int | None:
    if not duration:
        return None
    m = ISO_DURATION_RE.match(duration)
    if not m:
        return None
    hours = int(m.group(1) or 0)
    minutes = int(m.group(2) or 0)
    seconds = int(m.group(3) or 0)
    return hours * 3600 + minutes * 60 + seconds


def parse_yt_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def normalize_comment_text(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    return cleaned


def compute_text_hash(text: str) -> str:
    return hashlib.sha256(text.lower().encode("utf-8")).hexdigest()


class YouTubeService:
    """Official YouTube Data API v3 client with strict quota & deduplication."""

    # In-memory short-lived response cache keyed by query parameters.
    _search_cache: dict[str, tuple[datetime, list[str]]] = {}

    def __init__(self, youtube_client: Any | None = None):
        self.settings = get_settings()
        self._client = youtube_client

    @property
    def client(self) -> Any:
        if self._client is not None:
            return self._client
        if not self.settings.youtube_api_key:
            raise YouTubeServiceError("YOUTUBE_API_KEY is not configured in environment variables.")
        try:
            from googleapiclient.discovery import build

            self._client = build(
                "youtube", "v3", developerKey=self.settings.youtube_api_key, cache_discovery=False
            )
        except ImportError:
            self._client = _HttpxYouTubeClient(self.settings.youtube_api_key)
        return self._client

    def _log_quota(
        self,
        db: Session | None,
        *,
        endpoint: str,
        units_cost: int,
        analysis_id: uuid.UUID | None,
        workspace_id: uuid.UUID | None,
        http_status: int = 200,
    ) -> None:
        if db is None:
            return
        db.add(
            QuotaUsage(
                analysis_id=analysis_id,
                workspace_id=workspace_id,
                provider="youtube_data_v3",
                endpoint=endpoint,
                units_cost=units_cost,
                http_status=http_status,
            )
        )
        db.commit()

    def _check_daily_quota(self, db: Session | None, needed_units: int = 1) -> None:
        if db is None:
            return
        since = datetime.now(timezone.utc) - timedelta(hours=24)
        used = db.scalar(
            select(func.coalesce(func.sum(QuotaUsage.units_cost), 0)).where(
                QuotaUsage.recorded_at >= since
            )
        )
        if int(used or 0) + needed_units > self.settings.youtube_daily_quota_limit:
            raise YouTubeQuotaExceededError(
                f"Daily YouTube quota budget reached ({used}/{self.settings.youtube_daily_quota_limit} units)."
            )

    def search_video_ids(
        self,
        *,
        keywords: list[str],
        max_results: int,
        relevance_language: str | None = None,
        db: Session | None = None,
        analysis_id: uuid.UUID | None = None,
        workspace_id: uuid.UUID | None = None,
    ) -> list[str]:
        """Use a single combined search request where possible to conserve YouTube quota."""
        capped = max(1, min(max_results, self.settings.youtube_max_videos_per_analysis))
        combined_query = " ".join(k.strip() for k in keywords if k.strip())
        cache_key = f"{combined_query}|{capped}|{relevance_language or ''}"

        cached = self._search_cache.get(cache_key)
        if cached and cached[0] > datetime.now(timezone.utc):
            return cached[1][:capped]

        self._check_daily_quota(db, 100)
        try:
            params: dict[str, Any] = {
                "part": "id",
                "q": combined_query,
                "type": "video",
                "maxResults": min(50, capped),
                "order": "relevance",
            }
            if relevance_language:
                params["relevanceLanguage"] = relevance_language

            resp = self.client.search().list(**params).execute()
            self._log_quota(
                db,
                endpoint="search.list",
                units_cost=100,
                analysis_id=analysis_id,
                workspace_id=workspace_id,
            )
        except Exception as exc:
            is_http, status = _is_youtube_http_error(exc)
            if not is_http:
                raise
            self._log_quota(
                db,
                endpoint="search.list",
                units_cost=100,
                analysis_id=analysis_id,
                workspace_id=workspace_id,
                http_status=status,
            )
            if status == 403 and "quotaExceeded" in str(exc):
                raise YouTubeQuotaExceededError("YouTube Data API daily quota exceeded.") from exc
            raise YouTubeServiceError(f"YouTube search failed: {exc}") from exc

        deduped: list[str] = []
        seen: set[str] = set()
        for item in resp.get("items", []):
            vid = item.get("id", {}).get("videoId")
            if vid and vid not in seen:
                seen.add(vid)
                deduped.append(vid)

        self._search_cache[cache_key] = (
            datetime.now(timezone.utc) + timedelta(minutes=15),
            deduped,
        )
        return deduped[:capped]

    def fetch_and_store_videos(
        self,
        *,
        db: Session,
        analysis_id: uuid.UUID,
        workspace_id: uuid.UUID,
        video_ids: list[str],
    ) -> list[Video]:
        """Batch-fetch video metadata via videos.list (up to 50 IDs per 1-unit call)."""
        if not video_ids:
            return []

        stored_videos: list[Video] = []
        for i in range(0, len(video_ids), 50):
            batch = video_ids[i : i + 50]
            self._check_daily_quota(db, 1)
            try:
                resp = (
                    self.client.videos()
                    .list(
                        part="snippet,contentDetails,statistics",
                        id=",".join(batch),
                        maxResults=50,
                    )
                    .execute()
                )
                self._log_quota(
                    db,
                    endpoint="videos.list",
                    units_cost=1,
                    analysis_id=analysis_id,
                    workspace_id=workspace_id,
                )
            except Exception as exc:
                is_http, status = _is_youtube_http_error(exc)
                if not is_http:
                    raise
                self._log_quota(
                    db,
                    endpoint="videos.list",
                    units_cost=1,
                    analysis_id=analysis_id,
                    workspace_id=workspace_id,
                    http_status=status,
                )
                raise YouTubeServiceError(f"YouTube videos.list failed: {exc}") from exc

            for item in resp.get("items", []):
                yt_id = item["id"]
                existing = db.scalar(
                    select(Video).where(
                        Video.analysis_id == analysis_id, Video.youtube_video_id == yt_id
                    )
                )
                snippet = item.get("snippet", {})
                content_details = item.get("contentDetails", {})
                stats = item.get("statistics", {})
                thumbs = snippet.get("thumbnails", {})
                thumb_url = (
                    thumbs.get("high", {}).get("url")
                    or thumbs.get("medium", {}).get("url")
                    or thumbs.get("default", {}).get("url")
                )

                if existing is None:
                    video = Video(
                        analysis_id=analysis_id,
                        youtube_video_id=yt_id,
                        url=f"https://www.youtube.com/watch?v={yt_id}",
                        title=snippet.get("title", "Untitled Video")[:500],
                        description=snippet.get("description"),
                        channel_id=snippet.get("channelId"),
                        channel_title=snippet.get("channelTitle"),
                        published_at=parse_yt_datetime(snippet.get("publishedAt")),
                        duration_iso=content_details.get("duration"),
                        duration_seconds=parse_iso8601_duration(content_details.get("duration")),
                        default_language=snippet.get("defaultLanguage"),
                        default_audio_language=snippet.get("defaultAudioLanguage"),
                        thumbnail_url=thumb_url,
                        caption_available=str(content_details.get("caption", "false")).lower() == "true",
                        comments_disabled="commentCount" not in stats,
                        tags=snippet.get("tags", [])[:30],
                        raw_metadata={
                            "categoryId": snippet.get("categoryId"),
                            "liveBroadcastContent": snippet.get("liveBroadcastContent"),
                        },
                    )
                    db.add(video)
                    db.flush()
                else:
                    video = existing

                def _safe_int(val: Any) -> int | None:
                    if val is None:
                        return None
                    try:
                        return int(val)
                    except (TypeError, ValueError):
                        return None

                snapshot = VideoStatisticsSnapshot(
                    video_id=video.id,
                    view_count=_safe_int(stats.get("viewCount")),
                    like_count=_safe_int(stats.get("likeCount")),
                    comment_count=_safe_int(stats.get("commentCount")),
                )
                db.add(snapshot)
                stored_videos.append(video)

        db.commit()
        return stored_videos

    def fetch_and_store_comments(
        self,
        *,
        db: Session,
        video: Video,
        analysis_id: uuid.UUID,
        workspace_id: uuid.UUID,
        remaining_total_budget: int,
    ) -> int:
        """Paginate top-level comment threads (max 100/video) and inline replies, deduplicating by ID and hash."""
        if remaining_total_budget <= 0:
            return 0

        max_for_video = min(self.settings.youtube_max_comments_per_video, remaining_total_budget)
        collected = 0
        page_token: str | None = None
        seen_hashes: set[str] = set()

        while collected < max_for_video:
            self._check_daily_quota(db, 1)
            page_size = min(100, max_for_video - collected)
            try:
                params: dict[str, Any] = {
                    "part": "snippet,replies",
                    "videoId": video.youtube_video_id,
                    "maxResults": page_size,
                    "textFormat": "plainText",
                    "order": "relevance",
                }
                if page_token:
                    params["pageToken"] = page_token
                resp = self.client.commentThreads().list(**params).execute()
                self._log_quota(
                    db,
                    endpoint="commentThreads.list",
                    units_cost=1,
                    analysis_id=analysis_id,
                    workspace_id=workspace_id,
                )
            except Exception as exc:
                is_http, status = _is_youtube_http_error(exc)
                if not is_http:
                    raise
                self._log_quota(
                    db,
                    endpoint="commentThreads.list",
                    units_cost=1,
                    analysis_id=analysis_id,
                    workspace_id=workspace_id,
                    http_status=status,
                )
                err_str = str(exc)
                if status == 403 and (
                    "commentsDisabled" in err_str or "disabled comments" in err_str.lower()
                ):
                    video.comments_disabled = True
                    db.commit()
                    return collected
                if status == 404:
                    return collected
                raise YouTubeServiceError(
                    f"Failed fetching comments for {video.youtube_video_id}: {exc}"
                ) from exc

            items = resp.get("items", [])
            if not items:
                break

            for thread in items:
                if collected >= max_for_video:
                    break
                top = thread.get("snippet", {}).get("topLevelComment", {})
                top_id = top.get("id")
                top_snip = top.get("snippet", {})
                if top_id:
                    added = self._upsert_comment(
                        db=db,
                        analysis_id=analysis_id,
                        video_id=video.id,
                        youtube_comment_id=top_id,
                        parent_comment_id=None,
                        is_reply=False,
                        snippet=top_snip,
                        reply_count=int(thread.get("snippet", {}).get("totalReplyCount", 0) or 0),
                        seen_hashes=seen_hashes,
                    )
                    if added:
                        collected += 1

                # Store inline replies (if within total remaining budget)
                for reply in thread.get("replies", {}).get("comments", [])[:3]:
                    if collected >= max_for_video:
                        break
                    r_id = reply.get("id")
                    r_snip = reply.get("snippet", {})
                    if r_id:
                        added = self._upsert_comment(
                            db=db,
                            analysis_id=analysis_id,
                            video_id=video.id,
                            youtube_comment_id=r_id,
                            parent_comment_id=top_id,
                            is_reply=True,
                            snippet=r_snip,
                            reply_count=0,
                            seen_hashes=seen_hashes,
                        )
                        if added:
                            collected += 1

            page_token = resp.get("nextPageToken")
            if not page_token:
                break

        db.commit()
        return collected

    def _upsert_comment(
        self,
        *,
        db: Session,
        analysis_id: uuid.UUID,
        video_id: uuid.UUID,
        youtube_comment_id: str,
        parent_comment_id: str | None,
        is_reply: bool,
        snippet: dict[str, Any],
        reply_count: int,
        seen_hashes: set[str],
    ) -> bool:
        existing = db.scalar(
            select(Comment.id).where(
                Comment.analysis_id == analysis_id,
                Comment.youtube_comment_id == youtube_comment_id,
            )
        )
        if existing is not None:
            return False

        raw_text = snippet.get("textOriginal") or snippet.get("textDisplay") or ""
        norm_text = normalize_comment_text(raw_text)
        if not norm_text:
            return False

        t_hash = compute_text_hash(norm_text)
        is_dup = t_hash in seen_hashes
        seen_hashes.add(t_hash)

        db.add(
            Comment(
                analysis_id=analysis_id,
                video_id=video_id,
                youtube_comment_id=youtube_comment_id,
                parent_comment_id=parent_comment_id,
                is_reply=is_reply,
                author_name=(snippet.get("authorDisplayName") or "")[:255] or None,
                text_original=raw_text,
                text_normalized=norm_text,
                text_hash=t_hash,
                is_duplicate_content=is_dup,
                detected_language="unknown",
                like_count=int(snippet.get("likeCount", 0) or 0),
                reply_count=reply_count,
                published_at=parse_yt_datetime(snippet.get("publishedAt")),
            )
        )
        return True
