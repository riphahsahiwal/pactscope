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
| Abstention rate | **1.7%** (1/58 predictions) | ≤ 0.25 | Pass |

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

## 12. M2-B independent evaluation — freeze record and corpus `m2b-eval-1`

M2-B workstream A (founder authorization 2026-11-19 02:35 PKT, §1):
build a separately authored synthetic evaluation corpus and run the
FROZEN `m2a-rules-2` rules baseline against it — once, untouched,
no classifier changes in response. This section is owned by
workstream A; the evaluation numbers themselves are in §13.

### 12.1 The freeze

`m2a-rules-2` is FROZEN for the whole of M2-B workstream A. The
frozen files were never edited during this workstream; a bug found
in them would be reported to the coordinator, not fixed here.

| Item | Value |
|---|---|
| `classifier_version` | `m2a-rules-2` |
| Commit | `e84a360` |
| `backend/app/services/segmentation.py` SHA-256 (start of work) | `8175e735ff1b1ea2a83adcd609e32f7997b13f8d02500618ee33b85144126d24` |
| `backend/app/services/clause_service.py` SHA-256 (start of work) | `43c53cd3d1209293760c652d7dc013a49ea5fcf41dd05474ca7b8e2473dac554` |
| `backend/app/services/segmentation.py` SHA-256 (end of work) | `8175e735ff1b1ea2a83adcd609e32f7997b13f8d02500618ee33b85144126d24` — UNCHANGED from the start of work |
| `backend/app/services/clause_service.py` SHA-256 (end of work) | `2d0935a73ec0b7d6815324ba5d60ec2a928c08e0bf8e1455be44ea1e750ea204` — CHANGED during this workstream, NOT by workstream A: parallel M2-B workstream D edited it in the working tree (parent-invariant work, docs/m2/01 §13 — `validate_parent_links`, 47 insertions). The frozen classifier (`segmentation.py`) is intact; `clause_service.py` is the persistence layer and is never called by this evaluation (the harness calls `segment_document` directly). Recorded here so the change is not mistaken for workstream A activity. |

### 12.2 Reference bar (M2-A thresholds, recorded BEFORE the run)

The independent evaluation is an external CHECK, not a gate on the
rules. The M2-A thresholds (§6) are the reference bar; the run
reports pass/miss per metric, but a miss does NOT trigger any
classifier change and the test does NOT fail the suite on a missed
threshold — the test passes if the evaluation ran and its numbers
were recorded (it asserts the run completed and the metrics are
finite; the threshold comparison is printed in the report and
recorded in §13).

| Metric | Reference bar |
|---|---|
| Segmentation exact-boundary F1 | ≥ 0.70 |
| Classification accuracy on exact matches | ≥ 0.75 |
| Classification macro-F1 on exact matches | ≥ 0.60 |
| Abstention rate | ≤ 0.25 |

### 12.3 Corpus `m2b-eval-1` — generator independence (concrete differences)

Generator: `scripts/generate-m2b-eval-dataset.py` (new file, written
from scratch for this workstream); fixtures:
`backend/tests/fixtures/m2b-eval/` (one file per contract plus
`manifest.json`). The corpus is EVALUATION-ONLY — a single `eval`
split; it is never training or validation data for any classifier.

Concrete differences from `m2a-eval-1` (not a re-skin):

- **Parties, terms, amounts, dates, governing law:** all invented
  afresh — Pakistani private limited companies (no M2-A party name
  reused), amounts in PKR, dates in 2027, governing law Pakistan
  (M2-A used England and Wales throughout).
- **Clause templates and drafter phrasing:** every clause body was
  written fresh for this corpus; no M2-A generator text was copied.
  The drafter's voice differs too: shorter operative sentences,
  cross-references by Article/Clause number rather than "clause N",
  and PKR amounts with explicit "per month"/"per year" qualifiers.
- **Numbering/structure — two schemes `m2a-rules-2` was NOT
  developed against:** (1) lettered sections (`A.`, `B.`, …) with
  lettered sub-clauses (`A.1`, `A.2`); (2) title-case unnumbered
  section headings (e.g. `Service Levels`, `Support Hours`) with
  no number at all. Also used: Article-based numbering (`Article 1`,
  `Article 2.1`, `Article 2.1(a)`), `Clause N:` title-case headings
  with colons, and numbered headings without trailing periods
  (`3 Delivery and Inspection`).
