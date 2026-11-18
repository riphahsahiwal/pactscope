# M2-A Evaluation: Dataset, Metrics, and Pass Thresholds

**Dataset version:** `m2a-eval-1`
**Taxonomy version:** `0.2` (docs/m2/02-taxonomy-annotation.md §5; label set from
docs/m1/06 §2.2) · **Schema version:** `0.2` (02 §5.2)
**Status:** Phase 1 complete — dataset, harness, and thresholds are built and the
harness smoke-runs end to end on the DEV split against workstream C's real
segmentation code. **The final held-out evaluation has NOT run**; it runs in
Phase 2 only, on the coordinator's go-ahead, after workstream C's code is merged.

> Standing warning (02 §5): these annotations are provisional. D-10 (qualified
> legal reviewer) is still OPEN; no annotation here is legally validated. All
> content is synthetic and invented; no real contracts, names, or terms appear.

## 1. Dataset provenance

- **Source:** entirely synthetic invented text, authored in
  `scripts/generate-m2-eval-dataset.py`. No external dataset was downloaded,
  so no licensing review was needed.
- **Contract types:** NDA, service agreement, supply agreement — mirroring the
  L3 corpus types, but with fresh invented text; no corpus text is copied
  verbatim. Invented parties (Harbourline Foods Ltd, Kestrel Components Ltd,
  Aldergate Logistics Ltd, and others) are fictional.
- **Generator determinism:** PDF creation/modification dates and document IDs
  are pinned by length-preserving replacement; DOCX zips are rewritten with
  fixed entry timestamps (the M1 generator pattern). Generating twice produces
  byte-identical files: verified by comparing SHA-256s across two runs.
- **Regeneration rule:** fixtures are committed, never hand-edited. A fixture
  problem is fixed in the generator script and the files regenerated.
- **Files:** `backend/tests/fixtures/m2-eval/` — one file per contract plus
  `manifest.json` (SHA-256, page counts, document-text SHA-256, expected
  clauses with offsets, split assignment).

## 2. Generation method and the independence rule

Each contract is built from EXPLICIT clause markup in the generator: sections
with a number, heading, taxonomy label, body paragraphs, and optional table
rows. The source documents (PDF via reportlab, DOCX via python-docx) are
rendered from those records.

Expected offsets are computed WITHOUT any segmentation code:

1. The generator renders the contract and runs the REAL M1 extraction
   (`app.services.extraction.parse_document`) over the rendered bytes.
2. It locates each expected clause's text in that extracted text by exact
   search. Each expected text must occur exactly once, and spans must be in
   document order and non-overlapping; any violation fails generation loudly.
3. Offsets are therefore in the exact coordinate system a segmenter sees —
   the extracted document text — and no segmentation implementation is
   involved anywhere in the process. The dataset builder never imports
   segmentation code.

## 3. Coordinate system, span conventions, and annotation decisions

### 3.1 Document text

Extracted page texts are joined with a single `"\n"` separator between pages
(a PDF page's own text already ends in `"\n"`, so a page break inside a clause
appears as `"\n\n"`). A DOCX is a single page, so its text is unchanged. This
is the same convention as the M2 offset system (`join_pages` in the
segmentation module), written out in full in the generator so the builder
never imports segmentation code to compute expectations. The harness verifies
its joined text equals the segmenter's joined text.

### 3.2 Span convention

Spans are trimmed to non-whitespace content: the stored span is exactly
`text[start_char:end_char]` with no leading or trailing whitespace. An
exact-boundary match therefore tests boundary detection, not a whitespace
convention. For PDF, `start_page`/`end_page` are recorded per clause; for
DOCX they are 1 (a DOCX has no pages — the viewer is text-only, decision
D-13; the manifest does not invent page numbers).

### 3.3 Granularity — sub-clauses are separate clauses (02 §3.3, §3.5)

- Each numbered sub-clause (`1.1`, `2.1`, `2.1(a)`, …) is a SEPARATE expected
  clause with a `parent_number` (the enclosing section number; `2.1` for
  `2.1(a)`, `2` for `2.1`), labelled on its own operative content (02 §4.2),
  not inherited from the section heading.
