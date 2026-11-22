# M2-A · 01 — Deterministic Clause Segmentation: Design

- **Status:** implemented, DEV evaluation passing (see §11)
- **Classifier version:** `m2c-rules-3` (active as of M3-C; `m2c-rules-2`, `m2c-rules-1`, and `m2a-rules-2` frozen — see §5 and §16)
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
- `m2a-rules-2` (frozen — was current through M2-B; see §14) — heading attachment, preamble/signature
  dropping, quoted-term boundaries, weak-boundary rule restricted to
  genuine numbered lines, re-weighted scoring with phrase weight and
  heading tie-break, parent/section label inheritance. DEV evaluation:
  exact F1 1.000 (57/57), classification accuracy 1.000, macro-F1 1.000,
  abstention 1.8% (see §11).
- `m2c-rules-1` (frozen — was current through M2-C; see §14) — lettered
  headings, title-case unnumbered headings, section-body clauses,
  same-top parent resolution, guarded parent-first inheritance.
  DEV evaluation: exact F1 1.000 (60/60), classification accuracy
  1.000 (see docs/m2/08 §2.3.1).
- `m2c-rules-2` (frozen — was active through M3-B-R2; see §15) — classifier-only
  fixes for the force-majeure / renewal / notices / ip scoring
  contests lost on attested R1 DEV phrasing, plus heading-once
  scoring, tie/rival confidence capping, and one narrow
  segmentation guard (wrapped date lines are not boundaries).
  Evaluation: m2a–m2c identical to v1; m2d DEV exact F1 0.942 →
  1.000, completeness 0.750 → 0.800; m2d TEST exact F1 0.966 →
  1.000, completeness 0.810 → 0.845; R1 DEV full-document
  classification 104/132 → 132/132 (see docs/m3/20 §4–§5).
- `m2c-rules-3` (frozen — was active through M3-C; see §16) — the segmenter's
  classification/scoring rules are identical to `m2c-rules-2`; the
  version bump records a PIPELINE change: PDF extraction now
  inserts a blank line at layout-detected paragraph breaks
  (vertical gap ≫ modal line pitch, via pypdf `visitor_text`),
  so the v2 paragraph-split machinery operates on PDFs exactly as
  on DOCX, plus a page-boundary guard and per-clause uncertainty
  flags (U1–U10). Evaluation: m2a–m2d, R1 DEV, and R2 DEV
  identical to v2 on every split (see §16.4); m3c DEV exact F1
  0.958, completeness 0.884 (see docs/m3/28 §7).
- `m2c-rules-4` (frozen — was active through M3-C-R1; see §17) — classifier-only
  correction of the indemnity / confidentiality / liability-cap
  distinction: an indemnity subject test (operative cover-promise
  beats a topic word), a secrecy-duty gate for the bare
  `confidential` stem, and "hold harmless" as an indemnity phrase
  keyword. Evaluation: m3c DEV end-to-end 0.895/0.789/0.838 →
  0.995/0.938/0.966 (indemnity→confidentiality 6 → 0); R2 DEV
  0.891/0.873/0.882 → 0.928/0.940/0.934 (indemnity→confidentiality
  2 → 0); m2a–m2d DEV, R1 DEV, and all clause boundaries identical
  to v3 (see docs/m3/35).
- `m2c-rules-5` (frozen — was active through M3-C-R2; see §18) —
  classifier-only correction of the v4 secrecy-duty gate: the duty
  list gains the missing phrasings as one set (`hold … in confidence`
  within 80; treat window 40→80 + newline-tolerant tail;
  protect/safeguard window 40→120; "shall not pass … to any person",
  "disclose only the minimum", "use … only for", "(return|destroy) …
  confidential"). No keyword, threshold, label, or risk-rule change.
  Evaluation: m3c-r1 DEV end-to-end 0.995/0.921/0.956 (186,1,16) →
  0.995/0.970/0.982 (196,1,6); `confidentiality_survival` recall
  0.444 → 1.000; `indemnity_scope` recall stays 1.000;
  indemnity/confidentiality confusion stays 0 both ways; m3c and
  m3b-r2 DEV byte-identical to v4; all clause boundaries identical
  to v4 (see docs/m3/37).
- `m2c-rules-6` (frozen — was active through M3-C-R3 workstream C;
  see §19) — classifier-only
  prohibition-duty conjunction credit: a stem-less clause matching
  BOTH a direct prohibition and a bounded enforcement duty gains
  confidentiality +2, capped at medium confidence with the runner-up
  as rival. No keyword, threshold, label, or risk-rule change.
  Evaluation: m3c-r2 DEV end-to-end 1.000/0.906/0.951 (183,0,19) →
  1.000/0.926/0.961 (187,0,15); `confidentiality_survival` recall
  0.778 → 1.000; `indemnity_scope` recall stays 1.000; FP 0 on every
  DEV corpus. On the fresh m3c-r3 DEV extract the credit fires 0
  times (no enforcement duty in the corpus) and every number is
  byte-identical to v5 — see docs/m3/40 §7.4 and §9.1. All clause
  boundaries identical to v5 (see docs/m3/40 §4).
- `m2c-rules-7` (active as of M3-C-R3 workstream C2; see §20) —
  classifier-only paraphrase-duty credit: a stem-less clause stating
  its secrecy duty in one of nine bounded paraphrase idioms (keep to
  itself, hand over to no outsider, safeguard/protect from being
  seen, use-only-and-copy-nothing, circulate nothing beyond staff,
  give back and keep no copies, treat as the private business, not
  publish or post, regard as confidential) gains confidentiality +2,
  capped at medium confidence with the runner-up as rival. No
  keyword, threshold, label, or risk-rule change. Evaluation: fresh
  m3c-r3 DEV end-to-end 0.983/0.881/0.930 (178,3,24) →
  0.979/0.941/0.960 (190,4,12); `confidentiality_survival` recall
  0.111 → 0.778 at e2e (1.000 at classifier level — the e2e
  shortfall is a pre-existing 13.2 entire_agreement→survival
  inheritance mislabel meeting CS-01's last-survival-wins partner
  selection, see docs/m3/42 §7.3 and §9.1); `indemnity_scope`
  recall stays 1.000; m3c-r2, m3c-r1, m3c, and m3b-r2 DEV
  byte-identical to v6. All clause boundaries identical to v6 (see
  docs/m3/42 §4).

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

M3-B (workstream D, docs/m3/04 §8): re-segmentation also invalidates
risk findings and locks the version row. At the start of the
transaction — after the version is loaded and confirmed segmentable,
before the previous-count read and the DELETE — `segment_version`
takes `SELECT ... FOR UPDATE` on the `document_versions` row and
holds it until commit; the analysis service takes the SAME lock, so
segmentation and analysis serialize (whoever holds the lock first
completes, the other waits, then sees the new state). Immediately
after the DELETE, `risk_lifecycle.invalidate_findings_for_version`
marks every `proposed` finding on the version `stale` with reason
`RESEGMENTED` in the same transaction — EVERY re-segmentation,
including a byte-identical one, by founder override of design §7.2
(see docs/m3/04 §8.1; do not restore the byte-identical exception
without a founder decision and a verified identity-preserving
mechanism). The findings and their evidence spans are retained as
history; only their status changes and their clause links null out.
If any later step fails, the rollback undoes the invalidation too.
Do not remove the lock or the invalidation hook: the next workstream
that touches this transaction must keep both.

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
   `classifier_version` (active rules version — `m2c-rules-1` as of
   M2-C; earlier rows carry `m2a-rules-2`), `created_at`.

M3-B-R2 note (2026-11-20): the active classifier version is now
`m2c-rules-2` (docs/m3/20 §8); rows segmented earlier carry
`m2a-rules-2` or `m2c-rules-1`. The M2-C sentence above is the
historical record.

## 13. Parent-clause invariant (M2-B workstream D, 2026-11-19)

**Invariant.** A clause's `parent_clause_id`, when set, must resolve
to a clause row in the SAME `document_version` (hence the same
contract and the same tenant). A parent from another version, another
contract, or another tenant is never stored.

**Enforcement mechanism chosen: service-layer validation AND database enforcement (migration 008, M3-A).** Decided and recorded here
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
- Database enforcement (migration 008, M3-A, 2026-11-19): the invariant is now also enforced in the database — same-version composite FK `(document_version_id, parent_clause_id)` REFERENCES `clauses (document_version_id, id)` (DEFERRABLE INITIALLY DEFERRED, replacing 007's existence-only self-FK), self-parent CHECK, and deferred constraint trigger `trg_clauses_parent_acyclic` with a recursive ancestor walk (plain invoker-rights function, not SECURITY DEFINER, so RLS applies to its reads; a cross-tenant parent is rejected by the FK, whose check bypasses RLS). The trigger judges the final state at commit, so forward references within one re-segmentation transaction commit. Full detail in `docs/m3/02-database-parent-integrity.md`. The service validation stays as defence in depth at the persistence boundary and as the source of the generic 422 (a DB-level failure at commit would otherwise surface as a 500).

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
17 tests after the M2-C extension; `test_clauses.py` unchanged, 6 tests):
cross-version, cross-contract, and cross-tenant parents rejected with
the identical generic 422 (cross-tenant asserted byte-identical to the
nonexistent-parent error), including mixed valid+foreign parent lists
and nested-chain cases; same-version parent accepted; a dangling
parent reference rejected with 422 and the prior segmentation
preserved; forward/self parent references (the only way to express a
cycle through the segment path) rejected with 422 and the prior
segmentation preserved; deep nesting (4 levels) persists with its
chain intact; re-segmentation with a new shape drops every old parent
link; page-text hash unchanged through segment + re-segment + a
differently-shaped re-segment. Red-green demonstrated 2026-11-19:
before the fix the four validation tests failed (`AttributeError:
validate_parent_links` missing; dangling parent surfaced as 500) and
after it all 13 tests (7 new + 6 existing) pass; `ruff check` /
`ruff format --check` clean, `mypy` clean on the service. The M2-C
extension (10 more tests, 17 total) needed no service change — every
new rejection and every new pass was already the behaviour of the
M2-B code, which is itself evidence for the sufficiency conclusion
in the M2-C addendum below.

### M2-C addendum — parent-invariant sufficiency review (2026-11-19, workstream D)

**Write-path enumeration (grep-verified at HEAD `3983c73`).** Every
path that can create or modify a `clauses` row:

| # | Path | Creates/modifies clauses? | `validate_parent_links` (or equivalent) runs? |
|---|---|---|---|
| 1 | `clause_service.segment_version` (only caller: `POST /documents/{version_id}/segment`) | YES — the only production write: inline `DELETE` of the version's old rows, then `Clause(...)` inserts in one transaction | YES — twice over: ordinal resolution rejects any `parent_ordinal` not yet inserted (forward/self reference) before the insert, and `validate_parent_links` re-checks every resolved parent id against the DB before commit |
| 2 | `repositories/clauses.py` | NO — `get_clause` / `list_clauses` / `count_clauses` are reads; `delete_for_version` has NO caller (the service deletes inline) and deletes a whole version's rows, which cannot create a bad parent link | n/a |
| 3 | API routes (`api/v1/clauses.py`) | NO — besides the POST above, only GET list/get | n/a |
| 4 | `segmentation.py` | NO — builds in-memory `SegmentedClause` values, never DB rows | n/a (its parent ordinals are structurally earlier-only — see below) |
| 5 | `ml/tfidf_classifier.py` | NO — classifies in-memory segments | n/a |
| 6 | Migrations (001–007) | 007 creates the table + self-FK only; no migration writes clause rows | n/a — the FK checks parent *existence* only, not version match |
| 7 | Seed scripts (`backend/app/seed/`, `scripts/seed*.py`) | NO — seed no clauses | n/a |
| 8 | Eval dataset generators (`scripts/generate-m2*.py`, `train-tfidf.py`) | NO — in-memory expected clauses / model artifacts, never DB rows | n/a |
| 9 | Retention/backup/restore scripts | NO clause writes (`restore.py` deletes version/page rows as superuser; it writes no `clauses` rows) | n/a |
| 10 | Tests/fixtures (NOT production paths) | YES, by design, via superuser `_super_conn` or app-role direct SQL — only to create the foreign parents the invariant tests reject, and to probe what the DB itself enforces | NO — deliberately bypassed; that bypass is exactly what the residual tests pin |

**Why the segment path cannot express a foreign parent or a cycle
(structural, not just checked).** `segmentation.py` resolves a parent
from a stack of *earlier* clauses only (`parent_ordinal` is always a
strictly smaller ordinal; a sub-clause under an attached section
heading has `parent_ordinal` NULL — §3/§10). `segment_version`
resolves ordinals to ids in insert order, so a parent id can only
ever be a row inserted earlier in the same transaction, in the same
version. A foreign parent, a forward reference, a self reference,
and any cycle are all unexpressible in that path; the resolution
check and `validate_parent_links` are defence in depth on top of a
shape that already excludes them. The M2-C tests prove each half:
deep nesting passes, forward/self/3-cycle attempts fail with 422
and the prior segmentation intact.

**Race analysis.** The properties `validate_parent_links` checks are
immutable for the lifetime of a row: `document_version_id` and
`parent_clause_id` cannot change after insert — the app role has no
UPDATE grant and no UPDATE policy on `clauses` (verified: an
app-role UPDATE is refused with `InsufficientPrivilege`). A parent
row cannot be deleted while a child references it (self-FK, default
`NO ACTION`). The validation SELECT runs in the same transaction
after the flush and before commit, so it sees exactly the rows being
committed. A concurrent re-segmentation of the same version deletes
then inserts in its own transaction; row locks serialize the two,
and the worst case is a failed transaction, not a silently stored
cross-version link. A concurrent re-segmentation of a *different*
version cannot affect this version's parents (its delete is scoped
by `document_version_id`). No race in the reviewed paths can store a
cross-version parent through the service.

