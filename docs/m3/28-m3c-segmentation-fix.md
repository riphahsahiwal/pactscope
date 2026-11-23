# M3-C · 28 — PDF segmentation fix: layout-aware paragraph breaks (`m2c-rules-3`)

- **Status:** implemented, DEV evaluation passing; TEST not evaluated
- **Classifier version:** `m2c-rules-3` (active; `m2c-rules-2`, `m2c-rules-1`, `m2a-rules-2` frozen — see §6)
- **Owner workstream:** C (segmentation correction)
- **Date:** 2026-11-21
- **References:** `docs/m3/25-pdf-structure-audit.md` (evidence base),
  `docs/m2/01-segmentation-design.md` §15–§16 (rules, registration, verification),
  `docs/m3/20-m3b-r2-classifier-changes.md` §3.4/§8 (v2 paragraph split, registration),
  `docs/m3/27-m3c-evaluation-corpus.md` (B's corpus, frozen 2026-11-21 02:19 PKT),
  `docs/m3/29-m3c-segmentation-quality.md` (D's diagnostic; the uncertainty interface lives here, §5)

## 0. Summary in plain English

Some contracts have sections with no numbers — just an ALL-CAPS heading
like `CONFIDENTIALITY`, followed by several paragraphs of obligations.
The old segmenter merged each whole section into one clause, because
on a PDF a paragraph break and a wrapped line look identical in the
extracted text: both are a single newline.

The fix uses the one signal that does distinguish them: the vertical
gap between lines on the page. A wrapped line sits one line-pitch
below the previous line; a new paragraph sits further down. The PDF
extractor now measures those gaps and inserts a blank line at real
paragraph breaks, so the segmenter's existing paragraph-splitting
machinery — which already worked this way for DOCX files — now works
for PDFs too. The segmenter's classification rules did not change at
all: v3 classifies exactly like v2. The new version number records
that the pipeline changed, not the rules.

Where the text still cannot tell two structures apart, the segmenter
says so explicitly instead of guessing: every clause can carry
uncertainty flags (U1–U10), which workstream D's diagnostic consumes.

Nothing was tuned on the failing TEST document (`m3b-r2-franchise-02`).
The fix addresses the general class, and is measured on B's DEV corpus
and the existing DEV corpora only.

## 1. The problem

The frozen failure is `m3b-r2-franchise-02` (TEST PDF, unnumbered
ALL-CAPS headings): gold 40 clauses, segmenter produced 16 (one per
section); 28 of 46 end-to-end false negatives, 0 of its 28 gold risk
annotations detected. The audit (`docs/m3/25`) explains why:

- **F12:** text-only heuristics are NOT sufficient for the general
  class. A single newline is ambiguous (F6): it is either a wrapped
  line or a paragraph break, and nothing in the characters
  distinguishes them.
- **F5:** `_expand_paragraph_regions` is a no-op on PDFs — the
  paragraph-split machinery that fixed the R2 DEV saas-01 gap only
  ever fired on DOCX blank lines.
- **F4:** the page-join artefact `"\n\n"` passes the clean-sentence
  guard, so a page break can masquerade as a paragraph break.
- **F11:** page-spanning clauses carry the join artefact inside
  their span.
- **F9:** the resolving signal does NOT exist in the current corpora
  (uniform Helvetica 12 pt, 14.0 pt pitch) — so the fix can only be
  measured on the NEW corpus, where B typesets real paragraph
  spacing and heading styling.
- **F8:** pypdf 7.1.0 CAN provide the signal via `visitor_text`
  (`tm[5]` y-position, `font_size`, `font_dict['/BaseFont']`) with
  the current stack and no new dependency.

## 2. Design chosen: the extractor surfaces paragraph structure

PDF extraction inserts a blank line (`"\n\n"`) at layout-detected
paragraph breaks (vertical gap ≫ modal line pitch), so the existing
`_expand_paragraph_regions` machinery operates on PDFs exactly as
on DOCX. This design was verified against DEV evidence before it was
chosen, not assumed:

- **Visitor probe:** on DEV PDFs the runs align 1:1 with plain-text
  lines, uniform 14.0 pt gaps, Helvetica 12.0 — no signal, as F9
  says, and therefore no behaviour change on those corpora.
- **Synthetic layout probe:** a reportlab PDF with 12 pt body, 14 pt
  pitch, +10 pt paragraph spacing (24 pt gaps), 14 pt
  Helvetica-Bold headings recovered geometry exactly (10/10
  positional match; modal pitch 14.0; paragraph gaps 24.0, ratio
  1.71).
- **Mixed-font probe:** pypdf splits one visual line into several
  plain-text lines when the font changes mid-line, with and without
  a visitor (identical output — the visitor does not change
  `extract_text()` output). Consequence: align fragments to plain
  lines positionally, group consecutive fragments by shared baseline
  y into visual lines.
- **Page-break probe (DEV only):** no synthetic (`clause_number`
  None) clause starts at a page boundary under v1 or v2 — all
  boundary-starting clauses are real numbered/ALL-CAPS boundaries.
  So the page-boundary guard (§4) changes nothing on DEV corpora
  while fixing F4 in principle.

Why this design: it reuses existing machinery, needs no schema
change, and offsets stay self-consistent by construction — the
segmenter works on the STORED page text, so whatever the extractor
stores is what offsets are measured against. On uniform-layout
corpora the stored text is byte-identical (SHA-256 verified over 99
fixture files before the change); on typeset corpora it gains blank
lines and later offsets shift, but `validate_spans` still passes
for every segmented clause.

## 3. Rejected alternative: segmenter-side layout input

The alternative was to pass layout geometry into the segmenter as a
new input channel (per-line y-positions alongside the stored text),
and let the segmenter decide paragraph breaks from geometry directly.

Rejected on DEV evidence and interface cost:

- It would need a new geometry channel through stored page rows,
  `clause_service`, and the DB — a schema-adjacent change — for a
  signal the extractor can already normalise into the one
  representation the segmenter understands (blank lines).
- The segmenter's paragraph machinery (`_expand_paragraph_regions`,
  the clean-sentence and different-provision guards) is already
  correct and DEV-evidenced for blank-line paragraphs; duplicating
  that logic in geometry space would create two paragraph models
  that can disagree.
- The extraction-side insertion is byte-identical on uniform-layout
  corpora, so the entire m2a–m2d / R1 / R2 no-regression surface is
  preserved by construction; a segmenter-side channel would have
  needed the same proof with a larger blast radius.
- The only cost of the chosen design is that stored text gains blank
  lines on typeset corpora (offsets after each break shift). That
  cost is bounded and verified: spans stay self-consistent per
  version, and the M1 gold / long-MSA tests (whitespace-normalised)
  still pass (§7).

## 4. Extraction implementation

`backend/app/services/extraction.py` — `_layout_paragraph_breaks`
and the `_extract_pdf` visitor path. Only ever inserts blank lines;
never edits, deletes, or reorders text.

- **Break rule:** a gap between successive visual lines is a
  paragraph break when gap ≥ 1.4 × modal line pitch AND gap −
  modal pitch ≥ 4.0 pt (`LAYOUT_PARAGRAPH_GAP_RATIO = 1.4`,
  `LAYOUT_PARAGRAPH_GAP_MIN_EXTRA_PT = 4.0`). The modal pitch is
  the smallest gap among those with the highest count (wraps are
  the tightest spacing).
- **Calibration (synthetic fixtures):** 4 pt of extra spacing (18 pt
  gap) does not fire — conservative; 6/8/10 pt fire; 1 pt jitter
  (15 pt) never fires; uniform corpora never fire.
- **Visual lines:** fragments are grouped by shared baseline y
  (tolerance `LAYOUT_LINE_Y_TOLERANCE_PT = 2.0`) before gaps are
  measured, because pypdf splits a visual line at mid-line font
  changes.
- **Fallbacks (plain text kept unchanged, recorded in page
  metadata):** `"unaligned"` — fragments do not zip 1:1 with the
  plain-text non-empty lines, or a blank line is already in the
  plain text, or a fragment's text/length mismatches; `"unordered"`
  — any gap ≤ 0 (multi-column layout); `"no_geometry"` — no
  fragments or no text; single visual line → `"ok"` with modal
  pitch None.
- **Visitor safety:** the visitor never raises (fully
  try/except-wrapped); a bad font matrix or non-numeric y degrades
  to `"unaligned"` and the plain text is kept. Font-dict and matrix
  values are untrusted data — validated as numbers/names before
  arithmetic, never executed or logged verbatim as format strings,
  never used for paths (audit §8).
- **Metadata:** each page row now carries `layout_status`,
  `layout_paragraph_breaks` (int), and `layout_modal_pitch_pt`
  (float | None). The `PAGE_FAILED` path is unchanged.
- **Font size/bold NOT used as split signals** (considered and
  rejected): headings are already detected by text regexes; size
  and bold identify headings, not paragraph breaks; a break after a
  heading is harmless because the heading is already a boundary.
  Gap-only splitting.
- **B023 fix:** the visitor is defined inside the page loop and
  closed over the loop-rebound `fragments` list (ruff B023). Fixed
  by binding the per-page list as a default argument
  (`_visitor(..., _fragments=fragments)`); behaviour-identical.

### 4.1 Page-boundary guard (v3-only, in the segmenter)

A blank line that is only the `join_pages` artefact — an empty line
whose end offset equals the next page's start — never splits a region
in `_expand_paragraph_regions`. Implemented in
`backend/app/services/segmentation.py`: when the version is v3,
`segment_document` computes `boundary_blanks` from
`joined.page_starts` and passes them through `_paragraph_blocks` /
`_expand_paragraph_regions` (under the existing v2 gate). A genuine
paragraph break coinciding with a page end is unknowable from the
text, so v3 under-segments conservatively there and flags U5. The
cost case is traced in §7.3.

## 5. Uncertainty interface (for workstream D)

When the extracted text cannot reliably distinguish paragraph
structure, the segmenter exposes explicit uncertainty instead of
guessing silently (audit §6, U1–U10). The interface is the one D
built against (`backend/app/services/segmentation_quality.py`,
`docs/m3/29` §5).

### 5.1 Exact fields and functions

- `SegmentedClause.uncertainty_flags: tuple[str, ...] = ()` — new
  field at the end of the frozen dataclass, default empty. Populated
  only under `m2c-rules-3`; frozen/v2 rows carry `()` so their
  outputs are unchanged. In-memory only: there is no such column on
  `clauses`, so the endpoint passes `None` (absent) and D's
  diagnostic recomputes from stored text.
- `_attach_uncertainty_flags(clauses, text, page_starts,
  ambiguous_lines, medians)` — pure; computes document medians once,
  returns new rows via `dataclasses.replace`. Called at the end of
  `segment_document` only under v3.
- `summarize_uncertainty(clauses) -> dict[str, list[int]]` — flag →
  sorted clause ordinals.
- `unrecognised_heading_lines(text, clauses) -> list[tuple[int,
  str]]` — U4 (document-level): line-start offset + line text.
- `SegmentedClause.ambiguous` / `.secondary_candidate` — unchanged,
  still in-memory only; D's `ClauseInput` carries them as the older
  interface, but `uncertainty_flags` is the interface C actually
  landed.

D's side: `ClauseInput.uncertainty_flags: tuple[str, ...] | None =
None` — `None` means "not supplied"; a tuple (possibly empty) means
"supplied by the segmenter". When supplied for a `m2c-rules-3`
segmentation, the flags are authoritative for the per-clause signals
(U1, U2, U3, U5, U6, U7, U8, U9, U10) and override the recomputation
clause by clause; U4 is document-level and is always recomputed.
Supplied flags for any other classifier version are ignored.
`FLAG_VERSION = "m2c-rules-3"`;
`SAME_LABEL_GUARD_VERSIONS = ("m2c-rules-2", "m2c-rules-3")`.

### 5.2 Flag definitions (reconciled to D's exactly)

- **U1:** clean-sentence single-newline joints inside the clause
  (adjacent lines including blank lines, which break joints; joints
  where the next line starts at a page start are skipped).
- **U2:** length or sentence count ≥ 3.0× document median (max of
  the two ratios), assessed only with ≥ 4 clauses
  (`_U2_LONG_RATIO = 3.0`, `_U2_MIN_CLAUSES = 4`; D mirrors these
  as `LONG_RATIO` / `MIN_CLAUSES_FOR_MEDIAN`).
- **U3:** clause heading matches `_UNNUMBERED_RE` (ALL-CAPS) AND
  the clause has U1 joints.
- **U4 (document-level only):** heading-shaped lines
  (`_is_heading_shaped` or `_is_title_like`) minus recognised
  boundary lines (a clause starts there, or the line is the
  containing clause's own boundary line), minus the first-content
  ALL-CAPS title line (a document title, not a section heading).
- **U5:** `clause.end_page > clause.start_page`.
- **U6:** `clause.ambiguous` (exactly the segmenter's rule:
  ambiguous line with more content after it in the same region).
- **U7:** an `ambiguous_lines` entry with `clause.start_char <
  ls < last_content_start` (last non-blank line start in the clause
  span). Consequence: in this implementation U7 ⟹ U6 always. A
  trailing bare number flags NEITHER U6 nor U7.
- **U8:** type `other` + confidence low + sentence count > 1.
- **U9:** a heading-like block after the first blank-line block of
  the clause's text (blocks starting at a page start are page
  continuations, excluded).
- **U10:** a later blank-line block that stayed whole under the
  same-label guard (clean joint between the previous block's last
  line and this block's first line, not a different provision via
  `_is_different_provision`).

### 5.3 Two deliberate deviations from D (and their resolution)

1. **U9 `Clause 1:` prefix:** this implementation's U9 uses the
   segmenter's own `_is_heading_like_block`, which strips a
   `"Clause 1:"` prefix before testing for a sentence — D's mirror
   did not, so D's U9 missed a block like `"Clause 1. General
   Provisions"`. D has since aligned its mirror; the deviation is
   recorded here so the two stay in sync if either side changes.
2. **U10 empty-block guard:** this implementation's U10 joint test
   guards empty blocks; D's mirror indexed `splitlines()[-1]` /
   `[0]` unguarded and raised `IndexError` on an empty interior
   block. D fixed the crash after this note (docs/m3/29 §5) — the
   diagnostic now skips empty blocks.

### 5.4 Cross-check

`test_segmentation_m3c.py::test_flags_agree_with_diagnostic` proves
the segmenter's per-clause flags agree clause-for-clause with D's
`diagnose()` recomputed from the same output, and the U4 lists
agree, on four fixtures (U1 doc, U2 4-clause doc, U10 DOCX-shape
doc, U4 "General Notes" doc). Since the flags agree with the
recomputation, D's override is a no-op in agreement — the desired
state.

## 6. Versioning

`m2c-rules-3` is `ACTIVE_CLASSIFIER_VERSION`. The segmenter's
classification/scoring rules are identical under v3 and v2 (verified
by a unit test comparing clause rows on blank-line-free text,
excluding `classifier_version` and flags). The version bump exists
because the PIPELINE (extraction + segmentation) behaviour changed
and clause rows must record which pipeline produced them.

Registration — all three places together (§15.1a):

1. `backend/app/services/segmentation.py`: `ACTIVE_CLASSIFIER_VERSION
   = "m2c-rules-3"`, `KNOWN_CLASSIFIER_VERSIONS =
   ("m2a-rules-2", "m2c-rules-1", "m2c-rules-2", "m2c-rules-3")`,
   frozen `CLASSIFIER_VERSION = "m2a-rules-2"` default untouched,
   `CLASSIFIER_VERSION_V2 = "m2c-rules-2"` added.
2. `backend/app/services/risk_rules.py`:
   `KNOWN_CLASSIFIER_VERSIONS` tuple only (nothing else in that
   file changed).
3. `docs/m2/01-segmentation-design.md`: §5 version-list update +
   new §16.

`m2c-rules-1` and `m2c-rules-2` stay FROZEN, runnable, and
selectable, and reproduce their recorded baselines exactly (§7).
All new analysis runs record the correct version (clause rows carry
`classifier_version`; the risk engine enforces the registered tuple
— P-02 fail-closed keeps working). Stale-finding invalidation on
re-segmentation is preserved including byte-identical text (§7).

### 6.1 `PIPELINE_VERSION` stays `"m1-extraction-1"` (coordinator decision item)

Bumping it would ripple into `ingestion.py` hardcoded fallbacks and
`test_extraction_units.py` (which asserts `"m1-extraction-1"`), both
outside workstream C's owned files. The classifier version on the
clause rows records the pipeline change instead. If the coordinator
wants the pipeline version bumped as well, that is a separate,
coordinator-owned change.

## 7. No-regression evidence

All numbers below were obtained 2026-11-21 with the real
`parse_document` + `segment_document` (probe scripts in
`~/workspace/m3c-scratch/`; the m2a–m2d probe reuses each harness's
own `evaluate_split`). DEV material only; TEST was not evaluated
(the m2a–m2d TEST rows below are frozen-harness REPRODUCTION of
recorded baselines, no tuning decisions taken from them).

### 7.1 m2a–m2d evaluations (exact F1 / completeness)

| Split | v1 | v2 | v3 |
|---|---|---|---|
| m2a dev | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| m2a test | 1.000 / 0.983 | 1.000 / 0.983 | 1.000 / 0.983 |
| m2b eval | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| m2c dev | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| m2c test | 1.000 / 0.931 | 1.000 / 0.931 | 1.000 / 0.931 |
| m2d dev | 0.942 / 0.750 | 1.000 / 0.817 | 1.000 / 0.817 |
| m2d test | 0.966 / 0.810 | 1.000 / 0.845 | 1.000 / 0.845 |

v3 == v2 on all seven splits; v2 and v1 reproduce their recorded
baselines exactly. Probe prints `v3-no-regression: PASS;
v2-reproduction: PASS`.

### 7.2 R1 / R2 DEV full-document baselines

- **R1 DEV:** v3 132/132 exact spans, 132/132 classification,
  completeness 1.000 — identical to v2 and recorded. (v1: 130/132,
  104 correct, 0.788.)
- **R2 DEV:** v3 197/204 exact spans, 185/197 classification,
  completeness 0.907 — identical to v2 and recorded. Per-contract:
  nda 29/29, service 34/34, supply 35/37, saas 32/35, franchise
  34/36, distribution 33/33. (v1: 165/204, 137/165, 0.672.)
- **R2 harness DEV** (`test_m3b_r2_gold_dev` +
  `test_m3b_r2_e2e_dev`, `PACTSCOPE_M3B_R2_CLASSIFIER_VERSION=
  m2c-rules-3 PACTSCOPE_M3B_R2_RULE_VERSION=m3b-rules-3`): both
  PASS under v3 (gold OVERALL 0.955/0.980/0.967, support 150; e2e
  OVERALL 0.891/0.873/0.882, support 150).
- **R1 harness DEV:** `test_m3b_r1_e2e_dev` PASSES when run alone
  under v3 (OVERALL 1.000/1.000/1.000, support 78). The gold+e2e
  pair in one invocation was re-run with a quiet DB and passed 2/2
  (see §10 for the contention story).

### 7.3 m3c DEV (B's corpus, frozen 2026-11-21 02:19 PKT)

- `test_m3c_dataset_integrity` PASSES (corpus matches freeze
  hashes); `test_m3c_gold_dev` PASSES (OVERALL 1.000/1.000/1.000,
  support 194); `test_m3c_segmentation_dev` PASSES
  (exact-boundary P=0.980 R=0.936 F1=0.958, TP 250/267, 255
  predicted, 0 invalid; matched-only classification accuracy
  0.944, macro-F1 0.916; abstentions 6 (2.4%); completeness 0.884
  (236/267); targeted unnumbered-PDF family P=0.935 R=0.809
  F1=0.867, TP 72/89). DEV is reported-not-gated; the 0.90
  targeted-family gate applies only to TEST.
- **v2-vs-v3 on the same DEV split:** v3 improves by exactly +1
  exact span (franchise-01 TP 35→36, F1 0.843→0.857); all other
  contracts identical. (v2: F1 0.956, TP 249/267, 254 predicted,
  completeness 0.880, targeted 0.861 (71/89).)
- **m3c e2e DEV** (`test_m3c_e2e_dev`): PASSES under v3 (OVERALL
  0.895/0.789/0.838, support 194).

**Per-case triage — the +1 span (franchise-01).** The page-break
artefact splits a paragraph into a sentence-FRAGMENT block
(`"Either party shall be entitled to end this Agreement if the
other party is in"` — no terminal punctuation, ≤80 chars, single
line) that `_is_heading_like_block` mistakes for a heading. The
fragment becomes the pending heading for the continuation block
(`"breach of a material obligation..."`), which then fails the
clean-break test (lowercase start) and merges backward into the
previous clause — swallowing the whole paragraph. Under v2 the
region (2037, 2522) yielded groups `[(2037, 2318), (2319, 2521)]`
(one merged span); under v3 (skip `{2228}`, the artefact blank
line ending at page-2 start 2229) it yielded `[(2037, 2149),
(2150, 2318), (2319, 2521)]` — the complete multi-line paragraph
is not heading-like, the clean break passes, correct split.
Verified: `_classify_v2` on the truncated vs full block both give
`('termination', 2, None, False)` vs first label `('termination',
1, 'notices', False)` — the different-provision guard is NOT the
explanation; the fragment-as-heading misclassification is.
`has_numbered` is False for this doc.

**Per-case triage — the cost case (same contract).** Spans (7336,
7563) + (7565, 7698) are two GOLD clauses under v2; under v3 they
merge into one not-gold span (7336, 7698) — the genuine paragraph
break coincides EXACTLY with a page end (page 5 starts at 7565,
the `"If a part of this Agreement is held to be invalid..."`
paragraph starts there), so the guard cannot distinguish it from
an artefact. Net on franchise-01: +3 gold (2037–2148, 2150–2317,
4203–4360) − 2 gold (7336–7563, 7565–7698) = +1 TP. This is the
documented guard trade-off, with U5 flagging the merged clause.

### 7.4 DOCX behaviour unchanged

11 DOCX files (m2a/m2b/m2c/m2d DOCX contracts +
`m1/gold-msa.docx`): clause rows identical under v3 vs v2
excluding `classifier_version` and `uncertainty_flags`. ALL
IDENTICAL.

### 7.5 M1 gold / long-MSA

`test_m2a_long_fixtures.py` + `test_fixture_accuracy.py`: 16 pass.
The gold tests compare whitespace-normalised text, so inserted
blank lines are invisible to them; stored text for
gold-nda/gold-supply/long-MSA gains blank lines (13/14/224/458/922)
and offsets after each break shift, but spans stay self-consistent
per version. Gap probe: the gaps are bimodal {14.0, 28.0}; the
28 pt gaps sit before section headings and after fixture banner
lines — genuine section breaks, segmentation-neutral (regions
already split at those headings).

### 7.6 STALE + provenance

- Byte-identical re-segmentation STALE test
  (`tests/integration/test_resegmentation_invalidation.py::
  test_byte_identical_resegmentation_stales_findings`): PASSES
  under v3 (findings go stale, no silent reattachment).
- Version provenance (`test_classifier_version_provenance_r2.py`):
  2/2 PASS under v3 (old findings keep their version, new clause
  rows carry the re-segmented version).

### 7.7 D's diagnostic under v3

- `test_segmentation_quality.py`: 34/34 pass.
- `test_segmentation_quality_api.py`: 6/6 pass (with a quiet DB).
- D's `SAME_LABEL_GUARD_VERSIONS` already covers v2 and v3, and
  `FLAG_VERSION = "m2c-rules-3"` — no D fallout from the bump.

### 7.8 New unit tests (red-green verified)

- `backend/tests/unit/test_segmentation_m3c.py` — 18 tests, fresh
  synthetic wording only (parties Harbourlight Trading Ltd /
  Kestrel Foods Ltd; no corpus text copied): version registration;
  v3 rules == v2 rules on blank-line-free text; layout PDF
  unnumbered sections split per paragraph; wrapped lines do not
  split; uniform-PDF transfer pair stays merged (1 clause + U1);
  page-spanning clause keeps `"\n\n"` inside its span with real
  start/end pages + U5; page-boundary blank line never splits
  under v3 (v2 → 2 clauses, v3 → 1 + U5); DOCX behaviour identical
  under v3 vs v2; flags U1, U2, U3, U5, U6, U7, U8, U9, U10;
  `summarize_uncertainty` + `unrecognised_heading_lines` (U4);
  flags agree with D's diagnostic. **Red phase: whole file failed
  collection** (`ImportError: cannot import name
  'summarize_uncertainty'`) — expected, functions did not exist yet.
- `backend/tests/unit/test_extraction_layout_m3c.py` — 7 tests:
  uniform-PDF byte-identity vs plain pypdf extraction (3 DEV PDFs,
  all pages); layout PDF inserts exactly 6 blank lines at
  paragraph/heading breaks only; threshold calibration (4 pt→no,
  1 pt jitter→no, 6/8/10 pt→yes); mixed-font line stays aligned
  (1 break); two-column layout falls back to plain text unchanged
  (`"unordered"`); single-line and empty pages; DOCX unchanged.
  **Red phase: 6 failed / 1 passed** (DOCX pin passes before and
  after, as expected).
- **25/25 pass**, exit code 0; `ruff check` clean on both services,
  `risk_rules.py`, and both test files.

## 8. Cases where extracted text cannot reliably distinguish paragraph structure

1. **Uniform-layout transfer pairs** (audit F6): two clean-sentence
   paragraphs separated by a single newline, indistinguishable from
   a wrapped line. Done instead: the v2 different-provision guard
   (§15.2) splits them only when the continuation classifies to a
   genuinely different provision; otherwise they stay one clause,
   flagged U1 when the joint is a clean sentence. Never split on
   single newlines.
2. **A genuine paragraph break coinciding with a page end** (§7.3
   cost case): the guard cannot distinguish it from the join
   artefact. Done instead: under-segment conservatively (merge) and
   flag U5 on the merged clause. The alternative — splitting at
   every page boundary — would re-introduce the F4 artefact splits.
3. **Extra spacing below the calibration threshold** (< 6 pt above
   the modal pitch, e.g. 4 pt): the break rule does not fire.
   Done instead: conservative under-segmentation; the paragraphs
   stay one clause and the clean-sentence joints inside it flag U1.
   The threshold was set from synthetic calibration, not from any
   corpus, so a typeset corpus with 4–5 pt paragraph spacing would
   under-segment — a known, bounded miss, visible via U1.
4. **First-line indent:** no DEV evidence; B's corpus does not use
   it. Not implemented; recorded as a known unhandled signal. If a
   future corpus uses indent as its only paragraph signal, the
   extractor will need an indent channel (and the segmenter will
   need it as a second break source alongside blank lines).
5. **Multi-column / rotated layouts:** any non-positive gap falls
   back to plain text unchanged (`layout_status="unordered"`).
   Done instead: no guessing; the diagnostic's U1/U2 signals still
   apply to whatever the segmenter produces, and the page metadata
   records that no layout signal was used.

## 9. Version-pin fallout and fixes (2026-11-21 follow-up)

The bump is registered in the three §15.1a places, but other files
assert the literal string `"m2c-rules-2"`. The coordinator assigned
two of them to workstream C after D's clean full-suite run
(`tests/unit` + `tests/api`) surfaced exactly 2 failures belonging
to the bump. Both are fixed here; the rest remain coordinator-owned.

### 9.1 Fixed: `test_version_constants`

`backend/tests/unit/test_segmentation_m2c_r2.py::test_version_constants`
asserted `ACTIVE_CLASSIFIER_VERSION == "m2c-rules-2"` and the
3-version `KNOWN_CLASSIFIER_VERSIONS` tuple. Fixed (2026-11-21) to
pin the new registration surface without weakening it:

- `ACTIVE_CLASSIFIER_VERSION == "m2c-rules-3"`
- `CLASSIFIER_VERSION == "m2a-rules-2"` (frozen, never edited)
- `CLASSIFIER_VERSION_V1 == "m2c-rules-1"` (preserved, runnable)
- `CLASSIFIER_VERSION_V2 == "m2c-rules-2"` (frozen since M3-C;
  `CLASSIFIER_VERSION_V2` added to the file's import)
- `KNOWN_CLASSIFIER_VERSIONS == ("m2a-rules-2", "m2c-rules-1",
  "m2c-rules-2", "m2c-rules-3")`

Also fixed the stale docstring in
`test_default_is_still_frozen_old_version` ("the production service
passes `m2c-rules-2` explicitly (docs/m2/01 §15)") — the service
passes the active version explicitly (docs/m2/01 §16).

### 9.2 Fixed: `test_segment_then_list_filter_paginate_and_read`

`backend/tests/api/test_clause_endpoints.py::test_segment_then_list_filter_paginate_and_read`
asserted `body["classifier_version"] == "m2c-rules-2"`. Fixed
(2026-11-21) to assert against `ACTIVE_CLASSIFIER_VERSION`
(imported from `app.services.segmentation`). This is not a
weakening: the test is about the response echoing the version
actually used — asserting it equals ACTIVE still fails if the
service returned a stale or wrong version. The literal pin lives
in `test_version_constants` (§9.1).

### 9.3 Proof: full `tests/unit` + `tests/api` suite green

`backend/.venv/bin/python -m pytest tests/unit tests/api -q
-p no:cacheprovider` (serial, quiet DB, 2026-11-21):
**482 tests, 0 failures, 0 errors, 0 skipped** (JUnit XML
`~/workspace/m3c-scratch/unit-api-m3c.xml`). This includes the two
fixed tests, the 25 new M3-C tests, and D's 34 + 6 diagnostic tests.

### 9.4 Remaining pins (coordinator-owned, NOT fixed here)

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
  version explicitly — 2/2 pass under v3, §7.6);
  `docs/m3/27` (corpus doc; historical `m2c-rules-2` references
  describe the generator's observation, still true).

## 10. Environment notes (2026-11-21)

- **VM replacement wiped apt PostgreSQL again** (same as the
  2026-11-18 lesson): `/usr/lib/postgresql/` and the `postgres`
  OS user gone, data dir intact. The replay process's `apt-get
  update` (PID 812) was stuck for 7+ minutes holding the apt lock,
  so the documented apt recovery could not run. The cluster was
  started with the durable pgserver fallback binaries
  (`~/.local/lib/python3.12/site-packages/pgserver/pginstall/bin/`)
  via `setpriv --reuid=103 --regid=105 --clear-groups pg_ctl -D
  .pgdata -l .pgdata/logfile start` (the data dir is owned by uid
  103; postgres refuses to run as root). Both DBs verified at
  migration `009_m3b_risk_findings`. The apt install should still
  be completed when the lock clears, so `scripts/db-start.sh`
  works again — the pgserver start is a fallback, not a replacement.
- **Shared-DB fixture contention:** the single shared test DB uses
  fixed synthetic fixture identities (conftest `seeded_db`
  TRUNCATEs then INSERTs the same UUIDs). When two DB suites run
  concurrently — this session: C's R1 pair vs D's `tests/unit
  tests/api`; C's D-API run vs D's clean run; C's m3c e2e DEV vs
  D's clean re-run — the interleaved TRUNCATE/INSERT produces
  `UniqueViolation` on `users_pkey` or `ForeignKeyViolation` on
  `document_versions`. The fixture logic is correct in isolation
  (manual reproduction succeeds; every affected suite passes with
  a quiet DB). Mitigation used here: check `pg_stat_activity`
  and `ps aux | grep pytest` before every DB run, and run DB
  suites serially, alone. A durable fix (per-suite DBs or
  `ON CONFLICT` seeding) is a coordinator decision, not taken here.

## 11. Open items

- **Full backend suite run** — still owed; schedule with the
  coordinator (single shared test DB; suites must run serially —
  concurrent DB suites collide, §10).
- **`PIPELINE_VERSION`** — stays `"m1-extraction-1"`; bump is a
  coordinator decision (§6.1).
- **Remaining version pins** — integration + Playwright (§9.4).
- **First-line indent** — unhandled signal, no DEV evidence (§8.4).
- **Corpus freeze re-verification** — B froze the m3c corpus
  2026-11-21 02:19 PKT against C's in-progress `extraction.py` /
  `segmentation.py`; the DEV harness re-runs in §7 are that
  re-verification (TEST was not touched). If C's files change
  again after this doc, the corpus must be re-verified by
  regeneration and a DEV harness re-run before any TEST evaluation.
- **No migration** — none was needed; none created.