- A section heading attaches to the FIRST sub-clause under it: the heading
  line is included in that sub-clause's span (02 §3.3, "start at the clause's
  heading"). A heading with no body of its own is not a clause by itself.
- An unnumbered section (heading, no number) is a single expected clause.
- List items `(a)`, `(b)` that are themselves numbered sub-clauses with their
  own operative subject are separate clauses; plain list items inside a
  clause are part of that clause.
- Tables stay inside their containing clause's content (v0.1 §2.4; 02 §3.3).
  The dataset has one real python-docx table (in a DOCX delivery clause) and
  two text-rendered tables inside PDF payment clauses.
- **Parent spans are NOT separate expected annotations in this dataset
  version.** 02 §3.5 says a parent's span covers its sub-clauses, but 02 §4.1
  states the M2 evaluation relies on a one-label-per-span assumption, which
  overlapping parent spans would break. Hierarchy is therefore recorded via
  `parent_number` on each sub-clause (`parent_clause_id` is NULL — no parent
  annotation exists to point at), and parent-span accuracy is out of scope
  for `m2a-eval-1`.

### 3.4 What is NOT a clause (02 §3.2)

Document titles, party lines, preamble/recital paragraphs, and signature
blocks are rendered as non-clause text and are NOT expected clauses. A
segmenter that emits them as clauses loses precision; a segmenter that
absorbs them into a neighbouring clause loses that clause's exact match.
Both behaviours are real signals and are reported, not hidden.

### 3.5 Ambiguous regions (02 §4.4)

Two deliberately ambiguous regions are each ONE clause labelled `other` with
expected low confidence (0.3): a "GENERAL NOTES" administrative-arrangements
paragraph (dev-nda-02) and a "MISCELLANEOUS NOTES" paragraph
(test-service-02). No taxonomy label fits either; each carries a note saying
so. Per 02 §4.4 they are not split into invented clauses.

### 3.6 Secondary candidates and label judgements (02 §4.1)

Seven expected clauses record a `secondary_candidate` — the rival label that
was seriously considered, with the primary chosen by operative effect:

| Clause | Primary | Rival | Why |
|---|---|---|---|
| dev-nda-01-c09 (3.2) | `termination` | `term` | The span's job is ending the agreement, not defining its duration. |
| test-nda-01-c08 (3.2) | `termination` | `term` | Same as above. |
| dev-nda-02-c06 (3.1) | `survival` | `confidentiality` | The span only says duties continue; listing continuation is survival (02 §4.2). |
| dev-service-01-c02 (1.2) | `delivery` | `notices` | The span's job is providing an account manager; the 30-day notice is incidental. |
| dev-service-01-c14 (7.1) | `term` | `renewal` | The span defines duration and renewal together; duration is the primary effect. |
| dev-supply-01-c10 (6.2) | `force_majeure` | `termination` | The span's subject is the event and its consequences (02 §4.1 worked example). |
| test-supply-01-c08 (5.2) | `force_majeure` | `termination` | Same as above. |

Expected `classification_confidence` per clause: 0.9 numbered, 0.7
unnumbered, 0.3 ambiguous/`other`. These are annotation metadata, not
metrics; the harness measures the segmenter's own confidence.

## 4. Splits (contract-level only — AGENTS.md rule 12)

Split by CONTRACT, never by random clause rows. DEV contracts are for rule
development; TEST contracts are held out for the final evaluation and must
not be used to tune rules, thresholds, or labels.

| Split | Contracts | Clauses | Files |
|---|---|---|---|
| DEV | dev-nda-01 (NDA, PDF, 18), dev-service-01 (service, PDF, 19), dev-supply-01 (supply, DOCX, 13), dev-nda-02 (NDA, PDF, 7) | 57 | 3 PDF + 1 DOCX |
| TEST (held out) | test-nda-01 (NDA, PDF, 17), test-service-01 (service, PDF, 17), test-supply-01 (supply, DOCX, 13), test-service-02 (service, PDF, 11) | 58 | 3 PDF + 1 DOCX |
| **Total** | **8** | **115** | **6 PDF + 2 DOCX** |

