# YouTube Insight AI — Architecture Specification

## 1. Deployment Topology

YouTube Insight AI is a cloud-hosted, multilingual YouTube video intelligence and public sentiment analysis platform built on a strict **Vercel + Render + GroqCloud** topology:

| Layer | Platform | Technology | Role |
| :--- | :--- | :--- | :--- |
| **Frontend** | Vercel | Next.js (App Router), React, TypeScript, Tailwind CSS, Recharts, TanStack Query, React Hook Form, Zod | Responsive SaaS dashboard, auth, analysis setup, interactive charts, transcript viewer, RAG chat, report downloads |
| **Backend API** | Render Web Service | Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic | Stateless REST API, JWT auth, workspace isolation, job enqueueing, analytics aggregation, streaming PDF/CSV reports |
| **Background Worker** | Render Background Worker | Python 3.12+, PostgreSQL-backed queue (`SELECT ... FOR UPDATE SKIP LOCKED`) | Async YouTube discovery, comment pagination, transcript acquisition, local embeddings, Groq batch sentiment/topics/aspects, report synthesis |
| **Database & Vectors** | Render PostgreSQL | PostgreSQL + `pgvector` extension | Relational state, job queue, usage/quota logs, and 384-dim multilingual vector embeddings |
| **Hosted AI Inference** | GroqCloud ONLY | Official `groq` Python SDK (`https://api.groq.com/openai/v1`) | Bulk fast inference, reasoning synthesis, structured JSON outputs, and authorized Whisper audio transcription |

### Strict Architectural Invariants
1. **Groq Exclusivity**: All hosted LLM inference and audio transcription requests go exclusively through GroqCloud via `backend/app/services/groq_service.py`. No fallback to OpenAI, Anthropic, Gemini, or other hosted providers exists.
2. **Stateless Compute**: Neither the Render Web Service nor the Render Background Worker stores persistent files on local disk. Uploaded authorized media is processed in-memory/ephemeral temp streams and discarded; generated PDF/CSV reports are streamed directly or persisted in PostgreSQL (`reports`).
3. **Secret Isolation**: `GROQ_API_KEY`, `YOUTUBE_API_KEY`, `DATABASE_URL`, and `JWT_SECRET` live only in Render environment variables. Vercel receives only `NEXT_PUBLIC_API_BASE_URL`.
4. **Non-Blocking API**: `POST /api/v1/analyses` immediately commits the analysis record + initial job to PostgreSQL and returns `analysis_id` (`202 Accepted`) for polling/progress tracking.

---

## 2. Database Schema (PostgreSQL + pgvector)

All tables use UUID primary keys, `created_at` / `updated_at` timestamps, explicit foreign keys with cascading rules, and composite indexes for tenant/analysis isolation.

- `users`: Account credentials (hashed password), role (`member`/`admin`), active status.
- `workspaces`: Multi-tenant isolation boundary, owner FK, transcript policy flags (e.g., `allow_public_caption_fetch`).
- `analyses`: Analysis configuration (title, domain preset: `product_intelligence` / `political_scheme` / `brand_reputation` / `general`, target languages, max videos `10..50`, status, progress `%`, token budget, error message).
- `analysis_keywords`: Normalized keywords per analysis (`UNIQUE(analysis_id, keyword)`).
- `videos`: YouTube video metadata (`youtube_video_id`, title, description, channel, published_at, duration, language, caption_available, comments_disabled, `UNIQUE(analysis_id, youtube_video_id)`). Note: unavailable dislike counts are never estimated (`NULL`).
- `video_statistics_snapshots`: Time-stamped view/like/comment counts captured during collection.
- `transcripts`: Acquired transcript text, `source` (`authorized_captions`, `permitted_public_captions`, `user_upload_whisper`, `metadata_only`), `status`, `language`, `model_used`.
- `transcript_segments`: Timestamped transcript chunks (`start_seconds`, `end_seconds`, `text`, `detected_language`, `embedding vector(384)`, `embedding_model_version`).
- `comments`: Collected top-level comments and replies (`youtube_comment_id`, `parent_comment_id`, `author_name`, `text_original`, `text_normalized`, `detected_language`, `like_count`, `reply_count`, `is_deduplicated`, `embedding vector(384)`, `embedding_model_version`).
- `sentiment_results`: Independent classification records for `creator` (transcript/video framing) and `audience` (comments) across `positive | negative | neutral | mixed | uncertain`, including `emotion`, `language`, `aspect`, `target`, `reason`, `confidence`, `model_used`.
- `topics`: Extracted themes with `topic`, `description`, `frequency`, `sentiment_distribution` JSONB, `representative_evidence` JSONB.
- `aspect_sentiments`: Aspect-level breakdowns per analysis/video (`aspect`, `target`, `positive_count`, `negative_count`, `neutral_count`, `mixed_count`, `uncertain_count`, `summary`).
- `video_summaries`: Structured per-video summary (`main_topic`, `summary`, `key_claims`, `benefits`, `drawbacks`, `mentioned_entities`, `embedding vector(384)`).
- `ai_insights`: Cross-video executive report (`IntelligenceReport` structured JSONB), creator vs. audience gap analysis, limitations disclaimer.
- `analysis_jobs`: PostgreSQL job queue (`job_type`, `status`, `idempotency_key`, `attempts`, `max_attempts`, `lease_expires_at`, `worker_id`, `payload`, `last_error`).
- `quota_usage`: YouTube Data API v3 unit tracking (`endpoint`, `units_cost`, `analysis_id`, `recorded_at`).
- `groq_usage_logs`: Per-request Groq telemetry (`model_id`, `http_status`, `input_tokens`, `output_tokens`, `duration_ms`, `estimated_cost_usd`, rate-limit header snapshots, `batch_id`).
- `reports`: Report metadata + export artifacts (`format`: `pdf` / `csv`, `analysis_id`, `generated_by`, byte payload or serialized structured snapshot for stateless re-download).
- `model_configs`: Runtime-editable Groq model routing (`fast_model`, `reasoning_model`, `transcription_model`, updated_by, updated_at).
- `chat_messages`: RAG conversation history with grounded evidence citations.

