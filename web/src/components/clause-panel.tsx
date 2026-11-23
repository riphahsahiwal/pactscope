"use client";

import { useEffect, useRef, useState } from "react";

import {
  ApiError,
  listAllClauses,
  type Clause,
  type DocumentPage,
} from "@/lib/api";

/**
 * Read-only clause panel (M2-C workstream C, founder §4).
 *
 * Lists a version's clauses in document order (by `ordinal`) from
 * the tenant-authorized clause API, with provisional labels and
 * confidence as words only — never probabilities. No editing, no
 * approve/reject, no reviewer UI of any kind.
 *
 * Highlight mechanism (documented honestly in docs/m2/09): the
 * highlight surface is the EXTRACTED TEXT, not the rendered PDF.
 * Clicking a clause moves the PDF viewer to `start_page` and marks
 * the clause active; the page's extracted text then shows the
 * clause's exact character range in a <mark> (see
 * `splitTextForClause`, used by the viewer page), and this panel
 * shows the clause's full stored text in a <mark> under "Exact
 * supporting text". No PDF text-layer highlight is claimed or
 * built — react-pdf renders the page as canvas/text and the panel
 * does not annotate it.
 */

export const CLAUSE_TYPE_LABELS: Record<string, string> = {
  definitions: "Definitions",
  confidentiality: "Confidentiality",
  term: "Term",
  termination: "Termination",
  renewal: "Renewal",
  payment: "Payment",
  delivery: "Delivery",
  warranties: "Warranties",
  liability_cap: "Liability cap",
  indemnity: "Indemnity",
  ip: "Intellectual property",
  governing_law: "Governing law",
  dispute_resolution: "Dispute resolution",
  assignment: "Assignment",
  force_majeure: "Force majeure",
  data_protection: "Data protection",
  non_solicitation: "Non-solicitation",
  notices: "Notices",
  entire_agreement: "Entire agreement",
  survival: "Survival",
  other: "Other",
};

export const CONFIDENCE_WORDS: Record<string, string> = {
  high: "High confidence",
  medium: "Medium confidence",
  low: "Low confidence",
};

export function clauseTypeLabel(clauseType: string): string {
  return CLAUSE_TYPE_LABELS[clauseType] ?? clauseType;
}

export function confidenceWord(confidence: string): string {
  return CONFIDENCE_WORDS[confidence] ?? confidence;
}

/** A clause is uncertain when its confidence is low or it fits no label. */
export function isUncertain(clause: Clause): boolean {
  return clause.classification_confidence === "low" || clause.clause_type === "other";
}

export function clauseTitle(clause: Clause): string {
  const label = clause.heading?.trim() || clauseTypeLabel(clause.clause_type);
  return clause.clause_number ? `${clause.clause_number} ${label}` : label;
}

/**
 * Page location as words. DOCX has one flowing page, so it never
 * shows an invented page number — not even "Page 1".
 */
export function clausePageLabel(clause: Clause, isDocx: boolean): string {
  if (isDocx) return "Flowing text";
  if (clause.end_page > clause.start_page) {
    return `Pages ${clause.start_page}–${clause.end_page}`;
  }
  return `Page ${clause.start_page}`;
}

// ---------------------------------------------------------------------------
// Exact-span helpers. The version-level concatenated text is the page
// rows joined in page order with a single "\n" separator — the same
// rule as backend `join_pages()` (docs/m2/01 §1). Clause
// `start_char`/`end_char` are offsets into that joined text, and
// `text_content` must equal the slice exactly.
// ---------------------------------------------------------------------------

/** Pages sorted by number, joined with a single "\n" between pages. */
export function joinPageTexts(pages: DocumentPage[]): string {
  const ordered = [...pages].sort((a, b) => a.page_number - b.page_number);
  return ordered.map((p) => p.text_content ?? "").join("\n");
}

/** Offset in the joined text at which each page's text starts. */
export function pageStartOffsets(pages: DocumentPage[]): Map<number, number> {
  const ordered = [...pages].sort((a, b) => a.page_number - b.page_number);
  const starts = new Map<number, number>();
  let offset = 0;
  ordered.forEach((p, index) => {
    if (index > 0) offset += 1; // the "\n" separator between pages
    starts.set(p.page_number, offset);
    offset += (p.text_content ?? "").length;
  });
  return starts;
}

/**
 * True when the stored span reconstructs exactly from the joined
 * page text: `joined[start_char:end_char] === text_content`.
 * A clause that fails this check is never trusted as evidence.
 */
export function verifyClauseSpan(
  pages: DocumentPage[],
  clause: Clause,
): boolean {
  const joined = joinPageTexts(pages);
  if (
    clause.start_char < 0 ||
    clause.end_char > joined.length ||
    clause.start_char > clause.end_char
  ) {
    return false;
  }
  return joined.slice(clause.start_char, clause.end_char) === clause.text_content;
}

