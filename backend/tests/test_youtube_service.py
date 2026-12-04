"""Tests for YouTube search, comment pagination, disabled comments, and missing captions."""

from unittest.mock import MagicMock

from app.db.models import Analysis, Comment, User, Workspace
from app.services.transcript_service import TranscriptService
from app.services.youtube_service import YouTubeService


class FakeYouTubeHttpError(Exception):
    def __init__(self, status: int, content: bytes):
        super().__init__(content.decode("utf-8", errors="ignore"))
        self.resp = MagicMock(status=status)
        self.content = content


def test_youtube_search_pagination_and_disabled_comments(db_session):
    YouTubeService._search_cache.clear()
    user = User(email="yt@example.com", full_name="YT Tester", hashed_password="x")
    db_session.add(user)
    db_session.flush()
    ws = Workspace(owner_id=user.id, name="WS", slug="ws-yt", allow_public_caption_fetch=False)
    db_session.add(ws)
    db_session.flush()
    analysis = Analysis(
        workspace_id=ws.id, created_by=user.id, title="Apple iPhone launch", max_videos=10
    )
    db_session.add(analysis)
    db_session.commit()

    mock_yt = MagicMock()
    mock_yt.search().list().execute.return_value = {
        "items": [{"id": {"videoId": "vidA"}}, {"id": {"videoId": "vidB"}}]
    }
    mock_yt.videos().list().execute.return_value = {
        "items": [
            {
                "id": "vidA",
                "snippet": {"title": "iPhone Launch A", "channelTitle": "TechA", "defaultLanguage": "en"},
                "contentDetails": {"duration": "PT10M5S", "caption": "true"},
                "statistics": {"viewCount": "1000", "likeCount": "80", "commentCount": "2"},
            },
            {
                "id": "vidB",
                "snippet": {"title": "iPhone Launch B", "channelTitle": "TechB"},
                "contentDetails": {"duration": "PT5M0S", "caption": "false"},
                "statistics": {"viewCount": "500", "likeCount": "20"},
            },
        ]
    }

    # Paginated commentThreads for vidA, disabled comments 403 for vidB
    page1 = {
        "items": [
            {
                "snippet": {
                    "topLevelComment": {
                        "id": "cmt1",
                        "snippet": {"textOriginal": "Awesome launch!", "likeCount": 5},
                    },
                    "totalReplyCount": 0,
                }
            }
        ],
        "nextPageToken": "tok2",
    }
    page2 = {
        "items": [
            {
                "snippet": {
                    "topLevelComment": {
                        "id": "cmt2",
                        "snippet": {"textOriginal": "Too expensive.", "likeCount": 2},
                    },
                    "totalReplyCount": 0,
                }
            }
        ]
    }

    def _comment_threads_list(**kwargs):
        call = MagicMock()
        if kwargs.get("videoId") == "vidB":
            call.execute.side_effect = FakeYouTubeHttpError(
                status=403, content=b'{"error":{"message":"commentsDisabled"}}'
            )
            return call
        if kwargs.get("pageToken") == "tok2":
            call.execute.return_value = page2
        else:
            call.execute.return_value = page1
        return call

    mock_yt.commentThreads().list.side_effect = _comment_threads_list

    yt_service = YouTubeService(youtube_client=mock_yt)
    ids = yt_service.search_video_ids(
        keywords=["Apple iPhone launch"], max_results=10, db=db_session, analysis_id=analysis.id
    )
    assert ids == ["vidA", "vidB"]

    videos = yt_service.fetch_and_store_videos(
        db=db_session, analysis_id=analysis.id, workspace_id=ws.id, video_ids=ids
    )
    assert len(videos) == 2

    count_a = yt_service.fetch_and_store_comments(
        db=db_session,
        video=videos[0],
        analysis_id=analysis.id,
        workspace_id=ws.id,
        remaining_total_budget=5000,
    )
    count_b = yt_service.fetch_and_store_comments(
        db=db_session,
        video=videos[1],
        analysis_id=analysis.id,
        workspace_id=ws.id,
        remaining_total_budget=5000,
    )
    assert count_a == 2
    assert count_b == 0
    assert videos[1].comments_disabled is True
    assert db_session.query(Comment).count() == 2

    # Missing/non-permitted captions should cleanly record metadata_only without fabrication
    t_service = TranscriptService()
    transcript = t_service.process_video_transcript(
        db=db_session, video=videos[0], workspace=ws, target_languages=["en"]
    )
    assert transcript.source == "metadata_only"
    assert transcript.status == "unavailable"
    assert transcript.full_text == ""
