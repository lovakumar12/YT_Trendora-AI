"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { apiFetch } from "@/lib/api";
import { NewAnalysisFormValues, newAnalysisSchema } from "@/lib/schemas";

const LANGUAGE_OPTIONS = [
  { code: "te", label: "Telugu (తెలుగు)" },
  { code: "hi", label: "Hindi (हिन्दी)" },
  { code: "en", label: "English" },
  { code: "ta", label: "Tamil" },
  { code: "kn", label: "Kannada" },
];

export default function NewAnalysisPage() {
  const router = useRouter();
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    watch,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<NewAnalysisFormValues>({
    resolver: zodResolver(newAnalysisSchema),
    defaultValues: {
      title: "",
      keywordsText: "Apple iPhone launch",
      domain_preset: "product_intelligence",
      target_languages: ["te", "hi", "en"],
      max_videos: 50,
      token_budget: 250000,
      use_batch_api: false,
    },
  });

  const selectedLangs = watch("target_languages");
  const maxVideos = watch("max_videos");

  const toggleLanguage = (code: string) => {
    const exists = selectedLangs.includes(code);
    const next = exists
      ? selectedLangs.filter((c) => c !== code)
      : [...selectedLangs, code];
    setValue("target_languages", next, { shouldValidate: true });
  };

  const onSubmit = async (values: NewAnalysisFormValues) => {
    setServerError(null);
    const keywords = values.keywordsText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    try {
      const resp = await apiFetch<{ analysis_id: string }>("/api/v1/analyses", {
        method: "POST",
        body: JSON.stringify({
          title: values.title?.trim() || undefined,
          keywords,
          domain_preset: values.domain_preset,
          target_languages: values.target_languages,
          max_videos: values.max_videos,
          token_budget: values.token_budget,
          use_batch_api: values.use_batch_api,
        }),
      });
      router.push(`/dashboard/analyses/${resp.analysis_id}`);
    } catch (err) {
      setServerError(err instanceof Error ? err.message : "Failed to start analysis.");
    }
  };

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold">New Keyword Analysis</h1>
        <p className="text-sm text-[var(--text-muted)]">
          Automatically discover YouTube videos, collect multilingual comments, and run GroqCloud intelligence.
        </p>
      </div>

      {serverError && (
        <div
          role="alert"
          className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-500"
        >
          {serverError}
        </div>
      )}

      <form
        onSubmit={handleSubmit(onSubmit)}
        className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6 space-y-5"
        noValidate
      >
        <div className="flex flex-col gap-1">
          <label htmlFor="analysis-keywords" className="text-sm font-medium">
            Keywords (comma-separated) <span aria-hidden="true">*</span>
          </label>
          <span id="kw-hint" className="text-xs text-[var(--text-muted)]">
            Examples: &ldquo;Apple iPhone launch&rdquo; or &ldquo;PM Kisan scheme review&rdquo;
          </span>
          <input
            id="analysis-keywords"
            type="text"
            aria-describedby="kw-hint"
            className="min-h-11 rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-base"
            {...register("keywordsText")}
          />
          {errors.keywordsText && (
            <span role="alert" className="text-xs text-red-500">
              {errors.keywordsText.message}
            </span>
          )}
        </div>

        <div className="flex flex-col gap-1">
          <label htmlFor="analysis-title" className="text-sm font-medium">
            Custom Analysis Title (optional)
          </label>
          <input
            id="analysis-title"
            type="text"
            className="min-h-11 rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-base"
            {...register("title")}
          />
        </div>

        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">Intelligence Domain Preset</legend>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            {[
              { value: "product_intelligence", label: "Product Intelligence" },
              { value: "political_scheme", label: "Political / Public Scheme" },
              { value: "brand_reputation", label: "Brand & Creator Reputation" },
              { value: "general", label: "General Discourse" },
            ].map((opt) => (
              <label
                key={opt.value}
                className="flex items-center gap-2.5 rounded-lg border border-[var(--border)] p-3 cursor-pointer hover:bg-[var(--surface-muted)]"
              >
                <input
                  type="radio"
                  value={opt.value}
                  {...register("domain_preset")}
                />
                <span className="text-sm font-medium">{opt.label}</span>
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">Target Languages</legend>
          <div className="flex flex-wrap gap-3">
            {LANGUAGE_OPTIONS.map((lang) => (
              <label
                key={lang.code}
                className="inline-flex items-center gap-2 rounded-lg border border-[var(--border)] px-3 py-2 text-sm cursor-pointer hover:bg-[var(--surface-muted)]"
              >
                <input
                  type="checkbox"
                  checked={selectedLangs.includes(lang.code)}
                  onChange={() => toggleLanguage(lang.code)}
                />
                <span>{lang.label}</span>
              </label>
            ))}
          </div>
          {errors.target_languages && (
            <span role="alert" className="text-xs text-red-500">
              {errors.target_languages.message}
            </span>
          )}
        </fieldset>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="flex flex-col gap-1.5">
            <label htmlFor="max-videos" className="text-sm font-medium">
              Maximum Videos ({maxVideos})
            </label>
            <input
              id="max-videos"
              type="range"
              min={5}
              max={50}
              step={5}
              className="min-h-11"
              {...register("max_videos")}
            />
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs text-[var(--text-muted)]">5 to 50 videos per run</span>
              <div className="flex items-center gap-1.5" role="group" aria-label="Quick video count presets">
                {[5, 10, 25, 50].map((preset) => (
                  <button
                    key={preset}
                    type="button"
                    onClick={() => setValue("max_videos", preset, { shouldValidate: true })}
                    aria-pressed={Number(maxVideos) === preset}
                    className={`rounded-md border px-2 py-0.5 text-xs font-medium ${
                      Number(maxVideos) === preset
                        ? "border-[var(--accent)] bg-[var(--accent)] text-white"
                        : "border-[var(--border)] bg-[var(--bg)] hover:bg-[var(--surface-muted)]"
                    }`}
                  >
                    {preset}
                  </button>
                ))}
              </div>
            </div>
            {errors.max_videos && (
              <span role="alert" className="text-xs text-red-500">
                {errors.max_videos.message}
              </span>
            )}
          </div>

          <div className="flex flex-col gap-1">
            <label htmlFor="token-budget" className="text-sm font-medium">
              Groq Token Budget
            </label>
            <input
              id="token-budget"
              type="number"
              min={10000}
              max={5000000}
              className="min-h-11 rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-base"
              {...register("token_budget")}
            />
          </div>
        </div>

        <label className="inline-flex items-center gap-2.5 text-sm cursor-pointer">
          <input type="checkbox" {...register("use_batch_api")} />
          <span>Allow Groq Batch API for non-urgent background jobs (when supported)</span>
        </label>

        <button
          type="submit"
          disabled={isSubmitting}
          className="w-full min-h-11 rounded-lg bg-[var(--accent)] px-4 py-3 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-60"
        >
          {isSubmitting ? "Queueing analysis..." : "Start Analysis"}
        </button>
      </form>
    </div>
  );
}