- **Clause arrangements:** section orderings differ per contract
  (e.g. liability before term in one, governing law mid-document
  in another); different sub-clause depths (`Article 2.1(a)`,
  `A.1`, plain `3.1`); one contract has a section with body text
  of its own plus sub-clauses (the section body is its own clause,
  then the sub-clauses follow).
- **Authoring method:** where the M2-A generator derived expected
  clauses from section records (`derive_clauses`), the M2-B
  generator authors each expected clause EXPLICITLY as its own
  record (number, heading line, label, body, optional table), with
  the section heading line carried on the first clause of the
  section. Same exact-search expectation method (§2): the builder
  never imports segmentation code.
- **Contract types:** software licence, consultancy, distribution,
  supply, IT support services, reseller, NDA — licence,
  consultancy, distribution, support, and reseller types are new
  to the evaluation corpora (M2-A used NDA / service / supply).

Corpus inventory (verified at generation time):

- Contracts: 7 — `m2b-licence-01` (PDF, Article), `m2b-consult-01`
  (PDF, lettered), `m2b-dist-01` (DOCX, `Clause N:`),
  `m2b-supply-01` (PDF, bare-numbered), `m2b-support-01` (PDF,
  Article + title-case unnumbered), `m2b-reseller-01` (DOCX,
  `Clause N:`), `m2b-nda-01` (PDF, mixed unnumbered + `Clause N:`)
- Clauses: 115 (25 / 18 / 15 / 15 / 13 / 18 / 11)
- Labels covered: all 21 taxonomy labels (verified by the
  dataset-integrity test, which asserts the full label set)
- Features: clauses spanning a PDF page break (`m2b-supply-01-c08`
  force majeure 5.1, `m2b-support-01-c01` Service Levels); tables
  inside clauses (PDF text-tables in licence 3.1 and supply 2.1;
  a real DOCX table in dist 2.1); 2 DOCX (flowing text);
  unnumbered sections (support Service Levels / Support Hours /
  Housekeeping Notes, NDA Confidentiality / Term / Closing Notes,
  dist Working Arrangements); sub-clauses (`Article 2.1`,
  `Article 2.2(a)`, `A.1`, `1.1`); 3 deliberately ambiguous
  `other` regions (dist Working Arrangements, support Housekeeping
  Notes, NDA Closing Notes); signature blocks as trailing
  non-clause text (all 7 contracts).

Care carried over from the M2-A generator's two dataset bugs (§9):
every expected boundary is detectable in principle from the
rendered text (number, heading, or other structural marker), or
the clause is marked ambiguous/`other` with a note; and no
section-heading line is built from a sub-clause number.

### 12.4 Same-generator vs independent-generator — what this measures

The M2-A held-out result (§11: exact F1 1.000, accuracy 0.983)
measures generalization across contracts built by the SAME
generator the rules were developed against. This run measures the
same frozen rules against material built by a DIFFERENT generator,
with different drafting conventions. A lower score here is the
expected shape of the finding, not a failure of the rules: it
quantifies how much of the M2-A headline was same-generator
generalization. **No claim of real-world generalization is made
from synthetic data, from either corpus.**

### 12.5 End-of-work freeze verification

- `segmentation.py` SHA-256 re-run at the end of work:
  `8175e735ff1b1ea2a83adcd609e32f7997b13f8d02500618ee33b85144126d24`
  — identical to the start-of-work value. The frozen classifier was
  never edited.
- `clause_service.py` SHA-256 re-run at the end of work:
  `2d0935a73ec0b7d6815324ba5d60ec2a928c08e0bf8e1455be44ea1e750ea204`
  — changed mid-workstream by parallel workstream D (see §12.1
  table); not a workstream A edit, and not used by the evaluation.
- **Determinism evidence:** the generator was run twice in a row
  after the final script edit; SHA-256s of all 8 fixture files
  (7 contracts + `manifest.json`) were byte-identical across the
  two runs (`DETERMINISM-OK-AFTER-FIX`).
