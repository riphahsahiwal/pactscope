"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";

import { AppHeader } from "@/components/app-header";
import { Button } from "@/components/ui/button";
import { UploadDropzone, formatBytes } from "@/components/upload-dropzone";
import { UploadProgress } from "@/components/upload-progress";
import {
  ApiError,
  downloadDocument,
  failureReason,
  getContract,
  listAuditEvents,
  listVersions,
  retryExtraction,
  type AuditEvent,
  type ContractSummary,
  type DocumentVersion,
  type UploadResult,
} from "@/lib/api";

type LoadState =
  | { kind: "no-token" }
  | { kind: "loading" }
  | { kind: "not-found" }
  | { kind: "error"; message: string }
  | {
      kind: "ready";
      contract: ContractSummary;
      versions: DocumentVersion[];
      events: AuditEvent[];
    };

const STATUS_LABELS: Record<string, string> = {
  draft: "Draft",
  uploaded: "Uploaded",
  processing: "Processing",
  ready: "Ready",
  failed: "Failed",
  archived: "Archived",
};

const EXTRACTION_LABELS: Record<string, string> = {
  queued: "Queued",
  processing: "Processing",
  ready: "Ready",
  partial: "Partial",
  failed: "Failed",
};

function shortSha(sha: string): string {
  return `${sha.slice(0, 12)}…`;
}

/**
 * Contract detail (doc 05 §6): header, upload, version history,
 * activity. A cross-tenant or nonexistent contract shows the generic
 * not-found state — it never reveals whether the contract exists.
 */
