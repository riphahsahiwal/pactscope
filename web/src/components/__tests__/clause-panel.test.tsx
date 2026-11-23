import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  ClausePanel,
  joinPageTexts,
  splitTextForClause,
  verifyClauseSpan,
  type TextSegment,
} from "../clause-panel";
import type { Clause, DocumentPage } from "@/lib/api";

/**
 * Clause panel tests (M2-C). The API module is NOT mocked: the
 * panel's real `listAllClauses` runs against a stubbed `fetch`,
 * so the pagination loop is exercised too. Clause text here is
 * invented test data, never contract text.
 */

const PAGE_1_TEXT = "TITLE\n\n1. DEFINITIONS\n1.1 Confidential Information means all shared information.";
const PAGE_2_TEXT = "2. PAYMENT\n2.1 The Customer shall pay the fees within 30 days.\n\n3. GENERAL\n3.1 This is the entire agreement.";
const JOINED = `${PAGE_1_TEXT}\n${PAGE_2_TEXT}`;

const PAGES: DocumentPage[] = [
  { page_number: 1, text_content: PAGE_1_TEXT, extraction_quality: "good", metadata: {} },
  { page_number: 2, text_content: PAGE_2_TEXT, extraction_quality: "good", metadata: {} },
];

function clause(overrides: Partial<Clause> = {}): Clause {
  const start = PAGE_1_TEXT.indexOf("1. DEFINITIONS");
  return {
    id: "clause-1",
    document_version_id: "v1",
    parent_clause_id: null,
    clause_number: "1.1",
    heading: "Definitions",
    clause_type: "definitions",
    text_content: PAGE_1_TEXT.slice(start),
    start_page: 1,
    end_page: 1,
    start_char: start,
    end_char: PAGE_1_TEXT.length,
    ordinal: 1,
    classification_confidence: "high",
    classifier_version: "m2a-rules-2",
    created_at: "2026-11-19T00:00:00Z",
    ...overrides,
  };
}

function paymentClause(): Clause {
  const start = JOINED.indexOf("2. PAYMENT");
  const end = JOINED.indexOf("3. GENERAL");
  const text = JOINED.slice(start, end).trimEnd();
  return clause({
    id: "clause-2",
    clause_number: "2.1",
    heading: "Payment",
    clause_type: "payment",
    text_content: text,
    start_page: 2,
    end_page: 2,
    start_char: start,
    end_char: start + text.length,
    ordinal: 2,
    classification_confidence: "medium",
  });
}

/** Multi-page clause: starts on page 1, ends on page 2. */
function spanningClause(): Clause {
  const start = JOINED.indexOf("1.1 Confidential");
  const end = JOINED.indexOf("within 30 days.") + "within 30 days.".length;
  return clause({
    id: "clause-3",
    clause_number: "1.1",
    heading: "Definitions continued",
    clause_type: "definitions",
    text_content: JOINED.slice(start, end),
    start_page: 1,
    end_page: 2,
    start_char: start,
    end_char: end,
    ordinal: 3,
    classification_confidence: "low",
  });
}

function otherClause(): Clause {
  return clause({
    id: "clause-4",
    clause_number: null,
    heading: null,
    clause_type: "other",
    text_content: JOINED.slice(0, 5),
    start_page: 1,
    end_page: 1,
    start_char: 0,
    end_char: 5,
    ordinal: 4,
    classification_confidence: "low",
  });
}

function jsonResponse(body: unknown, ok = true, status = 200) {
  return {
    ok,
    status,
    json: async () => body,
  } as Response;
}

/** Stub fetch so the clauses endpoint pages like the real server. */
function stubClauseFetch(all: Clause[]) {
  return vi.fn((url: string) => {
    const parsed = new URL(url);
    const limit = Number(parsed.searchParams.get("limit") ?? "20");
    const offset = Number(parsed.searchParams.get("offset") ?? "0");
    return Promise.resolve(
      jsonResponse({ items: all.slice(offset, offset + limit), total: all.length }),
    );
  });
}

const onSelectClause = vi.fn();
const onShowInText = vi.fn();

