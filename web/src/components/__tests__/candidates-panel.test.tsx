import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  CandidatesPanel,
  ABSTENTION_REASON_CODES,
  VERIFICATION_FAILURE_CODES,
  abstentionReasonDescription,
  analyzeErrorMessage,
  formatAnalysisComplete,
  invalidationReasonDescription,
  verificationFailureDescription,
} from "../candidates-panel";
import {
  ApiError,
  type AnalysisRun,
  type EvidenceSpan,
  type RiskFinding,
  type RunOutcomes,
} from "@/lib/api";

/**
 * Candidates panel tests (M3-B workstream E). The API module is NOT
 * mocked: the panel's real `listAllFindings` / `analyzeContract` /
 * `getAnalysisRun` / `getRunOutcomes` / `listAllClauses` run against
 * a stubbed `fetch`, so request counts — the double-submit guard,
 * the refresh-after-analyze — are asserted on real calls. No
 * contract text is used here; every quoted span, title, and
 * explanation is invented for the test.
 *
 * Forbidden-phrase gate (design §10.5, task list): the sweep below
 * renders every string the panel can display — all severities, all
 * categories, the empty state, the disclaimer, and the error states
 * — and asserts none contains a forbidden phrase. The list is the
 * task's eight base forms plus case/plural variants, matched with
 * word boundaries:
 *   illegal, unlawful, void, unenforceable, non-compliant,
 *   compliant, legally safe, breach of the law.
 * One honest discrepancy, recorded here and in docs/m3/13: the
 * backend's wider list (risk_rules.py FORBIDDEN_PHRASES) also
 * flags "illegality", which appears in the API-mandated
 * provisional disclaimer — but only in negated form ("not findings
 * of illegality, invalidity, unenforceability, or
 * non-compliance", design §10.4, prescribed verbatim). The
 * disclaimer is rendered verbatim from the API (asserted
 * verbatim below) and is never edited to pass a sweep; the sweep
 * therefore follows the task's list, and the backend already gates
 * candidate titles/explanations with its wider list.
 */

const DISCLAIMER_LINE = "Automated review suggestion; not legal advice.";
const DISCLAIMER_FULL =
  "PactScope extracts and organises contract text. " +
  "It does not provide legal advice. " +
  "The risk candidates in this report are automated review prompts " +
  "based on patterns in the contract text. They are not findings of " +
  "illegality, invalidity, unenforceability, or non-compliance, and " +
  "they do not assess whether any term is adequate, fair, or " +
  "enforceable. Each candidate should be reviewed by a qualified " +
  "person with the source text cited. " +
  "PactScope does not replace legal advice.";

const FORBIDDEN_PATTERNS: { label: string; re: RegExp }[] = [
  { label: "illegal", re: /\billegals?\b/i },
  { label: "illegally", re: /\billegally\b/i },
  { label: "unlawful", re: /\bunlawful\b/i },
  { label: "unlawfully", re: /\bunlawfully\b/i },
  { label: "void", re: /\bvoids?\b/i },
  { label: "unenforceable", re: /\bunenforceable\b/i },
  { label: "non-compliant", re: /\bnon-?compliants?\b/i },
  { label: "compliant", re: /\bcompliants?\b/i },
  { label: "legally safe", re: /\blegally\s+safe\b/i },
  { label: "breach of the law", re: /\bbreach(?:es|ing)?\s+of\s+the\s+law\b/i },
  { label: "breach the law", re: /\bbreach(?:es|ing)?\s+the\s+law\b/i },
];

function findForbiddenPhrase(text: string): string | null {
  for (const { label, re } of FORBIDDEN_PATTERNS) {
    if (re.test(text)) return label;
  }
  return null;
}

function evidenceFixture(overrides: Partial<EvidenceSpan> = {}): EvidenceSpan {
  return {
    id: "e-1",
    clause_id: "cl-1",
    document_version_id: "v1",
    start_char: 0,
    end_char: 34,
    page_number: 1,
    end_page: 2,
    quoted_text: "Sample evidence excerpt for testing.",
    verification_status: "verified",
    verifier_version: "evidence-verifier-1",
    evidence_role: "supporting_span",
    ...overrides,
  };
}