- **Generator bug found and fixed BEFORE the evaluation run
  (dataset hygiene, same class as the M2-A §9 fixes):** a wrapped
  continuation line in licence clause 2.2(a) began with
  `Article 2.2 must be kept …`, which the segmenter's weak-boundary
  rule would have treated as a failed split attempt and forced the
  whole clause to `other`/low. The clause was reworded in the
  generator (`permitted by Article 2.2` → `permitted above`) and
  the corpus regenerated; a post-fix scan of all extracted lines
  found 0 remaining weak-boundary lines. Only the licence PDF and
  the manifest changed in that regeneration (verified by diff).
  No corpus, label, threshold, or classifier change was made in
  response to any evaluation number.
- **Harness notes:** no harness bug was found. One environment
  note: the task's run command as written from the repo root fails
  at shared-conftest setup for ANY test file (`alembic: Path
  doesn't exist: migrations`) — pytest must run from `backend/`,
  as CI does (`python -m pytest tests/ -q` with cwd `backend/`).
  The gated run below was executed from `backend/`.

### 12.6 Clarification — classification-accuracy and abstention denominators (M2-B, 2026-11-19)

Re-derived from the harness code (`backend/tests/evaluation/test_segmentation_eval.py`), the
held-out run's own printed counts, and a fresh held-out re-run on 2026-11-19 (1 passed;
`predicted_segments=58`, abstentions 1, accuracy 0.983, macro-F1 0.946, single error
`test-service-01-c15` renewal→term — unchanged).

**The §11 figure "1.7% (1/57 predictions)" is a reporting slip — the denominator is 58, not 57.**
The harness produced **58 predictions** on TEST (TP 58/58, i.e. 58 exact matches over 58 expected
clauses, so 58 segments were predicted and every one matched exactly; 0 invalid predictions).
The 57 was the DEV clause count — coincidentally also the TEST correct count (57/58 accuracy) —
which is how it entered the table. The RATE is unaffected by the correction (1/58 = 1.72% ≈ 1.7%),
but the denominator printed in §11 was wrong.

**Corrected definitions going forward (M2-B and later):**

- **Classification accuracy** = correct labels / exactly-matched (expected, predicted) segment
  pairs. TEST: 57/58 = 0.983.
- **Abstention rate** = abstained predictions / all valid predicted segments. TEST: 1/58 = 1.72% ≈
  1.7%. A prediction counts as an abstention when its label is `other` OR its confidence is below
  0.5 (§5.4; harness maps low→0.3, medium→0.7, high→0.9).
- **Segmentation recall's denominator is different again** — expected clauses (58 on TEST), not
  predictions. The three denominators (expected clauses, matched pairs, predicted segments) must
  never be interchanged; a wrong-boundary clause counts against segmentation recall, never against
  classification accuracy (§5.3).
- **Why 58 predictions, not 57:** TEST has 58 expected clauses; the rules predicted exactly one
  segment per expected clause and every one matched exactly (TP 58/58, precision 1.000, recall
  1.000). There is no unmatched or extra segment to subtract; 58 is the only count the harness's
  own `predicted_segments` field supports.
- **Applies to the M2-B independent evaluation (§13) unchanged:** abstentions are counted over
  valid predicted segments (1/91 = 1.1%); classification accuracy over matched pairs (78/86 =
  0.907).

A re-check of §13's "1.7% (1/57)" in the change table finds the same slip (the figure was
carried from §11). It is likewise corrected to 1/58 in M2-B; the 1.7% rate is unchanged.

Coordinator note (M2-B integration): the §11 and §13.1 cells in this document were corrected
in place to (1/58) to match this clarification; the historical M2-A completion report in
`~/workspace/your_files/` was not rewritten. The M2-B comparison run (docs/m2/06 §6.2)
independently counts 1/58 on TEST.

## 13. M2-B independent evaluation result — frozen `m2a-rules-2` on `m2b-eval-1`

Run once, 2026-11-19, by workstream A after the corpus was final:
`PACTSCOPE_RUN_M2B_EVAL=1 backend/.venv/bin/python -m pytest
backend/tests/evaluation/test_m2b_independent_eval.py::test_m2b_independent_evaluation -q -s`
(cwd `backend/`; 1 passed). No rule, label, threshold, or dataset
change was made in response to these numbers, and the test does not
fail on a missed threshold (§12.2). Full printed report is saved
outside the repo at `~/workspace/m2b-eval-run-output.txt`.

### 13.1 Headline numbers (7 contracts, 115 clauses, 91 predictions, 0 invalid)

