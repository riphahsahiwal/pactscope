"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import {
  ApiError,
  failureReason,
  getVersion,
  isTerminalStatus,
  retryExtraction,
  type DocumentVersion,
} from "@/lib/api";

const POLL_FAST_MS = 2000;
const POLL_SLOW_MS = 5000;
const SLOW_AFTER_MS = 30_000;
const GIVE_UP_MS = 5 * 60_000;

/**
 * Upload progress and processing states (doc 05 §4). Polls
 * GET /documents/{id} every 2 s (5 s after 30 s) until the status is
 * terminal. Polling stops on unmount and after 5 minutes without a
 * terminal status. Status changes are announced via aria-live.
 */
export function UploadProgress({
  token,
  versionId,
  contractId,
  onTerminal,
}: {
  token: string;
  versionId: string;
  contractId: string;
  onTerminal?: (version: DocumentVersion) => void;
}) {
  const [version, setVersion] = useState<DocumentVersion | null>(null);
  const [pollError, setPollError] = useState<string | null>(null);
  const [gaveUp, setGaveUp] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [epoch, setEpoch] = useState(0);
  const startedAt = useRef(Date.now());
  const onTerminalRef = useRef(onTerminal);
  onTerminalRef.current = onTerminal;

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function poll() {
      if (stopped) return;
      try {
        const next = await getVersion(token, versionId);
        if (stopped) return;
        setVersion(next);
        setPollError(null);
        if (isTerminalStatus(next.extraction_status)) {
          onTerminalRef.current?.(next);
          return;
        }
      } catch (err) {
        if (stopped) return;
        setPollError(
          err instanceof ApiError ? err.message : "Could not check status — retrying…",
        );
      }
      const elapsed = Date.now() - startedAt.current;
      if (elapsed >= GIVE_UP_MS) {
        setGaveUp(true);
        return;
      }
      timer = setTimeout(poll, elapsed >= SLOW_AFTER_MS ? POLL_SLOW_MS : POLL_FAST_MS);
    }

    void poll();
    return () => {
      stopped = true;
      if (timer) clearTimeout(timer);
    };
    // epoch restarts polling after a retry (the loop exits on a
    // terminal status, so a retry needs a fresh loop).
  }, [token, versionId, epoch]);

  async function onRetry() {
    setRetrying(true);
    try {
      const next = await retryExtraction(token, versionId);
      setVersion(next);
      setGaveUp(false);
      startedAt.current = Date.now();
      setEpoch((e) => e + 1);
    } catch (err) {
      setPollError(
        err instanceof ApiError ? err.message : "Retry failed. Try again.",
      );
    } finally {
      setRetrying(false);
    }
  }

  const status = version?.extraction_status ?? null;
  const pageCount = version?.page_count ?? null;
  const warnings = (version?.extraction_metadata?.warnings ?? {}) as Record<string, number>;
  const warnedPages = Object.values(warnings).reduce((a, b) => a + b, 0);

  return (
    <div className="rounded-lg border border-border bg-surface p-4" aria-live="polite">
      <ol className="flex flex-wrap items-center gap-2 text-sm">
        <li>
          <span className="font-medium">Uploaded ✓</span>
        </li>
        <li aria-hidden>→</li>
        <li>
          {status === "ready" || status === "partial" ? (
            <span className="font-medium">Extraction complete ✓</span>
          ) : status === "failed" ? (
            <span className="font-medium text-priority-high">Extraction failed</span>
          ) : status === "processing" ? (
            <span className="font-medium">Extracting (current)</span>
          ) : (
            <span className="font-medium">Queued (current)</span>
          )}
        </li>
      </ol>

      {status === "queued" ? (
        <p className="mt-3 text-sm text-muted-foreground">
          Waiting to start extraction.
        </p>
      ) : null}
      {status === "processing" ? (
        <p className="mt-3 text-sm text-muted-foreground">
          Extracting text…
          <span className="block text-xs">
            You can leave this page; extraction continues.
          </span>
        </p>
      ) : null}
      {status === "ready" ? (
        <p className="mt-3 text-sm">
          Extraction complete — {pageCount ?? 0}{" "}
          {pageCount === 1 ? "page" : "pages"} ready.
        </p>
      ) : null}
      {status === "partial" ? (
        <p className="mt-3 text-sm">
          Extraction finished with warnings — {warnedPages} of {pageCount ?? 0}{" "}
          pages have limited or no text.
        </p>
      ) : null}
      {status === "failed" ? (
        <div className="mt-3">
          <p role="alert" className="text-sm font-medium text-priority-high">
            Extraction failed:{" "}
            {failureReason(version?.extraction_metadata ?? {})}
          </p>
          <div className="mt-3 flex gap-2">
            <Button type="button" onClick={onRetry} disabled={retrying}>
              {retrying ? "Retrying…" : "Retry extraction"}
            </Button>
          </div>
          <p className="mt-2 text-xs text-muted-foreground">
            Retry uses the same stored file — no re-upload needed. The failed
            version stays listed as history.
          </p>
        </div>
      ) : null}

      {pollError && status !== "failed" ? (
        <p className="mt-3 text-xs text-muted-foreground">{pollError}</p>
      ) : null}

      {gaveUp && !isTerminalStatus(status) ? (
        <div className="mt-3">
          <p className="text-sm">
            Still processing — this is taking longer than expected. You can
            leave this page; extraction continues.
          </p>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            className="mt-2"
            onClick={() => {
              setGaveUp(false);
              startedAt.current = Date.now();
              void getVersion(token, versionId).then(setVersion).catch(() => {});
            }}
          >
            Refresh status
          </Button>
        </div>
      ) : null}

      {(status === "ready" || status === "partial") && version ? (
        <Link
          href={`/contracts/${contractId}/documents/${version.id}`}
          className="mt-4 inline-flex h-9 items-center rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground hover:opacity-90"
        >
          Open document
        </Link>
      ) : null}
    </div>
  );
}
