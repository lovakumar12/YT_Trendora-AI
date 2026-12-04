"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { apiFetch, ModelRegistry, UsageSummary } from "@/lib/api";
import { ModelRegistryFormValues, modelRegistrySchema } from "@/lib/schemas";

export default function UsageAndModelsPage() {
  const queryClient = useQueryClient();
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  const { data: usage, isLoading: usageLoading } = useQuery({
    queryKey: ["usage"],
    queryFn: () => apiFetch<UsageSummary>("/api/v1/admin/usage"),
    refetchInterval: 10000,
  });

  const { data: models } = useQuery({
    queryKey: ["model-registry"],
    queryFn: () => apiFetch<ModelRegistry>("/api/v1/admin/models"),
  });

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<ModelRegistryFormValues>({
    resolver: zodResolver(modelRegistrySchema),
  });

  useEffect(() => {
    if (models) {
      reset({
        fast_model: models.fast_model,
        reasoning_model: models.reasoning_model,
        transcription_model: models.transcription_model,
      });
    }
  }, [models, reset]);

  const mutation = useMutation({
    mutationFn: (payload: ModelRegistryFormValues) =>
      apiFetch<ModelRegistry>("/api/v1/admin/models", {
        method: "PUT",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      setSavedMsg("Groq model routing updated in PostgreSQL.");
      queryClient.invalidateQueries({ queryKey: ["model-registry"] });
    },
  });

  return (
    <div className="max-w-6xl mx-auto space-y-8">
      <div>
        <h1 className="text-2xl font-bold">Groq Usage &amp; Model Routing</h1>
        <p className="text-sm text-[var(--text-muted)]">
          Monitor 24-hour GroqCloud token consumption, YouTube Data API v3 quota, and configure active Groq model IDs without code edits.
        </p>
      </div>

      <section aria-label="24-hour API usage summary" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4">
          <div className="text-xs text-[var(--text-muted)]">Groq Requests (24h)</div>
          <div className="mt-1 text-2xl font-bold">{usage?.groq_requests_24h ?? 0}</div>
        </div>
        <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4">
          <div className="text-xs text-[var(--text-muted)]">Groq Tokens (24h)</div>
          <div className="mt-1 text-2xl font-bold">
            {(usage?.groq_tokens_24h ?? 0).toLocaleString()}
          </div>
        </div>
        <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4">
          <div className="text-xs text-[var(--text-muted)]">Estimated Groq Cost (24h)</div>
          <div className="mt-1 text-2xl font-bold">
            ${(usage?.groq_estimated_cost_24h_usd ?? 0).toFixed(4)}
          </div>
        </div>
        <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4">
          <div className="text-xs text-[var(--text-muted)]">YouTube Quota (24h)</div>
          <div className="mt-1 text-2xl font-bold">
            {usage?.youtube_quota_units_24h ?? 0} / {usage?.youtube_daily_quota_limit ?? 10000}
          </div>
        </div>
      </section>

      <section className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6 space-y-4">
        <h2 className="text-lg font-semibold">GroqCloud Model Registry (Admin)</h2>
        {savedMsg && (
          <div role="status" className="rounded-lg bg-emerald-500/15 px-4 py-2 text-sm text-emerald-500">
            {savedMsg}
          </div>
        )}
        <form
          onSubmit={handleSubmit((vals) => {
            setSavedMsg(null);
            mutation.mutate(vals);
          })}
          className="grid grid-cols-1 md:grid-cols-3 gap-4"
        >
          <div className="flex flex-col gap-1">
            <label htmlFor="fast-model" className="text-sm font-medium">
              Fast Model (Bulk &amp; JSON)
            </label>
            <input
              id="fast-model"
              type="text"
              className="min-h-11 rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm"
              {...register("fast_model")}
            />
            {errors.fast_model && (
              <span className="text-xs text-red-500">{errors.fast_model.message}</span>
            )}
          </div>

          <div className="flex flex-col gap-1">
            <label htmlFor="reasoning-model" className="text-sm font-medium">
              Reasoning Model (Complex &amp; RAG)
            </label>
            <input
              id="reasoning-model"
              type="text"
              className="min-h-11 rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm"
              {...register("reasoning_model")}
            />
            {errors.reasoning_model && (
              <span className="text-xs text-red-500">{errors.reasoning_model.message}</span>
            )}
          </div>

          <div className="flex flex-col gap-1">
            <label htmlFor="transcription-model" className="text-sm font-medium">
              Transcription Model (Whisper)
            </label>
            <input
              id="transcription-model"
              type="text"
              className="min-h-11 rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm"
              {...register("transcription_model")}
            />
            {errors.transcription_model && (
              <span className="text-xs text-red-500">{errors.transcription_model.message}</span>
            )}
          </div>

          <div className="md:col-span-3 flex items-center justify-between gap-4 pt-2">
            <span className="text-xs text-[var(--text-muted)]">
              {models?.available_models?.length
                ? `Account reports ${models.available_models.length} enabled Groq models.`
                : "Changes apply immediately to new API and worker requests."}
            </span>
            <button
              type="submit"
              disabled={isSubmitting || mutation.isPending}
              className="min-h-11 rounded-lg bg-[var(--accent)] px-5 py-2 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-60"
            >
              Save Model Routing
            </button>
          </div>
        </form>
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">Recent Groq Telemetry Logs</h2>
        {usageLoading ? (
          <p className="text-sm text-[var(--text-muted)]">Loading telemetry...</p>
        ) : (
          <div tabIndex={0} role="region" aria-labelledby="groq-logs-caption" className="table-wrapper">
            <table>
              <caption id="groq-logs-caption" className="visually-hidden">
                Recent GroqCloud inference telemetry logs
              </caption>
              <thead>
                <tr>
                  <th scope="col">Task</th>
                  <th scope="col">Model</th>
                  <th scope="col">Status</th>
                  <th scope="col">Tokens (In / Out)</th>
                  <th scope="col">Duration</th>
                  <th scope="col">Remaining RL</th>
                  <th scope="col">Time</th>
                </tr>
              </thead>
              <tbody>
                {(usage?.recent_groq_logs || []).map((log) => (
                  <tr key={log.id}>
                    <td className="font-medium">{log.task_type}</td>
                    <td><code>{log.model_id}</code></td>
                    <td>
                      <span
                        className={
                          log.http_status >= 400
                            ? "text-red-500 font-semibold"
                            : "text-emerald-500 font-semibold"
                        }
                      >
                        {log.http_status}
                      </span>
                    </td>
                    <td>
                      {log.input_tokens} / {log.output_tokens}
                    </td>
                    <td>{log.duration_ms} ms</td>
                    <td>
                      {log.rate_limit_remaining_requests ?? "—"} req /{" "}
                      {log.rate_limit_remaining_tokens ?? "—"} tok
                    </td>
                    <td className="text-xs text-[var(--text-muted)]">
                      {new Date(log.recorded_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
                {(usage?.recent_groq_logs || []).length === 0 && (
                  <tr>
                    <td colSpan={7} className="text-center text-[var(--text-muted)] py-6">
                      No Groq API calls recorded in the last 24 hours.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