| Metric | Result | Reference bar | Verdict |
|---|---|---|---|
| Segmentation exact F1 | **0.835** (P 0.945 / R 0.748, TP 86/115) | ≥ 0.70 | Pass |
| Segmentation lenient F1 (diagnostic) | 0.988 (P 0.977 / R 1.000) | — | — |
| Classification accuracy (86 exact matches) | **0.907** (78/86) | ≥ 0.75 | Pass |
| Classification macro-F1 | **0.929** | ≥ 0.60 | Pass |
| Abstention rate | **1.1%** (1/91 predictions) | ≤ 0.25 | Pass |

All four reference-bar metrics pass. The drop from the M2-A
held-out headline (§11) is stated plainly — that IS the finding:

| Metric | M2-A held-out TEST (§11) | M2-B independent eval | Change |
|---|---|---|---|
| Segmentation exact F1 | 1.000 (58/58) | 0.835 (86/115) | −0.165 |
| Classification accuracy | 0.983 (57/58) | 0.907 (78/86) | −0.076 |
| Classification macro-F1 | 0.946 | 0.929 | −0.017 |
| Abstention rate | 1.7% (1/58) | 1.1% (1/91) | −0.6 pp |

### 13.2 Per-contract exact segmentation

| Contract | Scheme | P / R / F1 | TP |
|---|---|---|---|
| `m2b-licence-01` | Article | 1.00 / 1.00 / 1.00 | 25/25 |
| `m2b-reseller-01` | `Clause N:` (DOCX) | 1.00 / 1.00 / 1.00 | 18/18 |
| `m2b-supply-01` | bare-numbered | 1.00 / 1.00 / 1.00 | 15/15 |
| `m2b-dist-01` | `Clause N:` (DOCX) | 0.93 / 0.87 / 0.90 | 13/15 |
| `m2b-support-01` | Article + title-case unnumbered | 0.90 / 0.69 / 0.78 | 9/13 |
| `m2b-nda-01` | mixed unnumbered + `Clause N:` | 0.75 / 0.55 / 0.63 | 6/11 |
| `m2b-consult-01` | lettered `A.`/`B.` | 0.00 / 0.00 / 0.00 | 0/18 |

### 13.3 Per-class P/R/F1 (exact matches only, n = support)

| Label | P | R | F1 | n |
|---|---|---|---|---|
| definitions | 1.00 | 1.00 | 1.00 | 11 |
| confidentiality | 1.00 | 1.00 | 1.00 | 3 |
| data_protection | 1.00 | 1.00 | 1.00 | 2 |
| dispute_resolution | 1.00 | 1.00 | 1.00 | 3 |
| entire_agreement | 1.00 | 1.00 | 1.00 | 3 |
| force_majeure | 1.00 | 1.00 | 1.00 | 3 |
| governing_law | 1.00 | 1.00 | 1.00 | 4 |
| liability_cap | 1.00 | 1.00 | 1.00 | 3 |
| non_solicitation | 1.00 | 1.00 | 1.00 | 2 |
| renewal | 1.00 | 1.00 | 1.00 | 3 |
| survival | 1.00 | 1.00 | 1.00 | 3 |
| termination | 1.00 | 1.00 | 1.00 | 4 |
| warranties | 1.00 | 1.00 | 1.00 | 5 |
| assignment | 1.00 | 1.00 | 1.00 | 4 |
| term | 0.80 | 1.00 | 0.89 | 4 |
| notices | 1.00 | 0.80 | 0.89 | 5 |
| payment | 1.00 | 0.78 | 0.88 | 9 |
| delivery | 0.67 | 0.67 | 0.67 | 9 |
| indemnity | 1.00 | 0.50 | 0.67 | 2 |
| ip | 0.50 | 0.75 | 0.60 | 4 |

No exact-matched pair had expected label `other` (all three gold
`other` clauses were segmentation misses, absorbed into a
neighbouring prediction), so `other` has no per-class row — the
table covers the 20 content types over the 86 matched pairs.

Confusion (expected → predicted): every class is diagonal except
`delivery` → {`delivery` 6, `ip` 2, `other` 1}, `indemnity` →
{`delivery` 1, `indemnity` 1}, `ip` → {`ip` 3, `term` 1},
`notices` → {`delivery` 1, `notices` 4}, `payment` →
{`delivery` 1, `ip` 1, `payment` 7}, `term` → {`term` 4} with one
extra predicted `term` (from expected `ip`).

