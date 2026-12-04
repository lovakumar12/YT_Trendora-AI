export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000"
)
  .trim()
  .replace(/\/+$/, "");

const TOKEN_STORAGE_KEY = "yt_insight_jwt";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
    });
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Network error";
    throw new ApiError(
      0,
      `${msg} while calling ${API_BASE_URL}. Check NEXT_PUBLIC_API_BASE_URL in Vercel (must be https://... and redeployed) and FRONTEND_URL CORS on Render.`
    );
  }

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      detail = errBody.detail || errBody.message || detail;
    } catch {
      // ignore non-json error bodies
    }
    throw new ApiError(res.status, detail);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: string;
  created_at: string;
}

export interface Workspace {
  id: string;
  name: string;
  slug: string;
  allow_public_caption_fetch: boolean;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
  workspace: Workspace;
}

export interface Analysis {
  id: string;
  workspace_id: string;
  title: string;
  domain_preset: string;
  target_languages: string[];
  max_videos: number;
  status: string;
  current_stage: string;
  progress_percent: number;
  token_budget: number;
  tokens_used: number;
  use_batch_api: boolean;
  error_message: string | null;
  keywords: string[];
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface AnalysisJob {
  id: string;
  job_type: string;
  status: string;
  attempts: number;
  max_attempts: number;
  worker_id: string | null;
  last_error: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export interface VideoItem {
  id: string;
  youtube_video_id: string;
  url: string;
  title: string;
  description: string | null;
  channel_title: string | null;
  published_at: string | null;
  duration_seconds: number | null;
  default_language: string | null;
  thumbnail_url: string | null;
  caption_available: boolean;
  comments_disabled: boolean;
  view_count: number | null;
  like_count: number | null;
  comment_count: number | null;
  transcript_status: string | null;
  transcript_source: string | null;
  main_topic: string | null;
  summary: string | null;
  creator_sentiment: string | null;
}

export interface TranscriptDetail {
  id: string;
  video_id: string;
  language: string;
  source: string;
  status: string;
  model_used: string | null;
  full_text: string;
  error_detail: string | null;
  segments: {
    id: string;
    segment_index: number;
    start_seconds: number;
    end_seconds: number;
    text: string;
    detected_language: string;
    translated_text: string | null;
  }[];
}

export interface CommentItem {
  id: string;
  video_id: string;
  youtube_comment_id: string;
  author_name: string | null;
  text_original: string;
  detected_language: string;
  like_count: number;
  reply_count: number;
  is_reply: boolean;
  published_at: string | null;
  sentiment: string | null;
  emotion: string | null;
  aspect: string | null;
  confidence: number | null;
}

export interface SentimentBreakdown {
  positive: number;
  negative: number;
  neutral: number;
  mixed: number;
  uncertain: number;
  total: number;
  positive_pct: number;
  negative_pct: number;
  neutral_pct: number;
  mixed_pct: number;
  uncertain_pct: number;
}

export interface AnalyticsDashboard {
  analysis_id: string;
  title: string;
  domain_preset: string;
  sample_size_videos: number;
  sample_size_comments: number;
  classification_denominator_audience: number;
  classification_denominator_creator: number;
  collection_timestamp: string | null;
  methodology_note: string;
  creator_sentiment: SentimentBreakdown;
  audience_sentiment: SentimentBreakdown;
  language_distribution: { language: string; count: number; percentage: number }[];
  topics: {
    id: string;
    topic: string;
    description: string;
    frequency: number;
    sentiment_distribution: Record<string, number>;
    representative_evidence: { quote: string; source_type: string }[];
  }[];
  aspects: {
    id: string;
    aspect: string;
    target: string;
    positive_count: number;
    negative_count: number;
    neutral_count: number;
    mixed_count: number;
    uncertain_count: number;
    total_mentions: number;
    summary: string;
  }[];
  video_comparisons: {
    video_id: string;
    youtube_video_id: string;
    title: string;
    channel_title: string | null;
    creator_sentiment: string | null;
    audience_breakdown: SentimentBreakdown;
  }[];
  ai_insight: {
    executive_summary: string;
    creator_sentiment: { overall_label: string; narrative: string; dominant_emotions: string[] };
    audience_sentiment: { overall_label: string; narrative: string; dominant_emotions: string[] };
    major_topics: { topic: string }[];
    positive_reactions: string[];
    negative_reactions: string[];
    public_concerns: string[];
    key_findings: string[];
    limitations: string[];
    model_used: string;
  } | null;
}

export interface ChatCitation {
  source_type: string;
  video_id: string | null;
  video_title: string | null;
  video_url: string | null;
  timestamp_seconds: number | null;
  comment_id: string | null;
  excerpt: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: ChatCitation[];
  model_used: string | null;
  created_at: string;
}

export interface ChatResponse {
  answer: string;
  model_used: string;
  citations: ChatCitation[];
  retrieved_count: number;
}

export interface ReportMeta {
  id: string;
  analysis_id: string;
  format: "pdf" | "csv";
  filename: string;
  content_type: string;
  size_bytes: number;
  created_at: string;
}

export interface ModelRegistry {
  fast_model: string;
  reasoning_model: string;
  transcription_model: string;
  available_models: string[];
}

export interface UsageSummary {
  groq_requests_24h: number;
  groq_tokens_24h: number;
  groq_estimated_cost_24h_usd: number;
  youtube_quota_units_24h: number;
  youtube_daily_quota_limit: number;
  recent_groq_logs: {
    id: string;
    task_type: string;
    model_id: string;
    http_status: number;
    input_tokens: number;
    output_tokens: number;
    duration_ms: number;
    estimated_cost_usd: number;
    rate_limit_remaining_requests: number | null;
    rate_limit_remaining_tokens: number | null;
    error_message: string | null;
    recorded_at: string;
  }[];
}
