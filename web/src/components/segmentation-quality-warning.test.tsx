import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  SegmentationQualityWarning,
  evidenceLabel,
  signalSummary,
  warningHeading,
  type SegmentationQuality,
} from "./segmentation-quality-warning";

/**
 * Segmentation-quality warning tests (M3-C workstream D, docs/m3/29).
 * The component's real `fetchSegmentationQuality` runs against a
 * stubbed global `fetch`, so the band → render mapping is asserted
 * on real calls. Fixture payloads are synthetic; no contract text
 * is used.
 */

const UNCERTAIN: SegmentationQuality = {
  document_version_id: "v1",
  classifier_version: "m2c-rules-7",
  clause_count: 15,
  quality_band: "uncertain",
  limitation_statement:
    "The structure of this document could not be fully resolved. " +
    "Some provisions may not have been identified, so the absence " +
    "of a potential issue is not evidence that the contract is safe. " +
    "This is a structural check only, not a legal assessment. " +
    "Review the document text directly.",
  heading_line_count: 9,
  signals: [
    {
      signal: "U2",
      title: "Long unbroken sections",
      detail: "3 clause(s) at least 3x the document's median clause.",
      count: 3,
      evidence: [
        { clause_ordinal: 4, page: 2, start_char: 1200, detail: "612 chars, ratio 3.4x" },
      ],
      note: null,
    },
    {
      signal: "U3",
      title: "Headings with a single clause beneath them",
      detail: "1 ALL-CAPS-headed clause contains a clean-sentence joint.",
      count: 1,
      evidence: [
        { clause_ordinal: 7, page: 3, start_char: 2400, detail: "Heading 'TERM' with 2 joints" },
      ],
      note: null,
    },
    {
      signal: "U1",
      title: "Possible merged provisions (sentence joints inside a clause)",
      detail: "No clean-sentence single-newline joints inside any clause.",
      count: 0,
      evidence: [],
      note: null,
    },
  ],
};

const OK: SegmentationQuality = {
  ...UNCERTAIN,
  quality_band: "ok",
  clause_count: 2,
  limitation_statement:
    "No structural uncertainty signals were found in this segmentation. " +
    "This is a structural check only — it does not assess whether " +
    "every provision was found, and it is not a legal assessment.",
  signals: UNCERTAIN.signals.map((s) => ({ ...s, count: 0, evidence: [] })),
};

const INCOMPLETE: SegmentationQuality = {
  ...UNCERTAIN,
  quality_band: "incomplete-signals",
  classifier_version: null,
  clause_count: 0,
  limitation_statement:
    "This document has not been segmented yet, so its structure could " +
    "not be checked. No conclusion can be drawn from the absence of " +
    "clauses or of potential issues. This is a structural check only, " +
    "not a legal assessment.",
  signals: UNCERTAIN.signals.map((s) => ({ ...s, count: 0, evidence: [] })),
};

function stubFetch(payload: SegmentationQuality | null, status = 200) {
  return vi.fn(async () => ({
    ok: status >= 200 && status < 300,
    status,
    json: async () =>
      payload ?? { error: { code: "RESOURCE_NOT_FOUND", message: "The requested resource was not found." } },
  }));
}

