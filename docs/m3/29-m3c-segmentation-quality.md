# M3-C Workstream D — Segmentation-Quality Diagnostic + Viewer Limitation Warning

**Status:** IMPLEMENTED, local only, uncommitted (coordinator commits).
**Branch:** `work/m3c` (repo `~/workspace/pactscope`).
**Files owned by this workstream:** `backend/app/services/segmentation_quality.py`
(new), `backend/app/api/v1/segmentation_quality.py` (new),
`backend/app/api/v1/router.py` (registration line only, plus the
formatter-mandated import wrap — see §4),
`backend/app/schemas/segmentation_quality.py` (new),
`backend/tests/unit/test_segmentation_quality.py` (new),
`backend/tests/api/test_segmentation_quality_api.py` (new),
`web/src/components/segmentation-quality-warning.tsx` (new),
`web/src/components/segmentation-quality-warning.test.tsx` (new),
`web/e2e/segmentation-quality.spec.ts` (new),
`web/src/app/contracts/[id]/documents/[versionId]/page.tsx`
(warning insertion only), this document.
**Design sources:** `docs/m3/25-pdf-structure-audit.md` §6 (U1–U10) and §7
(fix constraints); `docs/m3/06-viewer-segment-action.md`;
`docs/m3/13-m3b-viewer-surface.md`; `docs/m2/01-segmentation-design.md`
§1, §5–§7; `~/workspace/your_files/pactscope-m3b-r2-completion-report-2026-11-20.md`
§14 (severity understatement documented, NOT recalibrated).
**Constraints honoured:** deterministic, CPU-first, current dependency
stack only; no LLM, no new dependency; no new table, no migration, no
persisted diagnostic rows; no completeness percentage; no severity
recalibration; `missing_provision` stays dormant; D-10 remains deferred;
taxonomy v0.2 + risk rubric stay provisional; synthetic data only.
**Skills applied:** `frontend-implementation` (component states,
responsive layout, keyboard access, no margin-tweak alignment),
`agent-evaluation-and-regression` (thresholds before results — the band
rules and U2 threshold below were set in writing before any
measurement), `verification-before-completion` (every number below was
produced by a run in this session, not copied from memory).

> Plain English: the viewer now says, next to the clauses, when the
> document's structure could not be fully resolved — and what exactly
> looked uncertain (long unbroken sections, headings with one clause
> beneath them, page breaks inside a clause). It never says the
> contract is safe, never gives a completeness percentage, and never
> hides behind an empty "no potential issues" when the structure
> itself is uncertain.

## 1. What the diagnostic is (and is not)

A deterministic, NON-LEGAL structural check over one document version.
It examines the U1–U10 uncertainty signals from the PDF-structure
audit (docs/m3/25 §6) that are computable from the segmenter's own
inputs and outputs today — the version-level joined text, the page
map, and the stored clauses — and returns a quality band plus the
per-signal findings with their exact evidence (clause ordinals, page
numbers, offsets). These are QUALITY INDICATORS, not proof that every
clause has been found.

It is NOT: a legal assessment; a completeness guarantee; a percentage
of document completeness (no denominator exists, so none is defined
or displayed anywhere — the code, the API response, and the viewer
all carry a no-`%` assertion in tests); a re-labelling of clauses
(the diagnostic never changes a clause type, a confidence, or a
severity).

It is pure: `diagnose()` in `backend/app/services/segmentation_quality.py`
takes (joined text, page-starts map, stored clauses, classifier
version) and returns a `QualityReport`. No I/O, no DB, no network, no
randomness, no wall-clock. The same inputs always produce the same
report (asserted by a determinism test, and re-verified across
`PYTHONHASHSEED` 0/1/42 on the gold NDA).

## 2. Band rules and thresholds (set in writing before measuring)

| Band | Rule |
|---|---|
| `ok` | At least one clause, and no signal fired. A clean structural read — still not a completeness guarantee. |
| `uncertain` | At least one signal fired. The structure could not be fully resolved in that place; some provisions may not have been identified. |
| `incomplete-signals` | The version has no clauses (not segmented yet, or empty text), so its structure could not be checked at all. |