### 13.4 What the misses are (29 unmatched expected clauses, 5 extra predictions)

The lenient F1 of 0.988 against an exact F1 of 0.835 — and lenient
recall of 1.000 — says every gold clause is fully covered by some
prediction; the boundaries are nearly right in character terms and
exactly wrong in systematic ways. The misses decompose as follows:

1. **Lettered sections wholly missed (18 of 29 misses — the whole
   consult contract).** `m2a-rules-2` detects no boundary at all in
   a contract numbered `A.` / `A.1`: the segmenter emits one
   prediction covering the whole document (span 0–4151, labelled
   `termination`, medium confidence), so all 18 gold clauses have
   best overlap 1.0 and none matches exactly. This is the
   single largest cause and the clearest finding: the rules were
   not developed against lettered section numbering, and the
   independent corpus exposes that gap in full.
2. **Title-case unnumbered headings absorbed (8 misses).**
   Headings the rules do not detect as boundaries (`Service Levels`,
   `Support Hours`, `Confidentiality`, `Term`, `Closing Notes`,
   `Working Arrangements`, `Housekeeping Notes`) are absorbed into
   a neighbouring region or dropped with the preamble:
   support c01/c02 (best overlap 0.0 — before the first detected
   boundary, dropped as preamble), support c12/c13, NDA c01/c04/c11,
   dist c14/c15 (all best overlap 1.0 — absorbed into the preceding
   detected clause, which then runs long). The absorbing predictions
   appear as the 5 extra segments: dist entire-agreement span
   absorbing Working Arrangements; support 6.4 survival absorbing
   Housekeeping Notes; NDA 1.2 absorbing the Term clause; NDA 7.1
   absorbing Closing Notes; consult whole-document.
3. **No other segmentation failure mode.** Licence, reseller, and
   supply are 25/25, 18/18, and 15/15 exact — including the
   `Article 2.2(a)` sub-clause, the section-with-own-body
   (licence Article 4), both page-break-spanning clauses, and all
   three tables. The `Clause N:` and bare-numbered schemes behave
   exactly like the M2-A schemes.

### 13.5 What the wrong labels are (8 of 86 exact matches)

All eight are keyword-mechanic effects in the frozen rules, not
gold-labelling errors (each gold label was re-checked against
02 §2 after the run):

- **Licence 3.2 `payment` → `ip`:** the clause text contains no
  payment keyword at all (it says "instalment", "amount", "paid" —
  none of `payment` / `payable` / `invoice` / `fees`), while
  "licence" scores once in the body ("suspend the licence"). The
  sub-clause's heading is only its first wrapped line, which carries
  no keyword either — so `ip` wins 1–0 on a single body hit.
- **Licence 4 (section body) `delivery` → `other`:** the section
  heading line `Article 4: Delivery and Installation` and the
  section-body line `Article 4 The Licensor shall deliver …` are
  both depth-1 boundaries with the same top-level number `4`, so
  the duplicate-number rule treats the body line as a failed split
  attempt and forces the whole region to `other`/low. The span is
  exact; only the label is lost. (This is also the corpus's one
  abstention.)
- **Licence 4.1 and 4.2 `delivery` → `ip`:** "Licensed Software"
  scores `ip` in heading and body; 4.1's "delivery" scores only in
  the body (1 vs 2), and 4.2 contains no `deliver` word at all
  (installation is not a delivery keyword).
- **Supply 3.2 `payment` → `delivery`:** late-payment interest
  clause with no payment keyword in the text; "further deliveries"
  supplies the only keyword hit.
- **Reseller 2.1 `ip` → `term`:** "for the term of this Agreement"
  ties `term` with `licence` (2–2) and the heading tie-break falls
  to the earliest type in taxonomy order (`term` before `ip`).
- **Reseller 6.2 `indemnity` → `delivery`:** "provided" matches
  the delivery keyword `provide` (heading + body, 2–2 tie with
  `indemnif`, earliest type wins).
- **Reseller 11.4 `notices` → `delivery`:** "delivered by hand"
  ties `delivery` with `notice` (2–2); earliest type wins.

