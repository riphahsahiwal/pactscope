"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

import { AppHeader } from "@/components/app-header";
import { Button } from "@/components/ui/button";
import { ApiError, listContracts, type ContractSummary } from "@/lib/api";

type LoadState =
  | { kind: "no-token" }
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; contracts: ContractSummary[] };

const STATUS_LABELS: Record<string, string> = {
  draft: "Draft",
  in_review: "In review",
  reviewed: "Reviewed",
  archived: "Archived",
};

/** Dashboard shell (M0): contract list for the signed-in organisation. */
export default function DashboardPage() {
  const [state, setState] = useState<LoadState>({ kind: "loading" });

  useEffect(() => {
    const token = sessionStorage.getItem("pactscope_token");
    if (!token) {
      setState({ kind: "no-token" });
      return;
    }
    listContracts(token)
      .then((result) =>
        setState({ kind: "ready", contracts: result.items }),
      )
      .catch((err: unknown) => {
        if (err instanceof ApiError && err.status === 401) {
          sessionStorage.removeItem("pactscope_token");
          setState({ kind: "no-token" });
        } else if (err instanceof ApiError) {
          setState({ kind: "error", message: err.message });
        } else {
          setState({
            kind: "error",
            message: "Could not reach the local API.",
          });
        }
      });
  }, []);

  return (
    <div className="min-h-screen bg-background">
      <AppHeader />
      <main className="mx-auto max-w-7xl px-4 py-8">
        <div className="flex items-baseline justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold">Dashboard</h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Contracts in your organisation. Review priority is shown with a
              label as well as colour.
            </p>
          </div>
          <Button asChild variant="secondary">
            <Link href="/sign-in">Sign in</Link>
          </Button>
        </div>

        {state.kind === "no-token" ? (
          <section
            aria-label="Sign-in required"
            className="mt-8 rounded-lg border border-border bg-surface p-6"
          >
            <h2 className="text-lg font-semibold">Sign in required</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Sign in with your local account email to see your contracts.
            </p>
            <Button asChild className="mt-4">
              <Link href="/sign-in">Go to sign-in</Link>
            </Button>
          </section>
        ) : null}

        {state.kind === "loading" ? (
          <p className="mt-8 text-sm text-muted-foreground" role="status">
            Loading contracts…
          </p>
        ) : null}

        {state.kind === "error" ? (
          <p role="alert" className="mt-8 text-sm text-priority-high">
            {state.message}
          </p>
        ) : null}

        {state.kind === "ready" ? (
          state.contracts.length === 0 ? (
            <section
              aria-label="No contracts"
              className="mt-8 rounded-lg border border-border bg-surface p-6"
            >
              <h2 className="text-lg font-semibold">No contracts yet</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                Your organisation has no contracts in this local build. Upload
                is not part of M0; use the seed script to add a synthetic
                contract.
              </p>
            </section>
          ) : (
            <ul className="mt-8 space-y-3">
              {state.contracts.map((contract) => (
                <li
                  key={contract.id}
                  className="rounded-lg border border-border bg-surface p-4"
                >
                  <div className="flex items-baseline justify-between gap-4">
                    <h2 className="font-semibold">{contract.title}</h2>
                    <span className="shrink-0 rounded-full border border-border bg-surface-raised px-2 py-0.5 text-xs">
                      {STATUS_LABELS[contract.status] ?? contract.status}
                    </span>
                  </div>
                  <p className="mt-1 font-mono text-xs text-muted-foreground">
                    {contract.id}
                    {contract.contract_type
                      ? ` · ${contract.contract_type}`
                      : ""}
                  </p>
                </li>
              ))}
            </ul>
          )
        ) : null}
      </main>
    </div>
  );
}