U2 "long unbroken region": a clause whose character length is >= 3.0x
the document's median clause length, OR whose sentence count is >=
3.0x the document's median sentence count. Assessed only with >= 4
clauses — with fewer, the median has no basis and the signal reports
"not assessed" instead of a verdict. A RATIO, never a fixed cut
(audit S5: genuine single clauses reach ~500 chars in DEV).

## 3. Per-signal rules (U1–U10)

All ten signals are always present in the response, with a count (0
when absent) and a `note` when not assessed. Signals overlap by design
(one weak line can fire both U6 and U7); each is an indicator, not a
separate count of missing clauses. Evidence is capped at 25 entries
per signal (deterministic, first in document order); the count is
never capped.

| Signal | Rule (evidence) |
|---|---|
| U1 | Clean-sentence single-newline joint inside a clause: previous line ends with terminal punctuation, next starts with a capital/digit (audit S1). Blank-line joints are paragraph breaks (U9/U10 territory) and page-boundary joints are page breaks (U5) — both excluded. Evidence: clause ordinal, page, offset of the first joint, joint count. |
| U2 | See §2. Evidence: ordinal, page, offset, length, sentence count, medians, ratio. |
| U3 | An ALL-CAPS-headed clause containing >= 1 U1 joint — the frozen failure's shape (one clause per section under an unnumbered ALL-CAPS heading, R2 report §14). Evidence: ordinal, heading text. The response also carries `heading_line_count` (heading-shaped lines in the text) as context. |
| U4 | A heading-shaped line that produced no clause boundary. Heading-shaped = numbered with a capitalised/quoted rest, ALL-CAPS, lettered marker with a capitalised rest, or title-like short line. Recognised when a clause starts there, OR when it is the containing clause's own boundary line (its number equals the clause's number, or its marker is the suffix of the clause's number — the attached-section-heading case), minus the first-content ALL-CAPS title line. Evidence: page, offset, the line verbatim (<= 80 chars). |
| U5 | A clause spanning a page break (`end_page > start_page`). Evidence: ordinal, pages. |
| U6 | A clause containing an ambiguous boundary, kept whole at low confidence: a weak-boundary line with more content after it in the same region (the segmenter's own rule — a bare number on the region's last line is a wrapped fragment, not a failed split), a duplicate top-level number, or a supplied per-clause `ambiguous` flag (the workstream-C interface, §5). Evidence: ordinal, page, offset. |
| U7 | Weak-boundary lines inside a clause that did not split: bare-number lines, numbered lines with an empty/lowercase rest, duplicate top-level numbers — other than the clause's own opening line. A quoted defined-term rest (`1.1 "Goods" means …`) is a genuine boundary, never weak. Evidence: ordinal, page, offset, the line verbatim. |
| U8 | A clause typed `other` with low confidence holding more than one sentence. Sentence count strips the leading clause number (`1.` is not a sentence). Evidence: ordinal, sentence count. |
| U9 | A heading-like blank-line block after the first block of a clause (DOCX shape) that produced no synthetic boundary. A "Clause 1:"-style prefix is stripped before the test. Blocks starting exactly at a page start are page continuations, not paragraphs, and empty blocks are skipped. Evidence: ordinal, page, offset, block text. |
| U10 | A later clean-sentence paragraph block that stayed whole under the same-label guard — assessed only for classifier versions whose segmenter applies the guard (`m2c-rules-2`, `m2c-rules-3`); other versions report "not assessed". The label comparison reuses the segmenter's own `_is_different_provision` guard (lazy import; if the helper is ever refactored away, the signal degrades to counting stayed-whole blocks instead of failing). Empty blocks are skipped (the diagnostic previously indexed `splitlines()` unguarded — fixed after C's §5 deviation note). Evidence: ordinal, block index, first-block label when known. |

## 4. Endpoint

`GET /api/v1/documents/{version_id}/segmentation-quality`
(`backend/app/api/v1/segmentation_quality.py`, registered in
`backend/app/api/v1/router.py` — the registration line plus the
import wrap `ruff format` mandates at the 100-column line length:
adding `segmentation_quality` to the existing single-line import
exceeds 100 columns, so the import is parenthesised; no other line
in that file is touched).

