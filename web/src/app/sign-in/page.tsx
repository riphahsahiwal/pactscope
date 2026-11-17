"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";

import { AppHeader } from "@/components/app-header";
import { Button } from "@/components/ui/button";
import { ApiError, requestDevToken } from "@/lib/api";

/**
 * Sign-in shell (M0).
 *
 * Local development only: the backend issues a dev token by email
 * (POST /api/v1/auth/dev-token). No password is used in local mode —
 * real authentication arrives with hosted auth in Gate 2. The token
 * lives in sessionStorage and is never written to a cookie or log.
 */
export default function SignInPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const token = await requestDevToken(email.trim());
      sessionStorage.setItem("pactscope_token", token);
      router.push("/dashboard");
    } catch (err) {
      if (err instanceof ApiError) {
        setError(
          err.status === 401
            ? "No local account matches that email. Check the spelling and try again."
            : err.message,
        );
      } else {
        setError("Could not reach the local API. Is it running on port 8001?");
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen bg-background">
      <AppHeader />
      <main className="mx-auto max-w-md px-4 py-16">
        <h1 className="text-2xl font-semibold">Sign in to PactScope</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Commercial contract analysis and risk intelligence. This local
          build signs you in by email only — no password is used in local
          development mode.
        </p>
        <form onSubmit={onSubmit} className="mt-8 space-y-4">
          <div>
            <label htmlFor="email" className="block text-sm font-medium">
              Email
            </label>
            <input
              id="email"
              name="email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="you@example.invalid"
              className="mt-1 w-full rounded-md border border-border bg-surface-raised px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-ring"
            />
          </div>
          {error ? (
            <p role="alert" className="text-sm text-priority-high">
              {error}
            </p>
          ) : null}
          <Button type="submit" disabled={busy} className="w-full">
            {busy ? "Signing in…" : "Sign in (local development)"}
          </Button>
        </form>
        <p className="mt-6 text-xs text-muted-foreground">
          M0 scope: local-only sign-in stub. Hosted authentication is a Gate 2
          decision and is not part of this build.
        </p>
      </main>
    </div>
  );
}