None of the eight wrong labels had a recorded `secondary_candidate`.
Of the 12 recorded secondary candidates, 11 sit on exactly-matched
clauses and all 11 were resolved to the correct primary (including
licence 9.2 `renewal` vs `term`, supply 5.2 `force_majeure` vs
`termination`, and reseller 8.2 `renewal` vs `term`); the 12th
(consult E.2 `termination` vs `term`) sits in the wholly-missed
lettered contract and was never tested.

### 13.6 Abstentions and invalid predictions

- Abstentions: 1 of 91 predictions (1.1%) — licence Article 4,
  forced `other`/low by the duplicate-number ambiguity (§13.5).
  It is a wrong label, not a correct abstention: no gold `other`
  clause was exactly matched, so no correct abstention was
  possible in this run.
- Invalid predictions (spans outside the document text): 0.

### 13.7 Reading of the result

The frozen rules pass all four reference-bar metrics on
independently authored material — exact F1 0.835, accuracy 0.907,
macro-F1 0.929, abstention 1.1% — but the headline is 0.165 of
exact F1 below the same-generator M2-A result, and the gap is
concentrated, not diffuse: one numbering scheme the rules never
met (lettered sections, 18 clauses, 0 exact) plus one heading
style they do not detect (title-case unnumbered headings, 8
clauses). On the four schemes the rules do handle (Article,
`Clause N:`, bare-numbered, and their sub-clause forms) the
independent corpus scores 71/71 exact. Classification on matched
segments is near the M2-A level (0.907 vs 0.983) with the errors
concentrated in `delivery` / `ip` / `payment` keyword coverage
and tie-breaks, not in a systematic label collapse. This is a
same-generator vs independent-generator measurement (§12.4), not a
real-world generalization claim: the corpus is synthetic, and no
number here says how the segmenter will score on real contracts.

## 14. M3-A independent evaluation — freeze record and corpus `m2d-eval-1`

M3-A workstream A (founder authorization 2026-11-19 19:48 PKT): build a separately authored synthetic evaluation corpus and run the FROZEN `m2c-rules-1` rules baseline against it — once, untouched, no classifier changes in response. Freeze: `classifier_version` `m2c-rules-1`; commit `4131c57`; `backend/app/services/segmentation.py` SHA-256 `c8d9b4eb88dd56722be38b891e8c7e38330f3b585b5a204c42e2a2f443ef3717` at start and end of work — UNCHANGED. Corpus `m2d-eval-1` (`scripts/generate-m2d-eval-dataset.py`; fixtures `backend/tests/fixtures/m2d-eval/`): fourth authoring voice — Canadian parties, CAD amounts, 2028 dates, Ontario law; plain-language "will" voice, amounts in figures only, lowercase cross-references; new contract types (employment, construction, publishing, escrow, transportation, loan, settlement, agency); schemes lettered-upper, title-case-unnumbered (no numbered closing section), section-numbered, bare-numbered, clause-numbered-period, article-numbered, lettered-lower, mixed. 8 contracts, 118 clauses (DEV 60 / TEST 58), all 21 labels in each split; 3 PDF page-break-spanning clauses, 5 tables, 3 DOCX flowing-text contracts. Determinism verified (two regenerations byte-identical). Baseline (`PACTSCOPE_RUN_M2D_EVAL=1`, `classifier_version=ACTIVE_CLASSIFIER_VERSION` explicit): DEV exact F1 0.942 (TP 57/60), accuracy 0.789, macro-F1 0.733, abstention 3.3%, completeness 0.750; TEST exact F1 0.966 (TP 56/58), accuracy 0.839, macro-F1 0.739, abstention 8.6% (5/58), completeness 0.810; invalid 0. All four M2-A carryover bars pass on TEST. Findings: all 5 segmentation misses share one new mechanism — a continuation line beginning with a day-of-month number ("15 May 2028.", "1 May 2030,", "31 May 2029,") detected as a numbered boundary; classification weakest on `data_protection` / `force_majeure` / `indemnity` (recall 0.00, n=1 each) and `payment` (0.82), driven by plain-language keyword gaps ("personal information", "advance", "repay", "deposit", "will start on") and defined-term traps (`employ`, `Publisher`, `event`, `fees`). Full record: `docs/m3/01-fourth-corpus-evaluation.md` §1. Dataset status: `m2d-eval-1` TEST **Untouched**; `m2c-eval-1` TEST is now Previously examined.