function findingFixture(overrides: Partial<RiskFinding> = {}): RiskFinding {
  return {
    id: "f-1",
    analysis_run_id: "r-1",
    contract_id: "c1",
    document_version_id: "v1",
    primary_clause_id: "cl-1",
    risk_category: "liability_cap",
    severity: "medium",
    review_priority: "Review priority: medium",
    title: "Potential issue: liability cap wording appears unclear",
    explanation:
      "This clause appears to state no cap amount and no exclusion for the cap. Review priority: medium.",
    severity_rationale:
      "cap amount and scope are both unstated in the clause text",
    confidence: "high",
    source_method: "rule",
    rule_id: "m3b-liability_cap-01",
    rule_version: "m3b-rules-1",
    taxonomy_version: "0.2",
    rubric_version: "0.1",
    classifier_version: "m2c-rules-1",
    review_status: "unreviewed",
    candidate_status: "proposed",
    invalidation_reason: null,
    evidence_verification_status: "verified",
    evidence: [evidenceFixture()],
    disclaimer: DISCLAIMER_LINE,
    disclaimer_full: DISCLAIMER_FULL,
    disclaimer_provisional: true,
    created_at: "2026-11-20T00:00:00.000Z",
    ...overrides,
  };
}

function runFixture(overrides: Partial<AnalysisRun> = {}): AnalysisRun {
  return {
    id: "r-1",
    document_version_id: "v1",
    contract_id: "c1",
    status: "completed",
    error_code: null,
    rule_version: "m3b-rules-1",
    classifier_version: "m2c-rules-1",
    taxonomy_version: "0.2",
    rubric_version: "0.1",
    verifier_version: "evidence-verifier-1",
    run_purpose: "evaluation",
    summary: {
      candidates_persisted: 2,
      rejected_verification: 0,
      abstentions: 3,
      per_category: {
        liability_cap: {
          candidates: 2,
          rejected_verification: 0,
          abstentions: 1,
        },
        governing_law: {
          candidates: 0,
          rejected_verification: 0,
          abstentions: 2,
        },
      },
    },
    created_at: "2026-11-20T00:00:00.000Z",
    completed_at: "2026-11-20T00:00:01.000Z",
    ...overrides,
  };
}

function outcomesFixture(
  overrides: Partial<RunOutcomes> = {},
): RunOutcomes {
  return {
    run_id: "r-1",
    candidates: 2,
    abstentions: 3,
    rejected_verification: 0,
    per_rule: [
      {
        rule_id: "m3b-liability_cap-01",
        candidates: 2,
        abstentions: 0,
        rejected_verification: 0,
      },
      {
        rule_id: "m3b-governing_law-02",
        candidates: 0,
        abstentions: 2,
        rejected_verification: 0,
      },
    ],
    per_category_abstention_rates: {
      liability_cap: 1 / 3,
      governing_law: 1,
    },
    ...overrides,
  };
}

function jsonResponse(body: unknown, ok = true, status = 200) {
  return { ok, status, json: async () => body } as Response;
}

function findingsListBody(items: RiskFinding[]) {
  return {
    items,
    total: items.length,
    disclaimer: DISCLAIMER_LINE,
    disclaimer_full: DISCLAIMER_FULL,
    disclaimer_provisional: true,
  };
}

interface FetchStubOptions {
  /** Findings the GET list returns (before any analyze POST). */
  findings?: RiskFinding[];
  /** Findings returned after a successful analyze POST. */
  findingsAfterAnalyze?: RiskFinding[];
  /** Run returned by GET /analysis-runs/{id} (null = 404). */
  run?: AnalysisRun | null;
  /** Outcomes returned by GET /analysis-runs/{id}/outcomes. */
  outcomes?: RunOutcomes | null;
  /** Clause rows the GET clause list returns (segmented check). */
  clauseCount?: number;
  /** If set, the findings GET fails with this status + envelope. */
  findingsError?: { status: number; code: string; message: string };
  /** If set, the analyze POST fails with this status + envelope. */
  analyzeError?: { status: number; code: string; message: string };
  /** If set, the analyze POST returns this run (e.g. failed). */
  analyzeRun?: AnalysisRun;
  /** If set, the analyze POST never resolves until released. */
  deferAnalyze?: { resolve: (v: unknown) => void; promise: Promise<unknown> };
}

