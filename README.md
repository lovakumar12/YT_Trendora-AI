# YouTube Insight AI (`YT_Trendora-AI`)

Cloud-hosted, multilingual YouTube video intelligence and public sentiment analysis platform built on **Vercel (Next.js)**, **Render (FastAPI + Background Worker + PostgreSQL + pgvector)**, and **GroqCloud ONLY** for all hosted LLM & Whisper inference.

## Architecture & Documentation

- [Architecture Specification](docs/ARCHITECTURE.md)
- [Implementation Plan & Runbook](docs/IMPLEMENTATION_PLAN.md)

## Quick Local Start

1. Copy `.env.example` to `.env` and populate `GROQ_API_KEY`, `YOUTUBE_API_KEY`, and `JWT_SECRET`.
2. Start PostgreSQL (`pgvector`), FastAPI, and the Background Worker:
   ```bash
   docker compose up --build
   ```
3. Start the Next.js frontend:
   ```bash
   cd frontend
   cp .env.example .env.local
   npm install
   npm run dev
   ```

## Testing

### Automated Backend Suite (Mocked External APIs)
```bash
backend/.venv/Scripts/python.exe -m pytest -c backend/pytest.ini -v
```

### Live Integration Tests (Real Groq + YouTube Credentials)
Set `GROQ_API_KEY`, `YOUTUBE_API_KEY`, and `LIVE_INTEGRATION_TESTS=1`:
```bash
LIVE_INTEGRATION_TESTS=1 backend/.venv/Scripts/python.exe -m pytest -c backend/pytest.ini backend/tests/test_live_integration.py -v
```

### Frontend Tests & Production Build
```bash
cd frontend
npm test
npm run build
```

## Cloud Deployment (Vercel + Render)

1. **Render**: Connect this GitHub repository as a Blueprint using `render.yaml`. Set `GROQ_API_KEY`, `YOUTUBE_API_KEY`, and `FRONTEND_URL` in Render's environment dashboard.
2. **Vercel**: Import the repository with Root Directory set to `frontend`, and configure `NEXT_PUBLIC_API_BASE_URL` to your Render Web Service URL. Never place `GROQ_API_KEY`, `YOUTUBE_API_KEY`, or `DATABASE_URL` in Vercel.
