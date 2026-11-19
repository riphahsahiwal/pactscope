# M2-C · 09 — Clause Viewer Panel (read-only)

- **Status:** implemented (workstream C, M2-C)
- **Owner workstream:** C (clause viewer panel, frontend only)
- **References:** `docs/m1/05-ux-ui.md` §7–§8 (viewer design, disclaimer),
  `docs/API.md` §5 + §12a (clause endpoints, Clause object),
  `docs/m2/01-segmentation-design.md` §1 + §6 (offset system, API surface),
  `docs/m2/02-taxonomy-annotation.md` (taxonomy v0.2, provisional)
- **Files:** `web/src/components/clause-panel.tsx`,
  `web/src/app/contracts/[id]/documents/[versionId]/page.tsx` (wiring only),
  `web/src/lib/api.ts` (clause helpers only),
  `web/src/components/__tests__/clause-panel.test.tsx`,
  `web/e2e/clause-panel.spec.ts`
- **No backend change.** No new endpoint, no migration, no classifier change.

## 0. Summary in plain English

The document viewer gains a read-only **Clauses** panel below the
document. It lists the version's clauses in document order, each
with its provisional label and a confidence word. Selecting a clause
moves the PDF viewer to the clause's first page and marks the
clause's exact supporting text in the extracted text. There is no
editing, no approve/reject, and no reviewer workflow of any kind.

## 1. Data: existing endpoints only

