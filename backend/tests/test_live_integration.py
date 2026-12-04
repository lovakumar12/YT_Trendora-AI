"""Opt-in real integration test using configured GROQ_API_KEY and YOUTUBE_API_KEY."""

import os
import pytest

from app.core.config import get_settings
from app.services.groq_service import GroqService
from app.services.youtube_service import YouTubeService
from app.schemas.ai_outputs import SentimentResultSchema

pytestmark = pytest.mark.skipif(
    os.getenv("LIVE_INTEGRATION_TESTS") != "1",
    reason="Set LIVE_INTEGRATION_TESTS=1 with valid GROQ_API_KEY and YOUTUBE_API_KEY to run live tests.",
)


def test_live_groq_models_and_structured_output():
    settings = get_settings()
    assert settings.groq_api_key, "GROQ_API_KEY must be set for live test"
    svc = GroqService()
    models = svc.list_available_models()
    assert len(models) > 0
    assert svc.verify_model_available(settings.groq_fast_model)
    assert svc.verify_model_available(settings.groq_reasoning_model)

    res, _ = svc.complete_structured(
        schema_cls=SentimentResultSchema,
        system_prompt="Classify sentiment of this Telugu comment accurately.",
        user_prompt="ఈ ఫోన్ కెమెరా చాలా బాగుంది, కానీ ధర కొంచెం ఎక్కువ.",
        tier="fast",
    )
    assert res.sentiment in ("positive", "mixed", "neutral", "negative", "uncertain")


def test_live_youtube_search():
    settings = get_settings()
    assert settings.youtube_api_key, "YOUTUBE_API_KEY must be set for live test"
    yt = YouTubeService()
    ids = yt.search_video_ids(keywords=["Apple iPhone launch"], max_results=3)
    assert len(ids) >= 1
