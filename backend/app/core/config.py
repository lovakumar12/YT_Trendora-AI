"""Application configuration loaded from environment variables."""

from functools import lru_cache
import re
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for FastAPI web service and background worker."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: str = Field(default="development")
    app_name: str = Field(default="YouTube Insight AI")
    log_level: str = Field(default="INFO")

    # Database
    database_url: str = Field(
        default="postgresql+psycopg://postgres:postgres@localhost:5432/yt_insight_ai"
    )
    db_pool_size: int = Field(default=10)
    db_max_overflow: int = Field(default=20)
    db_pool_timeout: int = Field(default=30)

    # GroqCloud (Exclusive Hosted AI Provider)
    groq_api_key: str = Field(default="")
    groq_base_url: str = Field(default="https://api.groq.com/openai/v1")
    groq_fast_model: str = Field(default="openai/gpt-oss-20b")
    groq_reasoning_model: str = Field(default="openai/gpt-oss-120b")
    groq_transcription_model: str = Field(default="whisper-large-v3-turbo")
    groq_max_concurrency: int = Field(default=4)
    groq_request_timeout_seconds: float = Field(default=45.0)
    groq_max_retries: int = Field(default=4)
    groq_default_token_budget: int = Field(default=250_000)

    # Local Multilingual Embeddings (No second hosted LLM provider)
    embedding_backend: str = Field(default="auto")  # auto | fastembed | lightweight
    embedding_model_name: str = Field(
        default="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    )
    embedding_dimension: int = Field(default=384)
    embedding_model_version: str = Field(default="paraphrase-multilingual-MiniLM-L12-v2-onnx-v1")

    # YouTube Data API v3
    youtube_api_key: str = Field(default="")
    youtube_daily_quota_limit: int = Field(default=10_000)
    youtube_max_videos_per_analysis: int = Field(default=50)
    youtube_max_comments_per_video: int = Field(default=100)
    youtube_max_total_comments: int = Field(default=5000)

    # Security & CORS
    jwt_secret: str = Field(default="dev-insecure-secret-change-in-production")
    jwt_algorithm: str = Field(default="HS256")
    jwt_expire_minutes: int = Field(default=1440)
    frontend_url: str = Field(default="http://localhost:3000")
    cors_origins: str = Field(default="")

    # Worker settings
    worker_poll_interval_seconds: float = Field(default=2.0)
    worker_lease_seconds: int = Field(default=300)
    worker_job_max_attempts: int = Field(default=3)
    embedded_worker_enabled: bool = Field(default=False)

    @field_validator(
        "groq_api_key",
        "youtube_api_key",
        "jwt_secret",
        "frontend_url",
        "groq_base_url",
        mode="before",
    )
    @classmethod
    def strip_env_strings(cls, value: str) -> str:
        return value.strip() if isinstance(value, str) else value

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        """Strip whitespace/newlines and convert Render postgres:// URLs into psycopg3 URLs."""
        if not value:
            return value
        cleaned = value.strip()
        if cleaned.startswith("postgres://"):
            return "postgresql+psycopg://" + cleaned[len("postgres://") :]
        if cleaned.startswith("postgresql://") and "+psycopg" not in cleaned:
            return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
        return cleaned

    def allowed_origins(self) -> list[str]:
        origins = {self.frontend_url.strip().rstrip("/"), "http://localhost:3000"}
        if self.cors_origins:
            for item in self.cors_origins.split(","):
                cleaned = item.strip().rstrip("/")
                if cleaned:
                    origins.add(cleaned)
        return sorted(origins)

    def allowed_origin_regex(self) -> str | None:
        """Allow Vercel preview deployments matching the configured Vercel production app."""
        url = self.frontend_url.strip().rstrip("/")
        if url.startswith("https://") and url.endswith(".vercel.app"):
            subdomain = url[len("https://") : -len(".vercel.app")]
            if subdomain:
                return rf"^https://{re.escape(subdomain)}(-[a-zA-Z0-9-]+)?\.vercel\.app$"
        return None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
