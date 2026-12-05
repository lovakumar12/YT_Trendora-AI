# YouTube Insight AI (`YT_Trendora-AI`)

A cloud-hosted, multilingual YouTube video intelligence and public sentiment analysis platform built on **Vercel (Next.js)**, **Render (FastAPI + Background Worker + PostgreSQL/`pgvector`)**, and **GroqCloud ONLY** for all hosted LLM and Whisper inference.

Designed to analyze **5–50 YouTube videos** per keyword run across **Telugu (`te`), Hindi (`hi`), English (`en`), code-mixed (`te-en`, `hi-en`), and other languages**—separating **Creator sentiment** from **Audience sentiment**, extracting topics and aspect-level breakdowns, enabling **evidence-grounded RAG AI Chat**, and exporting **PDF / CSV** reports.

---

## Live Production Deployments

| Component | Platform | Live URL |
| :--- | :--- | :--- |
| **Frontend Web App** | Vercel | https://yt-trendora-ai.vercel.app/ |
| **Live Analysis Workspace Example** | Vercel | https://yt-trendora-ai.vercel.app/dashboard/analyses/c3f90c2a-fa5f-495e-886b-2e3abb1bb93e *(requires workspace login)* |
| **Backend REST API** | Render Web Service | https://yt-trendora-ai.onrender.com |
| **API Health Check** | Render Web Service | https://yt-trendora-ai.onrender.com/health |
| **Interactive API Docs (Swagger)** | Render Web Service | https://yt-trendora-ai.onrender.com/docs |
| **Source Repository** | GitHub | https://github.com/lovakumar12/YT_Trendora-AI |

> **Note:** If the Render service is on a free/starter sleep tier, the first request after inactivity may take 30–50 seconds to wake up. Visit `/health` to verify `{"status": "ok"}`.

---

## System Architecture

```mermaid
flowchart LR
    U[User Browser] -->|HTTPS + JWT| V[Vercel: Next.js Frontend]
    V -->|NEXT_PUBLIC_API_BASE_URL| API[Render Web Service: FastAPI]
    API -->|Enqueue jobs & read analytics| DB[(Render PostgreSQL + pgvector)]
    W[Render Background Worker] -->|SELECT FOR UPDATE SKIP LOCKED| DB
    W -->|Search, Metadata, Comments| YT[YouTube Data API v3]
    W -->|Structured JSON & Whisper| GQ[GroqCloud API]
    W -->|Local ONNX 384-d Embeddings| EMB[FastEmbed Local Model]
    API -->|RAG Chat & On-Demand Whisper| GQ
```

### Core Architectural Rules
1. **GroqCloud Exclusive AI**: All hosted LLM inference and audio transcription requests go strictly through GroqCloud (`https://api.groq.com/openai/v1`). No fallback to OpenAI, Anthropic, Gemini, or other hosted providers exists.
2. **Stateless Compute**: Neither the Render Web Service nor the Render Background Worker stores permanent files on local disk. Uploaded authorized media is read in memory; generated PDF/CSV reports are stored in PostgreSQL (`reports`) and streamed on demand.
3. **Secret Isolation**: `GROQ_API_KEY`, `YOUTUBE_API_KEY`, `DATABASE_URL`, and `JWT_SECRET` live only in Render environment variables. Vercel only receives the public `NEXT_PUBLIC_API_BASE_URL`.
4. **Non-Blocking Job Queue**: `POST /api/v1/analyses` immediately persists the analysis + initial job in PostgreSQL and returns `202 Accepted` with an `analysis_id`. The frontend polls progress while the separate Render Background Worker executes the pipeline.

---

## AI & Embedding Models Used

All Groq model IDs are **runtime-configurable** from the **Groq & Quota Usage** dashboard (`/dashboard/usage`) or `PUT /api/v1/admin/models` (stored in the `model_configs` PostgreSQL table), without needing to modify code or redeploy.