export default function ContractDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const [contractId, setContractId] = useState<string | null>(null);
  const [state, setState] = useState<LoadState>({ kind: "loading" });
  const [activeUpload, setActiveUpload] = useState<UploadResult | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    void params.then((p) => setContractId(p.id));
  }, [params]);

  const load = useCallback(async () => {
    if (!contractId) return;
    const token = sessionStorage.getItem("pactscope_token");
    if (!token) {
      setState({ kind: "no-token" });
      return;
    }
    try {
      const [contract, versions, events] = await Promise.all([
        getContract(token, contractId),
        listVersions(token, contractId),
        listAuditEvents(token, contractId),
      ]);
      setState({
        kind: "ready",
        contract,
        versions: versions.items,
        events: events.items,
      });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        sessionStorage.removeItem("pactscope_token");
        setState({ kind: "no-token" });
      } else if (err instanceof ApiError && err.status === 404) {
        setState({ kind: "not-found" });
      } else if (err instanceof ApiError) {
        setState({ kind: "error", message: err.message });
      } else {
        setState({ kind: "error", message: "Could not reach the local API." });
      }
    }
  }, [contractId]);

  useEffect(() => {
    void load();
  }, [load]);

  function tokenOrNull(): string | null {
    return sessionStorage.getItem("pactscope_token");
  }

  async function onDownload(version: DocumentVersion) {
    const token = tokenOrNull();
    if (!token) return;
    setBusy(`download-${version.id}`);
    setActionError(null);
    try {
      const { blob, filename } = await downloadDocument(token, version.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      void load();
    } catch (err) {
      setActionError(
        err instanceof ApiError ? err.message : "Download failed.",
      );
    } finally {
      setBusy(null);
    }
  }

  async function onRetry(version: DocumentVersion) {
    const token = tokenOrNull();
    if (!token) return;
    setBusy(`retry-${version.id}`);
    setActionError(null);
    try {
      await retryExtraction(token, version.id);
      void load();
    } catch (err) {
      setActionError(
        err instanceof ApiError ? err.message : "Retry failed.",
      );
    } finally {
      setBusy(null);
    }
  }

  const token = typeof window !== "undefined" ? tokenOrNull() : null;

  return (
    <div className="min-h-screen bg-background">
      <AppHeader />
      <main className="mx-auto max-w-7xl px-4 py-8">
        {state.kind === "loading" ? (
          <p className="text-sm text-muted-foreground" role="status">
            Loading contract…
          </p>
        ) : null}

        {state.kind === "no-token" ? (
          <div className="rounded-lg border border-border bg-surface p-6">
            <h1 className="text-lg font-semibold">Sign in required</h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Sign in to see this contract.
            </p>
            <Link
              href="/sign-in"
              className="mt-4 inline-flex h-9 items-center rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground hover:opacity-90"
            >
              Go to sign-in
            </Link>
          </div>
        ) : null}

        {state.kind === "not-found" ? (
          <div className="rounded-lg border border-border bg-surface p-6">
            <h1 className="text-lg font-semibold">Contract not found</h1>
            <p className="mt-1 text-sm text-muted-foreground">
              This contract does not exist, or you do not have access to it.
            </p>
            <Link
              href="/contracts"
              className="mt-4 inline-flex h-9 items-center rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground hover:opacity-90"
            >
              Back to contracts
            </Link>
          </div>
        ) : null}

        {state.kind === "error" ? (
          <div role="alert" className="rounded-lg border border-priority-high p-6">
            <p className="text-sm font-medium text-priority-high">{state.message}</p>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              className="mt-3"
              onClick={() => void load()}
            >
              Try again
            </Button>
          </div>
        ) : null}

        {state.kind === "ready" ? (
          <div>
            <div className="flex flex-wrap items-baseline justify-between gap-4">
              <div>
                <h1 className="text-2xl font-semibold">{state.contract.title}</h1>
                <p className="mt-1 text-sm text-muted-foreground">
                  {state.contract.contract_type ?? "Contract"}
                  {state.contract.counterparty_name
                    ? ` · ${state.contract.counterparty_name}`
                    : ""}
                  {state.contract.governing_law
                    ? ` · Governing law: ${state.contract.governing_law}`
                    : ""}
                </p>
              </div>
              <span className="rounded-full border border-border bg-surface px-3 py-1 text-sm">
                {STATUS_LABELS[state.contract.status] ?? state.contract.status}
              </span>
            </div>
            <p className="mt-2 text-xs text-muted-foreground">
              Created {new Date(state.contract.created_at).toLocaleString()} ·
              Updated {new Date(state.contract.updated_at).toLocaleString()}
            </p>

            <section aria-labelledby="upload-heading" className="mt-8">
              <h2 id="upload-heading" className="text-lg font-semibold">
                Upload a document
              </h2>
              {token && contractId ? (
                <div className="mt-3">
                  <UploadDropzone
                    token={token}
                    contractId={contractId}
                    onAccepted={(result) => setActiveUpload(result)}
                  />
                </div>
              ) : null}
              {token && contractId && activeUpload ? (
                <div className="mt-4">
                  <UploadProgress
                    token={token}
                    versionId={activeUpload.document_version_id}
                    contractId={contractId}
                    onTerminal={() => {
                      void load();
                    }}
                  />
                </div>
              ) : null}
            </section>

            <section aria-labelledby="versions-heading" className="mt-10">
              <h2 id="versions-heading" className="text-lg font-semibold">
                Versions
              </h2>
              {state.versions.length === 0 ? (
                <p className="mt-3 text-sm text-muted-foreground">
                  No documents uploaded yet.
                </p>
              ) : (
                <div className="mt-3 overflow-x-auto">
                <table className="w-full border-collapse text-sm">
                  <thead>
                    <tr className="border-b border-border text-left text-muted-foreground">
                      <th scope="col" className="py-2 pr-4 font-medium">Version</th>
                      <th scope="col" className="py-2 pr-4 font-medium">File</th>
                      <th scope="col" className="py-2 pr-4 font-medium">Size</th>
                      <th scope="col" className="py-2 pr-4 font-medium">SHA-256</th>
                      <th scope="col" className="py-2 pr-4 font-medium">Pages</th>
                      <th scope="col" className="py-2 pr-4 font-medium">Extraction</th>
                      <th scope="col" className="py-2 pr-4 font-medium">Uploaded</th>
                      <th scope="col" className="py-2 font-medium">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {state.versions.map((v, i) => {
                      const isLatest = i === state.versions.length - 1;
                      const failed = v.extraction_status === "failed";
                      const viewable =
                        v.extraction_status === "ready" ||
                        v.extraction_status === "partial";
                      return (
                        <tr key={v.id} className="border-b border-border align-top">
                          <td className="py-3 pr-4">
                            {v.version_number}
                            {isLatest ? (
                              <span className="ml-2 rounded-full bg-surface-raised px-2 py-0.5 text-xs">
                                Current
                              </span>
                            ) : null}
                          </td>
                          <td className="py-3 pr-4">
                            {v.original_filename ?? "—"}
                            {failed ? (
                              <span className="block text-xs text-priority-high">
                                {failureReason(v.extraction_metadata ?? {})}
                              </span>
                            ) : null}
                          </td>
                          <td className="py-3 pr-4">{formatBytes(v.file_size_bytes)}</td>
                          <td className="py-3 pr-4">
                            <span title={v.sha256}>{shortSha(v.sha256)}</span>
                          </td>
                          <td className="py-3 pr-4">{v.page_count ?? "—"}</td>
                          <td className="py-3 pr-4">
                            {v.extraction_status
                              ? (EXTRACTION_LABELS[v.extraction_status] ??
                                v.extraction_status)
                              : "—"}
                          </td>
                          <td className="py-3 pr-4">
                            {new Date(v.created_at).toLocaleDateString()}
                          </td>
                          <td className="py-3">
                            <span className="flex flex-wrap gap-2">
                              {viewable && contractId ? (
                                <Link
                                  href={`/contracts/${contractId}/documents/${v.id}`}
                                  className="text-primary hover:underline"
                                >
                                  Open
                                </Link>
                              ) : null}
                              <button
                                type="button"
                                className="text-primary hover:underline disabled:opacity-50"
                                disabled={busy === `download-${v.id}`}
                                onClick={() => void onDownload(v)}
                              >
                                Download
                              </button>
                              {failed ? (
                                <button
                                  type="button"
                                  className="text-primary hover:underline disabled:opacity-50"
                                  disabled={busy === `retry-${v.id}`}
                                  onClick={() => void onRetry(v)}
                                >
                                  Retry extraction
                                </button>
                              ) : null}
                            </span>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
                </div>
              )}
              {actionError ? (
                <p role="alert" className="mt-3 text-sm text-priority-high">
                  {actionError}
                </p>
              ) : null}
            </section>

            <section aria-labelledby="activity-heading" className="mt-10">
              <h2 id="activity-heading" className="text-lg font-semibold">
                Activity
              </h2>
              {state.events.length === 0 ? (
                <p className="mt-3 text-sm text-muted-foreground">
                  No activity yet.
                </p>
              ) : (
                <ul className="mt-3 space-y-2 text-sm">
                  {state.events.map((e) => (
                    <li key={e.id} className="flex gap-3">
                      <span className="text-muted-foreground">
                        {new Date(e.created_at).toLocaleString()}
                      </span>
                      <span>{e.event_type}</span>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <p className="mt-10 text-xs text-muted-foreground">
              PactScope extracts and organises contract text. It does not
              provide legal advice.
            </p>
          </div>
        ) : null}
      </main>
    </div>
  );
}
