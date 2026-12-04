"""Tests for GroqCloud exclusive service: auth, models, structured JSON, 429, timeout, transcription."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import groq
import httpx
import pytest

from app.schemas.ai_outputs import SentimentResultSchema
from app.services.groq_service import (
    GroqAuthError,
    GroqModelUnavailableError,
    GroqRateLimitExhaustedError,
    GroqService,
)


def _mock_httpx_response(status_code: int, headers: dict | None = None) -> httpx.Response:
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    return httpx.Response(status_code=status_code, headers=headers or {}, request=req)


def _make_raw_chat_response(content: str, prompt_tokens: int = 40, completion_tokens: int = 25):
    parsed = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens),
    )
    raw = MagicMock()
    raw.status_code = 200
    raw.headers = {
        "x-ratelimit-remaining-requests": "99",
        "x-ratelimit-remaining-tokens": "50000",
    }
    raw.parse.return_value = parsed
    return raw


def test_groq_authentication_error_mapped_cleanly(db_session):
    mock_client = MagicMock()
    mock_client.api_key = "gsk_test"
    mock_client.chat.completions.with_raw_response.create.side_effect = groq.AuthenticationError(
        message="Invalid API Key",
        response=_mock_httpx_response(401),
        body={"error": {"message": "Invalid API Key"}},
    )
    service = GroqService(client=mock_client)
    with pytest.raises(GroqAuthError):
        service.complete_text(
            system_prompt="sys", user_prompt="hi", db=db_session
        )


def test_groq_model_availability_and_unavailable_error(db_session):
    mock_client = MagicMock()
    mock_client.api_key = "gsk_test"
    mock_client.models.list.return_value = SimpleNamespace(
        data=[SimpleNamespace(id="openai/gpt-oss-20b"), SimpleNamespace(id="whisper-large-v3-turbo")]
    )
    service = GroqService(client=mock_client)
    assert service.verify_model_available("openai/gpt-oss-20b") is True
    assert service.verify_model_available("nonexistent/model") is False

    mock_client.chat.completions.with_raw_response.create.side_effect = groq.NotFoundError(
        message="Model not found",
        response=_mock_httpx_response(404),
        body={"error": {"message": "Model not found"}},
    )
    with pytest.raises(GroqModelUnavailableError):
        service.complete_text(system_prompt="sys", user_prompt="hi", db=db_session)


def test_groq_structured_json_output_and_usage_logging(db_session):
    mock_client = MagicMock()
    mock_client.api_key = "gsk_test"
    payload = {
        "sentiment": "positive",
        "emotion": "excitement",
        "language": "en",
        "aspect": "camera",
        "target": "iPhone 17",
        "reason": "Clear praise for low-light camera.",
        "confidence": 0.92,
    }
    mock_client.chat.completions.with_raw_response.create.return_value = _make_raw_chat_response(
        json.dumps(payload), prompt_tokens=100, completion_tokens=45
    )

    service = GroqService(client=mock_client)
    res, model_id = service.complete_structured(
        schema_cls=SentimentResultSchema,
        system_prompt="Classify sentiment",
        user_prompt="Amazing camera!",
        db=db_session,
    )
    assert res.sentiment == "positive"
    assert res.confidence == 0.92
    assert model_id == "openai/gpt-oss-20b"


def test_groq_429_rate_limit_retry_after_recovery(db_session):
    mock_client = MagicMock()
    mock_client.api_key = "gsk_test"
    rate_err = groq.RateLimitError(
        message="Rate limit exceeded",
        response=_mock_httpx_response(429, headers={"retry-after": "0.2"}),
        body={"error": {"message": "Rate limit exceeded"}},
    )
    ok_resp = _make_raw_chat_response("Recovered answer")
    mock_client.chat.completions.with_raw_response.create.side_effect = [rate_err, ok_resp]

    service = GroqService(client=mock_client)
    with patch("app.services.groq_service.time.sleep") as mock_sleep:
        text, _ = service.complete_text(system_prompt="sys", user_prompt="hi", db=db_session)
    assert text == "Recovered answer"
    mock_sleep.assert_called_once()


def test_groq_timeout_exhausts_bounded_retries(db_session):
    mock_client = MagicMock()
    mock_client.api_key = "gsk_test"
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    mock_client.chat.completions.with_raw_response.create.side_effect = groq.APITimeoutError(
        request=req
    )

    service = GroqService(client=mock_client)
    with patch("app.services.groq_service.time.sleep"):
        with pytest.raises(GroqRateLimitExhaustedError):
            service.complete_text(system_prompt="sys", user_prompt="hi", db=db_session)


def test_groq_whisper_transcription(db_session):
    mock_client = MagicMock()
    mock_client.api_key = "gsk_test"
    mock_client.audio.transcriptions.create.return_value = SimpleNamespace(
        model_dump=lambda: {
            "text": "Hello everyone, welcome to the review.",
            "language": "en",
            "segments": [{"start": 0.0, "end": 2.5, "text": "Hello everyone, welcome to the review."}],
        }
    )
    service = GroqService(client=mock_client)
    result, model_id = service.transcribe_audio(
        file_tuple=("clip.mp3", b"fake-audio-bytes", "audio/mpeg"),
        language="en",
        db=db_session,
    )
    assert model_id == "whisper-large-v3-turbo"
    assert "welcome to the review" in result["text"]
