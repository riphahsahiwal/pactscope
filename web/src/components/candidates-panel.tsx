"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  ApiError,
  analyzeContract,
  getAnalysisRun,
  getRunOutcomes,
  listAllClauses,
  listAllFindings,
  type AnalysisRun,
  type EvidenceSpan,
  type RiskFinding,
  type RunOutcomes,
} from "@/lib/api";

/**
 * Read-only risk-candidate panel (M3-B workstream E).
 *
 * Lists the current document version's potential issues from the
 * tenant-authorized findings API, with the provisional warning
 * banner, the draft disclaimer, and the run-diagnostics block.
 * Candidates are review prompts, not verdicts: severity is always
 * shown as the API's `review_priority` text ("Review priority:
 * <label>"), never as a bare score and never by colour alone.
 *
 * What this panel never does (founder §8, docs/m3/13): no
 * approve/reject, no export, no graph, no reviewer decisions of
 * any kind. The only action is "Analyze for potential issues",
 * which runs the synchronous analysis endpoint and refreshes this
 * list with the new run's candidates.
 *
 * Findings are contract-scoped server-side and exclude
 * stale/invalidated candidates by default; this panel filters the
 * returned list to the current document version client-side (the
 * list endpoint has no version filter) and never re-adds a stale
 * finding. After a re-segmentation the viewer page remounts this
 * panel (new `key`), so the list is refetched from scratch — the
 * old candidates are gone from the current list by construction.
 *
 * States mirror the Segment action pattern: idle → confirming
 * (always, before a run) → processing → success | error (with
 * retry). The run is synchronous — the POST returns the completed
 * run, so this panel never polls. Re-running the same version
 * with the same rule set returns the existing run (idempotent —
 * no duplicate candidates).
 */

export const RISK_CATEGORY_LABELS: Record<string, string> = {
  liability_cap: "Liability cap",
  indemnity_scope: "Indemnity scope",
  termination_rights: "Termination rights",
  auto_renewal: "Auto-renewal",
  payment_terms: "Payment terms",
  confidentiality_survival: "Confidentiality survival",
  ip_ownership: "IP ownership",
  governing_law: "Governing law / jurisdiction",
  limitation_period: "Limitation / notice periods",
  change_of_control: "Change of control / assignment",
  missing_provision: "Missing provision (dormant)",
};

export function riskCategoryLabel(category: string): string {
  return RISK_CATEGORY_LABELS[category] ?? category;
}

/** Severity text, always with its label — never colour-only. */
export function reviewPriorityText(finding: RiskFinding): string {
  return finding.review_priority?.trim() || `Review priority: ${finding.severity}`;
}

/**
 * Evidence location as words. DOCX has one flowing page, so it
 * never shows an invented page number — not even "Page 1" (same
 * rule as the clause panel).
 */
export function evidencePageLabel(span: EvidenceSpan, isDocx: boolean): string {
  if (isDocx) return "Flowing text";
  if (span.end_page > span.page_number) {
    return `Pages ${span.page_number}–${span.end_page}`;
  }
  return `Page ${span.page_number}`;
}

/** Severity → existing priority token (text label always present). */
function severityClass(severity: string): string {
  switch (severity) {
    case "critical":
    case "high":
      return "text-priority-high";
    case "medium":
      return "text-priority-medium";
    case "low":
      return "text-priority-low";
    default:
      return "text-muted-foreground";
  }
}

