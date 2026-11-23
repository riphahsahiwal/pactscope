"use client";

import { useEffect, useState } from "react";

import { API_BASE_URL, ApiError } from "@/lib/api";

/**
 * Segmentation-quality warning (M3-C workstream D, docs/m3/29).
 *
 * Renders the deterministic, non-legal segmentation-quality
 * diagnostic (`GET /documents/{id}/segmentation-quality`) in the
 * document viewer, directly above the clause panel. When the
 * quality band is NOT `ok`, the warning states in plain words that
 * the document's structure could not be fully resolved and some
 * provisions may not have been identified — with the specific
 * signals found (e.g. "3 long unbroken sections", "1 heading with
 * a single clause beneath it") — never a bare verdict, never a
 * completeness percentage, and never a legal conclusion.
 *
 * The point of the warning: a version with ZERO risk candidates
 * AND a non-`ok` diagnostic must never look like a confident
 * empty risk result. This component renders independently of the
 * candidates panel, so the warning is present whenever the
 * diagnostic is uncertain, whatever the candidate list says.
 *
 * States: loading (a short status line) → `ok` (renders nothing)
 * → `uncertain` / `incomplete-signals` (the warning) → load error
 * (a neutral "structure check unavailable" state, PQ-02: the
 * check must never disappear silently, and a failed fetch must
 * never be rendered as a warning or as a passing check — the
 * reviewer is told the quality could not be verified).
 *
 * The fetch lives here, not in `lib/api.ts`: this workstream owns
 * the component and the viewer wiring only, so the component uses
 * the public `API_BASE_URL` / `ApiError` exports and the same
 * error-envelope shape the client uses.
 */

export interface SegmentationQualityEvidence {
  clause_ordinal: number | null;
  page: number | null;
  start_char: number | null;
  detail: string;
}

export interface SegmentationQualitySignal {
  signal: string;
  title: string;
  detail: string;
  count: number;
  evidence: SegmentationQualityEvidence[];
  note: string | null;
}

export interface SegmentationQuality {
  document_version_id: string;
  classifier_version: string | null;
  clause_count: number;
  quality_band: string;
  limitation_statement: string;
  signals: SegmentationQualitySignal[];
  heading_line_count: number;
}