**Decision: migration 008 LANDED (M3-A, 2026-11-19, workstream B).** The M2-C NO-008 decision was revisited because the founder ordered the demonstrated residual addressed before persistent risk findings exist. The new decision: enforce the invariant in the database with the smallest combination that covers all three properties — composite FK (same-version) + self-parent CHECK + deferred acyclic trigger (cycles). The trigger protects against writers who hold database credentials and bypass the API; it does not stop a superuser (a superuser can drop or disable a trigger — stated as the remaining caveat). The cost argument from M2-C (a second enforcement site) was accepted as proportionate once the residual was a demonstrated bypass rather than a theoretical one: the trigger judges only the final committed state and needs no knowledge of the service's ordinal resolution. The tripwire is now satisfied by construction: any writer — including a second clause-writing path — is bound by the database. The two M2-C residual-pinning tests were inverted when 008 landed (direct SQL now fails); this section was rewritten accordingly.

**Residual (stated explicitly).** The M2-C demonstrated residual is CLOSED for every non-superuser writer: direct app-role SQL is now rejected for cross-version, cross-contract, cross-tenant, nonexistent, self-parent, 2-cycle, and 3-cycle parents (battery in `backend/tests/integration/test_migration_008.py`). What remains: no DB constraint binds a superuser — a superuser can disable or drop the trigger (and the FK); a superuser's accidental bad write fails while they stand. `validate_parent_links` still checks version membership only (it does not detect a self-parent or a cycle — the production path cannot produce either shape, and the DB now enforces both). What would detect a violation: no runtime detector exists today; the audit query below finds every violation class (run as superuser against a suspect database):

```sql
-- Cross-version / cross-tenant parents:
SELECT c.id, c.document_version_id, p.document_version_id AS parent_version
FROM clauses c JOIN clauses p ON p.id = c.parent_clause_id
WHERE p.document_version_id <> c.document_version_id;
-- Self-parents:
SELECT id FROM clauses WHERE parent_clause_id = id;
-- Cycles (any length), via a recursive walk from each row:
WITH RECURSIVE walk(id, parent_clause_id, depth, path) AS (
  SELECT id, parent_clause_id, 1, ARRAY[id] FROM clauses
  WHERE parent_clause_id IS NOT NULL
  UNION ALL
  SELECT c.id, c.parent_clause_id, w.depth + 1, w.path || c.id
  FROM clauses c JOIN walk w ON w.parent_clause_id = c.id
  WHERE NOT (c.id = ANY (w.path))
)
SELECT id FROM walk WHERE parent_clause_id = ANY (path);
```

Two tests previously pinned the residual; both were inverted when migration 008 landed (`test_direct_sql_cross_version_parent_rejected_by_database`, `test_database_rejects_self_parent_and_cycle`): direct SQL now fails at the database, and the inversion is itself the proof the enforcement is live. Neither test is permission to write clauses outside `segment_version`.

**Page-text immutability (M2-C extension).** The page-text test now
covers the whole persistence path, not just one segmentation: page
hash + per-page text are byte-identical before segmentation, after
segmentation, after re-segmentation, and after a re-segmentation
with a different clause shape — while the clause set itself changes
(6 → 2), proving the re-segmentations ran. No contract text is
fabricated or silently rewritten, and no page row is added or
removed.

## 14. M2-C rules `m2c-rules-1` (workstream B, 2026-11-19)

M2-C hardened deterministic segmentation for numbering schemes the
frozen rules could not see at all (lettered sections, title-case
unnumbered headings) and for two structural shapes they mishandled
(DOCX long single-line sub-clauses, section headings carrying
their own operative text). Results, per-dataset before/after, and
the audit trail are in docs/m2/08 §2; this section records the
design decisions so a later reader can tell why each rule exists
and what it deliberately does not do.

### 14.1 Versioning decision (why the default stays frozen)

`CLASSIFIER_VERSION = "m2a-rules-2"` is FROZEN and remains the
default of `segment_document(pages,
classifier_version=CLASSIFIER_VERSION)`. The new version is
`ACTIVE_CLASSIFIER_VERSION = "m2c-rules-1"`, listed in
`KNOWN_CLASSIFIER_VERSIONS`; any other version raises
`ValueError`. The production service passes the active version
explicitly (`clause_service._segment` → `segment_document(pages,
classifier_version=ACTIVE_CLASSIFIER_VERSION)`), and stored rows
carry `classifier_version` from the returned clauses, so the
audit metadata names the rules that actually ran.

The default stays old deliberately, against the task's suggestion
to default to the new version: A's baseline test
(`test_m2c_independent_eval.py::test_m2c_baseline_evaluation`)
calls `segment_document(pages)` with no version through the M2-A
harness `load_segmenter()`, and it must keep measuring the frozen
baseline — silently redefining "baseline" to the new rules would
make the comparison meaningless. Likewise `_classify(heading,
body)` keeps the frozen `_KEYWORD_PATTERNS` as its default
(`test_m2b_comparison.py` calls it with two arguments and asserts
the scorer label equals the stored label); v1 passes
`_KEYWORD_PATTERNS_V1` explicitly. All new behaviour is branched
on a `new_rules` flag; the frozen code path is never edited, and
the gate test proves it by reproducing A's baseline numbers
exactly (docs/m2/08 §2.2). `SegmentedClause.classifier_version`
is now set explicitly from the version argument.

`clause_service._segment` passes the version only when the
configured segmenter accepts it (checked by signature
inspection): the parent-invariant integration tests replace the
segmenter with 1-arg fakes, and a bare versioned call would raise
`TypeError` in them. The real path was verified to store
`classifier_version="m2c-rules-1"`; the signature check never
swallows an error raised inside the segmenter itself.

### 14.2 The new rules

- **Long-remainder rejection dropped.** The frozen rule rejected a
  numbered line as a boundary when its rest exceeded 200 chars
  with no `". "` in it. DOCX flowing text puts a whole clause body
  on one line, so long single-sentence sub-clauses were rejected
  (manufacturing §4/§5 merges). Dropped in v1 only; PDF text is
  wrapped at 78 chars, so the cap rarely fired there and its
  removal changes nothing on PDF corpora.
- **Lettered headings** (`_LETTERED_RE`). `A.`/`B.` with a
  title-like rest → section heading (either case); `A.1` → depth-2
  sub-clause; `A.1(a)` → depth 3; a quoted-term rest → heading
  `None` (a definition, not a title). Uppercase letter + body
  sentence → section-body clause (§14.3); lowercase letter + body
  sentence falls through to the old list-marker rule (sponsorship
  `a.` markers stay sub-clause markers, as under the frozen
  rules).
- **Title-case unnumbered headings** (`_is_title_case_heading` /
  `_is_title_like`, hyphen-aware, e.g. `Non-Solicitation`). A
  standalone short line (1–5 words, each capitalised or a small
  word, ≤60–80 chars, no terminal punctuation, no `|`) is a
  heading when the previous line is blank (DOCX) or
  sentence-ending (PDF) and the next non-empty line is longer body
  text — never the first content line. The previous-line guard is
  what blocks wrapped continuation lines (e.g. `Schedule 1.`
  ends with `.`; `as shown on the map in` has no terminal
  punctuation on the line before it).
- **Section-body clauses and same-top attachment.** A heading
  line and a body line sharing one top number or letter now
  attach: `_attach_section_headings` also attaches a bare section
  heading to a following section-body boundary with the same
  top-level number/letter, and numbered depth-1 boundaries carry
  `is_section_body` in v1 only. Without this the duplicate-top
  rule treated the body line as a failed split and forced the
  whole section to `other`/low (research / licence Article 4).
  **Attach-loop guard:** a boundary that already carries an
  attached heading is a clause, never a heading for the next
  boundary — otherwise a single-line section-body clause would
  attach the following sub-clause to itself and be dropped. PDF
  wrapping blocked this in all three corpora (diagnostic eval
  identical before/after the guard); the guard protects DOCX
  single-line section-body clauses.
- **Same-top parent resolution and guarded parent-first
  inheritance.** After the depth pop, stack entries whose
  top-level number differs from the child's top are skipped (child
  top `None` → old behaviour preserved), so a clause under an
  attached section heading keeps parent NULL, matching the gold
  `parent_number` rule, and cross-section parents (licence
  5.1–11.4 → Article 4; test-service-02 1.1–2.2 → SERVICES)
  disappear. Inheritance prefers the parent's label, but only
  when the parent is not `other` and its top equals the child's
  top; otherwise the frozen nearest-earlier-same-top sibling rule.
  `_top_level_number` now returns `A` for `A`/`A.1`/`A.1(a)`;
  `(a)` markers still return None as before.
- **Keyword changes** (`_KEYWORD_RULES_V1`, whole-type
  replacements, each with its DEV/m2b evidence in a code
  comment): payment += `pay=`, `interest=`; delivery:
  `provide` → `provide=` + `provides` + `providing`, +=
  `carry out`, `availab`, `install`, `fault`; ip:
  `licence`/`license` → whole-word `licence=`/`license=`, +=
  `belong`, `publish`, `trade mark`, `trademark`;
  non_solicitation += `employ`; notices += `delivered by hand`
  (weight 2); warranties += `warrants that` (weight 2). The
  whole-word change stops the defined term `Licensed Software`
  from scoring ip; the `provide` change stops the defined party
  term `Provider` and the conjunction `provided that` from
  scoring delivery. Full evidence table: docs/m2/08 §2.1.

### 14.3 What was deliberately not changed

- **`funding`, `instalment`/`installment`, `paid` were not
  added.** `funding` would flip research 5.1 ip → payment;
  every DEV/m2b instalment clause also carries `pay`/`interest`
  (and the `install` stem covers US `installment`, leaving a
  UK/US spelling asymmetry documented in docs/m2/08 §2.5);
  `paid` (`fees paid`) would flip consult F.1 liability_cap →
  payment on a tie.
- **Bare `event` kept.** It mislabels sponsorship c12
  (`other` → force_majeure — the defined term `Event` is the
  festival), but removing it would break DEV manufacturing 7.1
  (force_majeure). Same defined-term trap class as
  `Provider`/`Licensed`; the residual is recorded in docs/m2/08
  §2.5, not tuned on TEST.
- **No new rules for preambles, definitions, signature blocks,
  tables, or page-spanning clauses.** None of the three corpora
  produced a failure in those shapes that a new rule could fix
  without inventing boundaries; the conservative rule stands
  (preserve the source text, mark uncertainty — low confidence,
  `other` where appropriate). Every stored span still
  reconstructs exactly from the joined page text
  (span-reconstruction invariant, unit-tested).
- **No TF-IDF activation or retraining, no LLM, no training, no
  embeddings, no new dependencies** (stdlib only). Taxonomy stays
  v0.2 provisional (D-10 qualified expert review still OPEN).

### 14.4 Verification

- New unit tests: `backend/tests/unit/test_segmentation_m2c.py`
  (19 tests) + the 19 existing `test_segmentation.py` tests: 38
  passed.
- Gate test
  (`test_m2c_independent_eval.py::test_m2c_new_rules_gate`):
  frozen baseline reproduced exactly; TEST thresholds and
  completeness floors all pass (docs/m2/08 §2.3.3).
- D's invariant tests (`test_parent_clause_invariant.py`): 17
  passed after the `clause_service.py` change.
- `test_m2b_comparison.py` passes unchanged (frozen `_classify`
  default preserved).
- `ruff check` + `ruff format --check` clean; `mypy` clean on
  `segmentation.py` and `clause_service.py`.

## 15. M3-B-R2 rules `m2c-rules-2` (workstream C, 2026-11-20)

M3-B-R2 fixes the classifier scoring contests the M3-B-R1
evaluation lost on attested phrasing (docs/m3/18 audit §4; R1
report §5–§6): all 11 R1 force-majeure clauses landed in
`termination`, renewal lost to `term`, notices lost to
`delivery`, ip lost to `delivery`/`other`. No new labels — the
existing `force_majeure` label (taxonomy v0.2 §2.15) is used, and
the taxonomy's operative-effect test (§3.1) decides each contest.
Full per-fix before/after evidence: docs/m3/20.

### 15.1 Versioning decision