export interface TextSegment {
  text: string;
  highlighted: boolean;
}

/**
 * Split one page's text into highlighted / plain segments for a
 * clause. `pageStart` is the page's offset in the joined text (from
 * `pageStartOffsets`). The highlighted segments, joined, equal the
 * clause's portion of this page — and across all pages they cover,
 * exactly `text_content` (up to the "\n" separators, which belong to
 * the join, not to any page). Returns a single plain segment when
 * the clause does not touch this page.
 */
export function splitTextForClause(
  pageText: string,
  pageStart: number,
  clause: Clause,
): TextSegment[] {
  const localStart = Math.max(0, clause.start_char - pageStart);
  const localEnd = Math.min(pageText.length, clause.end_char - pageStart);
  if (localStart >= localEnd) {
    return pageText ? [{ text: pageText, highlighted: false }] : [];
  }
  const segments: TextSegment[] = [];
  if (localStart > 0) {
    segments.push({ text: pageText.slice(0, localStart), highlighted: false });
  }
  segments.push({
    text: pageText.slice(localStart, localEnd),
    highlighted: true,
  });
  if (localEnd < pageText.length) {
    segments.push({ text: pageText.slice(localEnd), highlighted: false });
  }
  return segments;
}

type PanelState =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; clauses: Clause[] };

