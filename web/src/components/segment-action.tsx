"use client";

import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  ApiError,
  listAllClauses,
  segmentDocument,
  type SegmentResult,
} from "@/lib/api";

/**
 * Segment clauses action (M3-A workstream E).
 *
 * A controlled, user-facing trigger for the existing authorized
 * endpoint `POST /documents/{id}/segment` (via `segmentDocument`
 * in `lib/api.ts` — no new endpoint). It lives in the viewer page
 * directly above the read-only clause panel, NOT inside the panel:
 * the panel stays a read-only inspection surface (M2-C), while this
 * is a version-level mutation, so the two concerns stay separate.
 * After a successful segmentation the page remounts the panel
 * (via `onSegmented` → a new `key`), which refetches the clause
 * list — the old clause IDs no longer exist, so a remount is the
 * correct refresh, not a patch of the old list.
 *
 * States: idle → confirming (only when a segmentation already
 * exists) → processing → success | error (with retry). The
 * confirm step is a real user gesture — an inline `alertdialog`
 * with its own buttons — never `window.confirm`. There is no
 * dialog component in the tree (only `ui/button`), so the
 * alertdialog is built from plain buttons with focus management.
 */

export function segmentErrorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    switch (err.status) {
      case 401:
        return "Your session has expired. Sign in again and try again.";
      case 404:
        return "This document is no longer available. It may have been removed, or you may no longer have access to it.";
      case 409:
        // The server message is already plain language
        // ("Only a ready or partially extracted document version
        // can be segmented."); reuse it rather than inventing a
        // paraphrase that could drift from the server rule.
        return (
          err.message ||
          "This document is not ready to be segmented yet. Only a document whose text extraction finished can be segmented."
        );
      case 429:
        return "Too many requests. Wait a little while and try again.";
      case 0:
        return "Could not reach the local API. Check the connection and try again.";
      default:
        return (
          err.message || "Segmentation failed. Try again."
        );
    }
  }
  if (err instanceof Error && err.message === "Failed to fetch") {
    return "Could not reach the local API. Check the connection and try again.";
  }
  return "Segmentation failed. Try again.";
}

type ActionState =
  | { kind: "idle" }
  | { kind: "confirming" }
  | { kind: "processing" }
  | { kind: "success"; result: SegmentResult }
  | { kind: "error"; message: string };

export function SegmentAction({
  token,
  versionId,
  onSegmented,
}: {
  token: string;
  versionId: string;
  onSegmented: () => void;
}) {
  // Whether a segmentation already exists. Unknown until the
  // clause list answers: the button stays disabled meanwhile so a
  // first click can never skip a required confirm step. A failed
  // count fetch (other than 404) falls back to "exists" — the safe
  // direction, an extra confirm click rather than a silent replace.
  // A 404 means the version is not visible to this caller at all
  // (including another tenant's version): render nothing.
  const [hasExisting, setHasExisting] = useState<boolean | null>(null);
  const [notVisible, setNotVisible] = useState(false);
  const [state, setState] = useState<ActionState>({ kind: "idle" });
  const inFlight = useRef(false);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const cancelRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    let cancelled = false;
    listAllClauses(token, versionId)
      .then((clauses) => {
        if (!cancelled) setHasExisting(clauses.length > 0);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 404) {
          setNotVisible(true);
        } else {
          setHasExisting(true);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [token, versionId]);

  // Focus the safe action (Cancel) when the confirm dialog opens,
  // and return focus to the trigger when it closes.
  useEffect(() => {
    if (state.kind === "confirming") {
      cancelRef.current?.focus();
    }
  }, [state.kind]);

  function closeConfirm() {
    setState({ kind: "idle" });
    triggerRef.current?.focus();
  }

  function onConfirmKeyDown(event: React.KeyboardEvent) {
    if (event.key === "Escape") {
      event.preventDefault();
      closeConfirm();
    }
  }

  async function runSegment() {
    // Double-click / double-activation guard: the button is
    // disabled during processing, but a second activation can still
    // arrive before React re-renders — the ref closes that race.
    if (inFlight.current) return;
    inFlight.current = true;
    setState({ kind: "processing" });
    try {
      const result = await segmentDocument(token, versionId);
      setHasExisting(result.clause_count > 0);
      setState({ kind: "success", result });
      onSegmented();
    } catch (err: unknown) {
      setState({ kind: "error", message: segmentErrorMessage(err) });
    } finally {
      inFlight.current = false;
    }
  }

  function onTrigger() {
    if (state.kind === "processing") return;
    if (hasExisting) {
      setState({ kind: "confirming" });
    } else {
      void runSegment();
    }
  }

  if (notVisible) return null;

  const busy = state.kind === "processing";
  const checking = hasExisting === null;

  return (
    <section aria-label="Segmentation" className="min-w-0">
      <h2 className="text-lg font-semibold">Segmentation</h2>
      <p className="mt-1 text-sm text-muted-foreground">
        {hasExisting
          ? "This document already has a segmentation. Segmenting again replaces it with a fresh one."
          : "Split this document into clauses so they can be listed and inspected below."}
      </p>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button
          type="button"
          ref={triggerRef}
          disabled={busy || checking}
          onClick={onTrigger}
          aria-describedby="segment-action-hint"
        >
          {busy
            ? "Segmenting…"
            : checking
              ? "Checking clauses…"
              : "Segment clauses"}
        </Button>
        {state.kind === "error" ? (
          <Button
            type="button"
            variant="secondary"
            disabled={busy}
            onClick={() => void runSegment()}
          >
            Retry segmentation
          </Button>
        ) : null}
      </div>
      <p id="segment-action-hint" className="mt-2 text-xs text-muted-foreground">
        Segmentation reads the extracted text and lists the clauses
        it finds. It does not change the document itself.
      </p>

      {state.kind === "confirming" ? (
        <div
          role="alertdialog"
          aria-labelledby="segment-confirm-title"
          aria-describedby="segment-confirm-body"
          onKeyDown={onConfirmKeyDown}
          className="mt-4 max-w-full rounded-md border border-priority-medium bg-surface p-4"
        >
          <h3 id="segment-confirm-title" className="text-sm font-semibold">
            Replace the existing segmentation?
          </h3>
          <p id="segment-confirm-body" className="mt-1 text-sm">
            This document already has a segmentation. Segmenting again
            will replace it: the current clauses will be deleted and
            replaced with a fresh set, including new clause IDs. Any
            previously verified evidence that refers to the old clause
            IDs will become stale and will need to be checked again.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <Button
              type="button"
              variant="danger"
              onClick={() => void runSegment()}
            >
              Replace clauses
            </Button>
            <Button
              type="button"
              variant="secondary"
              ref={cancelRef}
              onClick={closeConfirm}
            >
              Cancel
            </Button>
          </div>
        </div>
      ) : null}

      {/* Status changes are announced to screen readers. */}
      <div aria-live="polite">
        {state.kind === "processing" ? (
          <p className="mt-3 text-sm text-muted-foreground" role="status">
            Segmenting clauses…
          </p>
        ) : null}

        {state.kind === "success" ? (
          <p className="mt-3 text-sm" role="status">
            Segmented {state.result.clause_count}{" "}
            {state.result.clause_count === 1 ? "clause" : "clauses"} using{" "}
            {state.result.classifier_version}. The clause list below has
            been refreshed.
          </p>
        ) : null}

        {state.kind === "error" ? (
          <p role="alert" className="mt-3 text-sm text-priority-high">
            {state.message}
          </p>
        ) : null}
      </div>
    </section>
  );
}
