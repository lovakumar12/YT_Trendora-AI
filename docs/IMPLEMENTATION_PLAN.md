# YouTube Insight AI — Implementation Plan & Runbook

## Phased Delivery Order

1. **Phase 1 — Foundation, Auth & Database**:
   - PostgreSQL + `pgvector` schema and Alembic initial migration (`0001_initial_schema.py`).
   - FastAPI core config, JWT auth, workspace auto-provisioning, health check (`/health`).
   - Next.js App Router scaffold, Tailwind CSS, TanStack Query, Zod forms, auth flow.
2. **Phase 2 — YouTube Discovery & Quota Tracking**:
   - `youtube_service.py`: keyword search, batched metadata, caching, deduplication, quota unit logging (`quota_usage`).
3. **Phase 3 — Comments & Transcript Engine**:
   - Comment thread pagination with disabled-comment handling.
   - `transcript_service.py`: priority order (authorized captions -> workspace-policy captions -> user-uploaded media -> Groq Whisper).
4. **Phase 4 — Groq Exclusive AI & Model Routing**:
   - `groq_service.py`: official Groq SDK, strict JSON schema / JSON mode + Pydantic validation, rate-limit header tracking, bounded retries, Batch API support, `groq_usage_logs`.
   - `model_registry.py` + admin configuration endpoint.
5. **Phase 5 — Multilingual Embeddings, Sentiment & Topics**:
   - `embedding_service.py`: local ONNX multilingual embeddings (384-d) for Telugu, Hindi, English, mixed-language text.
   - Bulk deduplicated comment batching, fast-model classification, reasoning-model escalation, topic extraction.
6. **Phase 6 — Aspect Analysis & Creator vs. Audience Intelligence**:
   - `analytics_service.py`: deterministic SQL/Python aggregation, sample size & denominator reporting, video comparison, language distribution.
7. **Phase 7 — SaaS Dashboard & Grounded RAG Chat**:
   - Complete multi-tab dashboard (`Overview`, `New Analysis`, `Video Explorer`, `Creator Analysis`, `Audience Analysis`, `Sentiment`, `Topic Intelligence`, `Aspect Analysis`, `AI Chat`, `Reports`, `Usage & Settings`).
8. **Phase 8 — Reports & Usage Monitoring**:
   - `report_service.py`: streaming PDF (ReportLab) and CSV exports + Usage & Quota monitoring UI.
9. **Phase 9 — Deployment Artifacts**:
   - `backend/Dockerfile`, `render.yaml` (Web Service + Background Worker + PostgreSQL), `frontend/vercel.json`, `docker-compose.yml`, `.env.example`.
10. **Phase 10 — Automated & Live Verification**:
    - Comprehensive mocked `pytest` suite (Groq 429/timeout/auth/JSON, multilingual Telugu/Hindi/English/mixed, YouTube pagination/missing captions/disabled comments, DB queue SKIP LOCKED recovery, PDF/CSV export, API integration).
    - Frontend unit/build verification (`npm run build`, schema & API client tests).
    - Live integration test script/suite gated behind `LIVE_INTEGRATION_TESTS=1` for real Groq + YouTube verification once secrets are supplied.

## Deployment Commands

### Render (Managed via `render.yaml`)
- **Build**: `pip install -r backend/requirements.txt`
- **Pre-deploy / Migration**: `alembic -c backend/alembic.ini upgrade head`
- **Web Service Start**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT` (cwd `backend`)
- **Background Worker Start**: `python -m app.worker.main` (cwd `backend`)

### Vercel (Frontend Root: `frontend`)
- **Framework**: Next.js
- **Required Env Var**: `NEXT_PUBLIC_API_BASE_URL=https://<your-render-backend>.onrender.com`