- `GET /api/v1/documents/{versionId}/clauses?limit=&offset=` —
  paginated, `limit` 100 per call. `listAllClauses()` in
  `web/src/lib/api.ts` follows pages until `total` is reached; it
  never assumes one page covers a document (gold-msa.docx segments
  to 27 clauses, more than the server's default limit of 20).
  Results are sorted by `ordinal` defensively, in the client as
  well as by the server.
- `GET /api/v1/clauses/{id}` — typed helper `getClause()` exists
  for future use; the panel does not need it (the list response
  already carries `text_content` and the span), so it makes no
  per-clause request.
- `POST /api/v1/documents/{versionId}/segment` — typed helper
  `segmentDocument()` exists for tests and tooling. **M3-A (workstream E) added a "Segment clauses" action to the viewer** (see §1a): the panel itself stays read-only; the action is a version-level control mounted above it.

## 1a. Segment action (M3-A workstream E — reverses the §9 deliberate omission)

- The viewer now has a "Segment clauses" action directly above
  the panel (`web/src/components/segment-action.tsx`, mounted in
  the viewer page; the panel itself is untouched and stays
  read-only). It calls the existing `POST /documents/{id}/segment`
  via `segmentDocument()` in `web/src/lib/api.ts` — no new
  endpoint, no `api.ts` change.
- First segmentation runs immediately. A second segmentation
  requires explicit confirmation in an inline `role="alertdialog"`
  (never `window.confirm`) explaining in plain words that the
  current clauses — including their clause IDs — will be replaced
  and previously verified evidence references will become stale.
  Cancel sends no request; "Replace clauses" sends one.
- States: checking (button disabled until the clause count is
  known), processing (button disabled + in-flight ref guard, so a
  double-click issues exactly one request), success ("Segmented N
  clauses using {classifier_version}."), error (plain-language
  reason via `segmentErrorMessage()` — the 409 reuses the server's
  "Only a ready or partially extracted document version can be
  segmented." — plus a Retry button). After success the page
  remounts the panel (new `key`) and clears the active clause,
  because re-segmentation replaces every clause ID.
- The section is labelled "Segmentation", not "Segment clauses":
  accessible-name matching is substring-based, and a region named
  "Segment clauses" made `getByRole("region", { name: "Clauses" })`
  resolve to two elements in the M2-C E2E spec.
- Full detail: `docs/m3/06-viewer-segment-action.md`.

## 2. Highlight mechanism — what was actually built

The highlight surface is the **extracted text, not the rendered
PDF**. This is stated honestly because it is the mechanism that
exists; no PDF text-layer highlight was built or is claimed.

- The version-level concatenated text is the page rows joined in
  page order with a single `"\n"` separator — the same rule as
  backend `join_pages()` (`docs/m2/01` §1). Clause
  `start_char`/`end_char` are offsets into that joined text.
- `joinPageTexts(pages)`, `pageStartOffsets(pages)`,
  `verifyClauseSpan(pages, clause)`, and
  `splitTextForClause(pageText, pageStart, clause)` in
  `clause-panel.tsx` implement the offset arithmetic on the client.
  `verifyClauseSpan` returns true only when
  `joined[start_char:end_char] === text_content`; a clause that
  fails it shows a plain-words warning in the panel and is never
  trusted as evidence.
- When a clause is selected, the viewer page:
  1. moves the PDF viewer to `start_page` (`onSelectClause` →
     `goToPage`), and
  2. marks the clause active, so the selected page's extracted text
     (`<pre>` in Pages & text) and — for DOCX — the flowing text
     render the clause's overlapping character range inside
     `<mark class="bg-highlight-evidence">` (token
     `--highlight-evidence`, already in the design system).
- The panel itself shows the clause's full stored `text_content`
  inside a `<mark>` under "Exact supporting text", with a
  **Show in text** button that scrolls to the extracted-text view
  (and switches to the Pages & text tab below 1024 px, where the
  panes are tabs).
- Across the pages a multi-page clause covers, the highlighted
  ranges plus the `"\n"` page separators reconstruct `text_content`
  exactly; this is asserted in Vitest (see §7).

What this is not: react-pdf renders the page, and the panel does
not annotate the rendered PDF page. A reader who wants the clause
in the rendered page uses the page navigation; the exact words are
in the extracted text and in the panel.

## 3. Navigation and page ranges

- Clicking a clause navigates to `start_page`. A multi-page clause
  shows its range ("Pages 2–3") and lands on the first page; the
  full span stays identifiable in the text view, which shows the
  active clause's range on whichever page is selected.
- DOCX has one flowing page: the panel shows "Flowing text" for
  every clause and never renders an invented page number — not even
  "Page 1". Selecting a DOCX clause marks its span in the flowing
  text; there is no page navigation to perform.
- The navigation result is announced in an `aria-live="polite"`
  region: "Showing 5.1 NO LICENCE, Intellectual property, High
  confidence, Pages 2–3."

## 4. Labels, confidence, and uncertainty

- Clause type is shown as a human label ("Liability cap",
  "Governing law", …; full map in `CLAUSE_TYPE_LABELS`). The raw
  `clause_type` value is never shown.
- Confidence is shown as words only — "High confidence", "Medium
  confidence", "Low confidence". No probabilities, no percentages,
  no numeric scores anywhere in the panel.
- Uncertain clauses are distinct by text and shape, never colour
  alone: a dashed border, an "Uncertain" badge, and a plain-words
  note. Low confidence: "Uncertain — the boundary or label for this
  clause is unclear." Type `other`: "Other — this clause fits no
  label in the provisional taxonomy." A clause that is both shows
  both sentences.
- The panel title line is the clause number plus heading
  (`1.1 DEFINITIONS`); when the heading is absent it falls back to
  the type label.

## 5. Warnings (both visible, not in tooltips)

The panel footer always shows, in plain text:

1. "PactScope extracts and organises contract text. It does not
   provide legal advice." (the M1 disclaimer, `docs/m1/05` §8)
2. "Clause labels use a provisional taxonomy that has not been
   reviewed by a legal expert." (taxonomy v0.2 is provisional;
   D-10 expert review is still OPEN — see `docs/m2/02`.)

## 6. States

| State | What the user sees |
|---|---|
| Loading | "Loading clauses…" (`role="status"`). |
| Empty (no clauses) | "No clauses yet for this document version. Clauses appear here after the document has been segmented." Never presented as an error. |
| Error (fetch failed) | The API message, in `role="alert"`. A 404 — including another tenant's version — reads "Clauses are not available for this document." and renders no clauses. Cross-tenant versions already 404 at the viewer level (`getVersion`), so the panel never mounts for them; the 404 branch is defence in depth. |
| Segmented | The clause list in ordinal order, with the exact-text detail for the selected clause. |

Tenant isolation is enforced server-side (RLS + membership
check); the panel adds no client-side filtering and never renders
clauses from a version the caller cannot see — a failed fetch
renders nothing.

## 7. Accessibility and responsive decisions

- The clause list is a list of real `<button>` elements, so
  Enter/Space activate natively. ArrowUp/ArrowDown move focus
  between clauses, Home/End jump to the ends; the handler lives on
  the `<ul>` and moves DOM focus (roving focus by DOM order, no
  `tabindex` juggling — every button stays in the tab order).
  Visible focus comes from the global `:focus-visible` outline
  plus `focus-visible:outline-2` on the buttons. The viewer's
  existing window ArrowLeft/ArrowRight page navigation is
  untouched and does not conflict (different keys).
- Status and navigation results are announced via `aria-live`
  regions (`role="status"` for loading, `role="alert"` for errors,
  polite live region for navigation).
- Uncertain state is text + dashed border, never colour alone
  (M1 rule, `docs/m1/05` §9). The highlight uses the existing
  `--highlight-evidence` token with dark-mode value.
- Layout: the panel is a full-width section below the existing
  two-pane grid, so the M1 55%/45% split is unchanged. Clause
  buttons are full-width with wrapping text and no fixed widths;
  the exact-text block scrolls internally (`overflow-auto`).
  Verified at 360/768/1024/1280 px with zero horizontal overflow
  (E2E viewport test, M1 pattern).
- Touch targets: clause buttons are full-width rows (≥ 44 px
  tall in practice); the "Show in text" button is `h-9` (36 px),
  matching the viewer's other secondary buttons.

## 8. Verification

- Vitest `web/src/components/__tests__/clause-panel.test.tsx` —
  15 tests: ordering, pagination loop (server capped at 2
  rows/page), empty/error/404 states, uncertainty surfacing, DOCX
  no-page-numbers, page ranges, click → exact `<mark>` text +
  "Show in text", arrow-key/Enter navigation, both warning lines,
  no edit/approve/reject controls; plus 4 helper tests proving
  `verifyClauseSpan` passes on true spans and fails on tampered
  text, and that highlighted segments across pages reconstruct
  `text_content` exactly. Full suite: 36 passed (7 files).
- Playwright `web/e2e/clause-panel.spec.ts` — 5 tests: PDF order +
  multi-page navigation + exact-mark highlight; DOCX 27 clauses
  with no invented pages; keyboard End + Enter navigation;
  cross-tenant API 404 + no foreign panel; empty state + no
  overflow at 360/768/1024/1280. Run 2026-11-19 against live API
  :8001 + dev server :3001: **5 passed (1.2 min)**, after one
  fix to the spec itself (a strict-mode violation from
  `getByText("Clauses")` matching three elements; the product code
  was unchanged).
- `npm run typecheck`, `npm run lint`, `npm run test`,
  `npm run build` — all clean (see the workstream report for exact
  counts).

## 9. Deliberately not built

- **No PDF text-layer highlight.** The rendered PDF is not
  annotated; the extracted text is the highlight surface (§2).
  Annotating the react-pdf text layer would be a separate
  workstream (text-layer span mapping + re-render on page change).
- ~~**No "Segment" button in the panel.** Segmentation is a~~
  ~~deliberate API action; the viewer does not trigger it. E2E~~
  ~~segments via the API before opening the panel.~~ **Reversed in M3-A (workstream E):** the viewer now has a "Segment clauses" action above the panel (see §1a); the panel itself stays read-only.
- **No clause editing, approve/reject, or reviewer workflow**
  (founder §4). The panel is read-only by design; a test asserts
  no such control exists.
- **No `GET /clauses/{id}` call from the panel.** The list
  response already carries everything the panel shows; the typed
  helper exists in `api.ts` for future use.
- **No hierarchy display.** `parent_clause_id` is returned by the
  API but the panel lists clauses flat in document order; nesting
  is a viewer-design decision for a later milestone (M2-B kept
  parents flat under attached section headings — see `docs/m2/01`
  §13).