`CLASSIFIER_VERSION = "m2a-rules-2"` stays FROZEN as the
`segment_document` default, and `_classify` keeps the frozen
`_KEYWORD_PATTERNS` as its default, for the same reasons as §14.1
(the frozen baseline tests must keep measuring the frozen rules).
The new version is `ACTIVE_CLASSIFIER_VERSION = "m2c-rules-2"`,
listed in `KNOWN_CLASSIFIER_VERSIONS` alongside both frozen
versions; `m2c-rules-1` is now frozen and selectable in exactly
the same way. All new behaviour is branched on a `new_rules_v2`
flag; the frozen code path and the v1 tuples are never edited.
`clause_service` picks the active version up automatically (it
passes `ACTIVE_CLASSIFIER_VERSION` through); only its docstring
changed.

**Sequencing note (blocks end-to-end analysis, not the
segmenter):** `risk_rules.py` has its own
`KNOWN_CLASSIFIER_VERSIONS = ("m2a-rules-2", "m2c-rules-1")`,
and `analysis.py` imports it and rejects unknown classifier
versions (P-02, 422 `CLASSIFIER_VERSION_UNKNOWN`). Clauses
produced under `m2c-rules-2` fail closed in end-to-end analysis
until workstream D adds `"m2c-rules-2"` to that tuple — exact
patch spec in docs/m3/20 §8. Pure-segmenter work (m2a–m2d clause
evaluations, provenance via `clause_service`) is unaffected.

### 15.1a Registration surface (all three places, every bump)

A classifier version is not registered until it is listed in
ALL THREE places below; the `m2c-rules-2` bump repeated the
M2-C gap by landing the first two and leaving the third to a
separate workstream, which blocked the R2 harness's end-to-end
path at its version assert (docs/m3/20 §8). The next bump must
land all three together (or in one sequenced handoff that names
the third explicitly):

1. **`backend/app/services/segmentation.py`** (workstream C):
   `ACTIVE_CLASSIFIER_VERSION`, `KNOWN_CLASSIFIER_VERSIONS`,
   and the frozen `CLASSIFIER_VERSION` default. This is what the
   segmenter emits and what the clause evaluations measure.
2. **`backend/app/services/risk_rules.py`** (workstream D):
   `KNOWN_CLASSIFIER_VERSIONS` (line 72). This is what the risk
   engine enforces: `evaluate_rules` (A-07) and `run_analysis`
   (P-02) both reject an unregistered version, and the R2
   harness fails its `_require_classifier_registered` assert
   before evaluating anything. A version that is live in (1)
   but missing here is segmentable but unanalysable.
3. **`docs/m2/01-segmentation-design.md`** (this file): §5
   version list + the version section (§14, §15, …). This is
   the human-readable record that (1) and (2) agree.

To verify a bump end-to-end, run the R2 harness DEV path with
the version selected explicitly
(`PACTSCOPE_M3B_R2_CLASSIFIER_VERSION=<new version>`,
`PACTSCOPE_M3B_R2_RULE_VERSION=<installed rule version>` —
the harness defaults are the previous versions, so an
unselected run silently measures the old ones) and confirm the
DEV tests pass; the TEST tests stay gated
(`PACTSCOPE_RUN_M3B_R2_EVAL=1`) and are never run for tuning.
The rule version has the same shape of gap: the installed
`RULE_SET_VERSION` in `risk_rules.py` (now `m3b-rules-3`) must
match the harness's requested `RULE_VERSION`, or the harness
fails its `_require_rule_version` assert first.

### 15.2 The new rules

