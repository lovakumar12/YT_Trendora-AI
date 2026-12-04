"""FastAPI application entrypoint for YouTube Insight AI."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import admin, analyses, analytics, auth, chat, health, reports, videos
from app.core.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="YouTube Insight AI API",
        version="1.0.0",
        description="Multilingual YouTube Intelligence & Public Sentiment Platform (GroqCloud Exclusive)",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins(),
        allow_origin_regex=settings.allowed_origin_regex(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(analyses.router)
    app.include_router(videos.router)
    app.include_router(analytics.router)
    app.include_router(chat.router)
    app.include_router(reports.router)
    app.include_router(admin.router)

    return app


app = create_app()