export function analyzeErrorMessage(err: unknown): {
  code: string;
  message: string;
} {
  if (err instanceof ApiError) {
    switch (err.status) {
      case 401:
        return {
          code: err.code,
          message: "Your session has expired. Sign in again and try again.",
        };
      case 404:
        return {
          code: err.code,
          message:
            "This document is no longer available. It may have been removed, or you may no longer have access to it.",
        };
      case 409:
        // The server message is already plain language
        // ("The document version has not been segmented."); reuse
        // it rather than inventing a paraphrase — and keep the
        // code visible, so the caller can see which precondition
        // refused the run.
        return {
          code: err.code,
          message:
            err.message ||
            "This document has not been segmented yet. Only a segmented document version can be analysed.",
        };
      case 422:
        return {
          code: err.code,
          message:
            err.message || "This version cannot be analysed as requested.",
        };
      case 429:
        return {
          code: err.code,
          message: "Too many requests. Wait a little while and try again.",
        };
      case 0:
        return {
          code: err.code,
          message: "Could not reach the local API. Check the connection and try again.",
        };
      default:
        return {
          code: err.code,
          message: err.message || "Analysis failed. Try again.",
        };
    }
  }
  if (err instanceof Error && err.message === "Failed to fetch") {
    return {
      code: "NETWORK_ERROR",
      message: "Could not reach the local API. Check the connection and try again.",
    };
  }
  return { code: "UNKNOWN_ERROR", message: "Analysis failed. Try again." };
}

type PanelState =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | {
      kind: "ready";
      findings: RiskFinding[];
      disclaimer: string;
      disclaimerFull: string;
      disclaimerProvisional: boolean;
    };

type ActionState =
  | { kind: "idle" }
  | { kind: "confirming" }
  | { kind: "processing" }
  | {
      kind: "success";
      run: AnalysisRun;
      candidateCount: number;
      abstentions: number | null;
      rejectedVerification: number | null;
      isRepeat: boolean;
    }
  | { kind: "error"; code: string; message: string };

interface PerCategoryCounts {
  candidates: number;
  abstentions: number;
  rejected_verification: number;
}

function readSummaryCount(
  summary: Record<string, unknown>,
  key: string,
): number | null {
  const value = summary[key];
  return typeof value === "number" ? value : null;
}

function readPerCategory(
  summary: Record<string, unknown>,
): Record<string, PerCategoryCounts> {
  const raw = summary["per_category"];
  if (typeof raw !== "object" || raw === null) return {};
  const out: Record<string, PerCategoryCounts> = {};
  for (const [category, counts] of Object.entries(
    raw as Record<string, unknown>,
  )) {
    if (typeof counts !== "object" || counts === null) continue;
    const c = counts as Record<string, unknown>;
    const candidates = c["candidates"];
    const abstentions = c["abstentions"];
    const rejected = c["rejected_verification"];
    if (
      typeof candidates === "number" &&
      typeof abstentions === "number" &&
      typeof rejected === "number"
    ) {
      out[category] = {
        candidates,
        abstentions,
        rejected_verification: rejected,
      };
    }
  }
  return out;
}

function formatAbstentionRate(rate: number): string {
  return `${(rate * 100).toFixed(1)}%`;
}

/**
 * Analysis-complete status line (PQ-05). Candidates, abstentions,
 * and verification rejections are three different outcomes and are
 * named separately — the line must read the same for no other
 * combination, and must never imply every risk was checked or the
 * document is safe. Counts that the run summary does not carry
 * are omitted, never invented as zero.
 */
export function formatAnalysisComplete(
  candidateCount: number,
  abstentions: number | null,
  rejectedVerification: number | null,
  runId: string,
  isRepeat: boolean,
): string {
  const candidates = `${candidateCount} ${candidateCount === 1 ? "potential issue" : "potential issues"}`;
  const parts = [candidates];
  if (abstentions !== null) {
    parts.push(`${abstentions} ${abstentions === 1 ? "abstention" : "abstentions"}`);
  }
  if (rejectedVerification !== null) {
    parts.push(
      `${rejectedVerification} ${rejectedVerification === 1 ? "verification rejection" : "verification rejections"}`,
    );
  }
  const repeat =
    " (the existing run for these inputs — no duplicate candidates were created)";
  return (
    `Analysis complete: ${parts.join(", ")} in run ${runId}` +
    `${isRepeat ? repeat : ""}. The candidate list below has been refreshed.`
  );
}