/** Route fetch by method + URL, like the real API surface. */
function stubFetch(opts: FetchStubOptions = {}) {
  const calls: { method: string; url: string; body?: string }[] = [];
  let analyzed = false;
  const mock = vi.fn((url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    calls.push({ method, url, body: init?.body as string | undefined });
    if (url.includes("/findings") && method === "GET") {
      if (opts.findingsError) {
        const e = opts.findingsError;
        return Promise.resolve(
          jsonResponse(
            { error: { code: e.code, message: e.message } },
            false,
            e.status,
          ),
        );
      }
      const items = analyzed
        ? (opts.findingsAfterAnalyze ?? opts.findings ?? [])
        : (opts.findings ?? []);
      const limit = Number(new URL(url).searchParams.get("limit") ?? "100");
      const offset = Number(new URL(url).searchParams.get("offset") ?? "0");
      return Promise.resolve(
        jsonResponse({
          ...findingsListBody(items.slice(offset, offset + limit)),
          total: items.length,
        }),
      );
    }
    if (url.includes("/outcomes") && method === "GET") {
      if (opts.outcomes === null) {
        return Promise.resolve(
          jsonResponse(
            {
              error: {
                code: "RESOURCE_NOT_FOUND",
                message: "The requested resource was not found.",
              },
            },
            false,
            404,
          ),
        );
      }
      return Promise.resolve(jsonResponse(opts.outcomes ?? outcomesFixture()));
    }
    if (url.includes("/analysis-runs/") && method === "GET") {
      if (opts.run === null) {
        return Promise.resolve(
          jsonResponse(
            {
              error: {
                code: "RESOURCE_NOT_FOUND",
                message: "The requested resource was not found.",
              },
            },
            false,
            404,
          ),
        );
      }
      return Promise.resolve(jsonResponse(opts.run ?? runFixture()));
    }
    if (url.includes("/analyze") && method === "POST") {
      if (opts.deferAnalyze) return opts.deferAnalyze.promise as Promise<Response>;
      if (opts.analyzeError) {
        const e = opts.analyzeError;
        return Promise.resolve(
          jsonResponse(
            { error: { code: e.code, message: e.message } },
            false,
            e.status,
          ),
        );
      }
      analyzed = true;
      return Promise.resolve(jsonResponse(opts.analyzeRun ?? runFixture()));
    }
    if (url.includes("/clauses") && method === "GET") {
      const total = opts.clauseCount ?? 1;
      const items = Array.from({ length: total }, (_, i) => ({ id: `c-${i}` }));
      return Promise.resolve(jsonResponse({ items, total }));
    }
    return Promise.resolve(jsonResponse({}));
  });
  return { mock, calls };
}

function renderPanel() {
  return render(
    <CandidatesPanel
      token="t"
      contractId="c1"
      versionId="v1"
      isDocx={false}
    />,
  );
}

async function analyzeButton() {
  return screen.findByRole("button", { name: "Analyze for potential issues" });
}

