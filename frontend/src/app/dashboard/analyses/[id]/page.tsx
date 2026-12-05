"use client";

import { use, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  API_BASE_URL,
  Analysis,
  AnalysisJob,
  AnalyticsDashboard,
  apiFetch,
  ChatMessage,
  ChatResponse,
  CommentItem,
  getStoredToken,
  ReportMeta,
  TranscriptDetail,
  VideoItem,
} from "@/lib/api";
import {
  Download,
  ExternalLink,
  FileText,
  MessageSquare,
  RefreshCw,
  Send,
  Trash2,
  Upload,
} from "lucide-react";

const TABS = [
  { id: "overview", label: "Overview" },
  { id: "videos", label: "Video Explorer" },
  { id: "creator", label: "Creator Analysis" },
  { id: "audience", label: "Audience Analysis" },
  { id: "sentiment", label: "Sentiment" },
  { id: "topics", label: "Topic Intelligence" },
  { id: "aspects", label: "Aspect Analysis" },
  { id: "chat", label: "AI Chat" },
  { id: "reports", label: "Reports" },
  { id: "jobs", label: "Jobs & Progress" },
] as const;

type TabId = (typeof TABS)[number]["id"];

export default function AnalysisWorkspacePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const router = useRouter();
  const queryClient = useQueryClient();
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [selectedVideoId, setSelectedVideoId] = useState<string | null>(null);
  const [commentLangFilter, setCommentLangFilter] = useState<string>("");
  const [commentSentimentFilter, setCommentSentimentFilter] = useState<string>("");
  const [question, setQuestion] = useState("");
  const [whisperAuthConfirmed, setWhisperAuthConfirmed] = useState(false);
  const [whisperFile, setWhisperFile] = useState<File | null>(null);
  const [whisperLanguage, setWhisperLanguage] = useState("");
  const [whisperMessage, setWhisperMessage] = useState<string | null>(null);

  const { data: analysis, isLoading: analysisLoading } = useQuery({
    queryKey: ["analysis", id],
    queryFn: () => apiFetch<Analysis>(`/api/v1/analyses/${id}`),
    refetchInterval: (q) => {
      const st = q.state.data?.status;
      return st === "queued" || st === "running" ? 4000 : false;
    },
  });

  const { data: analytics } = useQuery({
    queryKey: ["analytics", id],
    queryFn: () => apiFetch<AnalyticsDashboard>(`/api/v1/analyses/${id}/analytics`),
    refetchInterval:
      analysis?.status === "queued" || analysis?.status === "running" ? 6000 : false,
  });

  const { data: videos = [] } = useQuery({
    queryKey: ["videos", id],
    queryFn: () => apiFetch<VideoItem[]>(`/api/v1/analyses/${id}/videos`),
  });

  const { data: transcript } = useQuery({
    queryKey: ["transcript", id, selectedVideoId],
    queryFn: () =>
      apiFetch<TranscriptDetail>(
        `/api/v1/analyses/${id}/videos/${selectedVideoId}/transcript`
      ),
    enabled: Boolean(selectedVideoId),
    retry: false,
  });

  const { data: comments = [] } = useQuery({
    queryKey: ["comments", id, commentLangFilter, commentSentimentFilter],
    queryFn: () => {
      const qs = new URLSearchParams({ limit: "150" });
      if (commentLangFilter) qs.set("language", commentLangFilter);
      if (commentSentimentFilter) qs.set("sentiment", commentSentimentFilter);
      return apiFetch<CommentItem[]>(`/api/v1/analyses/${id}/comments?${qs.toString()}`);
    },
  });

  const { data: chatHistory = [] } = useQuery({
    queryKey: ["chat", id],
    queryFn: () => apiFetch<ChatMessage[]>(`/api/v1/analyses/${id}/chat`),
  });

  const { data: reports = [] } = useQuery({
    queryKey: ["reports", id],
    queryFn: () => apiFetch<ReportMeta[]>(`/api/v1/analyses/${id}/reports`),
  });

  const { data: jobs = [] } = useQuery({
    queryKey: ["jobs", id],
    queryFn: () => apiFetch<AnalysisJob[]>(`/api/v1/analyses/${id}/jobs`),
    refetchInterval:
      analysis?.status === "queued" || analysis?.status === "running" ? 4000 : false,
  });

  const chatMutation = useMutation({
    mutationFn: (q: string) =>
      apiFetch<ChatResponse>(`/api/v1/analyses/${id}/chat`, {
        method: "POST",
        body: JSON.stringify({ question: q }),
      }),
    onSuccess: () => {
      setQuestion("");
      queryClient.invalidateQueries({ queryKey: ["chat", id] });
    },
  });

  const reportMutation = useMutation({
    mutationFn: (format: "pdf" | "csv") =>
      apiFetch<ReportMeta>(`/api/v1/analyses/${id}/reports?format=${format}`, {
        method: "POST",
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["reports", id] });
    },
  });

  const retryJobMutation = useMutation({
    mutationFn: (jobId: string) =>
      apiFetch<AnalysisJob>(`/api/v1/analyses/${id}/jobs/${jobId}/retry`, {
        method: "POST",
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["jobs", id] });
      queryClient.invalidateQueries({ queryKey: ["analysis", id] });
    },
  });

  const deleteAnalysisMutation = useMutation({
    mutationFn: () =>
      apiFetch<void>(`/api/v1/analyses/${id}`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["analyses"] });
      router.push("/dashboard");
    },
  });

  const whisperMutation = useMutation({
    mutationFn: async () => {
      if (!selectedVideoId || !whisperFile) throw new Error("Select a video and file.");
      const form = new FormData();
      form.append("file", whisperFile);
      form.append("authorized_confirmation", String(whisperAuthConfirmed));
      if (whisperLanguage.trim()) form.append("language", whisperLanguage.trim());
      return apiFetch<TranscriptDetail>(
        `/api/v1/analyses/${id}/videos/${selectedVideoId}/transcribe`,
        {
          method: "POST",
          body: form,
        }
      );
    },
    onSuccess: () => {
      setWhisperMessage("Groq Whisper transcription completed.");
      setWhisperFile(null);
      queryClient.invalidateQueries({ queryKey: ["transcript", id, selectedVideoId] });
      queryClient.invalidateQueries({ queryKey: ["videos", id] });
    },
    onError: (err) => {
      setWhisperMessage(err instanceof Error ? err.message : "Transcription failed.");
    },
  });

  const handleDownloadReport = async (report: ReportMeta) => {
    const token = getStoredToken();
    const res = await fetch(
      `${API_BASE_URL}/api/v1/analyses/${id}/reports/${report.id}/download`,
      {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      }
    );
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = report.filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const creatorVsAudienceData = useMemo(() => {
    if (!analytics) return [];
    return [
      {
        category: "Positive",
        Creator: analytics.creator_sentiment.positive_pct,
        Audience: analytics.audience_sentiment.positive_pct,
      },
      {
        category: "Negative",
        Creator: analytics.creator_sentiment.negative_pct,
        Audience: analytics.audience_sentiment.negative_pct,
      },
      {
        category: "Neutral",
        Creator: analytics.creator_sentiment.neutral_pct,
        Audience: analytics.audience_sentiment.neutral_pct,
      },
      {
        category: "Mixed",
        Creator: analytics.creator_sentiment.mixed_pct,
        Audience: analytics.audience_sentiment.mixed_pct,
      },
      {
        category: "Uncertain",
        Creator: analytics.creator_sentiment.uncertain_pct,
        Audience: analytics.audience_sentiment.uncertain_pct,
      },
    ];
  }, [analytics]);

  if (analysisLoading || !analysis) {
    return (
      <div className="p-8 text-sm text-[var(--text-muted)]">Loading analysis workspace...</div>
    );
  }

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs text-[var(--text-muted)] uppercase tracking-wider">
            <span>{analysis.domain_preset.replace("_", " ")}</span>
            <span>&bull;</span>
            <span>{analysis.target_languages.join(", ").toUpperCase()}</span>
          </div>
          <h1 className="text-2xl font-bold mt-0.5">{analysis.title}</h1>
          <p className="text-xs text-[var(--text-muted)] mt-1">
            Status: <strong>{analysis.status}</strong> &middot; Stage: {analysis.current_stage} (
            {analysis.progress_percent}%) &middot; Tokens used:{" "}
            {analysis.tokens_used.toLocaleString()} / {analysis.token_budget.toLocaleString()}
          </p>
        </div>

        <div className="flex flex-col items-end gap-2 w-full sm:w-auto">
          <div className="w-full sm:w-56">
            <div className="h-2 rounded-full bg-[var(--surface-muted)] overflow-hidden">
              <div
                className="h-full bg-[var(--accent)] transition-all"
                style={{ width: `${analysis.progress_percent}%` }}
              />
            </div>
          </div>
          {confirmDelete ? (
            <div className="flex items-center gap-2">
              <span className="text-xs text-red-500">Delete this analysis?</span>
              <button
                type="button"
                disabled={deleteAnalysisMutation.isPending}
                onClick={() => deleteAnalysisMutation.mutate()}
                className="rounded-md bg-red-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-red-700 disabled:opacity-60"
              >
                {deleteAnalysisMutation.isPending ? "Deleting..." : "Confirm Delete"}
              </button>
              <button
                type="button"
                onClick={() => setConfirmDelete(false)}
                className="rounded-md border border-[var(--border)] px-2.5 py-1 text-xs hover:bg-[var(--surface-muted)]"
              >
                Cancel
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => setConfirmDelete(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-red-500/40 px-3 py-1.5 text-xs font-medium text-red-500 hover:bg-red-500/10"
            >
              <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
              Delete Analysis
            </button>
          )}
        </div>
      </header>

      {analysis.error_message && (
        <div
          role="alert"
          className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-500"
        >
          <strong>Analysis Error:</strong> {analysis.error_message}
        </div>
      )}

      <div role="tablist" aria-label="Analysis views" className="tablist-scroller">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            id={`tab-${tab.id}`}
            aria-selected={activeTab === tab.id}
            onClick={() => setActiveTab(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* OVERVIEW */}
      {activeTab === "overview" && analytics && (
        <div role="tabpanel" aria-labelledby="tab-overview" className="space-y-6">
          <div className="rounded-xl border border-[var(--border)] bg-[var(--surface-muted)] px-4 py-3 text-xs text-[var(--text-muted)]">
            {analytics.methodology_note}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4">
              <div className="text-xs text-[var(--text-muted)]">Videos Sampled</div>
              <div className="mt-1 text-2xl font-bold">{analytics.sample_size_videos}</div>
            </div>
            <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4">
              <div className="text-xs text-[var(--text-muted)]">Comments Collected</div>
              <div className="mt-1 text-2xl font-bold">{analytics.sample_size_comments}</div>
            </div>
            <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4">
              <div className="text-xs text-[var(--text-muted)]">Audience Positive</div>
              <div className="mt-1 text-2xl font-bold text-emerald-500">
                {analytics.audience_sentiment.positive_pct}%
              </div>
              <div className="text-xs text-[var(--text-muted)]">
                n = {analytics.classification_denominator_audience}
              </div>
            </div>
            <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4">
              <div className="text-xs text-[var(--text-muted)]">Creator Positive</div>
              <div className="mt-1 text-2xl font-bold text-[var(--accent)]">
                {analytics.creator_sentiment.positive_pct}%
              </div>
              <div className="text-xs text-[var(--text-muted)]">
                n = {analytics.classification_denominator_creator}
              </div>
            </div>
          </div>

          {analytics.ai_insight && (
            <section className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6 space-y-4">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-lg font-semibold">Executive Intelligence Summary</h2>
                <span className="text-xs text-[var(--text-muted)]">
                  Model: <code>{analytics.ai_insight.model_used}</code>
                </span>
              </div>
              <p className="text-sm leading-relaxed">{analytics.ai_insight.executive_summary}</p>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
                <div>
                  <h3 className="text-sm font-semibold text-emerald-500 mb-2">Key Findings</h3>
                  <ul className="list-disc pl-5 text-sm space-y-1">
                    {analytics.ai_insight.key_findings.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-amber-500 mb-2">
                    Public Concerns &amp; Limitations
                  </h3>
                  <ul className="list-disc pl-5 text-sm space-y-1">
                    {analytics.ai_insight.public_concerns.map((item, idx) => (
                      <li key={`c-${idx}`}>{item}</li>
                    ))}
                    {analytics.ai_insight.limitations.map((item, idx) => (
                      <li key={`l-${idx}`} className="text-[var(--text-muted)]">
                        {item}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </section>
          )}
        </div>
      )}

      {/* VIDEO EXPLORER + TRANSCRIPT VIEWER */}
      {activeTab === "videos" && (
        <div role="tabpanel" aria-labelledby="tab-videos" className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2">
            <div tabIndex={0} role="region" aria-labelledby="videos-caption" className="table-wrapper">
              <table>
                <caption id="videos-caption" className="visually-hidden">
                  Discovered YouTube videos and metadata
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Video</th>
                    <th scope="col">Channel</th>
                    <th scope="col">Stats</th>
                    <th scope="col">Transcript</th>
                    <th scope="col">Inspect</th>
                  </tr>
                </thead>
                <tbody>
                  {videos.map((v) => (
                    <tr key={v.id}>
                      <td>
                        <div className="font-semibold">{v.title}</div>
                        <a
                          href={v.url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-xs text-[var(--accent)] hover:underline mt-0.5"
                        >
                          Watch on YouTube <ExternalLink className="h-3 w-3" aria-hidden="true" />
                        </a>
                      </td>
                      <td>{v.channel_title || "—"}</td>
                      <td className="text-xs space-y-0.5 whitespace-nowrap">
                        <div>Views: {v.view_count?.toLocaleString() ?? "n/a"}</div>
                        <div>Likes: {v.like_count?.toLocaleString() ?? "n/a"}</div>
                        <div>
                          Comments:{" "}
                          {v.comments_disabled ? "Disabled" : v.comment_count?.toLocaleString() ?? "n/a"}
                        </div>
                      </td>
                      <td className="text-xs">
                        <div>{v.transcript_source || "pending"}</div>
                        <div className="text-[var(--text-muted)]">{v.transcript_status || "—"}</div>
                      </td>
                      <td>
                        <button
                          type="button"
                          onClick={() => setSelectedVideoId(v.id)}
                          className="rounded-md border border-[var(--border)] px-2.5 py-1 text-xs font-medium hover:bg-[var(--surface-muted)]"
                        >
                          Transcript / Audio
                        </button>
                      </td>
                    </tr>
                  ))}
                  {videos.length === 0 && (
                    <tr>
                      <td colSpan={5} className="text-center py-6 text-[var(--text-muted)]">
                        No videos collected yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <aside className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-4">
            <h2 className="text-base font-semibold">Transcript &amp; Groq Whisper</h2>
            {!selectedVideoId ? (
              <p className="text-xs text-[var(--text-muted)]">
                Select a video from the table to view its transcript segments or upload authorized
                media for Groq Whisper transcription.
              </p>
            ) : (
              <>
                <div className="text-xs space-y-1">
                  <div>
                    Source: <strong>{transcript?.source || "none"}</strong> ({transcript?.status || "—"})
                  </div>
                  <div>Language: {transcript?.language || "unknown"}</div>
                  {transcript?.model_used && <div>Model: {transcript.model_used}</div>}
                </div>

                {transcript?.segments && transcript.segments.length > 0 ? (
                  <div className="max-h-60 overflow-y-auto space-y-2 border border-[var(--border)] rounded-lg p-3 text-xs">
                    {transcript.segments.map((seg) => (
                      <div key={seg.id}>
                        <span className="font-mono text-[var(--accent)] mr-1.5">
                          [{Math.floor(seg.start_seconds)}s]
                        </span>
                        <span>{seg.text}</span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-[var(--text-muted)]">
                    {transcript?.error_detail || "No transcript segments available."}
                  </p>
                )}

                <div className="border-t border-[var(--border)] pt-4 space-y-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wider">
                    Upload Authorized Media (Groq Whisper)
                  </h3>
                  {whisperMessage && (
                    <div role="status" className="text-xs text-[var(--accent)]">
                      {whisperMessage}
                    </div>
                  )}
                  <input
                    type="file"
                    accept="audio/*,video/*"
                    onChange={(e) => setWhisperFile(e.target.files?.[0] || null)}
                    className="block w-full text-xs"
                  />
                  <input
                    type="text"
                    placeholder="Language hint (e.g. te, hi, en)"
                    value={whisperLanguage}
                    onChange={(e) => setWhisperLanguage(e.target.value)}
                    className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-2.5 py-1.5 text-xs"
                  />
                  <label className="flex items-start gap-2 text-xs">
                    <input
                      type="checkbox"
                      checked={whisperAuthConfirmed}
                      onChange={(e) => setWhisperAuthConfirmed(e.target.checked)}
                    />
                    <span>I confirm I am authorized to process and transcribe this media.</span>
                  </label>
                  <button
                    type="button"
                    disabled={!whisperFile || !whisperAuthConfirmed || whisperMutation.isPending}
                    onClick={() => whisperMutation.mutate()}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent)] px-3 py-2 text-xs font-semibold text-white disabled:opacity-50"
                  >
                    <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                    {whisperMutation.isPending ? "Transcribing..." : "Transcribe with Groq Whisper"}
                  </button>
                </div>
              </>
            )}
          </aside>
        </div>
      )}

      {/* CREATOR ANALYSIS */}
      {activeTab === "creator" && (
        <div role="tabpanel" aria-labelledby="tab-creator" className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {videos.map((v) => (
              <article
                key={v.id}
                className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-2"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-medium text-[var(--text-muted)]">
                    {v.channel_title || "Creator"}
                  </span>
                  <span className="rounded-full bg-[var(--surface-muted)] px-2.5 py-0.5 text-xs font-semibold capitalize">
                    {v.creator_sentiment || "pending"}
                  </span>
                </div>
                <h3 className="font-semibold text-sm">{v.title}</h3>
                {v.main_topic && (
                  <div className="text-xs text-[var(--accent)] font-medium">
                    Main Topic: {v.main_topic}
                  </div>
                )}
                <p className="text-xs text-[var(--text-muted)]">
                  {v.summary || "Summary pending background worker execution."}
                </p>
              </article>
            ))}
          </div>
        </div>
      )}

      {/* AUDIENCE ANALYSIS */}
      {activeTab === "audience" && (
        <div role="tabpanel" aria-labelledby="tab-audience" className="space-y-4">
          <div className="flex flex-wrap gap-3">
            <select
              aria-label="Filter comments by language"
              value={commentLangFilter}
              onChange={(e) => setCommentLangFilter(e.target.value)}
              className="rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm"
            >
              <option value="">All languages</option>
              <option value="te">Telugu (te)</option>
              <option value="hi">Hindi (hi)</option>
              <option value="en">English (en)</option>
              <option value="te-en">Telugu-English (te-en)</option>
              <option value="hi-en">Hindi-English (hi-en)</option>
            </select>
            <select
              aria-label="Filter comments by sentiment"
              value={commentSentimentFilter}
              onChange={(e) => setCommentSentimentFilter(e.target.value)}
              className="rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm"
            >
              <option value="">All sentiments</option>
              <option value="positive">Positive</option>
              <option value="negative">Negative</option>
              <option value="neutral">Neutral</option>
              <option value="mixed">Mixed</option>
              <option value="uncertain">Uncertain</option>
            </select>
          </div>

          <div tabIndex={0} role="region" aria-labelledby="comments-caption" className="table-wrapper">
            <table>
              <caption id="comments-caption" className="visually-hidden">
                Classified audience comments
              </caption>
              <thead>
                <tr>
                  <th scope="col">Comment</th>
                  <th scope="col">Lang</th>
                  <th scope="col">Sentiment</th>
                  <th scope="col">Emotion / Aspect</th>
                  <th scope="col">Likes</th>
                </tr>
              </thead>
              <tbody>
                {comments.map((c) => (
                  <tr key={c.id}>
                    <td className="max-w-lg">{c.text_original}</td>
                    <td><code>{c.detected_language}</code></td>
                    <td className="capitalize font-medium">{c.sentiment || "pending"}</td>
                    <td className="text-xs">
                      {c.emotion || "—"} / {c.aspect || "—"}
                    </td>
                    <td>{c.like_count}</td>
                  </tr>
                ))}
                {comments.length === 0 && (
                  <tr>
                    <td colSpan={5} className="text-center py-6 text-[var(--text-muted)]">
                      No matching comments found.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* SENTIMENT DASHBOARD */}
      {activeTab === "sentiment" && analytics && (
        <div role="tabpanel" aria-labelledby="tab-sentiment" className="space-y-6">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5">
              <h2 className="text-base font-semibold mb-4">
                Creator vs. Audience Sentiment (%)
              </h2>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={creatorVsAudienceData}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis dataKey="category" />
                    <YAxis unit="%" />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="Creator" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Audience" fill="#10b981" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5">
              <h2 className="text-base font-semibold mb-4">Language Distribution</h2>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={analytics.language_distribution}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis dataKey="language" />
                    <YAxis />
                    <Tooltip />
                    <Bar dataKey="count" fill="#8b5cf6" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TOPIC INTELLIGENCE */}
      {activeTab === "topics" && analytics && (
        <div role="tabpanel" aria-labelledby="tab-topics" className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {analytics.topics.map((t) => (
            <article
              key={t.id}
              className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-2"
            >
              <div className="flex items-center justify-between gap-2">
                <h3 className="font-semibold">{t.topic}</h3>
                <span className="rounded-full bg-[var(--surface-muted)] px-2.5 py-0.5 text-xs font-medium">
                  {t.frequency} mentions
                </span>
              </div>
              <p className="text-sm text-[var(--text-muted)]">{t.description}</p>
              {t.representative_evidence.length > 0 && (
                <div className="pt-2 space-y-1 text-xs border-t border-[var(--border)]">
                  {t.representative_evidence.slice(0, 2).map((ev, i) => (
                    <blockquote key={i} className="italic text-[var(--text-muted)]">
                      &ldquo;{ev.quote}&rdquo;
                    </blockquote>
                  ))}
                </div>
              )}
            </article>
          ))}
          {analytics.topics.length === 0 && (
            <p className="text-sm text-[var(--text-muted)]">Topics will appear once analysis completes.</p>
          )}
        </div>
      )}

      {/* ASPECT ANALYSIS */}
      {activeTab === "aspects" && analytics && (
        <div role="tabpanel" aria-labelledby="tab-aspects" className="space-y-6">
          {analytics.aspects.length > 0 && (
            <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5">
              <h2 className="text-base font-semibold mb-4">Aspect Sentiment Breakdown</h2>
              <div className="h-80">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={analytics.aspects.slice(0, 12)}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis dataKey="aspect" />
                    <YAxis />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="positive_count" name="Positive" stackId="a" fill="#10b981" />
                    <Bar dataKey="negative_count" name="Negative" stackId="a" fill="#ef4444" />
                    <Bar dataKey="mixed_count" name="Mixed" stackId="a" fill="#f59e0b" />
                    <Bar dataKey="neutral_count" name="Neutral" stackId="a" fill="#64748b" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          <div tabIndex={0} role="region" aria-labelledby="aspects-caption" className="table-wrapper">
            <table>
              <caption id="aspects-caption" className="visually-hidden">
                Aspect-based sentiment counts
              </caption>
              <thead>
                <tr>
                  <th scope="col">Aspect</th>
                  <th scope="col">Target</th>
                  <th scope="col">Pos</th>
                  <th scope="col">Neg</th>
                  <th scope="col">Neu</th>
                  <th scope="col">Mixed</th>
                  <th scope="col">Total</th>
                </tr>
              </thead>
              <tbody>
                {analytics.aspects.map((a) => (
                  <tr key={a.id}>
                    <td className="font-semibold capitalize">{a.aspect}</td>
                    <td>{a.target}</td>
                    <td className="text-emerald-500">{a.positive_count}</td>
                    <td className="text-red-500">{a.negative_count}</td>
                    <td>{a.neutral_count}</td>
                    <td className="text-amber-500">{a.mixed_count}</td>
                    <td className="font-semibold">{a.total_mentions}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* AI INTELLIGENCE CHAT */}
      {activeTab === "chat" && (
        <div role="tabpanel" aria-labelledby="tab-chat" className="space-y-4">
          <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-4">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <MessageSquare className="h-4 w-4 text-[var(--accent)]" aria-hidden="true" />
              <span>Evidence-Grounded AI Chat (GroqCloud + pgvector RAG)</span>
            </div>

            <div className="space-y-3 max-h-[420px] overflow-y-auto pr-1">
              {chatHistory.map((m) => (
                <div
                  key={m.id}
                  className={`rounded-xl p-4 text-sm ${
                    m.role === "user"
                      ? "bg-[var(--accent)]/15 ml-8"
                      : "bg-[var(--surface-muted)] mr-8"
                  }`}
                >
                  <div className="text-xs font-semibold uppercase mb-1 text-[var(--text-muted)]">
                    {m.role === "user" ? "You" : `Assistant (${m.model_used || "Groq"})`}
                  </div>
                  <div className="whitespace-pre-wrap">{m.content}</div>
                  {m.citations && m.citations.length > 0 && (
                    <div className="mt-3 pt-2 border-t border-[var(--border)] space-y-1 text-xs">
                      <div className="font-semibold">Evidence Citations:</div>
                      {m.citations.slice(0, 5).map((c, idx) => (
                        <div key={idx} className="text-[var(--text-muted)]">
                          [{idx + 1}] ({c.source_type}) {c.video_title || ""}{" "}
                          {c.video_url && (
                            <a
                              href={c.video_url}
                              target="_blank"
                              rel="noreferrer"
                              className="text-[var(--accent)] hover:underline"
                            >
                              Link
                            </a>
                          )}
                          : &ldquo;{c.excerpt.slice(0, 140)}&rdquo;
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
              {chatHistory.length === 0 && (
                <p className="text-xs text-[var(--text-muted)]">
                  Ask questions about public reactions, creator vs. audience gaps, or multilingual
                  comment themes.
                </p>
              )}
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (question.trim().length >= 2 && !chatMutation.isPending) {
                  chatMutation.mutate(question.trim());
                }
              }}
              className="flex gap-2"
            >
              <label htmlFor="rag-question" className="visually-hidden">
                Ask AI Intelligence Chat
              </label>
              <input
                id="rag-question"
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && e.nativeEvent.isComposing) {
                    e.preventDefault();
                  }
                }}
                placeholder="Ask a question grounded in the collected videos & comments..."
                className="flex-1 min-h-11 rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm"
              />
              <button
                type="submit"
                disabled={chatMutation.isPending || question.trim().length < 2}
                className="inline-flex items-center gap-1.5 min-h-11 rounded-lg bg-[var(--accent)] px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
              >
                <Send className="h-4 w-4" aria-hidden="true" />
                <span>{chatMutation.isPending ? "Thinking..." : "Ask"}</span>
              </button>
            </form>
          </div>
        </div>
      )}

      {/* REPORTS */}
      {activeTab === "reports" && (
        <div role="tabpanel" aria-labelledby="tab-reports" className="space-y-4">
          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              disabled={reportMutation.isPending}
              onClick={() => reportMutation.mutate("pdf")}
              className="inline-flex items-center gap-2 rounded-lg bg-[var(--accent)] px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60"
            >
              <FileText className="h-4 w-4" aria-hidden="true" />
              Generate PDF Report
            </button>
            <button
              type="button"
              disabled={reportMutation.isPending}
              onClick={() => reportMutation.mutate("csv")}
              className="inline-flex items-center gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-4 py-2.5 text-sm font-semibold hover:bg-[var(--surface-muted)]"
            >
              <Download className="h-4 w-4" aria-hidden="true" />
              Generate CSV Export
            </button>
          </div>

          <div tabIndex={0} role="region" aria-labelledby="reports-caption" className="table-wrapper">
            <table>
              <caption id="reports-caption" className="visually-hidden">
                Generated PDF and CSV intelligence reports
              </caption>
              <thead>
                <tr>
                  <th scope="col">Filename</th>
                  <th scope="col">Format</th>
                  <th scope="col">Size</th>
                  <th scope="col">Created</th>
                  <th scope="col">Download</th>
                </tr>
              </thead>
              <tbody>
                {reports.map((r) => (
                  <tr key={r.id}>
                    <td className="font-medium">{r.filename}</td>
                    <td className="uppercase">{r.format}</td>
                    <td>{(r.size_bytes / 1024).toFixed(1)} KB</td>
                    <td>{new Date(r.created_at).toLocaleString()}</td>
                    <td>
                      <button
                        type="button"
                        onClick={() => handleDownloadReport(r)}
                        className="inline-flex items-center gap-1 text-[var(--accent)] font-medium hover:underline"
                      >
                        <Download className="h-3.5 w-3.5" aria-hidden="true" />
                        Download
                      </button>
                    </td>
                  </tr>
                ))}
                {reports.length === 0 && (
                  <tr>
                    <td colSpan={5} className="text-center py-6 text-[var(--text-muted)]">
                      No reports generated yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* JOBS & PROGRESS */}
      {activeTab === "jobs" && (
        <div role="tabpanel" aria-labelledby="tab-jobs" className="space-y-4">
          <div tabIndex={0} role="region" aria-labelledby="jobs-caption" className="table-wrapper">
            <table>
              <caption id="jobs-caption" className="visually-hidden">
                Background worker job queue entries
              </caption>
              <thead>
                <tr>
                  <th scope="col">Job Type</th>
                  <th scope="col">Status</th>
                  <th scope="col">Attempts</th>
                  <th scope="col">Worker</th>
                  <th scope="col">Last Error</th>
                  <th scope="col">Action</th>
                </tr>
              </thead>
              <tbody>
                {jobs.map((j) => (
                  <tr key={j.id}>
                    <td className="font-medium">{j.job_type}</td>
                    <td className="capitalize">{j.status}</td>
                    <td>
                      {j.attempts} / {j.max_attempts}
                    </td>
                    <td><code>{j.worker_id || "—"}</code></td>
                    <td className="text-xs text-red-500 max-w-md">{j.last_error || "—"}</td>
                    <td>
                      {(j.status === "failed" || j.status === "retry_scheduled") && (
                        <button
                          type="button"
                          onClick={() => retryJobMutation.mutate(j.id)}
                          className="inline-flex items-center gap-1 rounded-md border border-[var(--border)] px-2.5 py-1 text-xs font-medium hover:bg-[var(--surface-muted)]"
                        >
                          <RefreshCw className="h-3 w-3" aria-hidden="true" />
                          Retry
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
