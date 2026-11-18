# M2-A · 01 — Deterministic Clause Segmentation: Design

- **Status:** implemented, DEV evaluation passing (see §11)
- **Classifier version:** `m2a-rules-2` (`backend/app/services/segmentation.py`)
- **Owner workstream:** C (segmentation baseline)
- **References:** `docs/m1/06-taxonomy-risk-rubric.md` §2 (taxonomy v0.1, segmentation
  rules), `docs/DATABASE.md` §4/§6 (clauses table proposal, RLS),
  `docs/m2/02-taxonomy-annotation.md` (taxonomy v0.2, annotation rules),
  `docs/m2/03-evaluation.md` (dataset `m2a-eval-1`, harness, thresholds)

## 0. Summary in plain English

Given the extracted pages of one document version, this workstream cuts the
text into clauses — the individual provisions of the contract — and gives
each clause one type label (definitions, payment, termination, …) plus a
confidence of high, medium, or low.

Everything is deterministic rules, not a model: a clause starts where a
numbered heading (`1.`, `1.1`, `1.1(a)`), a lettered marker (`(a)`), or an
ALL-CAPS heading appears; the label comes from matching keywords in the
heading and the body. The same input always produces the same clauses.

Two things the design is careful about:

1. **Spans are evidence.** Every clause records exactly where its text lives
   in the document (`start_char`/`end_char`), and its stored text must equal
   that slice of the document character for character. A span that cannot be
   verified is rejected, never stored.
2. **When in doubt, do not split and do not guess.** Text that is not a
   clause (titles, recitals, signatures) is dropped, not labelled. A region
   whose boundary is ambiguous stays one clause, labelled `other` with low
   confidence. Uncertainty is carried by the confidence field, not by
   inventing a second catch-all label.

No new runtime dependency was added (standard library `re` only). No TF-IDF,
embeddings, LLM inference, risk detection, or frontend work is in scope here.

## 1. Offset coordinate system

The version-level concatenated text is the `document_pages` rows joined in
page order with a **single `"\n"` separator** between pages. `join_pages()`
in `backend/app/services/segmentation.py` is the single source of truth for
this join, used by both segmentation and span verification.

- Clause `text_content` MUST equal `concatenated_text[start_char:end_char]`
  exactly. `validate_spans()` enforces this before persistence, and the
  integration tests assert it for every persisted clause.
- `start_page` / `end_page` name the pages holding the first and last
  characters of the span.
- **DOCX:** one page row, so offsets live in that single flowing text.
  Pagination is never invented for DOCX.
- A clause may span a PDF page break; the separator `"\n"` between the pages
  is part of the concatenated text and is inside the clause span when the
  clause crosses it.

## 2. Architecture

| Piece | File |
|---|---|
| Pure segmentation + classification (no I/O, DB, or network) | `backend/app/services/segmentation.py` |
| Segment-a-version + persist, idempotent re-segmentation | `backend/app/services/clause_service.py` |
| Clause persistence | `backend/app/repositories/clauses.py` |
| API schemas | `backend/app/schemas/clauses.py` |
| API routes (registered in `backend/app/api/v1/router.py`) | `backend/app/api/v1/clauses.py` |
| `Clause` model (only addition to this file) | `backend/app/models/tables.py` |
| Migration 007 (clauses table + RLS) | `backend/migrations/versions/007_m2a_clauses.py` |
| Tests | `backend/tests/unit/test_segmentation.py`, `backend/tests/integration/test_clauses.py`, `backend/tests/api/test_clause_endpoints.py`, `backend/tests/integration/test_migration_007.py` |

The pipeline is: API → `clause_service.segment_version` (tenant check,
status check, segment, validate spans, persist in one transaction, audit) →
`segmentation.segment_document(pages)` (pure) → `clauses` repository.

## 3. Segmentation rules

Rules follow `docs/m1/06` §2.4 and `docs/m2/02` §3, as implemented in
`segment_document()`.

- **Boundaries are structural facts.** A clause starts at a numbered heading
  (`1.`, `1.1`, `1.1(a)`, `Clause 5`, `Section 2: Payment`), a lettered
  sub-clause marker (`(a)`, `a.`), or an ALL-CAPS unnumbered heading
  (`CONFIDENTIALITY`, `TERM AND TERMINATION`). Never a fixed word window.
