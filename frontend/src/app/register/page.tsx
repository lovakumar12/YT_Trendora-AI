"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { apiFetch, AuthResponse } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { RegisterFormValues, registerSchema } from "@/lib/schemas";

export default function RegisterPage() {
  const router = useRouter();
  const { setSession } = useAuth();
  const [serverError, setServerError] = useState<string | null>(null);
  const [showPassword, setShowPassword] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterFormValues>({
    resolver: zodResolver(registerSchema),
    mode: "onBlur",
  });

  const onSubmit = async (values: RegisterFormValues) => {
    setServerError(null);
    try {
      const resp = await apiFetch<AuthResponse>("/api/v1/auth/register", {
        method: "POST",
        body: JSON.stringify(values),
      });
      setSession(resp.access_token, resp.user, resp.workspace);
      router.push("/dashboard");
    } catch (err) {
      setServerError(err instanceof Error ? err.message : "Registration failed.");
    }
  };

  return (
    <main id="content" className="min-h-screen flex items-center justify-center px-4 py-12">
      <div className="w-full max-w-md rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-8 shadow-sm">
        <h1 className="text-2xl font-bold mb-1">Create Workspace</h1>
        <p className="text-sm text-[var(--text-muted)] mb-6">
          Provision your YouTube Insight AI intelligence workspace.
        </p>

        {serverError && (
          <div
            role="alert"
            className="mb-4 rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-500"
          >
            {serverError}
          </div>
        )}

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
          <div className="flex flex-col gap-1">
            <label htmlFor="reg-name" className="text-sm font-medium">
              Full name <span aria-hidden="true">*</span>
            </label>
            <input
              id="reg-name"
              type="text"
              autoComplete="name"
              aria-invalid={errors.full_name ? "true" : "false"}
              aria-describedby={errors.full_name ? "reg-name-err" : undefined}
              className="min-h-11 rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-base"
              {...register("full_name")}
            />
            {errors.full_name && (
              <span id="reg-name-err" role="alert" className="text-xs text-red-500">
                {errors.full_name.message}
              </span>
            )}
          </div>

          <div className="flex flex-col gap-1">
            <label htmlFor="reg-email" className="text-sm font-medium">
              Email <span aria-hidden="true">*</span>
            </label>
            <input
              id="reg-email"
              type="email"
              autoComplete="email"
              autoCorrect="off"
              autoCapitalize="none"
              spellCheck={false}
              aria-invalid={errors.email ? "true" : "false"}
              aria-describedby={errors.email ? "reg-email-err" : undefined}
              className="min-h-11 rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-base"
              {...register("email")}
            />
            {errors.email && (
              <span id="reg-email-err" role="alert" className="text-xs text-red-500">
                {errors.email.message}
              </span>
            )}
          </div>

          <div className="flex flex-col gap-1">
            <div className="flex items-center justify-between">
              <label htmlFor="reg-password" className="text-sm font-medium">
                Password <span aria-hidden="true">*</span>
              </label>
              <button
                type="button"
                aria-pressed={showPassword}
                onClick={() => setShowPassword((v) => !v)}
                className="text-xs font-medium text-[var(--accent)] hover:underline"
              >
                {showPassword ? "Hide password" : "Show password"}
              </button>
            </div>
            <span id="reg-pwd-hint" className="text-xs text-[var(--text-muted)]">
              At least 8 characters.
            </span>
            <input
              id="reg-password"
              type={showPassword ? "text" : "password"}
              autoComplete="new-password"
              aria-invalid={errors.password ? "true" : "false"}
              aria-describedby={
                errors.password ? "reg-pwd-hint reg-pwd-err" : "reg-pwd-hint"
              }
              className="min-h-11 rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-base"
              {...register("password")}
            />
            {errors.password && (
              <span id="reg-pwd-err" role="alert" className="text-xs text-red-500">
                {errors.password.message}
              </span>
            )}
          </div>

          <div className="flex flex-col gap-1">
            <label htmlFor="reg-ws" className="text-sm font-medium">
              Workspace name (optional)
            </label>
            <input
              id="reg-ws"
              type="text"
              className="min-h-11 rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-base"
              {...register("workspace_name")}
            />
          </div>

          <button
            type="submit"
            disabled={isSubmitting}
            className="w-full min-h-11 rounded-lg bg-[var(--accent)] px-4 py-2.5 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-60"
          >
            {isSubmitting ? "Creating workspace..." : "Create account"}
          </button>
        </form>

        <p className="mt-6 text-center text-sm text-[var(--text-muted)]">
          Already registered?{" "}
          <Link href="/login" className="font-medium text-[var(--accent)] hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </main>
  );
}