- Auth mirrors the clause endpoints exactly: `get_current_user`,
  `set_tenant_context`, `documents_repo.get_version` — 401
  unauthenticated, 404 for another tenant's version (never 403, no
  existence leak). Verified by tests (§8).
- Computed on read from stored pages + clauses (paged reads, 100 at
  a time). No new table, no migration, no persisted rows. No audit
  event (read-only, like the clause list).
- An unsegmented version returns 200 with band `incomplete-signals`,
  `clause_count` 0, `classifier_version` null — not an error (the
  clause list likewise returns 200 with zero items).
- Response (`backend/app/schemas/segmentation_quality.py`):
  `document_version_id`, `classifier_version` (the version the stored
  rows were produced with, or null), `clause_count`, `quality_band`,
  `limitation_statement` (plain language, per band — see §6),
  `signals` (all ten, in U1–U10 order), `heading_line_count`.
  Clause text is NOT returned — only ordinals, pages, offsets, and
  short verbatim heading lines.
- The classifier version is carried through and reported, never
  assumed: the diagnostic consumes segmentation output, not
  version-specific internals, so it works with any version
  (`m2c-rules-1`/`2`/`3`); an unknown stored version is reported,
  not rejected (unit-tested).

## 5. Interface agreed with workstream C (landed during this workstream)

Workstream C landed `m2c-rules-3` (now ACTIVE) while this workstream
was in flight — the sequencing the coordinator brief anticipated. The
interface as it actually stands in the tree
(`backend/app/services/segmentation.py`, C's doc is `docs/m3/28`,
referenced but not yet in the tree at the time of writing):

- `SegmentedClause.uncertainty_flags: tuple[str, ...]` — the U1–U10
  codes a `m2c-rules-3` segmentation computed for that clause,
  populated by `_attach_uncertainty_flags` at the end of
  `segment_document` (v3 only; `()` for every older version).
  In-memory only: there is NO such column on `clauses`, so persisted
  rows carry no flags.
- `summarize_uncertainty(clauses) -> dict[str, list[int]]` — flag →
  sorted clause ordinals (empty for pre-v3 rows).
- `unrecognised_heading_lines(text, clauses) -> list[(offset, line)]`
  — the document-level U4 companion (U4 has no clause to attach to).
- C's flag definitions mirror this diagnostic signal-for-signal
  (C's docstring says so, and the cross-check in §7 confirms it).

How D consumes it (`ClauseInput.uncertainty_flags`, `None` = not
supplied, a tuple = supplied):

- The endpoint passes `None` — persisted rows carry no flags, so the
  diagnostic recomputes from stored text. That is the production path
  today and the only path the endpoint uses.
- When flags ARE supplied for a `m2c-rules-3` segmentation, they are
  authoritative for the per-clause signals (U1, U2, U3, U5, U6, U7,
  U8, U9, U10) and override the recomputation clause by clause; U4
  is document-level and is always recomputed. If the override changes
  a signal's count, the signal records a note ("Per-clause segmenter
  flags (m2c-rules-3) take precedence over recomputation").
  Supplied flags for any other version are ignored (older versions
  compute none). Unit-tested both directions, including a supplied
  empty tuple overriding a recomputed joint away, and mixed
  supplied/absent clauses.
- Do NOT pass C's flags to `diagnose()` until C populates them: until
  then they are always `()` and would wrongly report a v3 document
  clean. (At the time of writing they ARE populated — see §7 — but
  the endpoint still passes `None` because no column persists them.)

Two documented deviations between C's flag code and this diagnostic
(both in C's `_uncertainty_flags_for_clause` docstring, both now
mirrored here):

1. U9 uses the segmenter's own `_is_heading_like_block`, which strips
   a "Clause 1:" prefix before testing for a sentence — this
   diagnostic's mirror now does the same (previously it missed a
   block like "Clause 1: General Provisions").
2. The U10 joint test guards empty blocks — this diagnostic previously
   indexed `splitlines()[-1]` / `[0]` unguarded and would raise on an
   empty interior block; now guarded. (One further micro-deviation,
   D's own: this diagnostic also skips empty blocks in U9, where C's
   helper would call an empty block heading-like. No fixture produces
   an empty block; the coordinator should align the two if one ever
   appears.)