function renderPanel(props: {
  isDocx?: boolean;
  pages?: DocumentPage[];
  activeClauseId?: string | null;
} = {}) {
  return render(
    <ClausePanel
      token="t"
      versionId="v1"
      isDocx={props.isDocx ?? false}
      pages={props.pages ?? PAGES}
      activeClauseId={props.activeClauseId ?? null}
      onSelectClause={onSelectClause}
      onShowInText={onShowInText}
    />,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("ClausePanel", () => {
  it("lists clauses in document order with labels and confidence words, never probabilities", async () => {
    const fetchMock = stubClauseFetch([paymentClause(), clause()]);
    vi.stubGlobal("fetch", fetchMock);
    renderPanel();
    const buttons = await screen.findAllByRole("button", { name: /Definitions|Payment/ });
    expect(buttons[0]).toHaveTextContent("Definitions");
    expect(buttons[1]).toHaveTextContent("Payment");
    expect(screen.getByText("High confidence")).toBeInTheDocument();
    expect(screen.getByText("Medium confidence")).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/\d+%/);
    // Pagination: listAllClauses follows pages until total is reached.
    expect(fetchMock.mock.calls.length).toBeGreaterThanOrEqual(1);
  });

  it("follows pagination when one page does not cover all clauses", async () => {
    // Server honours limit/offset: first page returns 2 of 3, the
    // panel must still show all three (listAllClauses loops).
    const all = [clause(), paymentClause(), spanningClause()];
    const fetchMock = vi.fn((url: string) => {
      const parsed = new URL(url);
      const limit = Number(parsed.searchParams.get("limit") ?? "20");
      const offset = Number(parsed.searchParams.get("offset") ?? "0");
      // Pretend the server caps pages at 2 rows regardless of limit.
      const pageSize = Math.min(limit, 2);
      return Promise.resolve(
        jsonResponse({ items: all.slice(offset, offset + pageSize), total: all.length }),
      );
    });
    vi.stubGlobal("fetch", fetchMock);
    renderPanel();
    await screen.findByRole("button", { name: /Definitions continued/ });
    const items = screen.getAllByRole("button", { name: /Definitions|Payment/ });
    expect(items).toHaveLength(3);
    expect(fetchMock.mock.calls.length).toBeGreaterThanOrEqual(2);
  });

  it("shows the empty state when the version has no clauses", async () => {
    vi.stubGlobal("fetch", stubClauseFetch([]));
    renderPanel();
    expect(
      await screen.findByText(/No clauses yet for this document version/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/after the document has been segmented/),
    ).toBeInTheDocument();
  });

  it("shows an error and no clauses when the fetch fails (404: cross-tenant)", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          jsonResponse(
            { error: { code: "RESOURCE_NOT_FOUND", message: "The requested resource was not found." } },
            false,
            404,
          ),
        ),
      ),
    );
    renderPanel();
    expect(
      await screen.findByRole("alert"),
    ).toHaveTextContent(/Clauses are not available for this document/);
    expect(
      screen.queryByRole("button", { name: /Definitions/ }),
    ).not.toBeInTheDocument();
  });

  it("surfaces other and low-confidence clauses in plain words, not colour alone", async () => {
    vi.stubGlobal("fetch", stubClauseFetch([otherClause()]));
    renderPanel();
    const button = await screen.findByRole("button", { name: /Other/ });
    expect(button).toHaveTextContent("Uncertain");
    expect(button).toHaveTextContent(
      /fits no label in the provisional taxonomy/,
    );
    expect(button).toHaveTextContent(
      /the boundary or label for this clause is unclear/,
    );
  });

  it("shows no invented page numbers for DOCX", async () => {
    vi.stubGlobal("fetch", stubClauseFetch([clause(), paymentClause()]));
    renderPanel({ isDocx: true });
    await screen.findByRole("button", { name: /Definitions/ });
    expect(screen.getAllByText("Flowing text")).toHaveLength(2);
    expect(screen.queryByText(/Page \d/)).not.toBeInTheDocument();
  });

  it("shows page ranges for multi-page clauses", async () => {
    vi.stubGlobal("fetch", stubClauseFetch([spanningClause()]));
    renderPanel();
    const button = await screen.findByRole("button", {
      name: /Definitions continued/,
    });
    expect(button).toHaveTextContent("Pages 1–2");
  });

  it("clicking a clause selects it, shows its exact stored text, and navigates", async () => {
    vi.stubGlobal("fetch", stubClauseFetch([clause(), paymentClause()]));
    const user = userEvent.setup();
    const { rerender } = renderPanel();
    const button = await screen.findByRole("button", { name: /Payment/ });
    await user.click(button);
    expect(onSelectClause).toHaveBeenCalledWith(
      expect.objectContaining({ id: "clause-2" }),
    );
    rerender(
      <ClausePanel
        token="t"
        versionId="v1"
        isDocx={false}
        pages={PAGES}
        activeClauseId="clause-2"
        onSelectClause={onSelectClause}
        onShowInText={onShowInText}
      />,
    );
    const mark = await screen.findByText((_content, element) =>
      element?.tagName === "MARK" &&
      element.textContent === paymentClause().text_content,
    );
    expect(mark).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Show in text" }));
    expect(onShowInText).toHaveBeenCalledWith(
      expect.objectContaining({ id: "clause-2" }),
    );
  });

  it("supports arrow-key navigation and Enter activation", async () => {
    vi.stubGlobal("fetch", stubClauseFetch([clause(), paymentClause()]));
    const user = userEvent.setup();
    renderPanel();
    const first = await screen.findByRole("button", { name: /Definitions/ });
    const second = screen.getByRole("button", { name: /Payment/ });
    first.focus();
    await user.keyboard("{ArrowDown}");
    expect(document.activeElement).toBe(second);
    await user.keyboard("{ArrowUp}");
    expect(document.activeElement).toBe(first);
    await user.keyboard("{Enter}");
    expect(onSelectClause).toHaveBeenCalledWith(
      expect.objectContaining({ id: "clause-1" }),
    );
  });

  it("always shows both warning lines", async () => {
    vi.stubGlobal("fetch", stubClauseFetch([clause()]));
    renderPanel();
    expect(
      await screen.findByText(
        /PactScope extracts and organises contract text\. It does not provide legal advice\./,
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        /Clause labels use a provisional taxonomy that has not been reviewed by a legal expert\./,
      ),
    ).toBeInTheDocument();
  });

  it("has no edit, approve, or reviewer controls", async () => {
    vi.stubGlobal("fetch", stubClauseFetch([clause()]));
    renderPanel();
    await screen.findByRole("button", { name: /Definitions/ });
    const panel = screen.getByRole("region", { name: "Clauses" });
    expect(within(panel).queryByRole("button", { name: /approve/i })).not.toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: /reject/i })).not.toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: /edit/i })).not.toBeInTheDocument();
  });

  it("shows a secondary candidate only when present, qualified as an alternative label — never a finding (PQ-06)", async () => {
    const rival = clause({
      id: "clause-rival",
      clause_type: "confidentiality",
      classification_confidence: "medium",
      classifier_version: "m2c-rules-7",
      secondary_candidate: "indemnity",
    });
    vi.stubGlobal("fetch", stubClauseFetch([rival]));
    renderPanel();
    const button = await screen.findByRole("button", {
      name: /Definitions/,
    });
    expect(button).toHaveTextContent(
      "Also considered: Indemnity (indemnity)",
    );
    expect(button).toHaveTextContent(
      "Alternative classifier label only; not a finding or verified evidence",
    );
    expect(button).toHaveTextContent("Classifier m2c-rules-7");
    // The rival is not presented as a second candidate or finding.
    expect(button).not.toHaveTextContent(/potential issue/i);
  });

  it("shows nothing about a secondary candidate when the API returned none (PQ-06 NULL semantics)", async () => {
    vi.stubGlobal(
      "fetch",
      stubClauseFetch([
        clause({ secondary_candidate: null }),
        paymentClause(),
      ]),
    );
    renderPanel();
    await screen.findByRole("button", { name: /Definitions/ });
    expect(screen.queryByText(/Also considered:/)).not.toBeInTheDocument();
  });
});

