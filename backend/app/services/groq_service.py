"""Exclusive GroqCloud AI inference, structured outputs, rate-limit tracking, and Batch API."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import random
import threading
import time
from typing import Any, BinaryIO, TypeVar
import uuid

import groq
from groq import Groq
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.model_registry import get_active_models
from app.db.models import Analysis, GroqBatch, GroqUsageLog

T = TypeVar("T", bound=BaseModel)

# Approximate USD per 1M tokens for internal budget estimation only.
MODEL_COST_PER_1M: dict[str, tuple[float, float]] = {
    "openai/gpt-oss-20b": (0.10, 0.50),
    "openai/gpt-oss-120b": (0.15, 0.75),
    "llama-3.1-8b-instant": (0.05, 0.08),
    "llama-3.3-70b-versatile": (0.59, 0.79),
    "whisper-large-v3-turbo": (0.0, 0.0),
}

# Models known to support strict json_schema mode on GroqCloud.
JSON_SCHEMA_CAPABLE_PREFIXES = (
    "openai/gpt-oss-",
    "meta-llama/llama-4-",
    "moonshotai/kimi-k2",
)


class GroqServiceError(Exception):
    """Base error for GroqCloud operations."""


class GroqAuthError(GroqServiceError):
    """Raised when Groq authentication fails (401/403)."""


class GroqModelUnavailableError(GroqServiceError):
    """Raised when configured Groq model is unavailable or disabled."""


class GroqContextLengthError(GroqServiceError):
    """Raised when input exceeds model context window."""


class GroqBudgetExceededError(GroqServiceError):
    """Raised when per-analysis token budget is exhausted."""


class GroqRateLimitExhaustedError(GroqServiceError):
    """Raised when bounded retries on 429/5xx/timeout are exhausted."""


@dataclass
class GroqCallResult:
    data: Any
    model_id: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    duration_ms: int


def _normalize_groq_sdk_base_url(configured_base_url: str) -> str:
    """Groq Python SDK appends /openai/v1 internally; strip trailing /openai/v1 if present."""
    cleaned = configured_base_url.strip().rstrip("/")
    if cleaned.endswith("/openai/v1"):
        return cleaned[: -len("/openai/v1")]
    return cleaned


def _estimate_cost(model_id: str, input_tokens: int, output_tokens: int) -> float:
    in_rate, out_rate = MODEL_COST_PER_1M.get(model_id, (0.20, 0.60))
    return round((input_tokens / 1_000_000) * in_rate + (output_tokens / 1_000_000) * out_rate, 6)


def _supports_json_schema(model_id: str) -> bool:
    return any(model_id.startswith(prefix) for prefix in JSON_SCHEMA_CAPABLE_PREFIXES)


def _parse_int_header(headers: Any, key: str) -> int | None:
    if not headers:
        return None
    val = headers.get(key)
    if val is None:
        return None
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


def _parse_retry_after(headers: Any) -> float | None:
    if not headers:
        return None
    raw = headers.get("retry-after")
    if not raw:
        return None
    try:
        return max(0.2, float(raw))
    except ValueError:
        return None


class GroqService:
    """GroqCloud exclusive inference service with bounded retries, budgets, and usage telemetry."""

    _semaphore_lock = threading.Lock()
    _semaphore: threading.BoundedSemaphore | None = None

    def __init__(self, client: Groq | None = None):
        self.settings = get_settings()
        if client is not None:
            self.client = client
        else:
            if not self.settings.groq_api_key:
                # Client is still constructible for mocked unit tests; live calls check key presence.
                self.client = Groq(
                    api_key="missing-key",
                    base_url=_normalize_groq_sdk_base_url(self.settings.groq_base_url),
                    timeout=self.settings.groq_request_timeout_seconds,
                    max_retries=0,
                )
            else:
                self.client = Groq(
                    api_key=self.settings.groq_api_key,
                    base_url=_normalize_groq_sdk_base_url(self.settings.groq_base_url),
                    timeout=self.settings.groq_request_timeout_seconds,
                    max_retries=0,
                )

    @classmethod
    def _get_semaphore(cls) -> threading.BoundedSemaphore:
        with cls._semaphore_lock:
            if cls._semaphore is None:
                cls._semaphore = threading.BoundedSemaphore(get_settings().groq_max_concurrency)
            return cls._semaphore

    def _ensure_api_key(self) -> None:
        if not self.settings.groq_api_key and getattr(self.client, "api_key", "") == "missing-key":
            raise GroqAuthError("GROQ_API_KEY is not configured in environment variables.")

    def list_available_models(self) -> list[str]:
        """Query GroqCloud /models endpoint for currently enabled models."""
        self._ensure_api_key()
        try:
            resp = self.client.models.list()
            return sorted([m.id for m in getattr(resp, "data", []) if getattr(m, "id", None)])
        except groq.AuthenticationError as exc:
            raise GroqAuthError(f"Groq authentication failed: {exc}") from exc
        except groq.APIError as exc:
            raise GroqServiceError(f"Failed to list Groq models: {exc}") from exc

    def verify_model_available(self, model_id: str) -> bool:
        """Verify that a specific model ID is enabled on the user's Groq account."""
        models = self.list_available_models()
        return model_id in models

    def _check_analysis_budget(self, db: Session | None, analysis_id: uuid.UUID | None) -> None:
        if db is None or analysis_id is None:
            return
        analysis = db.get(Analysis, analysis_id)
        if analysis and analysis.tokens_used >= analysis.token_budget:
            raise GroqBudgetExceededError(
                f"Analysis {analysis_id} exhausted token budget ({analysis.tokens_used}/{analysis.token_budget})."
            )

    def _record_usage(
        self,
        db: Session | None,
        *,
        analysis_id: uuid.UUID | None,
        workspace_id: uuid.UUID | None,
        task_type: str,
        model_id: str,
        http_status: int,
        input_tokens: int,
        output_tokens: int,
        duration_ms: int,
        headers: Any = None,
        batch_id: str | None = None,
        error_message: str | None = None,
    ) -> None:
        if db is None:
            return
        total_tokens = input_tokens + output_tokens
        cost = _estimate_cost(model_id, input_tokens, output_tokens)
        log = GroqUsageLog(
            analysis_id=analysis_id,
            workspace_id=workspace_id,
            task_type=task_type,
            model_id=model_id,
            http_status=http_status,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            duration_ms=duration_ms,
            estimated_cost_usd=cost,
            rate_limit_remaining_requests=_parse_int_header(
                headers, "x-ratelimit-remaining-requests"
            ),
            rate_limit_remaining_tokens=_parse_int_header(headers, "x-ratelimit-remaining-tokens"),
            rate_limit_reset_requests=(
                headers.get("x-ratelimit-reset-requests") if headers else None
            ),
            rate_limit_reset_tokens=(headers.get("x-ratelimit-reset-tokens") if headers else None),
            batch_id=batch_id,
            error_message=error_message[:1000] if error_message else None,
        )
        db.add(log)
        if analysis_id is not None and total_tokens > 0:
            analysis = db.get(Analysis, analysis_id)
            if analysis is not None:
                analysis.tokens_used = (analysis.tokens_used or 0) + total_tokens
        db.commit()

    def _execute_chat_with_retries(
        self,
        *,
        db: Session | None,
        analysis_id: uuid.UUID | None,
        workspace_id: uuid.UUID | None,
        task_type: str,
        model_id: str,
        messages: list[dict[str, str]],
        response_format: dict[str, Any] | None,
        temperature: float,
        max_tokens: int,
    ) -> tuple[str, int, int, int]:
        self._ensure_api_key()
        self._check_analysis_budget(db, analysis_id)

        max_retries = self.settings.groq_max_retries
        last_exc: Exception | None = None

        for attempt in range(max_retries + 1):
            start_ts = time.perf_counter()
            sem = self._get_semaphore()
            with sem:
                try:
                    kwargs: dict[str, Any] = {
                        "model": model_id,
                        "messages": messages,
                        "temperature": temperature,
                        "max_tokens": max_tokens,
                    }
                    if response_format is not None:
                        kwargs["response_format"] = response_format

                    raw_resp = self.client.chat.completions.with_raw_response.create(**kwargs)
                    duration_ms = int((time.perf_counter() - start_ts) * 1000)
                    headers = getattr(raw_resp, "headers", {})
                    parsed = raw_resp.parse()
                    usage = getattr(parsed, "usage", None)
                    in_tok = int(getattr(usage, "prompt_tokens", 0) or 0)
                    out_tok = int(getattr(usage, "completion_tokens", 0) or 0)
                    content = parsed.choices[0].message.content or ""

                    self._record_usage(
                        db,
                        analysis_id=analysis_id,
                        workspace_id=workspace_id,
                        task_type=task_type,
                        model_id=model_id,
                        http_status=getattr(raw_resp, "status_code", 200),
                        input_tokens=in_tok,
                        output_tokens=out_tok,
                        duration_ms=duration_ms,
                        headers=headers,
                    )
                    return content, in_tok, out_tok, duration_ms

                except groq.AuthenticationError as exc:
                    duration_ms = int((time.perf_counter() - start_ts) * 1000)
                    self._record_usage(
                        db,
                        analysis_id=analysis_id,
                        workspace_id=workspace_id,
                        task_type=task_type,
                        model_id=model_id,
                        http_status=getattr(exc, "status_code", 401),
                        input_tokens=0,
                        output_tokens=0,
                        duration_ms=duration_ms,
                        error_message=str(exc),
                    )
                    raise GroqAuthError(f"Groq authentication failed: {exc}") from exc

                except groq.NotFoundError as exc:
                    duration_ms = int((time.perf_counter() - start_ts) * 1000)
                    self._record_usage(
                        db,
                        analysis_id=analysis_id,
                        workspace_id=workspace_id,
                        task_type=task_type,
                        model_id=model_id,
                        http_status=404,
                        input_tokens=0,
                        output_tokens=0,
                        duration_ms=duration_ms,
                        error_message=str(exc),
                    )
                    raise GroqModelUnavailableError(
                        f"Configured Groq model '{model_id}' is unavailable: {exc}"
                    ) from exc

                except groq.BadRequestError as exc:
                    duration_ms = int((time.perf_counter() - start_ts) * 1000)
                    msg = str(exc).lower()
                    self._record_usage(
                        db,
                        analysis_id=analysis_id,
                        workspace_id=workspace_id,
                        task_type=task_type,
                        model_id=model_id,
                        http_status=400,
                        input_tokens=0,
                        output_tokens=0,
                        duration_ms=duration_ms,
                        error_message=str(exc),
                    )
                    if "model" in msg and ("decommissioned" in msg or "not found" in msg or "does not exist" in msg):
                        raise GroqModelUnavailableError(
                            f"Configured Groq model '{model_id}' is unavailable: {exc}"
                        ) from exc
                    if "context" in msg or "token" in msg and "length" in msg:
                        raise GroqContextLengthError(f"Groq context length exceeded: {exc}") from exc
                    raise GroqServiceError(f"Invalid Groq request: {exc}") from exc

                except (groq.RateLimitError, groq.InternalServerError, groq.APITimeoutError, groq.APIConnectionError) as exc:
                    duration_ms = int((time.perf_counter() - start_ts) * 1000)
                    status_code = getattr(exc, "status_code", 504 if isinstance(exc, groq.APITimeoutError) else 503)
                    resp_obj = getattr(exc, "response", None)
                    headers = getattr(resp_obj, "headers", None) if resp_obj else None
                    self._record_usage(
                        db,
                        analysis_id=analysis_id,
                        workspace_id=workspace_id,
                        task_type=task_type,
                        model_id=model_id,
                        http_status=status_code,
                        input_tokens=0,
                        output_tokens=0,
                        duration_ms=duration_ms,
                        headers=headers,
                        error_message=str(exc),
                    )
                    last_exc = exc
                    if attempt >= max_retries:
                        break
                    retry_after = _parse_retry_after(headers)
                    backoff = retry_after if retry_after is not None else min(30.0, (2 ** attempt) + random.uniform(0.1, 0.6))
                    time.sleep(backoff)

        raise GroqRateLimitExhaustedError(
            f"Groq request failed after {max_retries + 1} attempts on model '{model_id}': {last_exc}"
        ) from last_exc

    def complete_structured(
        self,
        *,
        schema_cls: type[T],
        system_prompt: str,
        user_prompt: str,
        tier: str = "fast",
        task_type: str = "structured_completion",
        db: Session | None = None,
        analysis_id: uuid.UUID | None = None,
        workspace_id: uuid.UUID | None = None,
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ) -> tuple[T, str]:
        """Run a Groq chat completion validated strictly against a Pydantic schema."""
        models = get_active_models(db)
        model_id = models.reasoning_model if tier == "reasoning" else models.fast_model

        schema_json = schema_cls.model_json_schema()
        use_strict_schema = _supports_json_schema(model_id)

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        # Bounded validation retries (at most 2 repair attempts).
        validation_attempts = 2
        for v_attempt in range(validation_attempts + 1):
            if use_strict_schema:
                response_format: dict[str, Any] = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": schema_cls.__name__,
                        "strict": False,
                        "schema": schema_json,
                    },
                }
            else:
                response_format = {"type": "json_object"}
                if v_attempt == 0:
                    messages[0] = {
                        "role": "system",
                        "content": (
                            f"{system_prompt}\n\nReturn ONLY valid JSON matching this JSON Schema:\n"
                            f"{json.dumps(schema_json)}"
                        ),
                    }

            try:
                content, _, _, _ = self._execute_chat_with_retries(
                    db=db,
                    analysis_id=analysis_id,
                    workspace_id=workspace_id,
                    task_type=task_type,
                    model_id=model_id,
                    messages=messages,
                    response_format=response_format,
                    temperature=temperature,
                    max_tokens=min(8192, max_tokens * (v_attempt + 1)),
                )
            except GroqServiceError as exc:
                err_lower = str(exc).lower()
                if v_attempt < validation_attempts and (
                    "json_schema" in err_lower
                    or "json_validate_failed" in err_lower
                    or "max completion tokens" in err_lower
                ):
                    use_strict_schema = False
                    continue
                raise

            try:
                validated = schema_cls.model_validate_json(content)
                return validated, model_id
            except ValidationError as exc:
                if v_attempt >= validation_attempts:
                    raise GroqServiceError(
                        f"Groq output failed Pydantic validation for {schema_cls.__name__}: {exc}"
                    ) from exc
                messages.append({"role": "assistant", "content": content})
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"The JSON failed validation with error: {exc}. "
                            "Return corrected JSON matching the schema only."
                        ),
                    }
                )

        raise GroqServiceError(f"Failed to obtain valid structured output for {schema_cls.__name__}")

    def complete_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        tier: str = "reasoning",
        task_type: str = "chat",
        db: Session | None = None,
        analysis_id: uuid.UUID | None = None,
        workspace_id: uuid.UUID | None = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
    ) -> tuple[str, str]:
        """Run a Groq text completion (used for grounded RAG chat responses)."""
        models = get_active_models(db)
        model_id = models.reasoning_model if tier == "reasoning" else models.fast_model
        content, _, _, _ = self._execute_chat_with_retries(
            db=db,
            analysis_id=analysis_id,
            workspace_id=workspace_id,
            task_type=task_type,
            model_id=model_id,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format=None,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return content, model_id

    def transcribe_audio(
        self,
        *,
        file_tuple: tuple[str, BinaryIO | bytes, str],
        language: str | None = None,
        db: Session | None = None,
        analysis_id: uuid.UUID | None = None,
        workspace_id: uuid.UUID | None = None,
    ) -> tuple[dict[str, Any], str]:
        """Transcribe authorized audio/video media using Groq Whisper."""
        self._ensure_api_key()
        models = get_active_models(db)
        model_id = models.transcription_model
        start_ts = time.perf_counter()

        try:
            kwargs: dict[str, Any] = {
                "file": file_tuple,
                "model": model_id,
                "response_format": "verbose_json",
            }
            if language:
                kwargs["language"] = language
            resp = self.client.audio.transcriptions.create(**kwargs)
            duration_ms = int((time.perf_counter() - start_ts) * 1000)
            payload = resp.model_dump() if hasattr(resp, "model_dump") else dict(resp)
            self._record_usage(
                db,
                analysis_id=analysis_id,
                workspace_id=workspace_id,
                task_type="whisper_transcription",
                model_id=model_id,
                http_status=200,
                input_tokens=0,
                output_tokens=0,
                duration_ms=duration_ms,
            )
            return payload, model_id
        except groq.AuthenticationError as exc:
            raise GroqAuthError(f"Groq authentication failed during transcription: {exc}") from exc
        except groq.NotFoundError as exc:
            raise GroqModelUnavailableError(
                f"Configured Whisper model '{model_id}' unavailable: {exc}"
            ) from exc
        except groq.APIError as exc:
            duration_ms = int((time.perf_counter() - start_ts) * 1000)
            self._record_usage(
                db,
                analysis_id=analysis_id,
                workspace_id=workspace_id,
                task_type="whisper_transcription",
                model_id=model_id,
                http_status=getattr(exc, "status_code", 500),
                input_tokens=0,
                output_tokens=0,
                duration_ms=duration_ms,
                error_message=str(exc),
            )
            raise GroqServiceError(f"Groq Whisper transcription failed: {exc}") from exc

    def submit_batch_requests(
        self,
        *,
        db: Session,
        analysis_id: uuid.UUID,
        jsonl_requests: list[dict[str, Any]],
        model_id: str | None = None,
    ) -> GroqBatch:
        """Submit non-urgent bulk classification requests via Groq Batch API."""
        self._ensure_api_key()
        active = get_active_models(db)
        target_model = model_id or active.fast_model

        jsonl_bytes = "\n".join(json.dumps(item) for item in jsonl_requests).encode("utf-8")
        uploaded = self.client.files.create(
            file=("batch_input.jsonl", jsonl_bytes, "application/jsonl"),
            purpose="batch",
        )
        batch = self.client.batches.create(
            input_file_id=uploaded.id,
            endpoint="/v1/chat/completions",
            completion_window="24h",
        )
        record = GroqBatch(
            analysis_id=analysis_id,
            groq_batch_id=batch.id,
            input_file_id=uploaded.id,
            model_id=target_model,
            status=getattr(batch, "status", "validating"),
            request_count=len(jsonl_requests),
            metadata_json={"created_at_utc": datetime.now(timezone.utc).isoformat()},
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record

    def refresh_batch_status(self, db: Session, batch_record: GroqBatch) -> GroqBatch:
        """Poll Groq Batch API status and update persisted record."""
        self._ensure_api_key()
        batch = self.client.batches.retrieve(batch_record.groq_batch_id)
        batch_record.status = getattr(batch, "status", batch_record.status)
        batch_record.output_file_id = getattr(batch, "output_file_id", None)
        db.commit()
        db.refresh(batch_record)
        return batch_record