Coverage across the 8 contracts: numbered headings; unnumbered sections
(headed, no number); sub-clauses (`2.1`, `2.1(a)`, `2.1(b)`); multiline
clauses; a clause spanning a PDF page break in each of dev-service-01
(clause 4.2) and test-service-01 (clause 5.2); tables inside a clause (PDF
payment tables in dev-service-01/test-service-01, DOCX delivery-schedule
tables in dev-supply-01/test-supply-01); DOCX flowing-text documents
(dev-supply-01, test-supply-01); 2 ambiguous `other` regions; signature
blocks as trailing non-clause text (3 contracts). All 21 taxonomy labels
appear (20 types + `other`).

## 5. Metric definitions

The harness is `backend/tests/evaluation/test_segmentation_eval.py`. It loads
each fixture, extracts it with the real M1 pipeline, calls the segmenter with
the extracted pages and the joined text, and compares against the manifest.

### 5.1 Segmentation — headline: EXACT-boundary match

A predicted segment is a true positive only when `(start_char, end_char)`
equals an expected clause's span exactly. Precision, recall, and F1 are
computed over the whole split. A span off by one character — including a
missing heading line or absorbed trailing text — is a miss, not a near-hit.

### 5.2 Segmentation — secondary: lenient character-overlap (diagnostic only)

For each expected clause, the best overlap with any predicted segment divided
by the clause length (recall-like); for each predicted segment, the best
overlap with any expected clause divided by its length (precision-like);
combined as F1 over the two means. This is reported alongside the headline
and NEVER mixed into it. It exists to distinguish "boundaries nearly right"
from "boundaries wrong".

### 5.3 Classification — over exactly-matched segment pairs only

Accuracy, per-class precision/recall/F1, macro-F1, and a confusion matrix,
computed over (expected, predicted) pairs whose spans match exactly. A clause
whose boundary is wrong contributes to segmentation recall, not to
classification accuracy — the two are reported separately, per the brief.

### 5.4 Abstentions

A prediction counts as an abstention when its label is `other` OR its
confidence is below 0.5. The M2-A segmenter's confidence words map to numbers
in the harness adapter: `low` → 0.3, `medium` → 0.7, `high` → 0.9, so a
`low` prediction is an abstention. Abstention rate is abstentions divided by
all predictions. A correctly predicted `other` on an expected `other` clause
still counts as correct for accuracy.

### 5.5 Error reporting

Every run prints a per-case error table: unmatched expected clauses with
their best character overlap, wrong-label exact matches, and extra predicted
segments (no exact expected match) with a text preview. Invalid predictions
(spans outside the document text) are counted separately and excluded.

## 6. Pass thresholds — written BEFORE the final run

These thresholds were set in the harness and this document before any
evaluation run against workstream C's code, and they apply to the HELD-OUT
TEST split in Phase 2. They are deliberately demanding on exact boundaries
(the headline is strict by design) and moderate on classification:

| Metric | Threshold |
|---|---|
| Segmentation exact-boundary F1 (test split) | ≥ 0.70 |
| Classification accuracy on exact matches (test split) | ≥ 0.75 |
| Classification macro-F1 on exact matches (test split) | ≥ 0.60 |
| Abstention rate (test split) | ≤ 0.25 |

Rationale: exact-boundary F1 of 0.70 requires the segmenter to get most
clause starts and ends character-exact on unseen contracts, including
headings and page breaks, while tolerating the genuinely hard cases
(ambiguous regions, trailing non-clause text). Classification accuracy of
0.75 on matched segments and macro-F1 of 0.60 require the keyword rules to
work across the label set without collapsing rare classes. Abstention above
25% would mean the segmenter declines to answer too often to be useful.

**Do NOT adjust these after a failing run without recording why.** If the
final run misses a threshold, the report records the miss, the cause, and
either a fix to the segmenter (followed by a re-run) or a dated, reasoned
threshold change approved by the coordinator — never a silent edit.

## 7. Segmenter protocol

The harness calls `segmenter(pages, text)` where `pages` is the list of M1
`ExtractedPage` objects and `text` is the joined document text (§3.1). It
returns a list of dicts with `start_char`, `end_char`, `clause_type`
(taxonomy v0.2 label), and optional `confidence` (float in [0, 1], or one of
the strings `"low"` / `"medium"` / `"high"`). Workstream C's
`app.services.segmentation.segment_document(pages)` is adapted to this
protocol in the harness (`_real_segmenter`); if that module is absent, the
harness falls back to `_stub_segmenter`, a naive heading-regex splitter
defined in the test file only, clearly marked, never shipped.