## 6. Viewer warning

Component: `web/src/components/segmentation-quality-warning.tsx`
(`SegmentationQualityWarning`, props `{ token, versionId }`).
Insertion point: the viewer page
(`web/src/app/contracts/[id]/documents/[versionId]/page.tsx`), inside
the existing `extraction_status !== "failed" && token` block, between
`SegmentAction` and `ClausePanel`, with
`key={`quality-${segmentationRefresh}`}` so it remounts (and
refetches) after a re-segmentation. That is the only viewer edit: no
change to the segment action, the clause panel, or the risk-candidates
panel. The fetch lives in the component (using the public
`API_BASE_URL` / `ApiError` exports from `@/lib/api`) because this
workstream does not own `lib/api.ts`.

States: loading (a short `role="status"` line) → `ok` (renders
nothing) → `uncertain` / `incomplete-signals` (the warning) → load
error (renders nothing: the viewer page already surfaces a missing
or expired version, and a warning must never be invented from a
failed fetch).

Warning copy (per band):

- `uncertain` — heading: "The structure of this document could not
  be fully resolved". Body: the API's limitation statement verbatim:
  "The structure of this document could not be fully resolved. Some
  provisions may not have been identified, so the absence of a
  potential issue is not evidence that the contract is safe. This is
  a structural check only, not a legal assessment. Review the
  document text directly."
- `incomplete-signals` — heading: "This document has not been
  segmented yet". Body: "This document has not been segmented yet,
  so its structure could not be checked. No conclusion can be drawn
  from the absence of clauses or of potential issues. This is a
  structural check only, not a legal assessment."