async function runAnalyzeFlow(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await analyzeButton());
  const dialog = await screen.findByRole("alertdialog");
  await user.click(
    within(dialog).getByRole("button", { name: "Run analysis" }),
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

const SEVERITIES = [
  "critical",
  "high",
  "medium",
  "low",
  "informational",
  "unrated",
] as const;

const CATEGORIES = [
  "liability_cap",
  "indemnity_scope",
  "termination_rights",
  "auto_renewal",
  "payment_terms",
  "confidentiality_survival",
  "ip_ownership",
  "governing_law",
  "limitation_period",
  "change_of_control",
  "missing_provision",
] as const;

const CATEGORY_LABELS: Record<string, string> = {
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

describe("CandidatesPanel", () => {
  it("shows a loading state, then candidates with spans, rule, and status", async () => {
    const { mock } = stubFetch({ findings: [findingFixture()] });
    vi.stubGlobal("fetch", mock);
    renderPanel();
    expect(screen.getByText("Loading potential issues…")).toBeInTheDocument();
    expect(
      await screen.findByText(
        "Potential issue: liability cap wording appears unclear",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("Review priority: medium")).toBeInTheDocument();
    expect(
      screen.getByText(/This clause appears to state no cap amount/),
    ).toBeInTheDocument();
    const list = screen.getByRole("list", { name: "Potential issue list" });
    expect(within(list).getByText(/Rule m3b-liability_cap-01/)).toBeInTheDocument();
    expect(within(list).getByText(/rule set m3b-rules-1/)).toBeInTheDocument();
    expect(screen.getByText(/Candidate status: proposed/)).toBeInTheDocument();
    expect(
      screen.getByText("Sample evidence excerpt for testing."),
    ).toBeInTheDocument();
    // Multi-page span renders as a page range, with verification.
    expect(screen.getByText(/Pages 1–2/)).toBeInTheDocument();
    expect(screen.getByText(/Verification: verified/)).toBeInTheDocument();
  });

  it("renders every severity as 'Review priority: <label>' — never a bare score", async () => {
    const findings = SEVERITIES.map((severity, i) =>
      findingFixture({
        id: `f-${severity}`,
        severity,
        review_priority: `Review priority: ${severity}`,
        title: `Potential issue: sample ${severity}`,
        rule_id: `m3b-liability_cap-0${(i % 4) + 1}`,
      }),
    );
    const { mock } = stubFetch({ findings });
    vi.stubGlobal("fetch", mock);
    renderPanel();
    for (const severity of SEVERITIES) {
      expect(
        await screen.findByText(`Review priority: ${severity}`),
      ).toBeInTheDocument();
    }
    const section = screen.getByRole("region", { name: "Potential issues" });
    expect(section.textContent).not.toMatch(/Risk: \d+%/);
    expect(section.textContent).not.toMatch(/\d+% safe/i);
  });

  it("renders every risk category with its provisional label", async () => {
    const findings = CATEGORIES.map((category, i) =>
      findingFixture({
        id: `f-${category}`,
        risk_category: category,
        title: `Potential issue: sample ${category}`,
        rule_id: `m3b-${category}-01`,
        created_at: `2026-11-20T00:00:0${i}.000Z`,
      }),
    );
    const { mock } = stubFetch({ findings });
    vi.stubGlobal("fetch", mock);
    renderPanel();
    for (const category of CATEGORIES) {
      expect(
        await screen.findByText(
          new RegExp(`Category: ${CATEGORY_LABELS[category].replace(/[()]/g, "\\$&")} \\(${category}\\)`),
        ),
      ).toBeInTheDocument();
    }
  });

  it("shows the exact empty state with its limitation statement — never 'No risks found'", async () => {
    const { mock } = stubFetch({ findings: [] });
    vi.stubGlobal("fetch", mock);
    renderPanel();
    expect(
      await screen.findByText(
        "No potential issues identified by the current experimental rules",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/The experimental rules cover only the listed categories/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Absence of a candidate is not a finding of safety/),
    ).toBeInTheDocument();
    expect(screen.getByText(/missing_provision category is dormant/)).toBeInTheDocument();
    const section = screen.getByRole("region", { name: "Potential issues" });
    expect(section.textContent).not.toMatch(/No risks found/);
    expect(section.textContent).not.toMatch(/Contract is clean/i);
    expect(section.textContent).not.toMatch(/0 issues/);
  });

  it("shows the diagnostics block with abstentions visible and run metadata", async () => {
    const { mock } = stubFetch({ findings: [findingFixture()] });
    vi.stubGlobal("fetch", mock);
    renderPanel();
    expect(
      await screen.findByText("Run diagnostics"),
    ).toBeInTheDocument();
    expect(await screen.findByText(/Run r-1/)).toBeInTheDocument();
    expect(
      screen.getByText(/Rule set m3b-rules-1 · Classifier m2c-rules-1 · Purpose evaluation/),
    ).toBeInTheDocument();
    expect(screen.getByText(/Candidates: 2 · Abstentions: 3/)).toBeInTheDocument();
    expect(screen.getByText(/Rejected verification: 0/)).toBeInTheDocument();
    // Per-category abstentions are shown, not hidden — including
    // a category with zero candidates but two abstentions.
    expect(screen.getByText(/Governing law \/ jurisdiction/)).toBeInTheDocument();
    expect(
      screen.getByText(/Rule m3b-governing_law-02: 0 candidates, 2 abstentions, 0 rejected verification/),
    ).toBeInTheDocument();
  });

  it("shows the disclaimer line always; the full text behind a toggle, marked PROVISIONAL, verbatim", async () => {
    const { mock } = stubFetch({ findings: [findingFixture()] });
    vi.stubGlobal("fetch", mock);
    const user = userEvent.setup();
    renderPanel();
    expect(await screen.findByText(DISCLAIMER_LINE)).toBeInTheDocument();
    expect(screen.queryByText(/PactScope extracts and organises/)).not.toBeInTheDocument();
    await user.click(
      screen.getByRole("button", { name: "Read the full limitation statement" }),
    );
    const full = await screen.findByText(/PactScope extracts and organises/);
    // Verbatim: the rendered full text is exactly the API value.
    expect(full.textContent).toBe(DISCLAIMER_FULL);
    expect(screen.getByText(/PROVISIONAL — draft wording, not approved/)).toBeInTheDocument();
    await user.click(
      screen.getByRole("button", { name: "Hide the full limitation statement" }),
    );
    expect(screen.queryByText(/PactScope extracts and organises/)).not.toBeInTheDocument();
  });

  it("shows a plain error when the findings list fails", async () => {
    const { mock } = stubFetch({
      findingsError: {
        status: 500,
        code: "INTERNAL_ERROR",
        message: "Something went wrong.",
      },
    });
    vi.stubGlobal("fetch", mock);
    renderPanel();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Something went wrong.",
    );
  });

  it("requires confirmation, disables while processing, issues exactly one request, and refreshes the list", async () => {
    const { mock, calls } = stubFetch({
      findings: [],
      findingsAfterAnalyze: [findingFixture()],
    });
    vi.stubGlobal("fetch", mock);
    const user = userEvent.setup();
    renderPanel();
    await analyzeButton();
    await user.click(await analyzeButton());
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent(/Run an analysis on this version/);
    expect(dialog).toHaveTextContent(/runs the whole experimental rule set/);
    expect(
      calls.filter((c) => c.method === "POST" && c.url.includes("/analyze")),
    ).toHaveLength(0);
    // Cancel sends nothing.
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(
      calls.filter((c) => c.method === "POST" && c.url.includes("/analyze")),
    ).toHaveLength(0);
    // Confirm: one request, success, refreshed list.
    await user.click(await analyzeButton());
    await screen.findByRole("alertdialog");
    await user.click(
      screen.getByRole("button", { name: "Run analysis" }),
    );
    expect(
      await screen.findByText(/Analysis complete: 2 potential issues, 3 abstentions, 0 verification rejections in run r-1/),
    ).toBeInTheDocument();
    expect(
      await screen.findByText(
        "Potential issue: liability cap wording appears unclear",
      ),
    ).toBeInTheDocument();
    expect(
      calls.filter((c) => c.method === "POST" && c.url.includes("/analyze")),
    ).toHaveLength(1);
  });

  it("double-click issues exactly one analyze request", async () => {
    let release!: (v: unknown) => void;
    const promise = new Promise<unknown>((resolve) => {
      release = resolve;
    });
    const { mock, calls } = stubFetch({
      findings: [],
      deferAnalyze: { resolve: release, promise },
    });
    vi.stubGlobal("fetch", mock);
    const user = userEvent.setup();
    renderPanel();
    await user.click(await analyzeButton());
    await screen.findByRole("alertdialog");
    const confirmButton = screen.getByRole("button", { name: "Run analysis" });
    await user.click(confirmButton);
    const trigger = await screen.findByRole("button", {
      name: "Analyzing…",
    });
    expect(trigger).toBeDisabled();
    // A second activation while processing (the disabled trigger)
    // must not double-submit.
    await user.click(trigger).catch(() => undefined);
    expect(
      calls.filter((c) => c.method === "POST" && c.url.includes("/analyze")),
    ).toHaveLength(1);
    release(jsonResponse(runFixture()));
    expect(
      await screen.findByText(/Analysis complete: 2 potential issues, 3 abstentions, 0 verification rejections/),
    ).toBeInTheDocument();
    expect(
      calls.filter((c) => c.method === "POST" && c.url.includes("/analyze")),
    ).toHaveLength(1);
  });

  it("surfaces the NOT_SEGMENTED code and message, and retry succeeds", async () => {
    let attempts = 0;
    const base = stubFetch({
      findings: [],
      analyzeError: {
        status: 409,
        code: "NOT_SEGMENTED",
        message: "The document version has not been segmented.",
      },
    });
    // Flip the stub to success on the retry.
    base.mock.mockImplementation((url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      if (url.includes("/analyze") && method === "POST") {
        attempts += 1;
        if (attempts === 1) {
          return Promise.resolve(
            jsonResponse(
              {
                error: {
                  code: "NOT_SEGMENTED",
                  message: "The document version has not been segmented.",
                },
              },
              false,
              409,
            ),
          );
        }
        return Promise.resolve(jsonResponse(runFixture()));
      }
      return stubFetch({ findings: [] }).mock(url, init) as Promise<Response>;
    });
    vi.stubGlobal("fetch", base.mock);
    const user = userEvent.setup();
    renderPanel();
    await runAnalyzeFlow(user);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("NOT_SEGMENTED");
    expect(alert).toHaveTextContent(
      "The document version has not been segmented.",
    );
    await user.click(screen.getByRole("button", { name: "Retry analysis" }));
    expect(
      await screen.findByText(/Analysis complete: 2 potential issues, 3 abstentions, 0 verification rejections/),
    ).toBeInTheDocument();
    expect(attempts).toBe(2);
  });

  it("shows a failed run's error code", async () => {
    const { mock } = stubFetch({
      findings: [],
      analyzeRun: runFixture({ status: "failed", error_code: "DATA_INTEGRITY" }),
    });
    vi.stubGlobal("fetch", mock);
    const user = userEvent.setup();
    renderPanel();
    await runAnalyzeFlow(user);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("DATA_INTEGRITY");
  });

  it("disables Analyze on an unsegmented version and explains why", async () => {
    const { mock } = stubFetch({ findings: [], clauseCount: 0 });
    vi.stubGlobal("fetch", mock);
    renderPanel();
    const button = await analyzeButton();
    expect(button).toBeDisabled();
    expect(
      screen.getByText(/Segment the document first/),
    ).toBeInTheDocument();
  });

  it("has no approve, reject, export, or graph controls anywhere in the section", async () => {
    const { mock } = stubFetch({ findings: [findingFixture()] });
    vi.stubGlobal("fetch", mock);
    renderPanel();
    await screen.findByText(
      "Potential issue: liability cap wording appears unclear",
    );
    const section = screen.getByRole("region", { name: "Potential issues" });
    expect(
      within(section).queryByRole("button", { name: /approve/i }),
    ).not.toBeInTheDocument();
    expect(
      within(section).queryByRole("button", { name: /reject/i }),
    ).not.toBeInTheDocument();
    expect(
      within(section).queryByRole("button", { name: /export/i }),
    ).not.toBeInTheDocument();
    expect(
      within(section).queryByRole("button", { name: /graph/i }),
    ).not.toBeInTheDocument();
    expect(section.querySelector('[aria-live="polite"]')).not.toBeNull();
  });

  it("FORBIDDEN-PHRASE SWEEP: no rendered string in any state contains a forbidden phrase", async () => {
    // One render per state; each render's whole visible text is
    // swept. The matrix covers all severities, all categories,
    // the empty state, the disclaimer (line + full text behind
    // the toggle), and the error states.
    const matrixFindings = CATEGORIES.map((category, i) => {
      const severity = SEVERITIES[i % SEVERITIES.length];
      return findingFixture({
        id: `f-${category}`,
        risk_category: category,
        severity,
        review_priority: `Review priority: ${severity}`,
        title: `Potential issue: sample ${category}`,
        explanation: `This clause appears to match the ${category} pattern. Review priority: ${severity}.`,
        severity_rationale: `sample rationale for ${category}`,
        rule_id: `m3b-${category}-01`,
        created_at: `2026-11-20T00:00:${String(i).padStart(2, "0")}.000Z`,
      });
    });
    const user = userEvent.setup();

    // 1. Candidates state, disclaimer opened.
    {
      const { mock } = stubFetch({ findings: matrixFindings });
      vi.stubGlobal("fetch", mock);
      const { container } = renderPanel();
      await screen.findByText(/Potential issue: sample liability_cap/);
      await user.click(
        screen.getByRole("button", { name: "Read the full limitation statement" }),
      );
      await screen.findByText(/PactScope extracts and organises/);
      const text = container.textContent ?? "";
      expect(findForbiddenPhrase(text)).toBeNull();
      cleanup();
    }

    // 2. Empty state.
    {
      const { mock } = stubFetch({ findings: [] });
      vi.stubGlobal("fetch", mock);
      const { container } = renderPanel();
      await screen.findByText(
        "No potential issues identified by the current experimental rules",
      );
      const text = container.textContent ?? "";
      expect(findForbiddenPhrase(text)).toBeNull();
      cleanup();
    }

    // 3. Findings-load error state.
    {
      const { mock } = stubFetch({
        findingsError: {
          status: 500,
          code: "INTERNAL_ERROR",
          message: "Something went wrong.",
        },
      });
      vi.stubGlobal("fetch", mock);
      const { container } = renderPanel();
      await screen.findByRole("alert");
      const text = container.textContent ?? "";
      expect(findForbiddenPhrase(text)).toBeNull();
      cleanup();
    }

    // 4. Analyze 409 error state (code + message rendered).
    {
      const { mock } = stubFetch({
        findings: [],
        analyzeError: {
          status: 409,
          code: "NOT_SEGMENTED",
          message: "The document version has not been segmented.",
        },
      });
      vi.stubGlobal("fetch", mock);
      const { container } = renderPanel();
      await runAnalyzeFlow(user);
      await screen.findByRole("alert");
      const text = container.textContent ?? "";
      expect(findForbiddenPhrase(text)).toBeNull();
      cleanup();
    }

    // 5. The sweep itself catches a forbidden phrase when one is
    // present (guard against a vacuous pass).
    expect(findForbiddenPhrase("This clause is unenforceable.")).toBe(
      "unenforceable",
    );
    expect(findForbiddenPhrase("No risks found here.")).toBeNull();
    expect(
      findForbiddenPhrase(
        "They are not findings of illegality, invalidity, unenforceability, or non-compliance.",
      ),
    ).toBeNull();
  });
});

describe("analyzeErrorMessage", () => {
  it("keeps the 409 code with the server's plain-language message", () => {
    expect(
      analyzeErrorMessage(
        new ApiError(
          409,
          "NOT_SEGMENTED",
          "The document version has not been segmented.",
        ),
      ),
    ).toEqual({
      code: "NOT_SEGMENTED",
      message: "The document version has not been segmented.",
    });
  });

  it("maps 404, 401, 422, 429, and network failures with their codes", () => {
    expect(
      analyzeErrorMessage(new ApiError(404, "RESOURCE_NOT_FOUND", "x")).code,
    ).toBe("RESOURCE_NOT_FOUND");
    expect(
      analyzeErrorMessage(new ApiError(401, "UNAUTHENTICATED", "x")).message,
    ).toMatch(/session has expired/);
    expect(
      analyzeErrorMessage(
        new ApiError(422, "REVIEW_NOT_COMPLETE", "A review-purpose run needs a recorded review."),
      ),
    ).toEqual({
      code: "REVIEW_NOT_COMPLETE",
      message: "A review-purpose run needs a recorded review.",
    });
    expect(
      analyzeErrorMessage(new ApiError(429, "RATE_LIMITED", "x")).message,
    ).toMatch(/Too many requests/);
    expect(
      analyzeErrorMessage(new ApiError(0, "NETWORK_ERROR", "x")).message,
    ).toMatch(/Could not reach the local API/);
    expect(analyzeErrorMessage(new Error("boom")).code).toBe("UNKNOWN_ERROR");
  });
});

describe("formatAnalysisComplete (PQ-05)", () => {
  it("names candidates, abstentions, and verification rejections separately", () => {
    expect(formatAnalysisComplete(10, 13, 0, "r-9", false)).toBe(
      "Analysis complete: 10 potential issues, 13 abstentions, " +
        "0 verification rejections in run r-9. " +
        "The candidate list below has been refreshed.",
    );
  });

  it("singularizes each count independently", () => {
    expect(formatAnalysisComplete(1, 1, 1, "r-1", false)).toBe(
      "Analysis complete: 1 potential issue, 1 abstention, " +
        "1 verification rejection in run r-1. " +
        "The candidate list below has been refreshed.",
    );
  });

  it("keeps the repeat-run note and never implies the document is safe", () => {
    const text = formatAnalysisComplete(2, 3, 0, "r-1", true);
    expect(text).toContain(
      "(the existing run for these inputs — no duplicate candidates were created)",
    );
    expect(text).not.toMatch(/safe|clean|no risks/i);
  });

  it("omits counts the run summary did not carry instead of inventing zeros", () => {
    expect(formatAnalysisComplete(2, null, null, "r-1", false)).toBe(
      "Analysis complete: 2 potential issues in run r-1. " +
        "The candidate list below has been refreshed.",
    );
    expect(formatAnalysisComplete(2, 3, null, "r-1", false)).toContain(
      "2 potential issues, 3 abstentions in run r-1",
    );
  });
});

describe("reason descriptions (PQ-03)", () => {
  it("describes every abstention reason code, and nothing for an unknown code", () => {
    for (const code of ABSTENTION_REASON_CODES) {
      const description = abstentionReasonDescription(code);
      expect(typeof description).toBe("string");
      expect((description as string).length).toBeGreaterThan(0);
    }
    // Grounded spot checks: the contested-triangle and pairing codes.
    expect(abstentionReasonDescription("A-01/X-03")).toMatch(
      /rival label from the indemnity \/ confidentiality \/ liability-cap triangle/,
    );
    expect(abstentionReasonDescription("A-08")).toMatch(
      /no finding was emitted with a possibly wrong partner/,
    );
    expect(abstentionReasonDescription("A-02")).toMatch(
      /the rule did not apply to it/,
    );
    expect(abstentionReasonDescription("A-99/X-99")).toBeNull();
    expect(abstentionReasonDescription("")).toBeNull();
  });

  it("describes every invalidation reason code, and nothing for an unknown code", () => {
    expect(invalidationReasonDescription("RESEGMENTED")).toMatch(
      /re-segmented after this finding was produced/,
    );
    expect(invalidationReasonDescription("BOUNDARY_CHANGED")).toMatch(
      /clause boundary changed/,
    );
    expect(invalidationReasonDescription("CLASSIFIER_VERSION_CHANGED")).toMatch(
      /classifier version changed/,
    );
    expect(invalidationReasonDescription("CLAUSE_REMOVED")).toMatch(
      /was removed/,
    );
    expect(invalidationReasonDescription("CLAUSE_RETYPE")).toMatch(
      /different label/,
    );
    expect(invalidationReasonDescription("SOMETHING_ELSE")).toBeNull();
  });

  it("describes every verification-failure code, and nothing for an unknown code", () => {
    for (const code of VERIFICATION_FAILURE_CODES) {
      expect(verificationFailureDescription(code)).not.toBeNull();
    }
    expect(verificationFailureDescription("TEXT_MISMATCH")).toMatch(
      /quoted words do not match the stored document text/,
    );
    expect(verificationFailureDescription("DUPLICATE_CANDIDATE")).toMatch(
      /identical finding was already recorded/,
    );
    expect(verificationFailureDescription("NOPE")).toBeNull();
  });
});

describe("CandidatesPanel PQ-03/PQ-04 rendering", () => {
  it("labels confidence as a classifier label, never a bare probability-like 'Confidence: high'", async () => {
    const { mock } = stubFetch({ findings: [findingFixture()] });
    vi.stubGlobal("fetch", mock);
    renderPanel();
    const section = await screen.findByRole("region", {
      name: "Potential issues",
    });
    expect(section.textContent).toMatch(
      /Classifier label confidence: high \(not a probability\)/,
    );
    expect(section.textContent).not.toMatch(/Confidence: high/);
    // No numeric confidence is invented anywhere.
    expect(section.textContent).not.toMatch(/confidence[^.]*\d+%/i);
  });

  it("shows an invalidation reason with its code and plain-language meaning when the API returns one", async () => {
    const { mock } = stubFetch({
      findings: [
        findingFixture({
          candidate_status: "stale",
          invalidation_reason: "RESEGMENTED",
        }),
      ],
    });
    vi.stubGlobal("fetch", mock);
    renderPanel();
    const item = await screen.findByText(/Invalidated: RESEGMENTED/);
    expect(item).toHaveTextContent(
      "the document was re-segmented after this finding was produced",
    );
    expect(item).toHaveTextContent(
      "This finding is stale, not a current potential issue.",
    );
  });

  it("shows no invalidation line when the finding has no invalidation reason", async () => {
    const { mock } = stubFetch({ findings: [findingFixture()] });
    vi.stubGlobal("fetch", mock);
    renderPanel();
    await screen.findByText(/Potential issue: liability cap wording/);
    expect(screen.queryByText(/Invalidated:/)).not.toBeInTheDocument();
  });

  it("explains the three outcome kinds and lists the reason-code vocabulary without attributing counts to reasons", async () => {
    const { mock } = stubFetch({ findings: [findingFixture()] });
    vi.stubGlobal("fetch", mock);
    renderPanel();
    expect(await screen.findByText("What the counts mean")).toBeInTheDocument();
    expect(
      screen.getByText(/An abstention means the rules declined to decide/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/A rejected verification means a proposed finding/),
    ).toBeInTheDocument();
    // Codes stay visible next to their descriptions.
    expect(screen.getByText(/A-01\/X-03 —/)).toBeInTheDocument();
    expect(screen.getByText(/A-08 —/)).toBeInTheDocument();
    expect(screen.getByText(/TEXT_MISMATCH —/)).toBeInTheDocument();
    // Honest limit: totals only, no per-reason breakdown here.
    expect(
      screen.getByText(
        /the per-reason breakdown of the abstentions is not available here/,
      ),
    ).toBeInTheDocument();
  });
});