## 8. Phase 1 smoke run (DEV split, real segmentation code)

Run 2026-11-18 (after the dataset fixes in §9): workstream C's code had
landed in the working tree, so the smoke run used the REAL segmenter, not
the stub. The DEV test gates on the §6 thresholds when the real segmenter
is present — and it FAILS, which is the gate working as designed:

| Metric | DEV result | Threshold | Pass? |
|---|---|---|---|
| Segmentation exact F1 | **0.355** (P 0.298, R 0.439; TP 25/57) | ≥ 0.70 | No |
| Segmentation lenient F1 (diagnostic) | 0.957 (P 0.941, R 0.974) | — | — |
| Classification accuracy (25 exact matches) | **0.680** | ≥ 0.75 | No |
| Classification macro-F1 | 0.628 | ≥ 0.60 | Yes |
| Abstention rate | 19.0% (16/84) | ≤ 0.25 | Yes |
| Predicted segments / invalid | 84 / 0 | — | — |

Per-class figures rest on only 25 exact matches and are noisy
(e.g. `definitions` F1 0.00 on n=1, `term` F1 0.00 on n=1); they are
reported for diagnosis, not as a verdict on any class.

### 8.1 What the misses are (32 unmatched expected clauses, 59 extra predictions)

The lenient F1 of 0.957 against an exact F1 of 0.355 says the boundaries
are nearly right in character terms and exactly wrong in systematic ways.
The misses decompose as follows (verified by span-delta diagnosis):

1. **Section headings split off as their own segment (25 of 32 misses).**
   For the first sub-clause of almost every numbered section, the gold span
   starts at the section heading line (02 §3.3) while C's span starts at the
   sub-clause number line (off by the heading length + 1, end exact). C
   emits the heading line as a separate tiny segment instead. This is the
   single largest cause and the clearest fix: attach a bare section heading
   to the following clause.
2. **Definitions sections merge (5 misses).** In dev-nda-01 and
   dev-supply-01, C merges sub-clauses 1.1/1.2/1.3 into one segment. Cause:
   their bodies begin with a quoted defined term (`"Confidential
   Information" means…`, `"Goods" means…`), and C's boundary detector
   rejects a numbered line whose remainder does not start with an uppercase
   letter (`"` is not uppercase) — so no split is detected at all.
3. **Signature absorption (2 misses).** The last clause of the two NDA
   contracts with signature trailers absorbs the signature block (end off
   by +146/+153 chars). Per 02 §3.2 signatures are not clauses; the
   segmenter currently has no trailing-non-clause handling.
4. **Preamble emitted as clauses (4 extra predictions).** C emits one
   preamble segment per contract; 02 §3.2 says titles/recitals are not
   clauses.
5. **Wrapped-line weak-boundary misfire (classification).** The spanning
   liability clause (dev-service-01 4.2) is classified `other`/low even
   though C's own keyword classifier scores it `liability_cap` 8: a wrapped
   continuation line reading `2 and the insurance each party is expected
   to hold.` starts with `2 `, which C's weak-boundary rule treats as a
   failed split attempt, marking the whole region ambiguous and forcing
   `other`. Same mechanism plausibly affects other `other`/low labels.
6. **No parent-label inheritance (classification).** Sub-clause 2.1(b)
   elaborates its confidentiality parent but contains no confidentiality
   keyword, so C labels it `other`; 02 §4.2 says such a sub-clause keeps
   the parent's label.
7. **Rival picks (classification).** Three of the eight wrong labels are
   cases where C picked the documented rival: 7.1 `term`→`renewal`,
   6.2 `force_majeure`→`termination`, 3.1 `survival`→`confidentiality`
   (each recorded as `secondary_candidate` in the manifest). Two more are
   keyword outweighing: 1.2 `delivery`→`notices` ("30 days' notice"),
   3.2 `termination`→`other`.

None of these findings is a judgement on workstream C's design — they are
the eval doing its job on the DEV split, where rule development happens.
The held-out TEST split is untouched by this analysis: no threshold, label,
or dataset change in §9 was made to favour any segmenter behaviour.