beforeEach(() => {
  vi.stubGlobal("fetch", stubFetch(UNCERTAIN));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("signalSummary", () => {
  it("pluralizes the plain-language summaries", () => {
    expect(signalSummary({ ...UNCERTAIN.signals[0], count: 3 })).toBe(
      "3 long unbroken sections",
    );
    expect(signalSummary({ ...UNCERTAIN.signals[0], count: 1 })).toBe(
      "1 long unbroken section",
    );
    expect(signalSummary({ ...UNCERTAIN.signals[1], count: 1 })).toBe(
      "1 heading with a single clause beneath it",
    );
  });
});

describe("warningHeading", () => {
  it("names the unresolved structure for uncertain, and the missing segmentation for incomplete", () => {
    expect(warningHeading("uncertain")).toBe(
      "The structure of this document could not be fully resolved",
    );
    expect(warningHeading("incomplete-signals")).toBe(
      "This document has not been segmented yet",
    );
  });
});

describe("evidenceLabel", () => {
  it("names the clause and page in words", () => {
    expect(
      evidenceLabel({ clause_ordinal: 4, page: 2, start_char: 1200, detail: "612 chars" }),
    ).toBe("Clause 5 · Page 2 · 612 chars");
    expect(
      evidenceLabel({ clause_ordinal: null, page: 1, start_char: 10, detail: "CONFIDENTIALITY" }),
    ).toBe("Page 1 · CONFIDENTIALITY");
  });
});

describe("SegmentationQualityWarning", () => {
  it("shows the loading state, then the warning with the specific signals for an uncertain band", async () => {
    render(<SegmentationQualityWarning token="t" versionId="v1" />);
    expect(screen.getByRole("status")).toHaveTextContent("Checking document structure…");
    const region = await screen.findByRole("region", {
      name: "Document structure warning",
    });
    expect(region).toHaveTextContent(
      "The structure of this document could not be fully resolved",
    );
    expect(region).toHaveTextContent("Some provisions may not have been identified");
    expect(region).toHaveTextContent("3 long unbroken sections");
    expect(region).toHaveTextContent("1 heading with a single clause beneath it");
    // The zero-count signal is not listed.
    expect(region).not.toHaveTextContent("sentence joint");
    expect(region).toHaveTextContent("Classifier version: m2c-rules-7");
    expect(region).toHaveTextContent("Clauses: 15");
  });

  it("renders nothing for an ok band", async () => {
    vi.stubGlobal("fetch", stubFetch(OK));
    const { container } = render(<SegmentationQualityWarning token="t" versionId="v1" />);
    await screen.findByText("Checking document structure…");
    await vi.waitFor(() => {
      expect(container.querySelector('[aria-label="Document structure warning"]')).toBeNull();
    });
    expect(container).toBeEmptyDOMElement();
  });

  it("renders the not-segmented copy for an incomplete-signals band", async () => {
    vi.stubGlobal("fetch", stubFetch(INCOMPLETE));
    render(<SegmentationQualityWarning token="t" versionId="v1" />);
    const region = await screen.findByRole("region", {
      name: "Document structure warning",
    });
    expect(region).toHaveTextContent("This document has not been segmented yet");
    expect(region).toHaveTextContent("not been segmented yet, so its structure");
    expect(region).toHaveTextContent("Classifier version: not segmented yet");
  });

  it("renders a neutral unavailable state — not a warning, not silence — when the quality fetch fails", async () => {
    vi.stubGlobal("fetch", stubFetch(null, 404));
    render(<SegmentationQualityWarning token="t" versionId="v1" />);
    const region = await screen.findByRole("region", {
      name: "Document structure check unavailable",
    });
    expect(region).toHaveTextContent("Structure check unavailable");
    expect(region).toHaveTextContent(
      "Structure check unavailable. The document's segmentation quality could not be verified.",
    );
    // Neutral, not a warning: no warning region, no invented
    // structural signal, and no claim the structure is sound.
    expect(
      screen.queryByRole("region", { name: "Document structure warning" }),
    ).toBeNull();
    expect(region).not.toHaveTextContent("long unbroken sections");
    expect(region).not.toHaveTextContent("could not be fully resolved");
    expect(region).toHaveTextContent("the absence of a warning here is not evidence");
  });

  it("details toggle is keyboard reachable and reveals the evidence", async () => {
    const user = userEvent.setup();
    render(<SegmentationQualityWarning token="t" versionId="v1" />);
    const region = await screen.findByRole("region", {
      name: "Document structure warning",
    });
    const toggle = within(region).getByRole("button", { name: "Show details" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    // Evidence is hidden until the toggle is used.
    expect(region).not.toHaveTextContent("Clause 5");
    await user.tab();
    expect(toggle).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(toggle).toHaveTextContent("Hide details");
    expect(region).toHaveTextContent("Clause 5 · Page 2 · 612 chars");
    expect(region).toHaveTextContent("Clause 8 · Page 3");
    await user.keyboard("{Enter}");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(region).not.toHaveTextContent("Clause 5");
  });

  it("the warning is announced as a live region", async () => {
    render(<SegmentationQualityWarning token="t" versionId="v1" />);
    const region = await screen.findByRole("region", {
      name: "Document structure warning",
    });
    expect(region).toHaveAttribute("aria-live", "polite");
  });

  it("FORBIDDEN-PHRASE SWEEP: no rendered string claims the contract is safe or risk-free", async () => {
    render(<SegmentationQualityWarning token="t" versionId="v1" />);
    const region = await screen.findByRole("region", {
      name: "Document structure warning",
    });
    const text = region.textContent ?? "";
    const forbidden: RegExp[] = [
      /\billegals?\b/i,
      /\bunlawful\b/i,
      /\bvoid\b/i,
      /\bunenforceable\b/i,
      /\bnon-?compliants?\b/i,
      /\blegally\s+safe\b/i,
      /\bno\s+risks?\s+found\b/i,
      // A positive "contract is safe/clean" claim only: the warning
      // itself must say "is not evidence that the contract is safe"
      // (the mandated limitation meaning, docs/m3/29 §3) — the
      // negated form is not a safety claim, exactly as the
      // candidates panel's disclaimer carries negated "illegality"
      // (docs/m3/13 §2). The lookbehind keeps the sweep honest
      // about the positive claim while allowing the negation.
      /(?<!not evidence that the )contract\s+is\s+(clean|safe)\b/i,
      /\b0\s+issues\b/i,
      /\bcomplet(e|eness)\b.*\b\d+%/i,
      /%/,
    ];
    for (const re of forbidden) {
      expect(text).not.toMatch(re);
    }
    // The sweep is not vacuous: it catches a planted forbidden phrase.
    expect("The contract is safe").toMatch(
      /(?<!not evidence that the )contract\s+is\s+(clean|safe)\b/i,
    );
    // And the negated form it allows is exactly the limitation wording.
    expect("is not evidence that the contract is safe").not.toMatch(
      /(?<!not evidence that the )contract\s+is\s+(clean|safe)\b/i,
    );
  });
});