export function ClausePanel({
  token,
  versionId,
  isDocx,
  pages,
  activeClauseId,
  onSelectClause,
  onShowInText,
}: {
  token: string;
  versionId: string;
  isDocx: boolean;
  pages: DocumentPage[];
  activeClauseId: string | null;
  onSelectClause: (clause: Clause) => void;
  onShowInText: (clause: Clause) => void;
}) {
  const [state, setState] = useState<PanelState>({ kind: "loading" });
  const [announcement, setAnnouncement] = useState("");
  const listRef = useRef<HTMLUListElement | null>(null);

  useEffect(() => {
    let cancelled = false;
    setState({ kind: "loading" });
    listAllClauses(token, versionId)
      .then((clauses) => {
        if (!cancelled) setState({ kind: "ready", clauses });
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        // A 404 here means the version is not visible to this caller
        // (including another tenant's version): say so in plain
        // words and render no clauses — never leak foreign text.
        if (err instanceof ApiError && err.status === 404) {
          setState({
            kind: "error",
            message: "Clauses are not available for this document.",
          });
        } else if (err instanceof ApiError) {
          setState({ kind: "error", message: err.message });
        } else {
          setState({
            kind: "error",
            message: "Could not load the clauses. Check the connection and try again.",
          });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [token, versionId]);

  const clauses =
    state.kind === "ready"
      ? [...state.clauses].sort((a, b) => a.ordinal - b.ordinal)
      : [];
  const activeClause =
    clauses.find((c) => c.id === activeClauseId) ?? null;

  // Announce navigation results for screen readers.
  useEffect(() => {
    if (!activeClause) return;
    setAnnouncement(
      `Showing ${clauseTitle(activeClause)}, ${clauseTypeLabel(activeClause.clause_type)}, ` +
        `${confidenceWord(activeClause.classification_confidence)}, ` +
        `${clausePageLabel(activeClause, isDocx)}.`,
    );
  }, [activeClause, isDocx]);

  function onListKeyDown(event: React.KeyboardEvent<HTMLUListElement>) {
    if (
      event.key !== "ArrowDown" &&
      event.key !== "ArrowUp" &&
      event.key !== "Home" &&
      event.key !== "End"
    ) {
      return;
    }
    const buttons = Array.from(
      event.currentTarget.querySelectorAll<HTMLButtonElement>(
        "button[data-clause-item]",
      ),
    );
    const index = buttons.indexOf(document.activeElement as HTMLButtonElement);
    if (index === -1) return;
    event.preventDefault();
    let next = index;
    if (event.key === "ArrowDown") next = Math.min(buttons.length - 1, index + 1);
    if (event.key === "ArrowUp") next = Math.max(0, index - 1);
    if (event.key === "Home") next = 0;
    if (event.key === "End") next = buttons.length - 1;
    buttons[next]?.focus();
  }

  return (
    <section aria-label="Clauses" className="min-w-0">
      <h2 className="text-lg font-semibold">Clauses</h2>
      <p className="mt-1 text-xs text-muted-foreground">
        Clauses are listed in document order. Select one to go to its
        source page and see its exact supporting text.
      </p>

      {state.kind === "loading" ? (
        <p className="mt-3 text-sm text-muted-foreground" role="status">
          Loading clauses…
        </p>
      ) : null}

      {state.kind === "error" ? (
        <p role="alert" className="mt-3 text-sm text-priority-high">
          {state.message}
        </p>
      ) : null}

      {state.kind === "ready" && clauses.length === 0 ? (
        <p className="mt-3 text-sm text-muted-foreground">
          No clauses yet for this document version. Clauses appear here
          after the document has been segmented.
        </p>
      ) : null}

      {state.kind === "ready" && clauses.length > 0 ? (
        <ul
          ref={listRef}
          onKeyDown={onListKeyDown}
          className="mt-3 space-y-2"
          aria-label="Clause list"
        >
          {clauses.map((clause) => {
            const uncertain = isUncertain(clause);
            const active = clause.id === activeClauseId;
            const spanOk = verifyClauseSpan(pages, clause);
            return (
              <li key={clause.id}>
                <button
                  type="button"
                  data-clause-item
                  onClick={() => onSelectClause(clause)}
                  aria-current={active}
                  aria-describedby={
                    uncertain ? `uncertain-${clause.id}` : undefined
                  }
                  className={`w-full rounded-md border px-3 py-2 text-left text-sm focus-visible:outline-2 focus-visible:outline-ring ${
                    active
                      ? "border-primary bg-surface-raised"
                      : "border-border bg-surface"
                  } ${uncertain ? "border-dashed border-priority-medium" : ""}`}
                >
                  <span className="flex flex-wrap items-baseline justify-between gap-2">
                    <span className="font-medium">{clauseTitle(clause)}</span>
                    <span className="text-xs text-muted-foreground">
                      {clausePageLabel(clause, isDocx)}
                    </span>
                  </span>
                  <span className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
                    <span>{clauseTypeLabel(clause.clause_type)}</span>
                    <span>
                      {confidenceWord(clause.classification_confidence)}
                    </span>
                    {uncertain ? (
                      <span className="font-medium text-priority-medium">
                        Uncertain
                      </span>
                    ) : null}
                  </span>
                  {uncertain ? (
                    <span
                      id={`uncertain-${clause.id}`}
                      className="mt-1 block text-xs"
                    >
                      {clause.clause_type === "other"
                        ? "Other — this clause fits no label in the provisional taxonomy. "
                        : ""}
                      {clause.classification_confidence === "low"
                        ? "Uncertain — the boundary or label for this clause is unclear."
                        : ""}
                    </span>
                  ) : null}
                  {/* PQ-06 — the classifier's runner-up label, only
                      when the API returned one. An alternative
                      classifier label only: never a finding, never
                      verified evidence, and never a second
                      candidate. NULL (or absent) renders nothing —
                      not every clause has a meaningful alternative,
                      and a missing rival says nothing about whether
                      the label is unambiguous. Provenance is the
                      clause's own classifier version. */}
                  {clause.secondary_candidate ? (
                    <span className="mt-1 block text-xs text-muted-foreground">
                      Also considered:{" "}
                      {clauseTypeLabel(clause.secondary_candidate)} (
                      {clause.secondary_candidate}) · Alternative
                      classifier label only; not a finding or verified
                      evidence · Classifier {clause.classifier_version}
                    </span>
                  ) : null}
                  {!spanOk && pages.length > 0 ? (
                    <span className="mt-1 block text-xs text-priority-high">
                      The stored text for this clause does not match the
                      document text, so its exact span cannot be shown.
                    </span>
                  ) : null}
                </button>
              </li>
            );
          })}
        </ul>
      ) : null}

      {activeClause ? (
        <div className="mt-6">
          <h3 className="text-sm font-semibold">
            Exact supporting text — {clauseTitle(activeClause)}
          </h3>
          <p className="mt-1 text-xs text-muted-foreground">
            This is the exact text stored for this clause. The same range
            is marked in the extracted text below the document.
          </p>
          <div className="mt-2 overflow-auto whitespace-pre-wrap rounded-md border border-border bg-surface p-3 text-sm leading-relaxed">
            <mark className="bg-highlight-evidence">
              {activeClause.text_content}
            </mark>
          </div>
          <button
            type="button"
            onClick={() => onShowInText(activeClause)}
            className="mt-2 inline-flex h-9 items-center rounded-md border border-border bg-surface px-4 text-sm font-medium hover:bg-surface-raised focus-visible:outline-2 focus-visible:outline-ring"
          >
            Show in text
          </button>
        </div>
      ) : null}

      {/* Navigation result, announced to screen readers. */}
      <p aria-live="polite" className="sr-only">
        {announcement}
      </p>

      <div className="mt-6 space-y-1 border-t border-border pt-4 text-xs text-muted-foreground">
        <p>
          PactScope extracts and organises contract text. It does not
          provide legal advice.
        </p>
        <p>
          Clause labels use a provisional taxonomy that has not been
          reviewed by a legal expert.
        </p>
      </div>
    </section>
  );
}
