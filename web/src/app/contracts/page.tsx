"use client";

import { useEffect, useMemo, useState } from "react";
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
  uploaded: "Uploaded",
  processing: "Processing",
  ready: "Ready",
  failed: "Failed",
  archived: "Archived",
};

/**
 * Contract library (doc 05 §5): a table on desktop, stacked list on
 * mobile. Filters and search run client-side — the M1 list endpoint
 * has no server-side q/status/type parameters (API.md §12 gap, noted
 * in the M1 report). Each row links to contract detail.
 */
export default function ContractsPage() {
  const [state, setState] = useState<LoadState>({ kind: "loading" });
  const [statusFilter, setStatusFilter] = useState("all");
  const [typeFilter, setTypeFilter] = useState("all");
  const [query, setQuery] = useState("");

  useEffect(() => {
    const token = sessionStorage.getItem("pactscope_token");
    if (!token) {
      setState({ kind: "no-token" });
      return;
    }
    listContracts(token)
      .then((result) => setState({ kind: "ready", contracts: result.items }))
      .catch((err: unknown) => {
        if (err instanceof ApiError && err.status === 401) {
          sessionStorage.removeItem("pactscope_token");
          setState({ kind: "no-token" });
        } else if (err instanceof ApiError) {
          setState({ kind: "error", message: err.message });
        } else {
          setState({ kind: "error", message: "Could not reach the local API." });
        }
      });
  }, []);

  const contracts = useMemo(
    () => (state.kind === "ready" ? state.contracts : []),
    [state],
  );
  const types = useMemo(
    () =>
      Array.from(
        new Set(contracts.map((c) => c.contract_type).filter((t): t is string => !!t)),
      ).sort(),
    [contracts],
  );
  const filtered = useMemo(
    () =>
      contracts.filter(
        (c) =>
          (statusFilter === "all" || c.status === statusFilter) &&
          (typeFilter === "all" || c.contract_type === typeFilter) &&
          (query.trim() === "" ||
            c.title.toLowerCase().includes(query.trim().toLowerCase())),
      ),
    [contracts, statusFilter, typeFilter, query],
  );

  return (
    <div className="min-h-screen bg-background">
      <AppHeader />
      <main className="mx-auto max-w-7xl px-4 py-8">
        <div className="flex flex-wrap items-baseline justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold">Contracts</h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Contracts in your organisation. Upload a contract to begin a
              review.
            </p>
          </div>
          <Link
            href="/contracts/new"
            className="inline-flex h-9 items-center rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground hover:opacity-90"
          >
            New contract
          </Link>
        </div>

        {state.kind === "no-token" ? (
          <div className="mt-8 rounded-lg border border-border bg-surface p-6">
            <h2 className="text-lg font-semibold">Sign in required</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Sign in to see your contracts.
            </p>
            <Link
              href="/sign-in"
              className="mt-4 inline-flex h-9 items-center rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground hover:opacity-90"
            >
              Go to sign-in
            </Link>
          </div>
        ) : null}

        {state.kind === "loading" ? (
          <p className="mt-8 text-sm text-muted-foreground" role="status">
            Loading contracts…
          </p>
        ) : null}

        {state.kind === "error" ? (
          <div role="alert" className="mt-8 rounded-lg border border-priority-high p-6">
            <p className="text-sm font-medium text-priority-high">{state.message}</p>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              className="mt-3"
              onClick={() => window.location.reload()}
            >
              Try again
            </Button>
          </div>
        ) : null}

        {state.kind === "ready" && contracts.length === 0 ? (
          <div className="mt-8 rounded-lg border border-border bg-surface p-6">
            <h2 className="text-lg font-semibold">No contracts yet</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Upload your first contract to begin a review.
            </p>
            <Link
              href="/contracts/new"
              className="mt-4 inline-flex h-9 items-center rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground hover:opacity-90"
            >
              Upload a contract
            </Link>
            <p className="mt-6 text-xs text-muted-foreground">
              PactScope extracts and organises contract text. It does not
              provide legal advice.
            </p>
          </div>
        ) : null}

        {state.kind === "ready" && contracts.length > 0 ? (
          <div className="mt-8">
            <div className="flex flex-wrap gap-3">
              <label className="text-sm">
                <span className="sr-only">Filter by status</span>
                <select
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  className="h-9 rounded-md border border-border bg-surface px-2 text-sm"
                >
                  <option value="all">All statuses</option>
                  {Object.entries(STATUS_LABELS).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="text-sm">
                <span className="sr-only">Filter by type</span>
                <select
                  value={typeFilter}
                  onChange={(e) => setTypeFilter(e.target.value)}
                  className="h-9 rounded-md border border-border bg-surface px-2 text-sm"
                >
                  <option value="all">All types</option>
                  {types.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </label>
              <label className="text-sm">
                <span className="sr-only">Search by title</span>
                <input
                  type="search"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search by title"
                  className="h-9 rounded-md border border-border bg-surface px-3 text-sm"
                />
              </label>
            </div>

            {filtered.length === 0 ? (
              <p className="mt-6 text-sm text-muted-foreground">
                No contracts match these filters.
              </p>
            ) : (
              <div className="mt-6 overflow-x-auto">
              <table className="w-full border-collapse text-sm">
                <thead>
                  <tr className="border-b border-border text-left text-muted-foreground">
                    <th scope="col" className="py-2 pr-4 font-medium">Title</th>
                    <th scope="col" className="py-2 pr-4 font-medium">Type</th>
                    <th scope="col" className="py-2 pr-4 font-medium">Counterparty</th>
                    <th scope="col" className="py-2 pr-4 font-medium">Status</th>
                    <th scope="col" className="py-2 font-medium">Updated</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((c) => (
                    <tr key={c.id} className="border-b border-border">
                      <td className="py-3 pr-4">
                        <Link
                          href={`/contracts/${c.id}`}
                          className="font-medium text-primary hover:underline"
                        >
                          {c.title}
                        </Link>
                      </td>
                      <td className="py-3 pr-4">{c.contract_type ?? "—"}</td>
                      <td className="py-3 pr-4">{c.counterparty_name ?? "—"}</td>
                      <td className="py-3 pr-4">
                        {STATUS_LABELS[c.status] ?? c.status}
                      </td>
                      <td className="py-3">
                        {new Date(c.updated_at).toLocaleDateString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              </div>
            )}
            <p className="mt-6 text-xs text-muted-foreground">
              PactScope extracts and organises contract text. It does not
              provide legal advice.
            </p>
          </div>
        ) : null}
      </main>
    </div>
  );
}