## 9. Changes made during Phase 1 (for the record)

- **Heading-line bug (dataset, fixed).** The first generator version built
  section-heading lines from the sub-clause number (`1.1. DEFINITIONS`).
  Found by the smoke run (C's duplicate-number rule merged the whole
  definitions section); fixed so the heading line is the section number +
  heading (`1. DEFINITIONS`), as the documents intend.
- **Unmarked boundary (dataset, fixed).** dev-nda-02's term paragraph had
  neither number nor heading, so no segmenter could detect its boundary.
  Given the heading `TERM` (still an unnumbered section).
- **Label corrections (dataset, per 02 §4.2).** Sub-clauses 3.2 in both NDAs
  relabelled `term` → `termination` (their operative content ends the
  agreement); `secondary_candidate` recorded on seven clauses (§3.6).
- **Signatures (dataset, per 02 §3.2).** Removed as expected `other`
  clauses; kept as trailing non-clause trailer text.
- **Granularity (dataset, per 02 §3.3/§3.5).** Restructured from
  section-level clauses (75) to sub-clause-level clauses (115) after
  reading the v0.2 annotation rules; parent spans scoped out (§3.3).
- **Coordinate system (dataset + harness).** Adopted the `join_pages`
  separator convention and trimmed-span convention so manifest offsets are
  directly comparable to the segmenter's output (verified: harness joined
  text equals the segmenter's joined text).
- Thresholds were written before any run against C's code and have not
  changed.

## 10. Phase 2 procedure (held-out final evaluation)

1. Wait for the coordinator's follow-up: workstream C's segmentation code
   merged, and an explicit go-ahead. Do NOT start Phase 2 on your own
   initiative.
2. Run: `PACTSCOPE_RUN_HELDOUT_EVAL=1 backend/.venv/bin/python -m pytest
   backend/tests/evaluation/test_segmentation_eval.py::test_held_out_evaluation -q`
   (from the repo root, with the repo venv). The held-out test is skipped
   unless that variable is set, requires the real segmenter, and FAILS if
   any §6 threshold is missed.
3. Record the numbers (segmentation exact P/R/F1, lenient F1, classification
   accuracy/macro-F1/per-class, abstentions, error table) in the M2-A report
   and in this document's §8 as a dated Phase 2 entry. Do not re-tune rules,
   labels, or thresholds on the TEST split; if a threshold is missed, §6
   governs what happens next.

## 11. Phase 2 result — held-out TEST evaluation (coordinator-run, 2026-11-18)

Run by the coordinator after workstream C merged (segmenter
`m2a-rules-2`): `PACTSCOPE_RUN_HELDOUT_EVAL=1 pytest
tests/evaluation/test_segmentation_eval.py::test_held_out_evaluation`
— 1 passed. Full eval file: 6 passed. No rule, label, or threshold
was changed on the TEST split.

| Metric (TEST, 4 contracts, 58 clauses) | Result | Threshold | Verdict |
|---|---|---|---|
| Segmentation exact F1 | **1.000** (P 1.000 / R 1.000, TP 58/58) | ≥ 0.70 | Pass |
| Segmentation lenient F1 (diagnostic) | 1.000 | — | — |
| Classification accuracy (58 exact matches) | **0.983** (57/58) | ≥ 0.75 | Pass |
| Classification macro-F1 | **0.946** | ≥ 0.60 | Pass |
| Abstention rate | **1.7%** (1/57 predictions) | ≤ 0.25 | Pass |

Per-class P/R/F1 is 1.00 for every class except `renewal`
(P/R/F1 0.00, n=1) and `term` (P 0.75 / R 1.00 / F1 0.86, n=3).
The single error: `test-service-01-c15` — expected `renewal`,
predicted `term`. The one abstention is the held-out `other`
clause at low confidence (a correct abstention).

**Caveat — read the headline with it.** DEV and TEST contracts
come from the same synthetic generator, so the held-out split
measures generalization across contracts built the same way, not
across real-world contract drafting. A 1.000 exact F1 on synthetic
material built from the same templates the rules were developed
against is a baseline working, not a claim that the segmenter will
score 1.000 on real contracts. It will score lower there; the next
stage must measure that on independently built material, not by
re-tuning these rules.