- **Subject tests** (`_subject_override`, v2 only, run after
  keyword scoring on the full clause text, first match wins in
  fixed order): (1) force_majeure — an event-list word plus relief
  language (prevents/stops a party from performing, non-liability
  for delay/failure, "while the event", "event goes on/lasts/
  continues", suspension); an event word without relief is NOT
  force majeure (an ending right that merely mentions a flood as
  its trigger stays `termination`). (2) renewal — "renews
  automatically" / "automatically renew" / "auto-renew", "notice
  of non-renewal", or extend + agreement/period, UNLESS the span's
  subject is the first period ("initial term" / "starts on" —
  this is what keeps the m2a dev-service-01 c14 gold `term` trap
  as `term`). (3) notices — a notice/notify word plus a notice
  method ("must be sent", "sent to", "by email", "deemed
  received", "delivered by hand", "must notify … within", "raise
  a claim"), no delivery operative duty, not a duty to tell about
  a specific event belonging to another type ("data breach" /
  "personal data" — taxonomy §2.18), and only when the keyword
  winner is `delivery` / `other` / `termination` (a
  confidentiality clause with a subordinate breach-notification
  sentence stays `confidentiality` — R1 DEV nda-01 c03, saas-01
  c12). (4) ip — an ownership statement ("owns … rights" within
  20 chars, "belong to", "ownership of", "all rights in"), no
  delivery operative duty, same winner guard as notices.
  (5) assignment — "no right to end/terminate" plus a
  change-of-control phrase, only when the keyword winner is
  `termination`. (6) termination via carry-out — delivery's whole
  score is "carry out", its object is a duty/obligation, and an
  operative ending right is present. (7) delivery vs payment —
  winner is payment but payment has no operative pattern while
  delivery does ("must deliver/supply/provide", "deliver the …
  to"). (8) termination vs payment — winner is payment, an
  operative ending right is present, and the ending is FOR
  non-payment ("fails to pay" / "non-payment").
- **Keyword additions** (`_KEYWORD_RULES_V2`, whole-type
  replacements, each with its DEV evidence in a code comment):
  force_majeure += "event goes on", "event lasts", "outside a
  party's control", "outside its control", "outside its reasonable
  control", "outside the party's control", "stops a party from
  performing", "prevents a party from performing", "liable for the
  delay", "liable for a failure to perform"; termination += "ends
  this agreement"; renewal += "extend"; delivery += "access to";
  ip += "owns", "right to run"; notices += "notify", "raise a
  claim", "raise any claim"; data_protection += "data breach",
  "personal information" (R2 round); assignment += "ownership
  change", "transfer this agreement" (R2 round — bare
  "transfer" stays out: payment/ip in the older corpora);
  payment += "instalment" (the §14.3 claim that every instalment
  clause also carries `pay`/`interest` is false for R1 DEV
  supply-01 c03 — "The annual fee for the produce is NZD 240,000,
  paid in monthly instalments of NZD 20,000" carries no other
  payment keyword), "paying" (R2 round — "late in paying the
  subscription fee", payment in every DEV hit, 4/4);
  definitions += "will have the meaning" (R2 round);
  confidentiality += "secret" (R2 round — nda-01 c03 has no
  "confidential" word at all).
- **Heading scored once** (v2 only): the body region for scoring
  is `risk_text.operative_text(content, heading)` — the full text
  minus a genuine title heading only; body-like headings (a whole
  first sentence) return unchanged, preserving the R1
  heading-strip lesson (docs/m3/16).
- **Ties and close contests** (v2 only): the rival is recorded
  when there is an exact tie OR the runner-up scored ≥ 2, and any
  subject-test override records the keyword winner as the rival;
  a rival present (or an override) caps confidence at medium — a
  tie is never high-confidence (taxonomy §5.3). Clean wins
  (margin ≥ 2 over a runner-up below 2) record no rival. The
  rival lives in the new `SegmentedClause.secondary_candidate`
  field (in-memory only, default `None`, `None` for all older
  versions) — the `Clause` model has no such column, so X-03
  still cannot fire on persisted rows; that residual is documented
  in docs/m3/20 §6, not hidden.
- **Wrapped date lines are not boundaries** (v2 only,
  `_DATE_FRAGMENT_RE`): a line that is a day number + month name +
  year (e.g. "14 January 2031.") is not a numbered depth-1
  boundary. Independently evidenced by the R1 DEV nda-01 c04/c05
  exact-span mismatch (a wrapped date line at the end of clause
  3.1's sentence was detected as boundary "14" and attached as a
  section heading to 3.2). Before: R1 DEV exact spans 130/132;
  after: 132/132. m2a–m2d segmentation is unchanged or improved
  (see §15.4).
- **Paragraph split** (v2 only, `_expand_paragraph_regions`): a
  region splits into one clause per blank-line-separated
  paragraph, with a heading-like block attaching to the next
  paragraph as its heading (or merging backward if trailing) and
  a continuation paragraph getting a synthetic boundary with no
  number (the number is not in the text, so it is not
  fabricated). Two guards keep the older corpora whole: (1) a
  blank line splits only at a clean sentence boundary
  (`_is_clean_paragraph_break` — previous block ends with
  terminal punctuation, next starts with a capital letter or
  digit; a blank line inside a sentence is a wrap), and (2) in a
  document that HAS numbered boundaries, a clean-sentence
  continuation splits only when it is a genuinely different
  provision (`_is_different_provision` — on its own it classifies
  to a real label, winner score ≥ 2, different from the first
  paragraph's label). In a document with no numbered boundaries
  at all, every clean sentence boundary splits. Evidenced by the
  R2 DEV saas-01 gap (17 clauses emitted for 35 gold; docs/m3/20
  §1.7, §3.4): R2 DEV exact spans 165/204 → 197/204. The
  unguarded form regressed m2a–m2d (m2a DEV exact F1 1.000 →
  0.915) and was narrowed on DEV evidence before accepting it.

### 15.3 What was deliberately not changed

- **Bare event-list words** ("flood", "fire", "war") are not
  standalone keywords — evidence only inside the force-majeure
  subject test (they would re-open the sponsorship c12 defined-term
  trap, §14.3).
- **"renews automatically" / "automatically renew" are not
  keywords** — subject-test only, because the m2a c14 gold `term`
  trap contains "renews automatically" ("starts on the Effective
  Date and continues for an initial term of 24 months, then renews
  automatically…"). Likewise "successive periods" / "further
  terms of" and "extension" ("extension of time" risk) are not
  added; "brand" has no DEV attestation.
- **"notification" / "notified"** are not added (not attested as a
  gap); **"paid"** stays out (consult F.1 liability_cap trap,
  §14.3); the US spelling **"installment"** stays out (the
  `install` stem already matches it as delivery — the v1 UK/US
  asymmetry, docs/m2/08 §2.5 — no US-spelled instalment clause is
  attested in any DEV corpus); bare **"fee"** stays out (39 DEV
  clauses across 9 gold labels — it would flip correctly-labelled
  liability_cap/indemnity clauses on a tie; docs/m3/20 §3.4).
- **No single-newline paragraph split** (docs/m3/20 §3.4): the PDF
  transfer pairs (supply/franchise 16.1s) are separated by one
  newline, indistinguishable from a wrapped line; splitting on
  single newlines would over-split ordinary two-sentence clauses.
  **No leading-space span change**: the 3 saas 1-char trims are a
  span convention difference, reported not fixed.
- **No `risk_rules.py` change** (workstream D owns it); no new
  guard module (classifier-side confidence capping + rival
  recording was sufficient); no schema migration
  (`secondary_candidate` is in-memory only — see §15.2); no
  threshold moves; taxonomy stays v0.2 provisional (D-10 still
  OPEN); CoC-02 untouched.

### 15.4 Verification

- New unit tests: `backend/tests/unit/test_segmentation_m2c_r2.py`
  (41 tests, red-green verified) + the 19 `test_segmentation.py`
  + 19 `test_segmentation_m2c.py` + `test_risk_text.py` tests:
  111 passed (single run).
- Reproducibility: the m2a–m2d evaluations re-run under
  `m2c-rules-1` reproduce the recorded baselines exactly on all
  seven splits (command: `backend/.venv/bin/python
  .tmp/eval_r2.py m2c-rules-1` — a scratch probe importing the
  existing harnesses, not a harness edit).
- No regression under `m2c-rules-2` (same probe): m2a DEV 1.000 /
  1.000, m2a TEST 1.000 / 0.983, m2b 1.000 / 1.000, m2c DEV 1.000 /
  1.000, m2c TEST 1.000 / 0.931 — all identical to v1; m2d DEV
  exact F1 0.942 → 1.000, accuracy 0.789 → 0.817, macro-F1
  0.733 → 0.789, completeness 0.750 → 0.817; m2d TEST exact F1
  0.966 → 1.000, accuracy 0.839 → 0.845, macro-F1 0.739 → 0.800,
  completeness 0.810 → 0.845. R1 DEV full-document: exact spans
  130/132 → 132/132, classification 104/130 → 132/132,
  completeness 0.788 → 1.000. R2 DEV full-document: exact spans
  165/204 → 197/204, classification 137/165 → 185/197,
  completeness 0.672 → 0.907 (docs/m3/20 §3.4).
- R2 harness DEV (`test_m3b_r2_gold_dev` +
  `test_m3b_r2_e2e_dev`, `PACTSCOPE_M3B_R2_CLASSIFIER_VERSION=
  m2c-rules-2 PACTSCOPE_M3B_R2_RULE_VERSION=m3b-rules-3`): both
  PASS under v2 (docs/m3/20 §8.3).
- Provenance + STALE: the two
  `test_classifier_version_provenance_r2.py` tests pass (scoped
  solo), and the existing byte-identical STALE test passes under
  ACTIVE `m2c-rules-2` (docs/m3/20 §7).
- Gate test
  (`test_m2c_independent_eval.py::test_m2c_new_rules_gate`,
  `PACTSCOPE_RUN_M2C_EVAL=1`): passes under v2 — part (b) now
  measures v2 and all thresholds + completeness floors hold
  (docs/m2/08 §2.3.3 bars).
- The frozen m2d baseline test
  (`test_m2d_independent_eval.py::test_m2d_baseline_evaluation`)
  asserts `ACTIVE_CLASSIFIER_VERSION == "m2c-rules-1"` and needs a
  one-line literal pin to `"m2c-rules-1"` in its segmenter call to
  keep measuring the frozen baseline — harness touch, NOT applied
  here, handed to the coordinator (docs/m3/20 §8).
- `ruff check` + `ruff format`, `mypy` clean on
  `segmentation.py` and `clause_service.py` (final run
  2026-11-20). A clean full-backend-suite run is still owed and
  must be scheduled with the coordinator first (docs/m3/20 §9).

## 16. M3-C rules `m2c-rules-3` (workstream C, 2026-11-21)

M3-C fixes the frozen failure `m3b-r2-franchise-02` (a TEST PDF with
unnumbered ALL-CAPS headings whose 40 gold clauses came out as 16
one-per-section segments; 28 of 46 end-to-end false negatives) by
fixing the GENERAL class, never by tuning on that document's text.
The audit (`docs/m3/25`) established that text-only heuristics are
not sufficient for the general class (F12): the resolving signal is
the vertical gap between successive text lines versus the document's
modal line pitch, plus heading font size/bold, and pypdf 7.1.0 can
provide all three via the `visitor_text` callback with the current
stack and no new dependency (F8). The full design, evidence, and
per-case triage are in `docs/m3/28`; this section records the
version, the rules, and the verification numbers.

### 16.1 Design: the extractor surfaces paragraph structure

PDF extraction inserts a blank line (`"\n\n"`) at layout-detected
paragraph breaks, so the existing `_expand_paragraph_regions`
machinery (§15.2, previously a no-op on PDFs — audit F5) operates
on PDFs exactly as on DOCX. The rejected alternative — a
segmenter-side layout input — would have needed a new geometry
channel through stored page rows, `clause_service`, and the DB; the
extraction-side insertion reuses existing machinery, needs no schema
change, and is byte-identical on uniform-layout corpora.

- **Break rule** (`backend/app/services/extraction.py`,
  `_layout_paragraph_breaks`): a gap between successive visual
  lines is a paragraph break when gap ≥ 1.4 × modal line pitch
  AND gap − modal pitch ≥ 4.0 pt (`LAYOUT_PARAGRAPH_GAP_RATIO =
  1.4`, `LAYOUT_PARAGRAPH_GAP_MIN_EXTRA_PT = 4.0`). The modal pitch
  is the smallest gap among those with the highest count (wraps are
  the tightest spacing). Calibration on synthetic fixtures: 4 pt of
  extra spacing (18 pt gap) does not fire — conservative; 6/8/10 pt
  fire; 1 pt jitter (15 pt) never fires; uniform corpora (14.0 pt
  pitch, no extra spacing) never fire.
- **Visual lines:** pypdf splits one visual line into several
  plain-text lines when the font changes mid-line, so fragments are
  grouped by shared baseline y (tolerance 2.0 pt) into visual lines
  before gaps are measured. Fragments must zip 1:1 with the
  plain-text non-empty lines; any blank line already in the plain
  text, any length/text mismatch, or any non-positive gap
  (multi-column) falls back to plain text unchanged, recorded in the
  page metadata `layout_status` (`"ok"`, `"unaligned"`,
  `"unordered"`, `"no_geometry"`). The visitor never raises; a bad
  font matrix or non-numeric y degrades to `"unaligned"` and the
  plain text is kept.
- **Font size/bold are NOT split signals** (considered and
  rejected): headings are already detected by text regexes; size and
  bold identify headings, not paragraph breaks; a break after a
  heading is harmless because the heading is already a boundary.
  Gap-only splitting.
- **First-line indent is NOT implemented** (no DEV evidence; B's
  corpus does not use it) — recorded as a known unhandled signal in
  `docs/m3/28` §8.
- **Offsets stay self-consistent by construction:** the segmenter
  works on the STORED page text, so whatever the extractor stores
  is what offsets are measured against. On uniform-layout corpora
  the stored text is byte-identical (verified by SHA-256 over 99
  fixture files); on typeset corpora the stored text gains blank
  lines and later offsets shift, but `validate_spans` still passes
  for every segmented clause. Page metadata now carries
  `layout_status`, `layout_paragraph_breaks`, and
  `layout_modal_pitch_pt`.

### 16.2 The `m2c-rules-3` segmenter changes

The classification/scoring rules are identical under v3 and v2
(verified by a unit test comparing clause rows on blank-line-free
text, excluding `classifier_version` and flags). The version bump
exists because the PIPELINE behaviour changed and clause rows must
record which pipeline produced them.

- **Page-boundary guard (v3-only, fixes audit F4):** a blank line
  that is only the `join_pages` artefact — an empty line whose end
  offset equals the next page's start — never splits a region in
  `_expand_paragraph_regions`. A genuine paragraph break coinciding
  with a page end is unknowable from the text, so v3 under-segments
  conservatively there and flags U5. Cost case on m3c DEV
  franchise-01: two gold clauses merged into one because the
  genuine break fell exactly on a page end (see `docs/m3/28` §7).
- **Per-clause uncertainty flags (v3-only):**
  `SegmentedClause.uncertainty_flags: tuple[str, ...]` (new field,
  default empty; frozen/v2 rows carry `()` so their outputs are
  unchanged). Flags are computed by `_attach_uncertainty_flags`
  (pure; medians computed once per document) and exposed as
  `summarize_uncertainty(clauses) -> dict[str, list[int]]` (flag →
  sorted clause ordinals) and
  `unrecognised_heading_lines(text, clauses) -> list[tuple[int,
  str]]` (U4: line-start offset + line text). The definitions are
  reconciled to workstream D's diagnostic
  (`backend/app/services/segmentation_quality.py`,
  `docs/m3/29` §5) — see `docs/m3/28` §5 for the exact
  definitions, the two deliberate deviations from D (U9
  `Clause 1:` prefix handling; U10 empty-block guard), and the
  cross-check test proving the flags agree clause-for-clause with
  D's recomputation on four fixtures.
- **`PIPELINE_VERSION` bumped to `"m3c-extraction-1"`**
  (coordinator decision, M3-C workstream E, `docs/m3/30` §2):
  the extractor now inserts blank lines at layout-detected
  paragraph breaks (docs/m3/28 §2), so the version records the
  changed pipeline instead of claiming the M1 pipeline. The
  ripple C deferred is closed here: the `ingestion.py` hardcoded
  fallbacks now reference the `PIPELINE_VERSION` constant, and
  the extraction-metadata assertions pin the new value. The
  classifier version on the clause rows records the pipeline
  change as well; see `docs/m3/28` §6.

### 16.3 Registration (all three places together — §15.1a)

1. `backend/app/services/segmentation.py`:
   `ACTIVE_CLASSIFIER_VERSION = "m2c-rules-3"`,
   `KNOWN_CLASSIFIER_VERSIONS = ("m2a-rules-2", "m2c-rules-1",
   "m2c-rules-2", "m2c-rules-3")`, frozen
   `CLASSIFIER_VERSION = "m2a-rules-2"` default untouched,
   `CLASSIFIER_VERSION_V2 = "m2c-rules-2"` added.
2. `backend/app/services/risk_rules.py`:
   `KNOWN_CLASSIFIER_VERSIONS = ("m2a-rules-2", "m2c-rules-1",
   "m2c-rules-2", "m2c-rules-3")` (only line changed).
3. This document: §5 + this §16.

### 16.4 Verification

- New unit tests: `backend/tests/unit/test_segmentation_m3c.py`
  (18 tests) + `backend/tests/unit/test_extraction_layout_m3c.py`
  (7 tests), red-green verified (the segmentation file failed
  collection before the fix — `ImportError: summarize_uncertainty`;
  the extraction file failed 6/7 before the fix). 25/25 pass;
  `ruff check` clean on both services, `risk_rules.py`, and both
  test files.
- No regression under `m2c-rules-3` (probe importing the existing
  harnesses, `~/workspace/m3c-scratch/eval_m3c.py`): m2a DEV
  1.000 / 1.000, m2a TEST 1.000 / 0.983, m2b 1.000 / 1.000, m2c
  DEV 1.000 / 1.000, m2c TEST 1.000 / 0.931, m2d DEV 1.000 /
  0.817, m2d TEST 1.000 / 0.845 — identical to v2 on all seven
  splits. Frozen-version reproduction: the same probe under
  `m2c-rules-1` and under `m2c-rules-2` reproduces the recorded
  baselines exactly (v1: m2d DEV 0.942 / 0.750, m2d TEST 0.966 /
  0.810; v2: as above).
- R1 DEV full-document under v3: exact spans 132/132,
  classification 132/132, completeness 1.000 — identical to v2
  and recorded. R2 DEV: exact spans 197/204, classification
  185/197, completeness 0.907 — identical to v2 and recorded
  (per-contract nda 29/29, service 34/34, supply 35/37, saas
  32/35, franchise 34/36, distribution 33/33).
- R2 harness DEV (`test_m3b_r2_gold_dev` +
  `test_m3b_r2_e2e_dev`, `PACTSCOPE_M3B_R2_CLASSIFIER_VERSION=
  m2c-rules-3 PACTSCOPE_M3B_R2_RULE_VERSION=m3b-rules-3`): both
  PASS under v3 (gold OVERALL 0.955/0.980/0.967, support 150;
  e2e OVERALL 0.891/0.873/0.882, support 150).
- R1 harness DEV (`test_m3b_r1_e2e_dev`, alone): PASSES under v3
  (OVERALL 1.000/1.000/1.000, support 78). Running
  `test_m3b_r1_gold_dev` + `test_m3b_r1_e2e_dev` together in one
  invocation errored in the `eval_seed` fixture setup
  (`UniqueViolation` on `users_pkey`) — the same failure occurs
  when any two DB suites run against the single shared test DB
  concurrently (also seen with D's `test_segmentation_quality_api`
  and D's own `tests/unit tests/api` run); it is a shared-DB
  fixture-contention effect, not a v3 effect. The pair was
  re-run with a quiet DB and passed 2/2.
- DOCX behaviour unchanged: 11 DOCX contracts (m2a/m2b/m2c/m2d
  DOCX contracts + `m1/gold-msa.docx`) produce identical clause
  rows under v3 vs v2 excluding `classifier_version` and
  `uncertainty_flags`.
- m3c DEV harness under v3
  (`PACTSCOPE_M3C_CLASSIFIER_VERSION=m2c-rules-3
  PACTSCOPE_M3C_RULE_VERSION=m3b-rules-3`):
  `test_m3c_dataset_integrity` PASSES (corpus matches the
  2026-11-21 02:19 PKT freeze hashes);
  `test_m3c_gold_dev` PASSES (OVERALL 1.000/1.000/1.000, support
  194); `test_m3c_segmentation_dev` PASSES (exact-boundary
  P=0.980 R=0.936 F1=0.958, TP 250/267, 255 predicted, 0 invalid;
  matched-only classification accuracy 0.944, macro-F1 0.916;
  abstentions 6 (2.4%); completeness 0.884 (236/267); targeted
  unnumbered-PDF family P=0.935 R=0.809 F1=0.867, TP 72/89).
  v2-vs-v3 on the same DEV split: v3 improves by exactly +1 exact
  span (franchise-01 TP 35→36, F1 0.843→0.857); all other
  contracts identical. The mechanism is traced per-case in
  `docs/m3/28` §7.
- M1 gold / long-MSA (`test_m2a_long_fixtures.py` +
  `test_fixture_accuracy.py`): 16 pass. The gold tests compare
  whitespace-normalised text, so inserted blank lines are invisible
  to them; stored text for gold-nda/gold-supply/long-MSA gains
  blank lines (13/14/224/458/922) and offsets after each break
  shift, but spans stay self-consistent per version.
- D's diagnostic under v3: `test_segmentation_quality.py`
  34/34 pass; `test_segmentation_quality_api.py` 6/6 pass (with a
  quiet DB). D's `SAME_LABEL_GUARD_VERSIONS` already covers
  `m2c-rules-2` and `m2c-rules-3`, and `FLAG_VERSION =
  "m2c-rules-3"` — no D fallout.
- m3c e2e DEV (`test_m3c_e2e_dev`): PASSES under v3 (OVERALL
  0.895/0.789/0.838, support 194).
- STALE + provenance under v3: the byte-identical STALE test
  (`tests/integration/test_resegmentation_invalidation.py::
  test_byte_identical_resegmentation_stales_findings`) PASSES;
  `test_classifier_version_provenance_r2.py` 2/2 PASS.
- Full `tests/unit` + `tests/api` suite under v3 (2026-11-21,
  after the two version-pin fixes in §16.5): **482 tests, 0
  failures, 0 errors, 0 skipped** (serial, quiet DB; JUnit XML
  `~/workspace/m3c-scratch/unit-api-m3c.xml`).
- A clean full-backend-suite run is still owed and must be
  scheduled with the coordinator first (single shared test DB;
  suites must run serially — concurrent DB suites collide on the
  fixed synthetic fixture identities, see above).

### 16.5 Known version-pin fallout

The version bump is registered in the three §15.1a places, but
other files assert the literal string `"m2c-rules-2"`. Two were
fixed by workstream C on coordinator assignment (2026-11-21; see
`docs/m3/28` §9); the rest remain coordinator-owned:

- FIXED: `backend/tests/unit/test_segmentation_m2c_r2.py::
  test_version_constants` — now pins `m2c-rules-3` as active,
  `m2c-rules-2` as known/frozen (`CLASSIFIER_VERSION_V2`), and
  the 4-version `KNOWN_CLASSIFIER_VERSIONS` tuple.
- FIXED: `backend/tests/api/test_clause_endpoints.py::
  test_segment_then_list_filter_paginate_and_read` — now asserts
  the segment response equals `ACTIVE_CLASSIFIER_VERSION` (the
  literal pin lives in `test_version_constants`).
- `backend/tests/integration/test_analysis_api.py:72,287` —
  asserts `body["classifier_version"] == "m2c-rules-2"`.
  Confirmed 2026-11-21: 12 tests, exactly 2 failures
  (`test_analyze_happy_path`,
  `test_get_finding_happy_and_cross_tenant`), 0 errors.
- `web/e2e/risk-candidates.spec.ts:136,256,334` and
  `web/e2e/segment-action.spec.ts:184,213,240,296,327,350,381` —
  assert `"Segmented 15 clauses using m2c-rules-2"` /
  `"Classifier m2c-rules-2"`.
- NOT affected: `test_segmentation_quality.py` (literal
  `"m2c-rules-2"` arguments to `diagnose()` still pass — the
  diagnostic reports whatever version it is given, and its U10
  gate covers both v2 and v3);
  `test_classifier_version_provenance_r2.py` (monkeypatches the
  version explicitly — 2/2 pass under v3, §16.4);
  `docs/m3/27` (corpus doc, historical `m2c-rules-2` references
  describe the generator's observation, still true).

## 17. M3-C-R1 rules `m2c-rules-4` (workstream C, 2026-11-21)

M3-C verdict: NOT COMPLETE — `confidentiality_survival` FDP 0.400 vs ≤0.30 (12/12
FPs upstream, indemnity→confidentiality); `indemnity_scope` recall 0.250 (4/16);
`liability_cap` recall 0.414. Gold-level P=R=F1=1.000, so the rules are fine on
correct labels; the classifier label was wrong. Workstream A diagnosed three
ranked causes (`docs/m3/32`): #1 no operative-effect test for this pair — c19
scores confidentiality 1 (defined term "Confidential Material") vs indemnity 1
(verb "indemnify"), and no `_subject_override` test exists for indemnity; #2 the
taxonomy-order tie-break decides it wrong (`-index` picks confidentiality, index
1, over indemnity, index 9, on all 12 failing clauses); #3 the `confidential`
stem fires on a defined term with no secrecy-duty requirement, while the indemnity
side has a single verb stem, no heading signal, and "hold harmless" is not a
keyword. The full design, evidence, per-case triage, and hard-negative results
are in `docs/m3/35`; this section records the version, the rules, and the
verification numbers.

### 17.1 Design: operative effect decides, topic words do not

Three v4-only, deterministic mechanisms (all gated on
`patterns is _KEYWORD_PATTERNS_V4`; v1/v2/v3 paths untouched and frozen):

- **Indemnity subject test** (new `_subject_override` test, 4th in the fixed
  first-match order, after notices, before ip): an operative cover-promise — an
  indemnify / hold-harmless verb plus a loss/claim/cost/liability object within
  80 chars — beats any topic word, however the keywords scored it (including a
  higher scorer, e.g. ip 2 vs indemnity 1). Position guards: the verb must
  precede any secrecy-duty verb (confidentiality-first + indemnity-second stays
  confidentiality) and any cap statement (cap-first = cap; cap AFTER the verb =
  indemnity carrying its own cap, taxonomy §2.10). Verb pattern
  `\b(indemnif(?:y|ies|ied|ying)|hold\w*\s+harmless)\b`; noun forms
  ("indemnity", "indemnification") excluded — they are already keywords; the
  test needs an operative verb. No first-operative-sentence requirement
  (sentence-splitting on lowercased text is fragile against numbered prefixes).
- **Secrecy-duty gate for the bare `confidential` stem**
  (`_apply_v4_confidentiality_gate`, after `_score_types`, before winner
  selection): the stem scores only when the clause states a secrecy duty
  (`_SECRECY_DUTY_RE`: `keep … confidential/secret` within 120 chars; `(must|
  shall|will|should) not (disclose|reveal|use|share|publish|divulge|
  communicate)`; `not (to)? (disclose|…)`; `never (disclose|…)`; `duty of
  confidence`; `(safeguard|protect) … (confidential|confidentiality)` within 40;
  `treat … as confidential`). Other confidentiality keywords ("non-disclosure",
  "proprietary information", "secret") keep credit. "shall not apply" is
  deliberately NOT a duty verb.
- **"hold harmless" as an indemnity phrase keyword** (`_KEYWORD_RULES_V4` only,
  derived from V2): phrase, weight 2 in body.

Deliberately NOT changed: the generic taxonomy-order tie-break (30 non-indemnity
1–1 DEV ties resolve correctly); the heading double-count fix (STOPPED — zeroing
the heading region for body-like headings would flip 7 currently-correct DEV
winners; evidence in `docs/m3/35` §8); re-weighting `indemnif` to 2; "cover" as a
keyword; "cover … against/for … loss", "reimburse" / "defend" as subject-test
verbs; boundary/splitting logic (untouched — no boundary change occurred).

### 17.2 The `m2c-rules-4` segmenter changes

Classification-only. The segmenter's flags gain `new_rules_v4` (v4 only);
`new_rules_v3` now covers v3+v4 (page-boundary guard + uncertainty flags).
`SegmentedClause.secondary_candidate` docstring: "m2c-rules-2 only" →
"m2c-rules-2 and later"; `uncertainty_flags` docstring: "m2c-rules-3 only" →
"m2c-rules-3 and later". The rival-generation change: rivals that existed only
because the label was wrong disappear with the fix (m3c DEV rival present 54 →
46, rival==gold 6 → 0; R2 DEV 50 → 48, rival==gold 3 → 1 — the one remaining is
`m3b-r2-service-01-c15`, a pre-existing liability_cap→payment mislabel); 3
survival clauses lose a spurious confidentiality rival (label unchanged); the
delivery tie now records its rival on a CORRECT label. The rival is still not
blindly trusted: 46/46 (m3c) and 47/48 (R2) rival-carrying clauses are correctly
labelled with a genuine runner-up.

### 17.3 Registration (all three places together — §15.1a)

1. `backend/app/services/segmentation.py`:
   `ACTIVE_CLASSIFIER_VERSION = "m2c-rules-4"`,
   `CLASSIFIER_VERSION_V3 = "m2c-rules-3"` (now frozen),
   `KNOWN_CLASSIFIER_VERSIONS = ("m2a-rules-2", "m2c-rules-1", "m2c-rules-2",
   "m2c-rules-3", "m2c-rules-4")`, frozen
   `CLASSIFIER_VERSION = "m2a-rules-2"` default untouched,
   `CLASSIFIER_VERSION_V1 = "m2c-rules-1"`,
   `CLASSIFIER_VERSION_V2 = "m2c-rules-2"` preserved.
2. `backend/app/services/risk_rules.py`:
   `KNOWN_CLASSIFIER_VERSIONS = ("m2a-rules-2", "m2c-rules-1", "m2c-rules-2",
   "m2c-rules-3", "m2c-rules-4")` (only line changed — registration, not a rule
   change; workstream E owns all other `risk_rules.py` changes).
3. This document: §5 + this §17.

### 17.4 Verification

- New unit tests: `backend/tests/unit/test_segmentation_m2c_r4.py` (38 tests),
  red-green verified (34 fail on v3, 38/38 pass on v4). Positive + hard-negative
  cases for every §4 shape in the brief (see `docs/m3/35` §3); rival-behaviour
  tests; a boundary-identity test (6-clause synthetic doc: spans identical v3
  vs v4, only the indemnity label changes).
- Mechanism independence (counterfactual probe, `~/workspace/r1c-scratch/
  probe_mech.py`): gate alone fixes 7/8 targets, subject test alone 8/8,
  "hold harmless" alone 6/8; each changes NO other matched clause's label on
  m3c + R2 DEV; full v4 fixes 8/8.
- No regression under `m2c-rules-4` (DEV only): m2a–m2d DEV identical to v3 on
  every split; frozen-version reproduction passes (v1/v2 reproduce their
  recorded baselines exactly). R1 DEV full-document: exact spans 132/132,
  classification 132/132, completeness 1.000 — identical to v3. R2 DEV:
  exact spans 197/204, classification 185 → 187/197, completeness 0.907 →
  0.917 (boundaries identical). m3c DEV: exact F1 0.958 (unchanged),
  classification accuracy 0.944 → 0.968, macro-F1 0.916 → 0.951, completeness
  0.884 → 0.906 (242/267); boundaries identical (P=0.9804 R=0.9363 F1=0.9579,
  TP 250/267, 255 predicted).
- m3c DEV harness under v4 (`test_m3c_dataset_integrity` +
  `test_m3c_gold_dev` + `test_m3c_segmentation_dev` + `test_m3c_e2e_dev`): 4/4
  pass. Gold OVERALL 1.000/1.000/1.000. E2E OVERALL 0.995/0.938/0.966,
  TP/FP/FN 182/1/12 (v3: 0.895/0.789/0.838, 153/18/41), FDP 0.005 (was 0.105).
  Per-category: liability_cap 1.000/1.000/0.000 (29/0/0), indemnity_scope
  1.000/1.000/0.000 (16/0/0), confidentiality_survival 1.000/1.000/0.000
  (18/0/0); all other categories unchanged. The 1 remaining FP is ip_ownership;
  the 12 remaining FNs are known segmentation losses, 0 rule-error.
- R2 DEV harness under v4 (`test_m3b_r2_gold_dev` + `test_m3b_r2_e2e_dev`):
  2/2 pass. Gold OVERALL 0.955/0.980/0.967 (identical to v3). E2E OVERALL
  0.928/0.940/0.934 (v3: 0.891/0.873/0.882), FDP 0.072 (was 0.109).
- R1 DEV harness under v4 (`test_m3b_r1_gold_dev` + `test_m3b_r1_e2e_dev`):
  2/2 pass. Gold 78/0/0; e2e 71/0/7 (1.000/0.910/0.953) — IDENTICAL to v3 run
  on the same head (`c779c92` temp worktree, same 7 rule-error FNs with
  segmented==gold labels). The 78/0/0 in `~/workspace/pactscope/.tmp/
  m3b-r1-eval-results.json` is stale (written 2026-11-20 22:37 UTC, before the
  M3-C head and D's merge); the 7 rule-error FNs are workstream E's.
- Existing segmentation unit files (131 tests): v3 baseline on the same head
  130 pass / 1 fail; v4 125 pass / 6 fail — 1 pre-existing D-caused failure +
  5 v4-triggered (see §17.5). API spot checks: `test_clause_endpoints.py::
  test_segment_then_list_filter_paginate_and_read` PASSES;
  `test_analysis_api.py` 11/13 (2 pin failures, §17.5).
- `ruff check` + `ruff format --check` over `app/ tests/ migrations/`: clean
  (161 files formatted).

### 17.5 Known version-pin fallout

The version bump is registered in the three §15.1a places, but other files assert
the literal string `"m2c-rules-3"`. All are coordinator-owned (do not edit in
this branch); each fails only on the version stamp, never on spans/labels:

- `backend/tests/unit/test_segmentation_m2c_r2.py::test_version_constants` —
  pins ACTIVE == "m2c-rules-3" and the 4-version tuple.
- `backend/tests/unit/test_segmentation_m3c.py::test_m3c_version_registered` —
  pins ACTIVE == "m2c-rules-3" and the 4-version tuple.
- `backend/tests/unit/test_segmentation_m3c.py::test_m3c_segmenter_rules_are_v2_rules` —
  fails only on `b.classifier_version == "m2c-rules-3"`; the
  span/label/confidence/number/heading tuple comparison passes.
- `backend/tests/unit/test_segmentation_m3c.py::test_layout_pdf_unnumbered_sections_split_per_paragraph` —
  fails only on `all(c.classifier_version == "m2c-rules-3")`; the label list
  passes.
- `backend/tests/integration/test_analysis_api.py:72,287` — pins
  `body["classifier_version"] == "m2c-rules-3"` (note: §16.5 still says
  `"m2c-rules-2"` there; the file was updated to v3 pins when v3 landed and the
  §16.5 text is stale on the literal — the line numbers match). 11/13 pass.
- `backend/tests/unit/test_segmentation_m3c.py::test_flags_agree_with_diagnostic` —
  fails because workstream D's diagnostic (`segmentation_quality.py`,
  `FLAG_VERSION = "m2c-rules-3"`, `SAME_LABEL_GUARD_VERSIONS = ("m2c-rules-2",
  "m2c-rules-3")`) skips U10 recomputation for v4 clauses, while the segmenter's
  U10 is identical under v3 and v4 (proven by probe). D must extend the
  diagnostic to v4.
- Pre-existing, not v4-caused: `test_segmentation_m2c_r2.py::
  test_secondary_candidate_is_in_memory_only` fails on the v3 head too — D's
  migration 010 added a `secondary_candidate` column to the persisted `clauses`
  table, superseding the test's premise (see `docs/m3/35` §9.2).
- `web/e2e/risk-candidates.spec.ts` and `web/e2e/segment-action.spec.ts` assert
  literal `"m2c-rules-2"` strings (per §16.5; not re-verified this round).

## 18. M3-C-R2 rules `m2c-rules-5` (workstream C, 2026-11-22)

M3-C-R1 verdict: regression verification FAIL — `confidentiality_survival`
recall TEST 0.333 / DEV 0.444 under v4 (founder does NOT accept 0.333); the
gold-NDA fixture drops from 11 candidates under v3 to 5 under v4. Workstream B
diagnosed seven ranked causes (`docs/m3/33`): #1 the duty list was built from
the old corpora — `_SECRECY_DUTY_RE` has no `hold … in confidence`
alternative and its `treat … as confidential` window is 40 chars against noun
phrases of 43–55 chars, with a literal-space tail a line break defeats — the
gate strips the only confidentiality evidence from 20/24 DEV conf-gold
clauses; #2 the gate is all-or-nothing on a single stem with no fallback; #3
the score-0 inheritance branch amplifies single failures section-wide; #4
once credit is stripped, one stray keyword decides the clause at high
confidence with no rival ("event" → force_majeure, "fault" → delivery,
"notice" → notices, "term" → term); #5 the 40-char windows/tails are not
grounded in the attested gap distribution (treat gaps 33–55, protect 55;
only the 120-char `keep` window covers everything attested); #6 (contributing)
heading double-count + "NON-DISCLOSURE" page footer; #7 (structural) X-03
cannot see the failure — Variant C needs a medium-confidence triangle rival,
and the gate destroys the rival with the score, so the loss is silent
non-emission, not abstention. The full design, evidence, per-case triage,
and hard-negative results are in `docs/m3/37`; this section records the
version, the rules, and the verification numbers.

### 18.1 Design: the duty list, completed — nothing else moves

One v5-only, deterministic mechanism (gated on
`patterns is _KEYWORD_PATTERNS_V5`; v1/v2/v3/v4 paths untouched and frozen):
the missing duty phrasings as one set, in `_SECRECY_DUTY_RE_V5`:

- **`hold … in confidence` within 80** (new). B simulated 40; the ~80-char
  hold object misses at 40, hold-80 recovers it with 0 DEV disturbance.
- **treat window 40→80 + newline-tolerant tail** (`as\s+confidential`).
  Covers noun phrases of 43–55 chars and a line break inside the tail.
- **protect/safeguard window 40→120.** Covers the attested 55-char gap with
  headroom; the same 120 the `keep` alternative already used.
- **Four new duty shapes**, each attested on DEV or in the gold-NDA fixture:
  "shall not pass/give/show/send/provide … to any person" (40), "disclose
  only the minimum" (40), "use … only for" (60), "(return|destroy) …
  confidential" (40).

All windows are BOUNDED and grounded in the attested gap distribution
(docs/m3/33 §2.6) — no unlimited regex. Deliberately NOT in the list: "held"
(no DEV attestation for a "held" duty in a confidentiality clause); "treats"
(`\btreat\b` only); "shall not apply" stays NOT a duty verb. The indemnity
subject test is unchanged except that its duty guard now takes a `duty_re`
parameter (default the frozen v4 regex, so v4 behaviour is byte-identical);
under v5 the guard reads `_SECRECY_DUTY_RE_V5`.

Decided NOT to ship, each with measured evidence (`docs/m3/37` §2.5–§2.8):
**the gate fallback** (mechanism 2) — recovers gold-NDA 3.1 (+1 candidate)
but loses 5 genuine DEV CS-01 findings + 1 mislabel, the same
silent-non-emission failure mode as the v4 gate (the spurious rival trips
CS-01's partner-loop skip); **the minimum-evidence floor** (mechanism 3) —
220 DEV 1–0 wins, 214 correct, 6 wrong, and a floor fixes none of the 6;
**the footer strip** (mechanism 4) — count-neutral under v5 (10/13 with or
without the footer); **"confidentiality obligations/duties" as a duty
signal** (mechanism 5) — topic mention, needs fresh-corpus attestation that
does not exist; **the heading double-count removal** (mechanism 6) — would
flip 7 currently-correct DEV winners. No keyword, threshold, label,
taxonomy, risk-rule, migration, schema, or RLS change. X-03 untouched.

### 18.2 The `m2c-rules-5` segmenter changes

Classification-only. No keyword was added, removed, or re-weighted:
`_KEYWORD_RULES_V5` IS the `_KEYWORD_RULES_V4` object, and
`_KEYWORD_PATTERNS_V5` is a fresh compilation of the same rules (a DISTINCT
patterns object so the identity gates select v5); keyword arithmetic is
identical under v4 and v5. New `_apply_v5_confidentiality_gate` — a separate
function duplicating the v4 gate logic with the v5 regex (the v4 gate is
frozen; a shared helper would have changed the v4 call site).
`_classify_v2` dispatches `if V5 → v5 gate elif V4 → v4 gate`. The
segmenter's flags gain `new_rules_v5` (v5 only); `new_rules` now covers
v1+v2+v3+v4+v5, `new_rules_v2` v2+v3+v4+v5, `new_rules_v3` v3+v4+v5,
`new_rules_v4` v4 only. `new_rules_v4` is used ONLY for pattern selection
(verified by grep), so boundaries are identical by construction.
The two subject-test ordering comments (lines ~1334/1762) were updated
from "m2c-rules-4 only" to "m2c-rules-4 and m2c-rules-5"; the
`SegmentedClause.secondary_candidate` / `uncertainty_flags` docstrings
were already "and later" from v4, so they needed no change. The
rival-generation change: rivals that existed only because the label was wrong
disappear with the fix (the 20 recovered conf clauses); the survival clause
carries NO confidentiality rival — a rival there would silently lose genuine
CS-01 findings (§18.1), so its absence is a feature, not a gap.

### 18.3 Registration (all three places together — §15.1a)

1. `backend/app/services/segmentation.py`:
   `ACTIVE_CLASSIFIER_VERSION = "m2c-rules-5"`,
   `CLASSIFIER_VERSION_V4 = "m2c-rules-4"` (now frozen),
   `KNOWN_CLASSIFIER_VERSIONS = ("m2a-rules-2", "m2c-rules-1", "m2c-rules-2",
   "m2c-rules-3", "m2c-rules-4", "m2c-rules-5")`.
2. `backend/app/services/risk_rules.py`:
   `KNOWN_CLASSIFIER_VERSIONS` gains `"m2c-rules-5"` (only line changed —
   registration, not a rule change; workstream E owns all other
   `risk_rules.py` changes).
3. This document: §5 + this §18.

### 18.4 Verification

- New unit tests: `backend/tests/unit/test_segmentation_m2c_r5.py` (75
  tests), red-green verified (64 fail at base `7a8003b`, 75/75 pass on v5).
  Positive + hard-negative cases for every new phrase family and every §4
  shape in the brief (see `docs/m3/37` §3); rival-behaviour tests; a
  boundary-identity test (6-clause synthetic doc: spans identical v4 vs v5,
  only the two confidentiality labels change); frozen-version tests (v2/v4
  patterns reproduce their labels).
- Mechanism independence (counterfactual probe, `.tmp/probe_mech_indep.py`):
  hold-80 alone 16/24 conf-gold, treat-80+newline 12/24, protect-120 4/24,
  not-pass 6/24, disclose-minimum 4/24, use-only 4/24, return/destroy 4/24;
  each changes NO non-conf clause's label; full v5 recovers 24/24.
  Gold-NDA conf labels: v4 2/7 → v5 6/7.
- No regression under `m2c-rules-5` (DEV only): m3c-r1 DEV manifest census
  24/24 conf-gold recovered, 0/259 non-conf disturbed. m3c DEV and m3b-r2
  DEV harness numbers byte-identical to v4 (see below). R1 DEV (v1-pinned
  harness): gold 78/0/0, e2e 78/0/0 — the e2e differs from doc 35 §7.4's
  71/0/7 because commit `47371c6` (X-03 narrowed to the triangle, in the
  base) fixed the 7 rule-error FNs; verified identical at base.
  Boundaries identical v4 vs v5 on every DEV contract (m3c-r1 6/6, m3c 6/6,
  R2 6/6, R1 6/6).
- m3c-r1 DEV harness under v5 (`test_m3c_r1_gold_dev` +
  `test_m3c_r1_e2e_dev` + `test_m3c_r1_segmentation_dev`): 3/3 pass. Gold
  OVERALL 1.000/1.000/1.000 (unchanged). E2E OVERALL 0.995/0.970/0.982,
  TP/FP/FN 196/1/6 (v4: 0.995/0.921/0.956, 186/1/16), FDP 0.005.
  Per-category: liability_cap 1.000/1.000, indemnity_scope 1.000/1.000,
  **confidentiality_survival 1.000/0.444 → 1.000/1.000 (18/0/0)**;
  payment_terms, ip_ownership, governing_law unchanged. Segmentation:
  exact-boundary F1 0.973 (unchanged); matched-only accuracy 0.908 → 0.971,
  completeness 0.873 → 0.933 (264/283); abstentions 19 → 5;
  indemnity/confidentiality confusion 0/0 both versions.
- m3c DEV harness under v5 (6 tests incl. stale/invalid/cross-tenant
  scenarios): 6/6 pass, numbers byte-identical to v4 (e2e 0.995/0.938/0.966,
  182/1/12; exact F1 0.958; completeness 0.906).
- m3b-r2 DEV harness under v5: 2/2 pass, numbers byte-identical to v4 (e2e
  0.934/0.940/0.937, 141/10/9).
- Gold-NDA in-memory e2e: v3 11/15 → v4 5/7 → **v5 10/13**; the gap to 11/15
  is the single clause 3.1 (EXCLUSIONS), a genuine limit of any per-clause
  duty test. Live pipeline (Playwright `risk-candidates.spec.ts` dev check,
  post-pin): 6 failed / 1 passed — all 6 failures are the "11 potential
  issues" count locator; the live page shows 10 candidates / 13
  abstentions / 0 rejected (see docs/m3/37 §7.6). The count expectation is
  NOT changed in this branch.
- Existing segmentation unit files: 6 failures, all expected pins (§18.5).
  `test_x03_uncertainty.py::test_x03_dev_tradeoff` passes unchanged under
  v5 (pinned counts identical). `ruff check` + `ruff format` clean on the
  changed files; `mypy` clean on the two changed source files.

### 18.5 Known version-pin fallout

The version bump is registered in the three §15.1a places, but other files
assert the literal string `"m2c-rules-4"`. All are updated in commit 2 of
branch `work/m3c-r2-c` (test-only, listed explicitly in `docs/m3/37` §9.1);
each fails only on the version stamp, never on spans/labels:

- `backend/tests/evaluation/test_m3b_r2_eval.py:159`,
  `test_m3c_eval.py:196`, `test_m3c_r1_eval.py:231` — harness defaults +
  docstrings.
- `backend/tests/integration/test_m3c_regression.py` —
  `test_active_clauses_carry_active_and_frozen_versions_stay_selectable`.
- `backend/tests/unit/test_segmentation_m2c_r2.py::test_version_constants`;
  `backend/tests/unit/test_segmentation_m3c.py::test_m3c_version_registered`,
  `::test_m3c_segmenter_rules_are_v2_rules`,
  `::test_layout_pdf_unnumbered_sections_split_per_paragraph`;
  `backend/tests/unit/test_segmentation_m2c_r4.py::test_version_constants_v4`;
  `backend/tests/integration/test_analysis_api.py:72,287`.
- `web/e2e/*.spec.ts` live-UI version strings (`risk-candidates.spec.ts`
  lines 136, 256, 334; `segment-action.spec.ts` 8 expects;
  `segmentation-quality.spec.ts` lines 46, 165).
- `backend/tests/unit/test_segmentation_m3c.py::test_flags_agree_with_diagnostic` —
  fails because the diagnostic (`segmentation_quality.py`,
  `FLAG_VERSIONS = ("m2c-rules-3", "m2c-rules-4")`,
  `SAME_LABEL_GUARD_VERSIONS = (..., "m2c-rules-4")`) does not include v5;
  the fix is the two-tuple extension (add `"m2c-rules-5"` to both).
  Coordinator-owned — `segmentation_quality.py` is NOT in workstream C's
  exclusive files. U10 is identical v4 vs v5 (proven by probe); U8 differs
  legitimately (18/24 DEV contracts have flag diffs, all U8 clearances on
  fixed clauses).
- `test_x03_uncertainty.py::test_x03_dev_tradeoff` needs NO change (counts
  identical under v5). `test_x03_uncertainty.py` (integration) `:55` SQL
  seed hardcodes 'm2c-rules-4' as fixture row data — keep (v4 stays
  registered).

## 19. M3-C-R3 rules `m2c-rules-6` (workstream C, 2026-11-22)

M3-C-R2 verdict: regression verification FAIL — `confidentiality_survival`
recall TEST 0.333 / DEV 0.778 under v5 (founder does NOT accept 0.333).
Workstream A diagnosed the remaining gap (`docs/m3/38`): the two missed
R2 DEV clauses are a prohibition-duty conjunction — a direct prohibition
("shall not use or disclose …") plus a bounded enforcement duty ("shall
prohibit any unauthorised use or disclosure …") in one stem-less clause,
which no keyword, duty phrasing, or gate sees. The full design, evidence,
per-case triage, and hard-negative results are in `docs/m3/40`; this
section records the version, the rules, and the verification numbers.

### 19.1 Design: the conjunction credit — nothing else moves

One v6-only, deterministic mechanism (gated on
`patterns is _KEYWORD_PATTERNS_V6`; v1–v5 paths untouched and frozen):
after the v6 gate, before winner selection, a clause matching BOTH halves
gains confidentiality +2 (phrase weight):

- **Half-A — direct prohibition** (verbatim v5 duty alternative 2):
  `\b(must|shall|will|should)\s+not\s+(disclose|reveal|use|share|publish|divulge|communicate)\b`.
- **Half-B — bounded enforcement duty** (new, 40-char window):
  `\b(prohibit|prevent|forbid)\b[\s\S]{0,40}\bunauthori[sz]ed\s+(use\s+or\s+disclosure|disclosure\s+or\s+use)\b`.
- **Conditions:** the confidentiality row's matched list is empty after
  the gate (stem-less only); no data-protection keyword matched (the DP
  guard is load-bearing — without it a DP conjunction clause ties 2–2
  and confidentiality wins the tie wrongly); the indemnity condition is
  handled by subject-test ordering, not a blanket verb+object guard —
  see D-1 below. Guards read already-computed scored rows / existing
  regexes, never duplicated lists.
- **Confidence:** a label resting solely on the credit is capped at
  medium with the runner-up recorded as rival. +2, not +1: the
  `publish`→ip and `employees`→non_solicitation side effects would
  otherwise tie and win only by taxonomy order.

Two design defects were found, documented in `docs/m3/40` §3, not
improvised around: **D-1** — condition 4 as literally worded (no
indemnity verb+object matched) contradicts the design's own H6/H7
expectations; implemented variant (b) (credit on conditions 1–3,
subject-test ordering decides combined clauses); coordinator ruling
owed. **D-2** — the design simulated `_classify_v2` only, so its P1/P3
expectations hold only there; through `segment_document` a side-effect
keyword in sentence 1 scores twice (heading + body) and wins the tie —
fixing needs mechanism M6, out of scope.

Decided NOT to ship, each with measured evidence (`docs/m3/40` §2.4):
**the broad fallback** (R2 mechanism 2 / M3) — stays rejected (gated on
the `confidential` stem, measured regression: 5 genuine DEV CS-01
findings lost + 1 mislabel); **M1a / M1b** (either half alone);
**M5** (bare keyword phrase); **M2** (duration demotion); **M4** (1–0
floor); **M6** (heading/cross-reference). No keyword, threshold, label,
taxonomy, risk-rule, migration, schema, or RLS change. X-03 untouched.

### 19.2 The `m2c-rules-6` segmenter changes

Classification-only. No keyword was added, removed, or re-weighted:
`_KEYWORD_RULES_V6` IS the `_KEYWORD_RULES_V5` object, and
`_KEYWORD_PATTERNS_V6` is a fresh compilation of the same rules (a
DISTINCT patterns object so the identity gates select v6); keyword
arithmetic is identical under v5 and v6. New `_apply_v6_confidentiality_gate`
— a separate function duplicating the v5 gate logic with the same frozen
`_SECRECY_DUTY_RE_V5` (the v5 gate is frozen; a shared helper would have
changed the v5 call site). New `_apply_v6_prohibition_credit(scored,
text)` — fires only on conditions 1–3 (+ DP guard); appends the marker
`"prohibition-duty-conjunction"` to the confidentiality row's `matched`
list. `_classify_v2` dispatches `if V6 → v6 gate, then credit elif V5 →
v5 gate elif V4 → v4 gate`; the subject-override dispatch runs the
indemnity test for V4/V5/V6 with `duty_re=_SECRECY_DUTY_RE_V5` for
V5/V6. The segmenter's flags gain `new_rules_v6` (v6 only); `new_rules`
now covers v1+v2+v3+v4+v5+v6, `new_rules_v2` v2+v3+v4+v5+v6,
`new_rules_v3` v3+v4+v5+v6; `new_rules_v5` is v5 only. The sole-credit
branch returns `(label, winner_score, rival, True)` — the `True` is a
sole-credit flag (not a subject override) driving the medium cap in
`segment_document`. `CLASSIFIER_VERSION_V5` is now a frozen constant
(the v5 bump had no V4-style frozen constant; v6 adds it).

### 19.3 Registration (all three places together — §15.1a)

1. `backend/app/services/segmentation.py`:
   `ACTIVE_CLASSIFIER_VERSION = "m2c-rules-6"`,
   `CLASSIFIER_VERSION_V5 = "m2c-rules-5"` (now frozen),
   `KNOWN_CLASSIFIER_VERSIONS = ("m2a-rules-2", "m2c-rules-1", "m2c-rules-2",
   "m2c-rules-3", "m2c-rules-4", "m2c-rules-5", "m2c-rules-6")`.
2. `backend/app/services/risk_rules.py`:
   `KNOWN_CLASSIFIER_VERSIONS` gains `"m2c-rules-6"` (only line changed —
   registration, not a rule change; workstream E owns all other
   `risk_rules.py` changes). `segmentation_quality.py`:
   `SAME_LABEL_GUARD_VERSIONS` and `FLAG_VERSIONS` gain `"m2c-rules-6"`.
3. This document: §5 + this §19.

### 19.4 Verification

- New unit tests: `backend/tests/unit/test_segmentation_m2c_r6.py` (85
  tests), red-green verified (69 fail at base `8352bec`, 85/85 pass on
  v6). Positive + hard-negative cases for every new phrase family
  (modal/verb variants, window-40 fires / window-41 does not) and every
  §4 shape in the brief (see `docs/m3/40` §7.1); direct credit-guard
  tests (incl. the DP-guard counterfactual and the D-1
  indemnity-verb-present test); D-2 pipeline tests asserting the
  measured (not designed) pipeline outcomes; frozen-version tests (v6
  agrees with v5 exactly on stem-bearing clauses; v4/v2 patterns
  reproduce their labels). Measured outcomes asserted as measured: H2
  (IP licence → confidentiality, a measured FP) and H13 (cross-sentence
  split → confidentiality, the R1 hole).
- m3c-r2 DEV harness under v6: 3/3 pass. Gold OVERALL 1.000/1.000/1.000
  (unchanged). E2E OVERALL 1.000/0.926/0.961, TP/FP/FN 187/0/15 (v5:
  1.000/0.906/0.951, 183/0/19), FDP 0.000. Per-category:
  **confidentiality_survival 1.000/0.778 → 1.000/1.000 (18/0/0)**;
  indemnity_scope 1.000/1.000; payment_terms 1.000/0.909, ip_ownership
  1.000/0.667, governing_law 1.000/0.615 (pre-existing boundary FNs,
  unchanged in kind). Segmentation: exact-boundary F1 0.950 (unchanged);
  matched-only accuracy 0.970, completeness 0.896 (259/289);
  indemnity/confidentiality confusion 0/0 both versions.
- m3c-r1 DEV harness under v6: 3/3 pass, numbers byte-identical to v5
  (e2e 0.995/0.970/0.982, 196/1/6; exact F1 0.973; completeness 0.933).
- m3c DEV harness under v6: 3/3 pass, numbers byte-identical to v5 (e2e
  0.995/0.938/0.966, 182/1/12; exact F1 0.958; completeness 0.906).
- Fresh m3c-r3 DEV extract under v6 (temporary probe reusing the
  m3c-r2 harness machinery; probe deleted before commit): gold
  1.000 (202/0/0); e2e 0.983/0.881/0.930, 178/3/24,
  `confidentiality_survival` recall 0.111 — byte-identical to the v5
  baseline; segmentation exact F1 0.975, targeted 0.924 — identical.
  Census: half-A 6, half-B 0, credit fires 0, label changes 0. The
  mechanism does not fix the fresh-DEV defect because the fresh corpus
  contains no enforcement duty (see `docs/m3/40` §7.4, §9.1).
- Gold-NDA in-memory e2e: v5 10/13 → **v6 10/13** (identical clause
  labels; the gap to 11/15 is still the single clause 3.1). The live
  count expectation (11/15) is NOT changed in this branch.
- Targeted unit set (9 files incl. the new r6 file): 367 passed.
  Integration pins: 25 passed. `ruff check` + `ruff format` clean on
  the changed files; `mypy` clean on the three changed source files.

### 19.5 Known version-pin fallout

The version bump is registered in the three §15.1a places, but other
files assert the literal string `"m2c-rules-5"`. All are updated in
commit 2 of branch `work/m3c-r3-c` (test-only, listed explicitly in
`docs/m3/40` §9.5); each fails only on the version stamp, never on
spans/labels:

- `backend/tests/evaluation/test_m3c_eval.py:195`,
  `test_m3c_r1_eval.py:231`, `test_m3b_r2_eval.py:160`,
  `test_m3c_r2_eval.py:240` — harness defaults + docstrings.
- `backend/tests/integration/test_m3c_regression.py` — `V6` const added,
  ACTIVE assertions V5→V6, resegmentation test renamed v5→v6.
- `backend/tests/unit/test_segmentation_m2c_r2.py::test_version_constants`;
  `backend/tests/unit/test_segmentation_m3c.py::test_m3c_version_registered`,
  `::test_layout_pdf_unnumbered_sections_split_per_paragraph`;
  `backend/tests/unit/test_segmentation_m2c_r4.py::test_version_constants_v4`;
  `backend/tests/unit/test_segmentation_m2c_r5.py::test_version_constants_v5`;
  `backend/tests/integration/test_analysis_api.py:72,287`.
- `web/e2e/*.spec.ts` live-UI version strings (`risk-candidates.spec.ts`
  4; `segment-action.spec.ts` 8; `segmentation-quality.spec.ts` 2).
- `backend/tests/unit/test_segmentation_m3c.py::test_flags_agree_with_diagnostic` —
  fails because the diagnostic (`segmentation_quality.py`,
  `FLAG_VERSIONS` / `SAME_LABEL_GUARD_VERSIONS`) does not include v6;
  the fix is the two-tuple extension (add `"m2c-rules-6"` to both).
  Coordinator-owned — `segmentation_quality.py` is NOT in workstream C's
  exclusive files. U10 is identical v5 vs v6 (boundaries proven
  identical, `docs/m3/40` §4); the only label changes v5→v6 on any DEV
  corpus are the two recovered R2 clauses, so any U8 difference is
  confined to them.
- `test_x03_uncertainty.py::test_x03_dev_tradeoff` needs NO change (counts
  identical under v6). `test_x03_uncertainty.py` (integration) `:55` SQL
  seed hardcodes 'm2c-rules-4' as fixture row data — keep (v4 stays
  registered).

## 20. M3-C-R3 rules `m2c-rules-7` (workstream C2, 2026-11-22)

Workstream C's `m2c-rules-6` (M1) left the fresh m3c-r3 DEV gap
untouched: only 4 of 24 gold confidentiality clauses label
`confidentiality` under v6, e2e CS recall 0.111, because the fresh
corpus states its secrecy duties as paraphrases with no keyword, no
duty phrasing the v5 regex recognises, and no prohibition-duty
conjunction (`docs/m3/40` §7.4, §9.1). Workstream A2 diagnosed the
gap (`docs/m3/41`) and recommended exactly one mechanism, M7 —
bounded paraphrase-duty credit — as a NEW version `m2c-rules-7`,
preserving v6 unchanged as the M1-only implementation (coordinator
decision 2026-11-22: the founder's R3 order named v6 when R3 was
understood as a single mechanism; silently amending v6 would make one
version string mean two behaviours; the gate judges v7). The full
design, evidence, per-case triage, and hard-negative results are in
`docs/m3/42`; this section records the version, the rules, and the
verification numbers.

### 20.1 Design: the paraphrase credit — nothing else moves

One v7-only, deterministic mechanism (gated on
`patterns is _KEYWORD_PATTERNS_V7`; v1–v6 paths untouched and frozen):
after the v7 gate, M1's credit runs first, then M7's; the two are
disjoint by condition 2 (a clause M1 credited has a non-empty
confidentiality matched list, so M7 does not fire on it). A clause
stating its secrecy duty in one of nine bounded paraphrase idioms,
with no confidentiality keyword credit surviving the gate, gains
confidentiality +2 (phrase weight):

- **Arm 1 — keep-to-itself** (window 80):
  `\bkeep\b[\s\S]{0,80}\bto\s+itself\b`.
- **Arm 2 — hand-over-to-no-outsider** (window 60):
  `\bnot\s+hand\s+over\b[\s\S]{0,60}\bto\s+any\s+outsider\b`.
- **Arm 3 — safeguard/protect-from-being-seen** (window 80):
  `\b(safeguard|protect)\b[\s\S]{0,80}\b(from|against)\s+being\s+seen\b`.
- **Arm 4 — use-only-and-copy-nothing (CONJUNCTION)** (window 120):
  `\buse\b[\s\S]{0,120}\bonly\s+for\b` AND `\bnot\s+copy\b`.
- **Arm 5 — circulate-nothing-beyond-staff** (window 60):
  `\bnot\s+circulate\b[\s\S]{0,60}\bbeyond\s+its\s+own\s+staff\b`.
- **Arm 6 — give-back-and-keep-no-copies (CONJUNCTION)** (no
  inter-half window): `\bgive\s+back\b` AND
  `\bnot\s+keep\s+any\s+copy\b`.
- **Arm 7 — private-business** (window 80):
  `\btreat\b[\s\S]{0,80}\bas\s+the\s+private\s+business\b`.
- **Arm 8 — not-publish, PRIMARY ONLY** (adjacent, no window):
  `\bnot\s+publish\s+or\s+post\b`. The secondary arm
  (`not publish … anywhere`) is dropped — see §20.2.
- **Arm 9 — regard-as-confidential** (window 80):
  `\bregard\b[\s\S]{0,80}\bas\s+confidential\b`.
- **Conditions:** the confidentiality row's matched list is empty
  after the gate (stem-less only); no data-protection keyword
  matched (the DP guard — defence-in-depth on current evidence: it
  blocks 0 DEV clauses, confirmed by counterfactual probe); the
  indemnity condition is handled by subject-test ordering, not a
  blanket verb+object guard — see D-1 below. Arms are scoped to the
  same SENTENCE, not the same clause (§20.2 R1). Guards read
  already-computed scored rows / existing regexes, never duplicated
  lists. No object vocabulary in any pattern (verbs, restrictions,
  and frames only — never the corpus's object nouns).
- **Confidence:** a label resting solely on the credit is capped at
  medium with the runner-up recorded as rival. +2, not +1: the
  `publish`→ip and `pay`→payment side effects would otherwise tie
  and win only by taxonomy order.

Two deviations from doc 41 §3.2 as specified, both measured on DEV
(`docs/m3/42` §3): **R1 — same-sentence scoping.** Each arm is
evaluated within one sentence of the clause, not the whole clause:
zero cross-sentence arm matches on any of 1,128 DEV clauses, so the
narrower scoping costs zero DEV recall, and it blocks the H13/H14
cross-sentence splits (a secrecy idiom in one sentence must not
rescue an unrelated obligation in the next sentence of the same
clause). **R2 — arm-8 secondary arm dropped.** Both DEV not-publish
clauses match the primary arm, so the secondary buys zero DEV
recall, while it fires on the H5 IP hard negative ("shall not
publish the licensed software anywhere"). No `anywhere` pattern
exists in the implementation (pinned by a unit test).

Two design defects were found in the v6 round and carried unchanged,
documented in `docs/m3/40` §3, not improvised around: **D-1** —
condition 4 as literally worded (no indemnity verb+object matched)
contradicts the design's own H6/H7 expectations; implemented
variant (b) (credit on conditions 1–3, subject-test ordering
decides combined clauses); coordinator ruling owed. **D-2** — the
design simulated `_classify_v2` only, so its P-case expectations
hold only there; through `segment_document` a side-effect keyword
in sentence 1 scores twice (heading + body) and wins the tie —
measured pipeline flips under v7: P6 → delivery, P10 → ip, P13 →
delivery (all medium, rival confidentiality); fixing needs
mechanism M6, out of scope.

Decided NOT to ship, each with measured evidence (`docs/m3/42`
§2.4): **the broad fallback** (R2 mechanism 2 / M3) — stays
rejected; **M7a** (generic restriction-duty family), **M7b**
(duty-list widening), **M7c** (per-idiom phrase keywords, M5-style);
**M1a / M1b** (either conjunction half alone); **M5** (bare keyword
phrase); **M2** (duration demotion); **M4** (1–0 floor); **M6**
(heading/cross-reference). No keyword, threshold, label, taxonomy,
risk-rule, migration, schema, or RLS change. X-03 untouched.

### 20.2 The `m2c-rules-7` segmenter changes

Classification-only. No keyword was added, removed, or re-weighted:
`_KEYWORD_RULES_V7` IS the `_KEYWORD_RULES_V6` object, and
`_KEYWORD_PATTERNS_V7` is a fresh compilation of the same rules (a
DISTINCT patterns object so the identity gates select v7); keyword
arithmetic is identical under v6 and v7. New
`_apply_v7_confidentiality_gate` — a separate function duplicating
the v6 gate logic with the same frozen `_SECRECY_DUTY_RE_V5` (the v6
gate is frozen; a shared helper would have changed the v6 call
site). New `_apply_v7_paraphrase_credit(scored, text) -> str |
None` — fires only on conditions 1–3 (+ DP guard); appends the
marker `"paraphrase-duty-credit:<arm>"` to the confidentiality row's
`matched` list. Sentence splitting uses
`_SENTENCE_SPLIT_RE_V7 = re.compile(r"(?<=[.!?])\s+")`.
`_classify_v2` dispatches `if V7 → v7 gate, then M1 credit, then M7
credit elif V6 → v6 gate, then M1 credit elif V5 → v5 gate elif V4
→ v4 gate`; the subject-override dispatch runs the indemnity test
for V4/V5/V6/V7 with `duty_re=_SECRECY_DUTY_RE_V5` for V5/V6/V7.
The segmenter's flags gain `new_rules_v7` (v7 only); `new_rules`
now covers v1+v2+v3+v4+v5+v6+v7, `new_rules_v2`
v2+v3+v4+v5+v6+v7, `new_rules_v3` v3+v4+v5+v6+v7; `new_rules_v5`
is v5 only, `new_rules_v6` is v6 only. The sole-credit branch
returns `(label, winner_score, rival, True)` — the `True` is a
sole-credit flag (not a subject override) driving the medium cap in
`segment_document`. `CLASSIFIER_VERSION_V6` is now a frozen constant
(the v6 bump had no V5-style frozen constant; v7 adds it).

### 20.3 Registration (all three places together — §15.1a)

1. `backend/app/services/segmentation.py`:
   `ACTIVE_CLASSIFIER_VERSION = "m2c-rules-7"`,
   `CLASSIFIER_VERSION_V6 = "m2c-rules-6"` (now frozen),
   `KNOWN_CLASSIFIER_VERSIONS = ("m2a-rules-2", "m2c-rules-1", "m2c-rules-2",
   "m2c-rules-3", "m2c-rules-4", "m2c-rules-5", "m2c-rules-6", "m2c-rules-7")`.
2. `backend/app/services/risk_rules.py`:
   `KNOWN_CLASSIFIER_VERSIONS` gains `"m2c-rules-7"` (only line changed —
   registration, not a rule change; workstream E owns all other
   `risk_rules.py` changes). `segmentation_quality.py`:
   `SAME_LABEL_GUARD_VERSIONS` and `FLAG_VERSIONS` gain `"m2c-rules-7"`.
3. This document: §5 + this §20.

### 20.4 Verification

- New unit tests: `backend/tests/unit/test_segmentation_m2c_r7.py` (127
  tests), red-green verified (104 fail at base `55372ac`, 127/127 pass on
  v7). Positive + hard-negative cases for every arm (window bounds:
  arm1 80 fires / 81 does not; arm4 120 fires / 121 does not) and every
  §4 shape in the brief (see `docs/m3/42` §7.1); direct credit-guard
  tests (incl. the DP-guard counterfactuals, the D-1
  indemnity-verb-present test, the no-secondary-arm pin, and the
  sentence-scoping test); D-2 pipeline tests asserting the measured
  (not designed) pipeline outcomes; frozen-version tests (v7 agrees
  with v6 exactly on stem-bearing clauses; v4/v2 patterns reproduce
  their labels). Measured outcomes asserted as measured: H3 (DP
  paraphrase → confidentiality, a measured FP), H6 (IP use-only+copy
  → confidentiality, a measured FP), H18 (premises "keep … to
  itself" → confidentiality, a measured FP), H11 (termination, not
  ip) and H20 (renewal, not other — the design's label expectations
  were wrong, the code is right).
- Fresh m3c-r3 DEV harness under v7 (temporary probe reusing the
  m3c-r2 harness machinery; probe deleted before commit): gold
  1.000 (202/0/0); e2e 0.979/0.941/0.960, 190/4/12,
  `confidentiality_survival` recall 0.778 (14/18) at e2e — 1.000
  (18/18) at classifier level; `indemnity_scope` recall 1.000;
  segmentation exact F1 0.975 (278/281/289), targeted 0.924
  (85/88/96), matched-only accuracy 0.950 (264/278, was 0.878),
  completeness 0.913 (was 0.844). A2's §3.3 e2e prediction
  (194/0/8, CS 1.000) is REFUTED at e2e level: the shortfall is the
  r02 wrong-pairing on the four numbered contracts — clause 13.2
  (`entire_agreement`) scores 0 and inherits `survival` from
  section sibling 13.1 (present identically under v5/v6/v7), and
  CS-01 takes the last survival-labelled clause as its evidence
  partner (see `docs/m3/42` §7.3, §9.1). Census: 20 label changes,
  all gold-confidentiality → confidentiality; M1 fires 0; X-03
  trips on recovered clauses 0; DP-guard-disabled flips 0.
- m3c-r2 DEV harness under v7: 3/3 pass, numbers byte-identical to
  v6 (e2e 1.000/0.926/0.961, 187/0/15; CS 1.000 — M1 unchanged).
- m3c-r1 DEV harness under v7: 3/3 pass, numbers byte-identical to
  v6 (e2e 0.995/0.970/0.982, 196/1/6).
- m3c DEV harness under v7: 3/3 pass, numbers byte-identical to v6
  (e2e 0.995/0.938/0.966, 182/1/12).
- m3b-r2 DEV harness under v7: gold + e2e pass, numbers
  byte-identical to v6 (e2e 141/10/9).
- Gold-NDA in-memory e2e: v6 10/13 → **v7 10/13** (identical clause
  labels; the gap to 11/15 is still the single clause 3.1). The live
  count expectation (11/15) is NOT changed in this branch.
- Targeted unit set (10 files incl. the new r7 file): **494 passed
  in 9.20s** (v6 precedent 367 on 9 files; 367 + 127 = 494 exactly).
  `test_x03_dev_tradeoff` separately: **3 passed** (counts identical
  under v7). Integration pins: **25 passed in 53.30s** (matches the
  v6 precedent). `ruff check` + `ruff format` clean on the changed
  files (one E501 long comment fixed by rewrapping; `ruff format`
  reformatted `segmentation.py` only — docstring rewrap); `mypy`
  clean on the three changed source files. (The copied gate test
  carries 2 pre-existing ruff findings from its origin copy —
  F841 unused `by_id`, B007 unused loop variable — not introduced
  by C2 and not fixed, per the version-strings-only scope.)

### 20.5 Known version-pin fallout

The version bump is registered in the three §15.1a places, but other
files assert the literal string `"m2c-rules-6"`. All are updated in
commit 2 of branch `work/m3c-r3-c2` (test-only, listed explicitly in
`docs/m3/42` §10); each fails only on the version stamp, never on
spans/labels:

- `backend/tests/evaluation/test_m3c_eval.py:195`,
  `test_m3c_r1_eval.py:231`, `test_m3b_r2_eval.py:160`,
  `test_m3c_r2_eval.py:240` — harness defaults + docstrings.
- `backend/tests/integration/test_m3c_regression.py` — `V7` const added,
  ACTIVE assertions V6→V7, resegmentation test renamed v6→v7.
- `backend/tests/unit/test_segmentation_m2c_r2.py::test_version_constants`;
  `backend/tests/unit/test_segmentation_m3c.py::test_m3c_version_registered`,
  `::test_layout_pdf_unnumbered_sections_split_per_paragraph`;
  `backend/tests/unit/test_segmentation_m2c_r4.py::test_version_constants_v4`;
  `backend/tests/unit/test_segmentation_m2c_r5.py::test_version_constants_v5`;
  `backend/tests/unit/test_segmentation_m2c_r6.py::test_version_constants_v6`
  (ACTIVE v7 + `CLASSIFIER_VERSION_V6` + 8-tuple; test name kept);
  `backend/tests/integration/test_analysis_api.py:72,287`.
- `web/e2e/*.spec.ts` live-UI version strings (`risk-candidates.spec.ts`
  4; `segment-action.spec.ts` 8; `segmentation-quality.spec.ts` 2).
- `test_x03_uncertainty.py::test_x03_dev_tradeoff` needs NO change (counts
  identical under v7). `test_x03_uncertainty.py` (integration) `:55` SQL
  seed hardcodes 'm2c-rules-4' as fixture row data — keep (v4 stays
  registered).