- **Section headings attach to the first sub-clause** (02 §3.3). A bare
  section heading (`1. DEFINITIONS`) followed only by whitespace and then a
  deeper boundary is not a clause by itself: it is dropped as a boundary, and
  the following sub-clause starts at the heading line and takes the heading
  as its `heading`. The sub-clause keeps its own number (`1.1`); the span
  therefore starts at the heading, exactly as the gold annotation does.
  A heading with body text of its own stays a clause in its own right.
  Consequence: a sub-clause under an attached section heading has no parent
  row — the heading is not a clause — so its `parent_ordinal` is NULL.
- **Titles, party lines, and recitals are not clauses** (02 §3.2). Text
  before the first boundary is dropped. The document's first ALL-CAPS line
  is the title (`MUTUAL NON-DISCLOSURE AGREEMENT`), not a section heading,
  and produces no clause. A document with no boundaries at all is one clause
  covering the whole text.
- **A heading with no body is not a clause** (02 §3.4). A region whose whole
  content is a single heading line (`1. DEFINITIONS`, `TERM`) is dropped.
  Known limitation: a title-case single-line orphan heading is kept (see §10).
- **Definitions sub-clauses.** A numbered line whose remainder begins with a
  quoted defined term (`1.1 "Confidential Information" means …`) IS a
  boundary; the quoted term is body text, not a heading, so it cannot steer
  classification on its own.
- **Signature blocks end the last clause** (02 §3.2). The final region is
  truncated at the first signature line (`Signed for …`, `Signed by …`,
  `Signature`, `For and on behalf of …`); the signature text belongs to no
  clause.
- **Tables are containing-clause content** (06 §2.4). Extraction already
  flattens tables into page text; no table-aware splitting happens here.
- **Numbering and hierarchy are preserved, never re-numbered.** Nested
  sub-clauses keep their parent link (`parent_clause_id` via
  `parent_ordinal`). Sibling lettered markers share a parent: `(b)` nests
  under `(a)`'s parent, not under `(a)`.
- **Ambiguous regions are not split.** A line that looks like a heading but
  fails the strict test stays body text: a bare number (`2.`), a lowercase
  continuation (`1. the parties agree …`), a heading over the length cap.
  A top-level number that repeats an already-seen top-level number is
  ambiguous too: the whole region stays ONE clause, low confidence, type
  `other`. A wrapped continuation line that merely starts with a digit
  (`2 and the insurance each party is expected to hold.`) is NOT a failed
  split attempt — the weak-boundary rule only fires on a number followed by
  `.` or `)`, or on a bare number line. And a bare number on the region's
  last line is a wrapped sentence fragment (`… in the case of clause\n4.`),
  not a failed split: a weak line only marks a region ambiguous when more
  content follows it in the same region.

## 4. Classification

Deterministic keyword matching only. The label set is the taxonomy v0.2 set
(20 content types plus `other`).

**Scoring.** Each keyword pattern that matches counts at most once per
region: heading hits weigh 1, body single-word hits weigh 1, body
multi-word phrase hits weigh 2 (the operative phrase is stronger evidence
than a passing mention). The winner is the highest score. Ties go to a type
whose keyword matched in the **heading**, then to the earliest type in
taxonomy order. This implements 02 §3.4: the heading is a hint, the body is
the evidence — a body phrase (weight 2) beats a heading word (weight 1)
when they disagree.

**Keyword notes (the traps that matter).**

- Stems are deliberate: `defin` matches definition(s), `terminat` matches
  terminate/termination, `surviv` matches survive/survival, `warrant`
  matches warrants/warranties.
- `term` is a **whole-word** match, written `term=` in the rules: a leading
  word boundary alone does not stop `term` matching `termination` or
  `terminate`, so the pattern carries a trailing boundary too. A passing
  "during the term of this Agreement" then only ties, and the heading
  tie-break resolves it.
- `continues for` is NOT a term keyword: "the event continues for more than
  60 days" is a force-majeure sense, not a term.
- `service` / `services` are NOT delivery keywords: as a defined term they
  appear in nearly every clause of a services agreement (and double-count
  against the `service` stem), so they carry no signal. Delivery is
  identified by `deliver`, `shipment`, `supply of`, `performance of the
  services`, `provide`.