describe("exact-span helpers", () => {
  it("verifyClauseSpan passes when text_content equals the joined slice", () => {
    expect(verifyClauseSpan(PAGES, clause())).toBe(true);
    expect(verifyClauseSpan(PAGES, paymentClause())).toBe(true);
    expect(verifyClauseSpan(PAGES, spanningClause())).toBe(true);
  });

  it("verifyClauseSpan fails when the stored text is tampered with", () => {
    expect(
      verifyClauseSpan(PAGES, clause({ text_content: "forged text" })),
    ).toBe(false);
    expect(
      verifyClauseSpan(PAGES, clause({ start_char: 0, end_char: 4 })),
    ).toBe(false);
  });

  it("splitTextForClause highlighted segments join to the clause's page portion", () => {
    const c = spanningClause();
    // Page 1 portion.
    const page1 = splitTextForClause(PAGE_1_TEXT, 0, c);
    const highlighted1 = page1
      .filter((s: TextSegment) => s.highlighted)
      .map((s) => s.text)
      .join("");
    expect(highlighted1).toBe(JOINED.slice(c.start_char, PAGE_1_TEXT.length));
    // Page 2 portion.
    const page2Start = PAGE_1_TEXT.length + 1;
    const page2 = splitTextForClause(PAGE_2_TEXT, page2Start, c);
    const highlighted2 = page2
      .filter((s: TextSegment) => s.highlighted)
      .map((s) => s.text)
      .join("");
    expect(highlighted2).toBe(JOINED.slice(page2Start, c.end_char));
    // Across both pages (plus the "\n" join separator, which belongs
    // to neither page) the highlighted text is the stored span.
    expect(`${highlighted1}\n${highlighted2}`).toBe(c.text_content);
    // A clause that does not touch a page highlights nothing there.
    const untouched = splitTextForClause(PAGE_2_TEXT, page2Start, clause());
    expect(untouched.every((s: TextSegment) => !s.highlighted)).toBe(true);
  });

  it("joinPageTexts joins pages with a single newline, matching the backend rule", () => {
    expect(joinPageTexts(PAGES)).toBe(JOINED);
  });
});
