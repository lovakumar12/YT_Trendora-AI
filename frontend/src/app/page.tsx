"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useAuth } from "@/lib/auth";

export default function HomePage() {
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!loading && user) {
      router.replace("/dashboard");
    }
  }, [user, loading, router]);

  return (
    <main id="content" className="min-h-screen flex flex-col items-center justify-center px-6 py-16">
      <div className="max-w-3xl text-center space-y-6">
        <span className="inline-block rounded-full border border-[var(--border)] bg-[var(--surface)] px-4 py-1 text-xs font-semibold uppercase tracking-wider text-[var(--accent)]">
          GroqCloud Exclusive AI + Render PostgreSQL pgvector
        </span>
        <h1 className="text-4xl sm:text-5xl font-bold tracking-tight">
          YouTube Insight AI
        </h1>
        <p className="text-base sm:text-lg text-[var(--text-muted)] max-w-2xl mx-auto">
          Discover up to 50 multilingual YouTube videos per keyword, analyze Telugu, Hindi, English,
          and mixed-language sentiment, compare creators against audience reactions, and query
          grounded evidence with AI chat.
        </p>
        <div className="flex flex-wrap items-center justify-center gap-4 pt-2">
          <Link
            href="/login"
            className="rounded-lg bg-[var(--accent)] px-6 py-3 text-sm font-semibold text-white hover:opacity-90"
          >
            Sign in to Dashboard
          </Link>
          <Link
            href="/register"
            className="rounded-lg border border-[var(--border)] bg-[var(--surface)] px-6 py-3 text-sm font-semibold hover:bg-[var(--surface-muted)]"
          >
            Create Workspace
          </Link>
        </div>
      </div>
    </main>
  );
}