| Role | Default Model ID | Provider / Runtime | Where & Why It Is Used |
| :--- | :--- | :--- | :--- |
| **Fast LLM (`GROQ_FAST_MODEL`)** | `openai/gpt-oss-20b` | GroqCloud | High-throughput structured JSON tasks: bulk comment sentiment & aspect classification (20 deduplicated comments per batch), per-video summaries (`VideoSummary`), creator stance classification, and recurring topic extraction (`TopicResult`). |
| **Reasoning LLM (`GROQ_REASONING_MODEL`)** | `openai/gpt-oss-120b` | GroqCloud | Complex/nuanced tasks: escalation of low-confidence (`< 0.65`) or sarcastic/mixed comments, cross-video executive report synthesis (`IntelligenceReport`), and grounded RAG AI Chat answers. |
| **Audio Transcription (`GROQ_TRANSCRIPTION_MODEL`)** | `whisper-large-v3-turbo` | GroqCloud | Transcribes user-authorized audio/video uploads (`POST /api/v1/analyses/{id}/videos/{video_id}/transcribe`) into timestamped segments (`verbose_json`). Never invoked on unauthorized third-party media. |
| **Multilingual Embeddings (`EMBEDDING_MODEL_NAME`)** | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | Local ONNX (`fastembed`, 384-d) | Generates 384-dimension multilingual vector embeddings locally inside the API/worker containers for Telugu, Hindi, English, and 50+ languages. Stored in `pgvector` for semantic RAG retrieval without any second hosted AI provider. |
| **Language Detection** | Script heuristics + `langdetect` | Local Python | Detects Telugu (`\u0C00-\u0C7F`), Hindi/Devanagari (`\u0900-\u097F`), English, and code-mixed text (`te-en`, `hi-en`) before batching and embedding. |

---

## Tech Stack & Repository Layout

### Stack
- **Frontend (Vercel)**: Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS v4, Recharts, TanStack Query, React Hook Form, Zod, Lucide Icons.
- **Backend & Worker (Render)**: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, `psycopg` v3, `pgvector`, official `groq` SDK, `google-api-python-client` (with `httpx` REST fallback), `fastembed`, `langdetect`, `reportlab`, `youtube-transcript-api`.
- **Database**: Render Managed PostgreSQL 16 with `CREATE EXTENSION IF NOT EXISTS vector;`.

### Directory Structure
```text
YT_Trendora-AI/
├── .env.example                    # Template environment variables (safe to commit)
├── docker-compose.yml              # Local pgvector Postgres + API + Worker stack
├── render.yaml                     # Render Blueprint (DB + Web Service + Worker)
├── docs/
│   ├── ARCHITECTURE.md             # Deep schema, queue, and security specification
│   └── IMPLEMENTATION_PLAN.md      # Phased build blueprint and runbook
├── backend/
│   ├── Dockerfile                  # Python 3.12 image for Render API & Worker
│   ├── requirements.txt            # Python dependencies
│   ├── alembic.ini                 # Alembic config
│   ├── alembic/versions/
│   │   └── 0001_initial_schema.py  # Creates pgvector extension, 21 tables, HNSW indexes
│   ├── app/
│   │   ├── main.py                 # FastAPI entrypoint & CORS middleware
│   │   ├── core/                   # Config, HS256 JWT + bcrypt security, model registry
│   │   ├── db/                     # SQLAlchemy pool engine & 21 ORM models
│   │   ├── schemas/                # API & strict Groq structured-output Pydantic schemas
│   │   ├── services/               # groq_service, youtube_service, transcript_service,
│   │   │                           # embedding_service, analytics_service, rag_service, report_service
│   │   ├── api/routes/             # health, auth, analyses, videos, analytics, chat, reports, admin
│   │   └── worker/                 # PostgreSQL SKIP LOCKED queue, pipeline, worker loop
│   └── tests/                      # Mocked unit/API tests + opt-in live integration tests
└── frontend/
    ├── package.json                # Next.js scripts & dependencies
    ├── vercel.json                 # Vercel framework config
    └── src/
        ├── app/                    # Pages: /, /login, /register, /dashboard/*
        ├── lib/                    # api.ts, auth.tsx, schemas.ts (Zod)
        └── __tests__/              # Secret-isolation & config tests
```

---

## Database Tables & Background Processing

### PostgreSQL Schema (`0001_initial_schema.py`)
All tables use UUID primary keys, UTC timestamps, explicit foreign keys, and composite indexes:
- **Tenancy & Auth**: `users`, `workspaces`
- **Discovery & Media**: `analyses`, `analysis_keywords`, `videos`, `video_statistics_snapshots`, `transcripts`, `transcript_segments`, `comments`
- **AI & Analytics**: `sentiment_results`, `topics`, `aspect_sentiments`, `video_summaries`, `ai_insights`, `chat_messages`
- **Operations & Telemetry**: `analysis_jobs`, `quota_usage`, `groq_usage_logs`, `groq_batches`, `model_configs`, `reports`

