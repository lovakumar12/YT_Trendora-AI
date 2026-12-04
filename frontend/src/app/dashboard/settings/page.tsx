"use client";

import { useEffect, useState } from "react";
import { apiFetch, Workspace } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function SettingsPage() {
  const { workspace, refreshWorkspace } = useAuth();
  const [name, setName] = useState("");
  const [allowPublicCaptions, setAllowPublicCaptions] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (workspace) {
      setName(workspace.name);
      setAllowPublicCaptions(workspace.allow_public_caption_fetch);
    }
  }, [workspace]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setStatusMsg(null);
    try {
      await apiFetch<Workspace>("/api/v1/workspaces/current", {
        method: "PATCH",
        body: JSON.stringify({
          name,
          allow_public_caption_fetch: allowPublicCaptions,
        }),
      });
      await refreshWorkspace();
      setStatusMsg("Workspace settings saved.");
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Failed to save settings.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Workspace &amp; Compliance Settings</h1>
        <p className="text-sm text-[var(--text-muted)]">
          Manage workspace metadata and transcript acquisition policy.
        </p>
      </div>

      {statusMsg && (
        <div role="status" className="rounded-lg border border-[var(--border)] bg-[var(--surface)] px-4 py-3 text-sm">
          {statusMsg}
        </div>
      )}

      <form
        onSubmit={handleSave}
        className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6 space-y-5"
      >
        <div className="flex flex-col gap-1">
          <label htmlFor="ws-name" className="text-sm font-medium">
            Workspace Name
          </label>
          <input
            id="ws-name"
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
            className="min-h-11 rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-base"
          />
        </div>

        <label className="flex items-start gap-3 rounded-xl border border-[var(--border)] p-4 cursor-pointer">
          <input
            type="checkbox"
            checked={allowPublicCaptions}
            onChange={(e) => setAllowPublicCaptions(e.target.checked)}
            className="mt-1"
          />
          <div className="text-sm">
            <div className="font-semibold">Allow permitted public caption track fetch</div>
            <p className="text-xs text-[var(--text-muted)] mt-0.5">
              When disabled (strict mode), only owner-authorized captions and explicitly uploaded
              authorized media (transcribed via Groq Whisper) are used; otherwise videos use
              official metadata only.
            </p>
          </div>
        </label>

        <button
          type="submit"
          disabled={saving}
          className="min-h-11 rounded-lg bg-[var(--accent)] px-5 py-2.5 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-60"
        >
          {saving ? "Saving..." : "Save Policy"}
        </button>
      </form>
    </div>
  );
}