// ---------------------------------------------------------------------------
// PQ-03 — grounded reason descriptions. The codes are the vocabulary
// the backend records (risk_rules.py `_exclusion_reason` /
// `_abstain` call sites; analysis.py verification failure codes;
// the `ck_risk_findings_invalidation_reason` CHECK). A code shown
// here is always shown WITH its code — never paraphrased away —
// and an unknown code renders with its code and no invented
// explanation. These helpers describe what a code MEANS; they
// never attribute a count to a reason, because the outcomes
// endpoint returns aggregated counts only (no per-reason
// breakdown) — see the diagnostics legend below.
// ---------------------------------------------------------------------------

/** Human-readable meaning of an abstention reason code, or null when unknown. */
export function abstentionReasonDescription(code: string): string | null {
  switch (code) {
    case "A-01/X-01":
      return "the clause fits no label in the provisional taxonomy, so no rule could judge it";
    case "A-01/X-02":
      return "the clause label was assigned with low confidence, so no rule relied on it";
    case "A-01/X-03":
      return "the clause label was assigned with medium confidence and the classifier also considered a rival label from the indemnity / confidentiality / liability-cap triangle, so the label was treated as contested";
    case "A-01/X-07":
      return "the clause is a parent clause whose operative content lives in its sub-clauses, so the parent's aggregate text was not judged";
    case "A-01/X-08":
      return "a number the rule needed could not be parsed, so the rule declined to guess";
    case "A-01/X-09":
      return "a page the clause touches failed extraction, needs OCR, or its quality is unknown, so the clause was not judged";
    case "A-02":
      return "the rule's pattern did not match this clause, so the rule did not apply to it — not a problem with the clause";
    case "A-05":
      return "a critical finding would have had fewer than two distinct evidence spans, so it was not emitted";
    case "A-06":
      return "a threshold the rule needed could not be applied because the clause states no number to compare against";
    case "A-08":
      return "no survival-labelled clause with a stated survival obligation was found to pair with the confidentiality clause, so no finding was emitted with a possibly wrong partner";
    default:
      return null;
  }
}

/** Human-readable meaning of a finding invalidation reason code, or null when unknown. */
export function invalidationReasonDescription(code: string): string | null {
  switch (code) {
    case "RESEGMENTED":
      return "the document was re-segmented after this finding was produced";
    case "BOUNDARY_CHANGED":
      return "a clause boundary changed after this finding was produced";
    case "CLASSIFIER_VERSION_CHANGED":
      return "the classifier version changed after this finding was produced";
    case "CLAUSE_REMOVED":
      return "the clause this finding was based on was removed";
    case "CLAUSE_RETYPE":
      return "the clause this finding was based on was given a different label";
    default:
      return null;
  }
}

/** Human-readable meaning of an evidence-verification failure code, or null when unknown. */
export function verificationFailureDescription(code: string): string | null {
  switch (code) {
    case "NO_EVIDENCE":
      return "the proposed finding cited no evidence span";
    case "STALE":
      return "the clause the evidence cited no longer exists as recorded";
    case "WRONG_VERSION":
      return "the evidence was recorded against a different document version";
    case "INVALID_OFFSET":
      return "the evidence span's character offsets do not fit the document text";
    case "TEXT_MISMATCH":
      return "the quoted words do not match the stored document text at the cited span";
    case "CLAUSE_EXCLUDED":
      return "the clause the evidence cited became excluded on re-check";
    case "INVALID_CONFIDENCE":
      return "the clause label's confidence does not support a finding";
    case "CRITICAL_SINGLE_SPAN":
      return "a critical finding cited only one evidence span";
    case "DUPLICATE_CANDIDATE":
      return "an identical finding was already recorded for this run";
    default:
      return null;
  }
}

/**
 * The reason-code vocabulary the system records, as shown in the
 * diagnostics legend. Each entry names the code first — the code
 * is the authoritative record; the description is a reading aid.
 * This is a vocabulary list, NOT this run's breakdown: the
 * outcomes endpoint reports totals per rule, not counts per
 * reason, so no count is attached to any code here.
 */