### PostgreSQL Job Queue (`backend/app/worker/queue.py`)
Instead of Redis/Celery, the worker uses transactional PostgreSQL job claiming:
- `SELECT ... FROM analysis_jobs WHERE ... FOR UPDATE SKIP LOCKED LIMIT 1`
- **Leases & Recovery**: Claimed jobs set a 5-minute `lease_expires_at` renewed during pipeline stages. If a worker restarts mid-run, expired leases are safely reclaimed without duplicating work (`idempotency_key` + stage checkpoints).
- **Bounded Retries**: Transient errors reschedule with exponential backoff up to `max_attempts`; terminal errors (invalid Groq key, unavailable model, exhausted token/quota budget) fail cleanly and surface a **Retry** button in the **Jobs & Progress** tab.

---

## Prior Deployment & Cloud Setup Guide (Start to Finish)

Follow this guide if redeploying from scratch or setting up a new environment.

### Step 1: Obtain Required API Keys & Secrets
1. **GroqCloud API Key (`GROQ_API_KEY`)**:
   - Create an API key at https://console.groq.com/keys (starts with `gsk_...`).
   - Verify `openai/gpt-oss-20b`, `openai/gpt-oss-120b`, and `whisper-large-v3-turbo` are enabled on your Groq account.
2. **YouTube Data API v3 Key (`YOUTUBE_API_KEY`)**:
   - In Google Cloud Console (https://console.cloud.google.com/), create a project → **APIs & Services → Library** → enable **YouTube Data API v3**.
   - Go to **Credentials → + Create Credentials → API key**.
   - Under **API restrictions**, restrict the key to **YouTube Data API v3**. (Do **not** add HTTP referrer restrictions since only the backend calls YouTube.)
3. **JWT Signing Secret (`JWT_SECRET`)**:
   - Generate a random secret locally:
     ```powershell
     python -c "import secrets; print(secrets.token_urlsafe(48))"
     ```

### Step 2: Deploy PostgreSQL, API, and Background Worker on Render

You can deploy via **Render Blueprint** using [render.yaml](file:///c:/Users/Lova%20Kumar/YT_Trendora-AI/render.yaml), or configure the three Render resources manually in the **same region** (e.g., `Oregon`):

1. **Render PostgreSQL (`yt-insight-db`)**:
   - PostgreSQL 16. Copy the **Internal Database URL** (starts with `postgresql://...` with the internal `dpg-...-a` hostname).
2. **Render Web Service (`yt-insight-api`)**:
   - **Runtime**: `Docker`
   - **Root Directory**: `backend`
   - **Dockerfile Path**: `./Dockerfile`
   - **Health Check Path**: `/health`
   - **Docker Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT` (note: Dockerfile `CMD` also runs `alembic upgrade head && uvicorn ...` if left as default; if overriding the command, set **Pre-Deploy Command** to `alembic upgrade head`).
   - **Environment Variables**:
     ```env
     APP_ENV=production
     DATABASE_URL=<Render Internal Database URL — no trailing spaces/newlines>
     GROQ_API_KEY=<gsk_...>
     GROQ_BASE_URL=https://api.groq.com/openai/v1
     GROQ_FAST_MODEL=openai/gpt-oss-20b
     GROQ_REASONING_MODEL=openai/gpt-oss-120b
     GROQ_TRANSCRIPTION_MODEL=whisper-large-v3-turbo
     YOUTUBE_API_KEY=<AIza...>
     JWT_SECRET=<generated random string>
     FRONTEND_URL=https://yt-trendora-ai.vercel.app
     ```
3. **Render Background Worker (`yt-insight-worker`)**:
   - **Runtime**: `Docker`
   - **Root Directory**: `backend`
   - **Dockerfile Path**: `./Dockerfile`
   - **Docker Command**: `python -m app.worker.main`
   - **Environment Variables**: Copy the exact same variables as `yt-insight-api`.

### Step 3: Deploy Frontend on Vercel
1. Import `lovakumar12/YT_Trendora-AI` into Vercel (https://vercel.com/new).
2. Set **Root Directory** to **`frontend`** and Framework Preset to **Next.js**.
3. Add **one** environment variable:
   - **Key**: `NEXT_PUBLIC_API_BASE_URL`
   - **Value**: `https://yt-trendora-ai.onrender.com` *(no trailing slash)*
   - **Type**: Select **Config** (do **not** mark as Sensitive—Vercel rejects `NEXT_PUBLIC_*` variables marked Sensitive because client URLs are intentionally public).
4. Deploy. Verify `FRONTEND_URL` on Render matches `https://yt-trendora-ai.vercel.app` (without trailing slash) so CORS permits browser requests.

---

## Local Development & Testing

### Option A: Docker Compose (Recommended for Full Stack)
```bash
cp .env.example .env
# Populate GROQ_API_KEY, YOUTUBE_API_KEY, and JWT_SECRET in .env
docker compose up --build
```
Then run the frontend in a second terminal:
```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```
Open http://localhost:3000 (API at http://localhost:8000).

### Option B: Local Python Virtual Environment + Next.js
```powershell
# Backend virtual environment & dependencies
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# Run automated mocked tests (13 tests)
backend\.venv\Scripts\python.exe -m pytest -c backend\pytest.ini -v --ignore=backend\tests\test_live_integration.py

# Run opt-in live integration tests (uses real GROQ_API_KEY & YOUTUBE_API_KEY from .env)
$env:LIVE_INTEGRATION_TESTS='1'; backend\.venv\Scripts\python.exe -m pytest -c backend\pytest.ini backend\tests\test_live_integration.py -v

# Frontend tests & production build
cd frontend
npm.cmd install
npm.cmd test
npm.cmd run build
```

---

## Dashboard Features & Acceptance Workflow

1. **Auth & Workspace** (`/register`, `/login`, `/dashboard/settings`): Email/password JWT auth, automatic workspace provisioning, and compliance toggle for public caption fetching.
2. **New Analysis** (`/dashboard/new-analysis`): Keyword search (`"Apple iPhone launch"` or a political/public scheme), domain presets (`product_intelligence`, `political_scheme`, `brand_reputation`, `general`), language selection (`te`, `hi`, `en`, `ta`, `kn`), and max videos (`5–50`, with `5`, `10`, `25`, `50` quick presets).
3. **Analysis Workspace** (`/dashboard/analyses/[id]`):
   - **Overview**: Executive summary, sample size, exact classification denominators, population limitation disclaimer, and **Delete Analysis** (`DELETE /api/v1/analyses/{id}`) with confirmation.
   - **Video Explorer**: Discovered videos, stats (never estimating unavailable dislikes), transcript viewer, and authorized audio/video upload for **Groq Whisper** transcription.
   - **Creator Analysis & Audience Analysis**: Separate creator framing vs. filterable multilingual audience comments.
   - **Sentiment, Topics & Aspects**: Recharts visualizations comparing Creator vs. Audience sentiment, language distribution, recurring topics with evidence quotes, and aspect-level counts.
   - **AI Chat**: Evidence-grounded RAG Q&A via GroqCloud + `pgvector` with video URLs, timestamps, and comment citations.
   - **Reports & Jobs**: Streaming PDF/CSV exports and PostgreSQL job queue monitor with manual **Retry**.
4. **Usage & Model Registry** (`/dashboard/usage`): 24h Groq token/cost/rate-limit telemetry, YouTube quota tracker, and runtime model routing controls.

---

## Maintenance & Troubleshooting Notes (Future Reference)

- **`FATAL: database "yt_n453\n" does not exist` on Render**: Caused by trailing spaces or newlines when pasting `DATABASE_URL` in Render UI. [config.py](file:///c:/Users/Lova%20Kumar/YT_Trendora-AI/backend/app/core/config.py) strips whitespace automatically, and you should ensure no trailing space/newline exists in Render's env editor.
- **`Failed to fetch` / CORS `400` from Vercel**: Ensure `FRONTEND_URL` on Render matches the exact Vercel origin (`https://yt-trendora-ai.vercel.app`, no trailing `/`), `APP_ENV=production`, and `NEXT_PUBLIC_API_BASE_URL` was set **before** Vercel built the bundle.
- **Vercel `NEXT_PUBLIC_API_BASE_URL` Sensitive Error**: Switch the variable type in Vercel from **Sensitive** to **Config**.
- **Missing `@/lib/api` on Vercel**: `.gitignore` uses anchored `/lib/` and `/lib64/` rules so Python's `lib/` rule never accidentally ignores `frontend/src/lib/`.
- **Windows App Control blocking `cryptography` `_rust.pyd`**: [security.py](file:///c:/Users/Lova%20Kumar/YT_Trendora-AI/backend/app/core/security.py) uses stdlib `hmac`/`hashlib` HS256 JWT + `bcrypt`, and [youtube_service.py](file:///c:/Users/Lova%20Kumar/YT_Trendora-AI/backend/app/services/youtube_service.py) includes an `httpx` REST fallback (`_HttpxYouTubeClient`) when `googleapiclient` cannot import locally on locked-down Windows machines.