export async function fetchSegmentationQuality(
  token: string,
  versionId: string,
): Promise<SegmentationQuality> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/documents/${versionId}/segmentation-quality`,
    { headers: { Authorization: `Bearer ${token}` } },
  );
  const body = (await response.json()) as {
    error?: { code?: string; message?: string };
  } & SegmentationQuality;
  if (!response.ok) {
    throw new ApiError(
      response.status,
      body.error?.code ?? "UNKNOWN_ERROR",
      body.error?.message ?? `Request failed with status ${response.status}`,
    );
  }
  return body as SegmentationQuality;
}

/** Plain-language summary of one signal finding, with its count. */
export function signalSummary(signal: SegmentationQualitySignal): string {
  const n = signal.count;
  const plural = (one: string, many: string) => (n === 1 ? one : many);
  switch (signal.signal) {
    case "U1":
      return `${n} ${plural(
        "sentence joint inside a clause that may hide a merged provision",
        "sentence joints inside clauses that may hide merged provisions",
      )}`;
    case "U2":
      return `${n} ${plural("long unbroken section", "long unbroken sections")}`;
    case "U3":
      return `${n} ${plural(
        "heading with a single clause beneath it",
        "headings with a single clause beneath them",
      )}`;
    case "U4":
      return `${n} ${plural(
        "heading-shaped line that produced no clause",
        "heading-shaped lines that produced no clause",
      )}`;
    case "U5":
      return `${n} ${plural(
        "clause spanning a page break",
        "clauses spanning a page break",
      )}`;
    case "U6":
      return `${n} ${plural(
        "ambiguous section kept whole",
        "ambiguous sections kept whole",
      )}`;
    case "U7":
      return `${n} ${plural(
        "possible heading the segmenter declined to split on",
        "possible headings the segmenter declined to split on",
      )}`;
    case "U8":
      return `${n} ${plural(
        "unclassified multi-sentence section",
        "unclassified multi-sentence sections",
      )}`;
    case "U9":
      return `${n} ${plural(
        "heading-like block that produced no clause",
        "heading-like blocks that produced no clause",
      )}`;
    case "U10":
      return `${n} ${plural(
        "paragraph kept together by the same-label guard",
        "paragraphs kept together by the same-label guard",
      )}`;
    default:
      return `${n} ${signal.title}`;
  }
}

/** Heading for the warning, per band. */
export function warningHeading(qualityBand: string): string {
  if (qualityBand === "incomplete-signals") {
    return "This document has not been segmented yet";
  }
  return "The structure of this document could not be fully resolved";
}

/** One evidence line in words: clause ordinal, page, detail. */
export function evidenceLabel(evidence: SegmentationQualityEvidence): string {
  const parts: string[] = [];
  if (evidence.clause_ordinal !== null && evidence.clause_ordinal !== undefined) {
    parts.push(`Clause ${evidence.clause_ordinal + 1}`);
  }
  if (evidence.page !== null && evidence.page !== undefined) {
    parts.push(`Page ${evidence.page}`);
  }
  if (evidence.detail) {
    parts.push(evidence.detail);
  }
  return parts.join(" · ") || "No location recorded";
}

type PanelState =
  | { kind: "loading" }
  | { kind: "error" }
  | { kind: "ready"; quality: SegmentationQuality };

export function SegmentationQualityWarning({
  token,
  versionId,
}: {
  token: string;
  versionId: string;
}) {
  const [state, setState] = useState<PanelState>({ kind: "loading" });
  const [detailsOpen, setDetailsOpen] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setState({ kind: "loading" });
    fetchSegmentationQuality(token, versionId)
      .then((quality) => {
        if (!cancelled) setState({ kind: "ready", quality });
      })
      .catch(() => {
        if (!cancelled) setState({ kind: "error" });
      });
    return () => {
      cancelled = true;
    };
  }, [token, versionId]);

  if (state.kind === "loading") {
    return (
      <p className="text-sm text-muted-foreground" role="status">
        Checking document structure…
      </p>
    );
  }

  // Load error (PQ-02): a neutral unavailable state, not silence
  // and not a warning. No structural signal was observed — the
  // check itself could not run — so nothing here claims the
  // structure is sound or unsound. An `ok` band still renders
  // nothing — there is no warning to show.
  if (state.kind === "error") {
    return (
      <section
        aria-label="Document structure check unavailable"
        aria-live="polite"
        className="min-w-0 rounded-md border border-border bg-surface p-4"
      >
        <h2 className="text-sm font-semibold break-words">
          Structure check unavailable
        </h2>
        <p className="mt-1 text-sm break-words">
          Structure check unavailable. The document&apos;s segmentation
          quality could not be verified.
        </p>
        <p className="mt-1 text-sm text-muted-foreground break-words">
          No structural warning is shown because the check did not
          run — the absence of a warning here is not evidence that
          the document&apos;s structure was fully resolved. Review the
          document text directly.
        </p>
      </section>
    );
  }
  if (state.quality.quality_band === "ok") return null;

  const quality = state.quality;
  const found = quality.signals.filter((s) => s.count > 0);
  const notes = quality.signals.filter((s) => s.note);
  const detailsId = `segmentation-quality-details-${versionId}`;

  return (
    <section
      aria-label="Document structure warning"
      aria-live="polite"
      className="min-w-0 rounded-md border border-priority-medium bg-surface p-4"
    >
      <h2 className="text-sm font-semibold break-words">
        {warningHeading(quality.quality_band)}
      </h2>
      <p className="mt-1 text-sm break-words">{quality.limitation_statement}</p>

      {found.length > 0 ? (
        <div className="mt-3">
          <p className="text-sm font-medium">What was found:</p>
          <ul className="mt-1 list-disc space-y-1 pl-5 text-sm break-words">
            {found.map((signal) => (
              <li key={signal.signal}>{signalSummary(signal)}</li>
            ))}
          </ul>
        </div>
      ) : null}

      {found.some((s) => s.evidence.length > 0) || notes.length > 0 ? (
        <div className="mt-3">
          <button
            type="button"
            aria-expanded={detailsOpen}
            aria-controls={detailsId}
            onClick={() => setDetailsOpen((open) => !open)}
            className="inline-flex h-9 items-center rounded-md border border-border bg-surface px-4 text-sm font-medium hover:bg-surface-raised focus-visible:outline-2 focus-visible:outline-ring"
          >
            {detailsOpen ? "Hide details" : "Show details"}
          </button>
          {detailsOpen ? (
            <div id={detailsId} className="mt-3 space-y-3">
              {found
                .filter((s) => s.evidence.length > 0)
                .map((signal) => (
                  <div key={signal.signal} className="min-w-0">
                    <p className="text-sm font-medium break-words">{signal.title}</p>
                    <ul className="mt-1 list-disc space-y-1 pl-5 text-sm break-words">
                      {signal.evidence.map((ev, i) => (
                        <li key={i}>{evidenceLabel(ev)}</li>
                      ))}
                    </ul>
                  </div>
                ))}
              {notes.map((signal) => (
                <p
                  key={`note-${signal.signal}`}
                  className="text-xs text-muted-foreground break-words"
                >
                  {signal.signal}: {signal.note}
                </p>
              ))}
            </div>
          ) : null}
        </div>
      ) : null}

      <p className="mt-3 text-xs text-muted-foreground break-words">
        Segmentation quality is a structural check, not a legal
        assessment. Classifier version:{" "}
        {quality.classifier_version ?? "not segmented yet"} · Clauses:{" "}
        {quality.clause_count}
      </p>
    </section>
  );
}
