"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Analysis, apiFetch, UsageSummary } from "@/lib/api";
import { PlusCircle, ArrowRight, AlertCircle, CheckCircle2, Clock, Trash2 } from "lucide-react";

function StatusBadge({ status }: { status: string }) {
  if (status === "completed") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs font-medium text-emerald-500">
        <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
        Completed
      </span>
    );
  }
  if (status === "failed") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-red-500/15 px-2.5 py-0.5 text-xs font-medium text-red-500">
        <AlertCircle className="h-3.5 w-3.5" aria-hidden="true" />
        Failed
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 px-2.5 py-0.5 text-xs font-medium text-amber-500">
      <Clock className="h-3.5 w-3.5" aria-hidden="true" />
      {status}
    </span>
  );
}

export default function DashboardOverviewPage() {
  const queryClient = useQueryClient();
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const { data: analyses = [], isLoading } = useQuery({
    queryKey: ["analyses"],
    queryFn: () => apiFetch<Analysis[]>("/api/v1/analyses"),
    refetchInterval: 5000,
  });

  const { data: usage } = useQuery({
    queryKey: ["usage"],
    queryFn: () => apiFetch<UsageSummary>("/api/v1/admin/usage"),
  });

  const deleteMutation = useMutation({
    mutationFn: (analysisId: string) =>
      apiFetch<void>(`/api/v1/analyses/${analysisId}`, { method: "DELETE" }),
    onSuccess: () => {
      setConfirmDeleteId(null);
      setDeleteError(null);
      queryClient.invalidateQueries({ queryKey: ["analyses"] });
    },
    onError: (err) => {
      setDeleteError(err instanceof Error ? err.message : "Failed to delete analysis.");
    },
  });

  const completedCount = analyses.filter((a) => a.status === "completed").length;
  const activeCount = analyses.filter((a) => a.status === "queued" || a.status === "running").length;

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">Overview</h1>
          <p className="text-sm text-[var(--text-muted)]">
            Multilingual YouTube sentiment and intelligence analyses powered by GroqCloud.
          </p>
        </div>
        <Link
          href="/dashboard/new-analysis"
          className="inline-flex items-center gap-2 rounded-lg bg-[var(--accent)] px-4 py-2.5 text-sm font-semibold text-white hover:opacity-90"
        >
          <PlusCircle className="h-4 w-4" aria-hidden="true" />
          New Analysis
        </Link>
      </div>

      <section aria-label="Workspace metrics" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4">
          <div className="text-xs font-medium text-[var(--text-muted)]">Total Analyses</div>
          <div className="mt-1 text-2xl font-bold">{analyses.length}</div>
        </div>
        <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4">
          <div className="text-xs font-medium text-[var(--text-muted)]">Completed / Active</div>
          <div className="mt-1 text-2xl font-bold">
            {completedCount} <span className="text-sm font-normal text-[var(--text-muted)]">/ {activeCount} active</span>
          </div>
        </div>
        <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4">
          <div className="text-xs font-medium text-[var(--text-muted)]">Groq Tokens (24h)</div>
          <div className="mt-1 text-2xl font-bold">
            {(usage?.groq_tokens_24h ?? 0).toLocaleString()}
          </div>
        </div>
        <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4">
          <div className="text-xs font-medium text-[var(--text-muted)]">YouTube Quota (24h)</div>
          <div className="mt-1 text-2xl font-bold">
            {usage?.youtube_quota_units_24h ?? 0}{" "}
            <span className="text-xs font-normal text-[var(--text-muted)]">
              / {usage?.youtube_daily_quota_limit ?? 10000}
            </span>
          </div>
        </div>
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">Recent Analyses</h2>
        {deleteError && (
          <div role="alert" className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2 text-sm text-red-500">
            {deleteError}
          </div>
        )}
        {isLoading ? (
          <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-8 text-center text-sm text-[var(--text-muted)]">
            Loading analyses...
          </div>
        ) : analyses.length === 0 ? (
          <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-8 text-center space-y-3">
            <p className="text-sm text-[var(--text-muted)]">
              No analyses yet. Launch a keyword intelligence run (e.g., &ldquo;Apple iPhone launch&rdquo; or a political scheme).
            </p>
            <Link
              href="/dashboard/new-analysis"
              className="inline-flex items-center gap-1.5 text-sm font-semibold text-[var(--accent)] hover:underline"
            >
              Start your first analysis <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>
        ) : (
          <div tabIndex={0} role="region" aria-labelledby="analyses-table-caption" className="table-wrapper">
            <table>
              <caption id="analyses-table-caption" className="visually-hidden">
                Workspace YouTube intelligence analyses
              </caption>
              <thead>
                <tr>
                  <th scope="col">Title / Keywords</th>
                  <th scope="col">Domain</th>
                  <th scope="col">Languages</th>
                  <th scope="col">Status &amp; Progress</th>
                  <th scope="col">Tokens</th>
                  <th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {analyses.map((a) => (
                  <tr key={a.id}>
                    <td>
                      <div className="font-semibold">{a.title}</div>
                      <div className="text-xs text-[var(--text-muted)]">
                        Max {a.max_videos} videos
                      </div>
                    </td>
                    <td className="capitalize">{a.domain_preset.replace("_", " ")}</td>
                    <td>{a.target_languages.join(", ").toUpperCase()}</td>
                    <td>
                      <div className="space-y-1.5">
                        <StatusBadge status={a.status} />
                        <div className="w-32 h-1.5 rounded-full bg-[var(--surface-muted)] overflow-hidden">
                          <div
                            className="h-full bg-[var(--accent)] transition-all"
                            style={{ width: `${a.progress_percent}%` }}
                          />
                        </div>
                        <div className="text-xs text-[var(--text-muted)]">
                          {a.current_stage} ({a.progress_percent}%)
                        </div>
                      </div>
                    </td>
                    <td>{a.tokens_used.toLocaleString()}</td>
                    <td>
                      <div className="flex items-center gap-3">
                        <Link
                          href={`/dashboard/analyses/${a.id}`}
                          className="inline-flex items-center gap-1 font-medium text-[var(--accent)] hover:underline"
                        >
                          Inspect <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                        </Link>
                        {confirmDeleteId === a.id ? (
                          <div className="inline-flex items-center gap-1.5">
                            <button
                              type="button"
                              disabled={deleteMutation.isPending}
                              onClick={() => deleteMutation.mutate(a.id)}
                              className="rounded-md bg-red-600 px-2 py-1 text-xs font-semibold text-white hover:bg-red-700 disabled:opacity-60"
                            >
                              {deleteMutation.isPending ? "Deleting..." : "Confirm"}
                            </button>
                            <button
                              type="button"
                              onClick={() => setConfirmDeleteId(null)}
                              className="rounded-md border border-[var(--border)] px-2 py-1 text-xs hover:bg-[var(--surface-muted)]"
                            >
                              Cancel
                            </button>
                          </div>
                        ) : (
                          <button
                            type="button"
                            aria-label={`Delete analysis ${a.title}`}
                            onClick={() => {
                              setDeleteError(null);
                              setConfirmDeleteId(a.id);
                            }}
                            className="inline-flex items-center gap-1 rounded-md border border-red-500/30 px-2 py-1 text-xs font-medium text-red-500 hover:bg-red-500/10"
                          >
                            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                            Delete
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