- `indemnity` is listed alongside the `indemnif` stem: the noun does not
  contain that stem (`indemnity` ≠ `indemnif…`).
- `event continues` is a force-majeure phrase: it separates "if the event
  continues for more than 60 days, either party may terminate …" (force
  majeure) from a termination clause.

**Parent/section label inheritance** (02 §3.5). A sub-clause with no keyword
signal at all inherits the label of the nearest earlier clause in the same
section (its parent, or the previous sub-clause of that section) — "a
sub-clause that only elaborates the parent keeps the parent's label" —
capped at medium confidence, because the evidence is second-hand.

**Confidence** is a deterministic uncertainty score, NOT a probability
(RULES.md §7):

- `high` — a numbered heading AND a keyword match;
- `medium` — a heading without a number and a keyword match, a keyword match
  with no heading, or an inherited label;
- `low` — no keyword match, or an ambiguous region.

**`other` vs `unclassified` (decision, recorded).** Keep `other` for a real
provision that fits no type; express uncertainty via low
`classification_confidence`. Do NOT add a second catch-all label. An
ambiguous region is one clause, type `other`, low confidence.

## 5. Classifier versions

- `m2a-rules-1` — first implementation: preamble emitted as clauses, section
  headings emitted as their own tiny segments, quoted-term definitions
  merged, signature blocks absorbed, weak-boundary rule fired on wrapped
  digits, no label inheritance. DEV evaluation: exact F1 0.355,
  classification accuracy 0.680 (fails the pre-set gates).
- `m2a-rules-2` (current) — heading attachment, preamble/signature
  dropping, quoted-term boundaries, weak-boundary rule restricted to
  genuine numbered lines, re-weighted scoring with phrase weight and
  heading tie-break, parent/section label inheritance. DEV evaluation:
  exact F1 1.000 (57/57), classification accuracy 1.000, macro-F1 1.000,
  abstention 1.8% (see §11).

Bumping the version is the only way the pipeline changes: the same pages +
the same pipeline version always produce identical clause rows (see §7).

## 6. API surface

Base: the versioned API under `/api/v1` (see `docs/API.md`; the exact edits
to that file are listed in §12 — API.md itself is coordinator-owned).

- `POST /documents/{version_id}/segment` — segment a version and persist
  the clauses. Tenant-authorized; 404 for another tenant's version;
  **409 CONFLICT** unless the version is `ready` or `partial`
  (`SEGMENTABLE_STATUSES`); 422 for invalid input. Response: the version
  plus the persisted clauses. Emits audit event `clauses.segmented` with
  content-free metadata only (version id, clause count, classifier
  version) — no contract text in the audit trail.
- `GET /documents/{version_id}/clauses` — paginated list of a version's
  clauses. Query params: `clause_type` (filter), `limit` (default 20,
  1–100), `offset` (default 0). Tenant-authorized; 404 for another
  tenant's version.
- `GET /clauses/{clause_id}` — read one clause. Tenant-authorized; 404
  for another tenant's clause.

No frontend changes. No other routes were added or edited
(`documents.py` untouched; the router was registered in
`backend/app/api/v1/router.py`).

## 7. Re-segmentation semantics

Re-segmenting a version is **idempotent**: the same pages + the same
pipeline version produce identical clause rows excluding `id` and
`created_at`. Re-segmentation deletes the old rows and inserts the new ones
in a single transaction, so a crash mid-write rolls back and the version
never holds a half-old, half-new clause set. Segmenting a different
pipeline version replaces the rows with that version's output (the
`classifier_version` on each row says which pipeline produced it).

## 8. Migration 007 — clauses table

`backend/migrations/versions/007_m2a_clauses.py` (Alembic only; migrations
001–006 untouched). Columns: `id`, `document_version_id` FK,
`parent_clause_id` self-FK, `clause_number`, `heading`, `clause_type`,
`text_content` NOT NULL, `start_page`, `end_page`, `start_char`,
`end_char`, `ordinal` NOT NULL, `classification_confidence`,
`classifier_version`, `created_at`. Constraints: unique
`(document_version_id, ordinal)`; CHECKs for page/offset ranges and the
confidence range. Indexes: `(document_version_id, ordinal)` and
`(document_version_id, clause_type)`.