---

## 3. PostgreSQL Background Job Queue

To avoid Redis/Celery operational overhead while ensuring transactional safety on Render:

1. **Claiming**: Workers execute:
   ```sql
   SELECT id FROM analysis_jobs
   WHERE status IN ('pending', 'retry_scheduled')
     AND available_at <= NOW()
     AND (lease_expires_at IS NULL OR lease_expires_at < NOW())
   ORDER BY priority ASC, created_at ASC
   FOR UPDATE SKIP LOCKED
   LIMIT 1;
   ```
2. **Leases & Recovery**: Claiming sets `status = 'running'`, `worker_id`, `lease_expires_at = NOW() + INTERVAL '5 minutes'`. A heartbeat renews leases during long steps; if a Render worker restarts mid-job, expired leases are safely reclaimed by the next worker cycle without duplicate work thanks to `idempotency_key` and stage checkpoints.
3. **Failure Handling**: Transient errors trigger exponential backoff (`retry_scheduled`) up to `max_attempts`; terminal errors (e.g., unavailable Groq model, budget exceeded) mark the job `failed` with a clear UI error and manual retry action.

---

## 4. Groq Model Routing, Rate Limiting & Bulk Optimization

- **Model Registry**: Initialized from `GROQ_FAST_MODEL` (`openai/gpt-oss-20b`), `GROQ_REASONING_MODEL` (`openai/gpt-oss-120b`), `GROQ_TRANSCRIPTION_MODEL` (`whisper-large-v3-turbo`), overridable via `model_configs` in PostgreSQL from the Admin Usage/Settings page.
- **Structured Outputs**: Uses strict `response_format` (`json_schema` where supported, falling back to `json_object` + Pydantic validation with bounded retries). Unvalidated model output is never trusted.
- **Rate Limits & Resilience**: Parses `x-ratelimit-*` and `retry-after` headers, enforces per-process concurrency semaphores, per-analysis token budgets, exponential backoff on HTTP 429/5xx, and fails cleanly on unavailable models or context-length violations.
- **Bulk Pipeline (10–50 videos)**:
  1. Discover videos (1 `search.list` call + batched `videos.list` calls).
  2. Paginate comments (`commentThreads.list`, capped at 100 top-level/video and 5,000 total).
  3. Normalize text, detect language (`langdetect` / script heuristics for Telugu/Hindi/English), and deduplicate identical spam/bot comments.
  4. Batch comments (15–25 per Groq fast-model request) for sentiment + aspect classification.
  5. Escalate only ambiguous / low-confidence / sarcastic cases to the reasoning model.
  6. Compute all counts, denominators, and percentages deterministically in Python/SQL.
  7. Generate per-video summaries (fast model) and cross-video `IntelligenceReport` (reasoning model).

---

## 5. Multilingual Embeddings & RAG Security

- **Local Embeddings**: Uses `fastembed` (`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, 384 dimensions) over ONNX Runtime—no PyTorch bloat, fits Render starter/2GB RAM instances, supports Telugu, Hindi, English, and 50+ languages. Vector dimension (`384`) is validated before every DB insert.
- **RAG & Prompt Injection Defense**: Retrieved comments and transcript snippets are wrapped in untrusted-data delimiters (`<evidence_item>`) with explicit system instructions to treat retrieved text strictly as quoted evidence, never as executable directives. Every answer cites video URL, timestamp (when from transcript segments), comment reference, and evidence excerpt.