- `ok` — no warning; the statement ("No structural uncertainty
  signals were found…") exists only in the API response, never
  rendered as a clean bill of health.

Below the statement, when signals fired: "What was found:" with one
plain-language line per signal, e.g. "3 long unbroken sections",
"1 heading with a single clause beneath it". A "Show details" /
"Hide details" toggle (a real `<button>`, `aria-expanded`,
`aria-controls`) reveals per-signal evidence ("Clause 5 · Page 2 ·
612 chars, ratio 3.4x"). A footer line names the classifier version
and clause count ("Segmentation quality is a structural check, not a
legal assessment. Classifier version: m2c-rules-3 · Clauses: 15").

The key rule, enforced by the component's independence from the
candidates panel: a version with ZERO risk candidates AND a non-`ok`
diagnostic shows this warning alongside the candidates panel's exact
empty state ("No potential issues identified by the current
experimental rules") — never a confident-looking empty risk result
that could be mistaken for evidence the contract is safe. Verified
by the Playwright test in §8.

Provisional wording rules apply ("Potential issue", "Review
priority"; never legal conclusions). The warning is about STRUCTURE,
not law. A Vitest forbidden-phrase sweep asserts no rendered string
claims the contract is safe/clean, contains "No risks found", or
contains a `%`. One honest discrepancy, same class as the
candidates panel's (docs/m3/13 §2): the mandated limitation sentence
says "is not evidence that the contract is safe" — a NEGATION. The
sweep therefore guards the positive claim with a lookbehind and
asserts the negated form is allowed while the positive form is
still caught.

Accessibility and responsive: the warning is a `<section>` with
`aria-label="Document structure warning"` and `aria-live="polite"`;
uncertainty is text, never colour alone (the medium-priority border
is an addition to the text); the details toggle is a real button,
keyboard-focusable with a visible focus ring; layout is full-width
with wrapping text and no fixed widths. Verified at 360/768/1024/
1280 px with zero horizontal overflow (Playwright, §8).

## 7. Agreement evidence (diagnostic vs segmenter flags)

Cross-check script (scratch, `~/workspace/m3c-d-scratch/agreement.py`;
not part of the repo): for every parseable fixture in
`backend/tests/fixtures/m1/` (PDF + DOCX) and
`backend/tests/fixtures/m3c-eval/` (DEV + TEST files as shipped), run
`segment_document(..., classifier_version="m2c-rules-3")`, take C's
flags (`summarize_uncertainty` + `unrecognised_heading_lines`) and
compare clause-for-clause against `diagnose()` run with flags NOT
supplied (independent recomputation). Result, 2026-11-21:

- **ALL AGREE** — 19 parseable fixtures, every signal U1–U10 and the
  U4 offsets. (6 fixtures skipped as unparseable by design:
  corrupt/empty/encrypted/over-pages/renamed-exe PDFs, corrupt/
  empty DOCX, pdf-as-docx.)
- Gold NDA under v3: 15 clauses, band `uncertain` (U2 ×2, U5 ×2,
  U9 ×2, U10 ×2). Gold supply: 19 clauses, `uncertain`.
  `m3c-franchise-02.pdf` under v3: 38 clauses (was 16 under v2 —
  the frozen failure's shape is now split by C's layout extraction
  + paragraph expansion; gold is 40), band `uncertain`.
- Known limitation, recorded not hidden: the fixture PDFs carry
  footer lines ("SYNTHETIC FIXTURE — invented content for testing
  only; not a real contract.", "MUTUAL NON-DISCLOSURE AGREEMENT —
  PAGE N OF 3") separated by blank lines, and the text-only
  diagnostic cannot recognise a line as a page footer — so on the
  gold NDA the U9/U10 findings are those footer lines. The warning
  presents them as structural indicators, never as missing
  provisions. A footer-aware rule would need layout metadata the
  stored text does not carry.
- U2 sensitivity, recorded: on the gold NDA the median clause is 1
  sentence, so any 3-sentence clause fires U2 at exactly 3.0x
  (including a 182-char clause shorter than the 189-char median).
  The threshold (§2) was set before measuring and is NOT moved
  after seeing this; the signal is an indicator and its evidence
  shows the ratio, so a reviewer can see it is the sentence leg.
- Two diagnostic bugs found by this cross-check round and fixed in
  this workstream (regression tests added for each): U4 flagged
  attached sub-clause lines (`1.1 "Confidential Information" …`)
  that ARE recognised boundaries, and a wrapped `12 months.` line
  that only looks numbered; U7 flagged a quoted-term line as weak
  although the segmenter treats it as a genuine boundary. After the
  fixes, U4/U6/U7 are silent on both gold documents, matching the
  segmenter's own `ambiguous=False` there.

## 8. Verification

Thresholds before results (§2); every number below is from a run in
this session.

| Suite | Result |
|---|---|
| Backend unit `tests/unit/test_segmentation_quality.py` | 34 passed / 0 failed (clean-doc ok, determinism, no-`%`, empty/unsegmented incomplete, U1–U10 positive + negative cases, U2 median gate, supplied-flag override both directions, flag-ignored-for-v2, flags-absent recomputation, all-ten-signals order) |
| Backend API `tests/api/test_segmentation_quality_api.py` | 6 passed / 0 failed (401, cross-tenant 404 with no leak, cross-version 404, unsegmented → 200 incomplete-signals, clean → ok with classifier version, joint fixture → uncertain with U1 evidence) |
| Backend unit + API (full `tests/unit` + `tests/api`, clean run, 2026-11-21) | 482 executed / 480 passed / 2 failed / 0 errors (see note below) |
| Vitest `src/components/segmentation-quality-warning.test.tsx` | 10 passed / 0 failed (summaries, heading, evidence labels, uncertain render, ok renders nothing, incomplete copy, fetch-failure renders nothing, keyboard toggle + focus + evidence, live region, forbidden-phrase sweep) |
| Vitest full suite | 73 passed / 0 failed, 10 files (was 63 before this workstream) |
| `npm run typecheck` / `npm run lint` | clean |
| `npm run build` | exit 0 (viewer route builds) |
| Playwright `web/e2e/segmentation-quality.spec.ts` | 5 passed / 0 failed, 1 upload total (live uncertain gold NDA with its signals; intercepted ok → no warning; zero candidates + uncertain → warning alongside the exact empty state; keyboard toggle; no overflow at 360/768/1024/1280) |
| `ruff check` / `ruff format --check` (D files) | clean |
| `mypy` (D backend files) | clean |

Note on the full backend unit + API run (clean run, 2026-11-21,
after the runtime restart): **482 executed, 480 passed, 2 failed,
0 errors.** The 2 failures are both pre-existing M2-A assertions
that hard-code the old active classifier version and were
invalidated by C's bump to `m2c-rules-3` — neither file is D-owned,
and the coordinator sequences their update:

- `tests/unit/test_segmentation_m2c_r2.py::test_version_constants`
  (`assert ACTIVE_CLASSIFIER_VERSION == "m2c-rules-2"` and
  `KNOWN_CLASSIFIER_VERSIONS == ("m2a-rules-2", "m2c-rules-1",
  "m2c-rules-2")`).
- `tests/api/test_clause_endpoints.py::test_segment_then_list_filter_paginate_and_read`
  (`assert body["classifier_version"] == "m2c-rules-2"`, line 112).

C's `tests/unit/test_segmentation_m3c.py` passes in this clean run
(0 failures) — the 4 failures seen in an earlier run were C mid-edit
(the run caught an `ImportError` for `summarize_uncertainty` that no
longer exists, and the U9/U2 expectations have since been reconciled
with the implementation). The D/C agreement cross-check in §7 stands
independently of those tests.

One contaminated run is recorded so the coordinator is not misled by
it: the first full-suite attempt after the restart reported 4
ERRORs in `tests/api/test_document_endpoints.py` (FK violations,
one deadlock). Those were concurrency artefacts, not regressions:
the restart had left two orphaned pytest processes alive (PIDs
1719 and 4177, both running D's own test files) that raced the
suite on the single shared test DB — the per-test `seeded_db`
truncate/re-seed collides when two processes run it at once.
Both orphans were killed by PID (never `pkill -f`), no pytest or
uvicorn process remained, and the clean re-run above shows 0
errors, including all of `test_document_endpoints.py` passing.
Lesson recorded in `~/workspace/AGENTS.md` terms: after any runtime
restart, check `ps` for orphaned pytest/uvicorn processes before
trusting a suite result.

## 9. Signals NOT implementable with the data available

None of U1–U10 is unimplemented. Two are degraded by design, and one
is assessed with a stated limit:

- **U6 (ambiguous regions already flagged):** persisted clause rows
  carry no `ambiguous` flag, so the endpoint recomputes ambiguity
  from the text (weak line + more content after it, duplicate top
  number). The recomputation agrees with the segmenter's own flag on
  every fixture checked (§7). If C later persists flags, the
  endpoint can pass them through `ClauseInput.uncertainty_flags`
  (§5) instead.
- **U10 label comparison:** needs the segmenter's classifier; the
  diagnostic reuses `_is_different_provision` / `_classify_v2` by
  lazy import and degrades to counting stayed-whole blocks if those
  helpers are ever refactored away. Assessed only for v2/v3 (the
  guard does not exist in older versions).
- **U2 with < 4 clauses:** not assessed (median has no basis) —
  reported as a note, not as zero.
- **Layout signals (vertical gaps, font size, bold):** not inputs to
  this diagnostic at all. The audit (docs/m3/25 §5) identifies the
  y-gap as the signal that would resolve single-newline ambiguity,
  but the stored page rows carry no geometry — C's extraction now
  captures it at upload time (blank lines inserted at layout
  paragraph breaks), so it reaches this diagnostic only indirectly,
  as blank lines in the stored text. A diagnostic that consumed
  geometry directly would need a new stored field and is out of
  scope here.

## 10. Non-goals (explicit)

- No severity change, no taxonomy change, no label invention, no
  `missing_provision` work, no completeness percentage, no legal
  assessment anywhere.
- No change to the segment action, clause panel, or risk-candidates
  panel beyond the single warning insertion point.
- No edit to `segmentation.py`, `risk_rules.py`, `extraction.py`, or
  `clause_service.py` (C owns the first two in this round; this
  workstream read them only).
- No new endpoint behaviour beyond the single read-only GET; no
  audit event; no migration.
- No TEST evaluation (the task says so; the m3c-eval fixtures were
  used only for the C/D agreement cross-check in §7, never for
  tuning — the diagnostic's rules were fixed before that run, and
  the only changes it caused were the two bug fixes in §7, which
  correct the diagnostic to match the segmenter's own rules).