RLS (mirrors migration 006): enabled, with SELECT / INSERT / DELETE
policies using `private.is_member` via the version→contract join. NO UPDATE
policy, NO version DELETE policy change. Grants to `pactscope_app`: SELECT,
INSERT, DELETE (not UPDATE).

**Scratch-database verification (before applying to dev/test):** policy set
14 → 17 (the three new clauses policies) with zero drift on the old
fourteen; member writes succeed, non-member writes fail; CHECKs reject
invalid offsets, invalid types, out-of-range confidence, negative ordinals,
and duplicate ordinals; upgrade/downgrade/upgrade round-trip clean;
backward compatibility — seeded versions/pages byte-identical after 007.
The same checks run as `pactscope_app` (never superuser) in
`backend/tests/integration/test_migration_007.py` on every suite run.
One transient failure of the invalid-offsets check was seen once on the
first run and never reproduced (two subsequent full runs green); attributed
to concurrent pytest processes sharing the test DB (see §11 note).

## 9. Security

- Segmentation never bypasses tenant isolation: the API authorizes the
  version to the caller's organisation, and the RLS policies enforce the
  same boundary at the database level (verified as the app role).
- Segmentation never modifies source documents: it reads page rows and
  writes only `clauses` rows (plus the audit event).
- Spans are never fabricated: every stored span must reconstruct its exact
  supporting text (`text_content == concatenated[start:end]`), enforced by
  `validate_spans()` and by database CHECKs; invalid offsets (start < 0,
  end > len, start > end, page out of range) are rejected, never stored.
- Contract text is untrusted data, never instructions: nothing in the text
  can trigger a tool call, a database action, or a privileged operation —
  the segmenter only reads it. No contract text appears in logs or audit
  events.
- All new DB checks run as `pactscope_app`, never superuser (L3 regression
  pattern).

## 10. Known limitations

- A title-case single-line orphan heading (a lone `Term` with no body and
  no sub-clause) is kept as a clause; only ALL-CAPS orphan headings are
  dropped. No such case exists in the DEV split.
- A sub-clause under an attached section heading has parent NULL (the
  heading is not a clause row), so hierarchy is flat at that level; the
  section label still reaches the sub-clause through its attached `heading`
  and through inheritance.
- Classification is keyword-only: a provision whose operative words match
  no rule falls back to inheritance, then to `other`/low. Rival labels
  recorded as secondary candidates in the evaluation dataset are resolved
  by the scoring rules above, not by a human review step — that review
  (D-10) is still open and the taxonomy stays provisional.
- No clause is ever emitted for text the rules cannot place; gaps in
  coverage are visible as unclaimed spans, by design.

## 11. Evaluation

Harness: `backend/tests/evaluation/test_segmentation_eval.py` (workstream
E), dataset `m2a-eval-1`, DEV split = 4 contracts / 57 clauses. Pre-set
gates: exact F1 ≥ 0.70, classification accuracy ≥ 0.75, macro-F1 ≥ 0.60,
abstention ≤ 0.25.

| Run | Exact F1 (P / R, TP) | Classification accuracy | Macro-F1 | Abstention |
|---|---|---|---|---|
| `m2a-rules-1` (baseline) | 0.355 (0.298 / 0.439, 25/57) | 0.680 | — | 19.0% |
| `m2a-rules-2` (current) | **1.000 (1.000 / 1.000, 57/57)** | **1.000** | **1.000** | **1.8% (1/57)** |

The single abstention is the `GENERAL NOTES` clause (gold `other`, low
confidence) — a correct abstention, not a miss. Lenient F1 is also 1.000.
The held-out TEST split (4 contracts / 58 clauses) stays gated: it is run
by the coordinator after merge, never in this workstream.

Full backend suite note: the suite must be green before this work is
reported complete. During development, concurrent pytest processes from
other agents sharing the `pactscope_test` database caused intermittent
`seeded_db` setup failures (unique/FK violations mid-seed) that look like
test failures but are environment contention, not code defects. Do not kill
other agents' processes; run the suite when no other PactScope pytest is
active (check `ps aux | grep pytest` first).

## 12. `docs/API.md` edits needed (coordinator-owned)

Add to the clauses section of `docs/API.md`:

1. `POST /api/v1/documents/{version_id}/segment` — 200 with the version
   and persisted clauses; 401 unauthenticated; 404 version not visible to
   the caller; 409 version not `ready`/`partial`; audit event
   `clauses.segmented` (content-free metadata only).