export const ABSTENTION_REASON_CODES = [
  "A-01/X-01",
  "A-01/X-02",
  "A-01/X-03",
  "A-01/X-07",
  "A-01/X-08",
  "A-01/X-09",
  "A-02",
  "A-05",
  "A-06",
  "A-08",
] as const;

export const VERIFICATION_FAILURE_CODES = [
  "NO_EVIDENCE",
  "STALE",
  "WRONG_VERSION",
  "INVALID_OFFSET",
  "TEXT_MISMATCH",
  "CLAUSE_EXCLUDED",
  "INVALID_CONFIDENCE",
  "CRITICAL_SINGLE_SPAN",
  "DUPLICATE_CANDIDATE",
] as const;

export function CandidatesPanel({
  token,
  contractId,
  versionId,
  isDocx,
}: {
  token: string;
  contractId: string;
  versionId: string;
  isDocx: boolean;
}) {
  const [panel, setPanel] = useState<PanelState>({ kind: "loading" });
  const [run, setRun] = useState<AnalysisRun | null>(null);
  const [outcomes, setOutcomes] = useState<RunOutcomes | null>(null);
  const [action, setAction] = useState<ActionState>({ kind: "idle" });
  const [showFullDisclaimer, setShowFullDisclaimer] = useState(false);
  // Whether the version is segmented (at least one clause exists).
  // Unknown until the clause list answers: the Analyze button stays
  // disabled meanwhile, so a run can never start on a version the
  // API would refuse with 409 NOT_SEGMENTED. A failed count fetch
  // falls back to "segmented" — the API's own 409 then surfaces
  // with its code, rather than the button being stuck disabled.
  const [hasClauses, setHasClauses] = useState<boolean | null>(null);
  const inFlight = useRef(false);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const cancelRef = useRef<HTMLButtonElement | null>(null);
  // The run id that produced the findings currently shown, when
  // known: from the newest finding, or from the Analyze action's
  // last successful run. A run that produced zero candidates in
  // an earlier session leaves no finding to derive a run id from
  // (there is no list-runs endpoint), so its diagnostics cannot
  // be reloaded on a later visit — recorded in docs/m3/13.
  const knownRunId = useRef<string | null>(null);

  const loadRun = useCallback(
    async (runId: string) => {
      try {
        const [runOut, runOutcomes] = await Promise.all([
          getAnalysisRun(token, runId),
          getRunOutcomes(token, runId),
        ]);
        setRun(runOut);
        setOutcomes(runOutcomes);
      } catch {
        // Diagnostics are secondary: a failure here never hides
        // the candidate list itself.
        setRun(null);
        setOutcomes(null);
      }
    },
    [token],
  );

  const loadFindings = useCallback(async () => {
    setPanel({ kind: "loading" });
    try {
      const list = await listAllFindings(token, contractId);
      const findings = list.items
        .filter((f) => f.document_version_id === versionId)
        .sort((a, b) => a.created_at.localeCompare(b.created_at));
      setPanel({
        kind: "ready",
        findings,
        disclaimer: list.disclaimer,
        disclaimerFull: list.disclaimer_full,
        disclaimerProvisional: list.disclaimer_provisional,
      });
      const newest = findings[findings.length - 1];
      if (newest) {
        knownRunId.current = newest.analysis_run_id;
        void loadRun(newest.analysis_run_id);
      }
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status === 404) {
        setPanel({
          kind: "error",
          message: "Potential issues are not available for this document.",
        });
      } else if (err instanceof ApiError) {
        setPanel({ kind: "error", message: err.message });
      } else {
        setPanel({
          kind: "error",
          message:
            "Could not load the potential issues. Check the connection and try again.",
        });
      }
    }
  }, [token, contractId, versionId, loadRun]);

  useEffect(() => {
    let cancelled = false;
    listAllClauses(token, versionId)
      .then((clauses) => {
        if (!cancelled) setHasClauses(clauses.length > 0);
      })
      .catch(() => {
        if (!cancelled) setHasClauses(true);
      });
    return () => {
      cancelled = true;
    };
  }, [token, versionId]);

  useEffect(() => {
    void loadFindings();
  }, [loadFindings]);

  // Focus the safe action (Cancel) when the confirm dialog opens,
  // and return focus to the trigger when it closes.
  useEffect(() => {
    if (action.kind === "confirming") {
      cancelRef.current?.focus();
    }
  }, [action.kind]);

  function closeConfirm() {
    setAction({ kind: "idle" });
    triggerRef.current?.focus();
  }

  function onConfirmKeyDown(event: React.KeyboardEvent) {
    if (event.key === "Escape") {
      event.preventDefault();
      closeConfirm();
    }
  }

  async function runAnalysis() {
    // Double-click / double-activation guard: the button is
    // disabled during processing, but a second activation can still
    // arrive before React re-renders — the ref closes that race.
    if (inFlight.current) return;
    inFlight.current = true;
    setAction({ kind: "processing" });
    try {
      const previousRunId = knownRunId.current;
      const result = await analyzeContract(token, contractId, versionId);
      if (result.status === "failed") {
        setAction({
          kind: "error",
          code: result.error_code ?? "ANALYSIS_FAILED",
          message:
            "The analysis run failed. Try again with a fresh run.",
        });
        return;
      }
      knownRunId.current = result.id;
      const candidateCount =
        readSummaryCount(result.summary, "candidates_persisted") ?? 0;
      setAction({
        kind: "success",
        run: result,
        candidateCount,
        abstentions: readSummaryCount(result.summary, "abstentions"),
        rejectedVerification: readSummaryCount(
          result.summary,
          "rejected_verification",
        ),
        isRepeat: previousRunId === result.id,
      });
      await loadFindings();
      await loadRun(result.id);
    } catch (err: unknown) {
      const { code, message } = analyzeErrorMessage(err);
      setAction({ kind: "error", code, message });
    } finally {
      inFlight.current = false;
    }
  }

  function onTrigger() {
    if (action.kind === "processing") return;
    setAction({ kind: "confirming" });
  }

  const findings = panel.kind === "ready" ? panel.findings : [];
  const busy = action.kind === "processing";
  const checking = hasClauses === null;
  const analyzeDisabled = busy || checking || hasClauses === false;
  const perCategory = run ? readPerCategory(run.summary) : {};
  const perCategoryNames = Object.keys(perCategory).sort();

  return (
    <section aria-label="Potential issues" className="min-w-0">
      <h2 className="text-lg font-semibold">Potential issues</h2>
      <p className="mt-1 text-sm text-muted-foreground">
        Experimental review prompts for this document version, produced
        by deterministic rules over the segmented clauses. Each one
        names its evidence — read the quoted text before deciding
        anything about it.
      </p>

      {/* Provisional warning banner (design §7, binding). */}
      <div className="mt-4 rounded-md border border-priority-medium bg-surface p-4">
        <p className="text-sm font-medium">
          Provisional and unreviewed — these are potential issues, not
          legal findings.
        </p>
        <p className="mt-1 text-sm">
          The taxonomy (v0.2) and the risk rubric are provisional and
          have not been reviewed by a qualified legal expert. The
          candidates below are experimental potential issues for a
          reviewer to check, not legal findings. Evidence verification
          proves the quoted words match the stored document text; it
          does not show that the interpretation is right.
        </p>
        {panel.kind === "ready" ? (
          <div className="mt-3 space-y-2 border-t border-border pt-3 text-sm">
            <p>{panel.disclaimer}</p>
            {showFullDisclaimer ? (
              <div>
                <p className="whitespace-pre-wrap">{panel.disclaimerFull}</p>
                {panel.disclaimerProvisional ? (
                  <p className="mt-1 text-xs font-medium text-priority-medium">
                    PROVISIONAL — draft wording, not approved. The final
                    wording is for a qualified reviewer to confirm.
                  </p>
                ) : null}
              </div>
            ) : null}
            <button
              type="button"
              onClick={() => setShowFullDisclaimer((v) => !v)}
              aria-expanded={showFullDisclaimer}
              className="inline-flex h-9 items-center rounded-md border border-border bg-surface px-4 text-sm font-medium hover:bg-surface-raised focus-visible:outline-2 focus-visible:outline-ring"
            >
              {showFullDisclaimer
                ? "Hide the full limitation statement"
                : "Read the full limitation statement"}
            </button>
          </div>
        ) : null}
      </div>

      {/* Analyze action (mirrors the Segment action pattern). */}
      <div className="mt-4">
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            ref={triggerRef}
            disabled={analyzeDisabled}
            onClick={onTrigger}
            aria-describedby="analyze-action-hint"
          >
            {busy
              ? "Analyzing…"
              : checking
                ? "Checking clauses…"
                : "Analyze for potential issues"}
          </Button>
          {action.kind === "error" ? (
            <Button
              type="button"
              variant="secondary"
              disabled={busy}
              onClick={() => void runAnalysis()}
            >
              Retry analysis
            </Button>
          ) : null}
        </div>
        <p id="analyze-action-hint" className="mt-2 text-xs text-muted-foreground">
          {hasClauses === false
            ? "Segment the document first — analysis reads the segmented clauses, and this version has none yet."
            : "Re-running the same version with the same rule set returns the existing run — no duplicate candidates are created."}
        </p>

        {action.kind === "confirming" ? (
          <div
            role="alertdialog"
            aria-labelledby="analyze-confirm-title"
            aria-describedby="analyze-confirm-body"
            onKeyDown={onConfirmKeyDown}
            className="mt-4 max-w-full rounded-md border border-priority-medium bg-surface p-4"
          >
            <h3 id="analyze-confirm-title" className="text-sm font-semibold">
              Run an analysis on this version?
            </h3>
            <p id="analyze-confirm-body" className="mt-1 text-sm">
              This runs the whole experimental rule set over the current
              segmentation and replaces the candidate list below with
              the new run&apos;s candidates. The run is synchronous.
              Previously staled candidates never reappear as current.
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button type="button" onClick={() => void runAnalysis()}>
                Run analysis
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
          {action.kind === "processing" ? (
            <p className="mt-3 text-sm text-muted-foreground" role="status">
              Analyzing this version…
            </p>
          ) : null}

          {action.kind === "success" ? (
            <p className="mt-3 text-sm" role="status">
              {formatAnalysisComplete(
                action.candidateCount,
                action.abstentions,
                action.rejectedVerification,
                action.run.id,
                action.isRepeat,
              )}
            </p>
          ) : null}

          {action.kind === "error" ? (
            <p role="alert" className="mt-3 text-sm text-priority-high">
              Analysis failed ({action.code}). {action.message}
            </p>
          ) : null}
        </div>
      </div>

      {/* Candidate list. */}
      {panel.kind === "loading" ? (
        <p className="mt-4 text-sm text-muted-foreground" role="status">
          Loading potential issues…
        </p>
      ) : null}

      {panel.kind === "error" ? (
        <p role="alert" className="mt-4 text-sm text-priority-high">
          {panel.message}
        </p>
      ) : null}

      {panel.kind === "ready" && findings.length === 0 ? (
        <div className="mt-4">
          <p className="text-sm">
            No potential issues identified by the current experimental
            rules
          </p>
          <p className="mt-1 text-sm text-muted-foreground">
            The experimental rules cover only the listed categories.
            Absence of a candidate is not a finding of safety, and
            the missing_provision category is dormant — no playbook
            has been chosen, so absence is never reported as a
            candidate.
          </p>
        </div>
      ) : null}

      {panel.kind === "ready" && findings.length > 0 ? (
        <ul className="mt-4 space-y-4" aria-label="Potential issue list">
          {findings.map((finding) => (
            <li
              key={finding.id}
              data-finding-item
              className="min-w-0 rounded-md border border-border bg-surface p-4"
            >
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h3 className="min-w-0 text-sm font-semibold break-words">
                  {finding.title}
                </h3>
                <span
                  className={`shrink-0 text-xs font-medium ${severityClass(finding.severity)}`}
                >
                  {reviewPriorityText(finding)}
                </span>
              </div>
              <p className="mt-1 text-xs text-muted-foreground">
                Category: {riskCategoryLabel(finding.risk_category)} (
                {finding.risk_category}) · Rule {finding.rule_id} ·
                rule set {finding.rule_version} · taxonomy v
                {finding.taxonomy_version}
              </p>
              <p className="mt-2 text-sm">{finding.explanation}</p>
              {finding.severity_rationale ? (
                <p className="mt-1 text-sm text-muted-foreground">
                  Why this priority: {finding.severity_rationale}
                </p>
              ) : null}
              <p className="mt-2 text-xs text-muted-foreground">
                Candidate status: {finding.candidate_status} · Review
                status: {finding.review_status} · Classifier label
                confidence: {finding.confidence} (not a probability) ·
                Evidence verification:{" "}
                {finding.evidence_verification_status}
              </p>
              {finding.invalidation_reason ? (
                <p className="mt-1 text-xs text-muted-foreground">
                  Invalidated: {finding.invalidation_reason}
                  {invalidationReasonDescription(
                    finding.invalidation_reason,
                  )
                    ? ` — ${invalidationReasonDescription(finding.invalidation_reason)}`
                    : ""}
                  . This finding is stale, not a current potential
                  issue.
                </p>
              ) : null}
              {finding.evidence.length > 0 ? (
                <div className="mt-3 space-y-2">
                  <h4 className="text-xs font-semibold">Evidence</h4>
                  {finding.evidence.map((span) => (
                    <div
                      key={span.id}
                      className="min-w-0 rounded-md border border-border bg-surface-raised p-3"
                    >
                      <blockquote className="overflow-auto whitespace-pre-wrap text-sm leading-relaxed break-words">
                        {span.quoted_text}
                      </blockquote>
                      <p className="mt-1 text-xs text-muted-foreground">
                        {evidencePageLabel(span, isDocx)} · Verification:{" "}
                        {span.verification_status}
                        {span.evidence_role
                          ? ` · Role: ${span.evidence_role}`
                          : ""}
                      </p>
                    </div>
                  ))}
                </div>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}

      {/* Run diagnostics — abstentions are visible, never hidden. */}
      <div className="mt-6 border-t border-border pt-4">
        <h3 className="text-sm font-semibold">Run diagnostics</h3>
        {run && outcomes ? (
          <div className="mt-2 space-y-2 text-sm">
            <p className="text-xs text-muted-foreground break-all">
              Run {run.id}
            </p>
            <p>
              Rule set {run.rule_version} · Classifier{" "}
              {run.classifier_version} · Purpose {run.run_purpose}
            </p>
            <p>
              Candidates: {outcomes.candidates} · Abstentions:{" "}
              {outcomes.abstentions} · Rejected verification:{" "}
              {outcomes.rejected_verification}
            </p>
            {/* PQ-03 — what the three outcome kinds mean, and the
                reason-code vocabulary behind them. A candidate is a
                proposed finding whose evidence verified; an
                abstention is a check the rules declined to decide
                (not a finding, and not a cleared check); a rejected
                verification is a proposed finding whose evidence did
                not verify, so it was never saved as a candidate.
                The code list below is the vocabulary the system
                records — it is NOT this run's per-reason breakdown:
                the diagnostics report totals per rule only, so no
                count is attached to any code here. Per-reason
                counts need the harness reporting in D-05/D-06. */}
            <div className="space-y-2 rounded-md border border-border bg-surface-raised p-3 text-xs sm:text-sm">
              <p className="font-medium">What the counts mean</p>
              <p>
                A candidate is a proposed finding whose quoted evidence
                was verified against the stored document text. An
                abstention means the rules declined to decide on a
                clause — it is not a finding, and it is not a check
                that passed. A rejected verification means a proposed
                finding&apos;s evidence did not verify, so it was not
                saved as a candidate.
              </p>
              <p className="font-medium">
                Reason codes the system records (vocabulary, not this
                run&apos;s breakdown)
              </p>
              <ul className="list-disc space-y-1 pl-5">
                {ABSTENTION_REASON_CODES.map((code) => (
                  <li key={code}>
                    {code} — {abstentionReasonDescription(code)}
                  </li>
                ))}
              </ul>
              <p className="font-medium">
                Evidence-verification failure codes (vocabulary, not
                this run&apos;s breakdown)
              </p>
              <ul className="list-disc space-y-1 pl-5">
                {VERIFICATION_FAILURE_CODES.map((code) => (
                  <li key={code}>
                    {code} — {verificationFailureDescription(code)}
                  </li>
                ))}
              </ul>
              <p className="text-muted-foreground">
                This run&apos;s diagnostics report totals per rule only —
                the per-reason breakdown of the abstentions is not
                available here.
              </p>
            </div>
            {perCategoryNames.length > 0 ? (
              <div className="mt-2 overflow-x-auto">
              <table className="w-full min-w-0 border-collapse text-left text-xs sm:text-sm">
                <caption className="pb-1 text-left text-xs text-muted-foreground">
                  Per-category outcomes. Abstentions are counted
                  separately from candidates — a category with zero
                  candidates may still have abstentions.
                </caption>
                <thead>
                  <tr className="border-b border-border">
                    <th scope="col" className="py-1 pr-2 font-semibold">
                      Category
                    </th>
                    <th scope="col" className="py-1 pr-2 font-semibold">
                      Candidates
                    </th>
                    <th scope="col" className="py-1 pr-2 font-semibold">
                      Abstentions
                    </th>
                    <th scope="col" className="py-1 pr-2 font-semibold">
                      Rejected verification
                    </th>
                    <th scope="col" className="py-1 font-semibold">
                      Abstention rate
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {perCategoryNames.map((category) => {
                    const counts = perCategory[category];
                    const rate =
                      outcomes.per_category_abstention_rates[category];
                    return (
                      <tr
                        key={category}
                        className="border-b border-border align-top"
                      >
                        <td className="py-1 pr-2">
                          {riskCategoryLabel(category)}
                        </td>
                        <td className="py-1 pr-2">{counts.candidates}</td>
                        <td className="py-1 pr-2">{counts.abstentions}</td>
                        <td className="py-1 pr-2">
                          {counts.rejected_verification}
                        </td>
                        <td className="py-1">
                          {typeof rate === "number"
                            ? formatAbstentionRate(rate)
                            : "—"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              </div>
            ) : null}
            {outcomes.per_rule.length > 0 ? (
              <ul className="space-y-1 text-xs text-muted-foreground">
                {outcomes.per_rule.map((entry) => (
                  <li key={entry.rule_id}>
                    Rule {entry.rule_id}: {entry.candidates}{" "}
                    {entry.candidates === 1 ? "candidate" : "candidates"},{" "}
                    {entry.abstentions}{" "}
                    {entry.abstentions === 1 ? "abstention" : "abstentions"}
                    , {entry.rejected_verification} rejected verification
                  </li>
                ))}
              </ul>
            ) : null}
          </div>
        ) : (
          <p className="mt-2 text-sm text-muted-foreground">
            {findings.length > 0
              ? "Run diagnostics could not be loaded for this version."
              : "Run an analysis to see run diagnostics for this version."}
          </p>
        )}
      </div>
    </section>
  );
}