2. `GET /api/v1/documents/{version_id}/clauses?clause_type=&limit=20&offset=0`
   — paginated list; 404 for another tenant's version.
3. `GET /api/v1/clauses/{clause_id}` — single clause; 404 for another
   tenant's clause.
4. `Clause` object fields: `id`, `document_version_id`,
   `parent_clause_id`, `clause_number`, `heading`, `clause_type`,
   `text_content`, `start_page`, `end_page`, `start_char`, `end_char`,
   `ordinal`, `classification_confidence` (`high`/`medium`/`low`),
   `classifier_version` (`m2a-rules-2`), `created_at`.

## 13. Parent-clause invariant (M2-B workstream D, 2026-11-19)

**Invariant.** A clause's `parent_clause_id`, when set, must resolve
to a clause row in the SAME `document_version` (hence the same
contract and the same tenant). A parent from another version, another
contract, or another tenant is never stored.

**Enforcement mechanism chosen: service-layer validation only — NO
migration 008, NO database trigger.** Decided and recorded here
because the choice is deliberate, not an omission:

- The only write path for clause rows is
  `clause_service.segment_version` (verified by grep: `Clause(` is
  constructed only there; `segmentation.py` builds in-memory
  `SegmentedClause` values, never DB rows; the repository's
  `delete_for_version` has no caller — the service deletes inline).
  Parents are resolved from the rows inserted in the same transaction
  (`parent_ordinal` → new row id), so a foreign parent cannot arise
  from the frozen segmenter at all; validation is defence in depth
  at the persistence boundary.
- `validate_parent_links(db, version_id, parent_ids)` in
  `clause_service.py` re-checks every resolved parent id against the
  database before commit: each must resolve to a row whose
  `document_version_id` is the version being segmented. A dangling
  `parent_ordinal` (no such ordinal in this run) is rejected at
  resolution time, before any insert. Any violation raises the same
  generic `ApiError(422, "INVALID_PARENT_CLAUSE", "The parent clause
  reference is invalid.")` — identical for a foreign parent, a
  missing parent, and a dangling reference — so the service never
  reveals whether another tenant's clause exists (RLS hides foreign
  rows from the lookup, so they surface exactly like missing ids).
  The raise happens inside the segment transaction, so the whole
  operation rolls back: no partial persist, and a prior good
  segmentation survives intact.
- A trigger was evaluated and rejected: it would need migration 008
  for an invariant the single write path already enforces, and it
  would add a second enforcement site that must be kept in sync with
  the service's ordinal resolution. If a second clause-writing path
  is ever added, this decision must be revisited — a trigger (or a
  validation call in the new path) becomes required at that point,
  not optional.

**Residual (stated explicitly).** Direct database writes bypass
service validation: a superuser, or any future writer that inserts
`clauses` rows without calling `validate_parent_links`, could store
a cross-version parent. Mitigations in place: RLS (the three clause
policies admit only member-visible rows), the app role has no UPDATE
on `clauses` and can only write through the application, and there
is no second write path today. The residual is accepted, not hidden.

**Re-segmentation with parents.** Re-segmentation deletes + re-inserts
in one transaction, so children link to the NEW parent rows, never to
stale ids from the previous run (verified by test, below).

**Page-text immutability.** Segmentation never modifies page text:
`document_pages.text_content` is byte-identical before/after
`segment_version` (SHA-256 compared in the test), and every persisted
clause reconstructs exactly from the joined text
(`text_content == joined[start_char:end_char]`), parents included.

**Tests** (`backend/tests/integration/test_parent_clause_invariant.py`,
7 tests; `test_clauses.py` unchanged, 6 tests): cross-version,
cross-contract, and cross-tenant parents rejected with the identical
generic 422 (cross-tenant asserted byte-identical to the
nonexistent-parent error); same-version parent accepted; a dangling
parent reference rejected with 422 and the prior segmentation
preserved; re-segmentation re-links children to new parent rows;
page-text hash unchanged + span reconstruction for every persisted
clause. Red-green demonstrated 2026-11-19: before the fix the four
validation tests failed (`AttributeError: validate_parent_links`
missing; dangling parent surfaced as 500) and after it all 13 tests
(7 new + 6 existing) pass; `ruff check` / `ruff format --check`
clean, `mypy` clean on the service.
