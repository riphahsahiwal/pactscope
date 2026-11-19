# M3-A · 01 — Fourth Evaluation Corpus and Frozen Baseline

**Dataset version:** `m2d-eval-1`
**Taxonomy version:** `0.2` (docs/m2/02-taxonomy-annotation.md §5) ·
**Schema version:** `0.2` (02 §5.2)
**Status:** §1 complete (workstream A — evaluation controls, freeze
snapshot, corpus provenance, baseline results, thresholds,
dataset-status table). This document is workstream A's only
deliverable doc; it does not cover any other M3-A workstream.
**Owner workstream:** A (evaluation controls)
**Founder authorization:** 2026-11-19 19:48 PKT (M3-A authorized:
"Evidence Integrity and Risk Intelligence Foundations" — workstream
A is item (1), the fourth independent corpus; stop after M3-A).

> Standing warning (03 §1 / 02 §5): the annotations are provisional.
> D-10 (qualified legal reviewer) is still OPEN; no annotation here
> is legally validated. All content is synthetic and invented; no
> real contracts, names, or terms appear. No number here is a
> real-world generalization claim.

## 1. Freeze snapshot, corpus provenance, baseline results, thresholds

### 1.1 The freeze — `m2c-rules-1` verified before and after the baseline

`m2c-rules-1` was frozen before the corpus was built and never edited
during this workstream. Workstream A owns no rule code and touched no
`app/` file.

| Item | Value |
|---|---|
| `classifier_version` | `m2c-rules-1` (`ACTIVE_CLASSIFIER_VERSION`) |
| Commit (HEAD at start of work) | `4131c57` |
| `backend/app/services/segmentation.py` SHA-256 (start of work) | `c8d9b4eb88dd56722be38b891e8c7e38330f3b585b5a204c42e2a2f443ef3717` |
| `backend/app/services/segmentation.py` SHA-256 (end of work) | `c8d9b4eb88dd56722be38b891e8c7e38330f3b585b5a204c42e2a2f443ef3717` — UNCHANGED |
| Branch | `main` — no commit or push by this workstream (the coordinator integrates and commits) |

The start-of-work hash is the same value the M2-C report records as
the new-rules implementation hash (M2-C report §2.2), confirming the
frozen file is exactly the `m2c-rules-1` implementation M2-C gated.

Known results snapshot (the frozen classifier's known results before
this corpus — docs/m2/03 §§11/13, docs/m2/08 §§1.3/2.3, M2-C report
§3; each figure re-checked against its source while writing this
section — no transcription error found):

| Material | Exact F1 | Accuracy | Macro-F1 | Abstention |
|---|---|---|---|---|
| `m2a-rules-2` on `m2a-eval-1` TEST (58 clauses) | 1.000 (58/58) | 0.983 (57/58) | 0.946 | 1.7% (1/58 — corrected denominator, 03 §12.6) |
| `m2a-rules-2` on `m2b-eval-1` (115 clauses) | 0.835 (P 0.945 / R 0.748, TP 86/115) | 0.907 (78/86) | 0.929 | 1.1% (1/91) |
| `m2c-rules-1` on `m2a-eval-1` TEST (58 clauses) | 1.000 (58/58) | 0.983 (57/58) | 0.946 | 1.7% (1/58) |
| `m2c-rules-1` on `m2b-eval-1` (115 clauses) | 1.000 (115/115) | 1.000 (115/115) | 1.000 | 2.6% (3/115) |
| `m2c-rules-1` on `m2c-eval-1` TEST (58 clauses) | 1.000 (58/58) | 0.931 (54/58) | 0.936 | 1.7% (1/58); completeness 0.931 (54/58) |

### 1.2 Corpus `m2d-eval-1` — provenance (fourth authoring voice)

Generator: `scripts/generate-m2d-eval-dataset.py` (new file, written
from scratch for this workstream); fixtures:
`backend/tests/fixtures/m2d-eval/` (one file per contract plus
`manifest.json`).

Concrete differences from `m2a-eval-1`, `m2b-eval-1` and `m2c-eval-1`
(not a re-skin):

- **Parties, terms, amounts, dates, governing law:** all invented
  afresh — Canadian companies and people (no earlier-corpus party
  name reused), amounts in CAD, dates in 2028, governing law
  Ontario (M2-A used England and Wales; M2-B used Pakistan, PKR,
  2027 dates; M2-C used Australia, AUD, 2028 dates, New South
  Wales).
- **Clause templates and drafter phrasing:** every clause body was
  written fresh for this corpus; no earlier generator text was
  copied. The drafter's voice differs too: plain language
  throughout, the operative verb is "will" (M2-C used "must"),
  amounts are stated in figures only (M2-C used words and figures),
  and cross-references read "section 4.2" / "clause 2.1" /
  "article 3.1" in lowercase, rather than "clause 4.2" (M2-C),
  "Article 4.2" (M2-B) or "clause N" (M2-A).
- **Contract types:** employment, construction, publishing, escrow,
  transportation, loan, settlement, agency — all eight are new to
  the evaluation corpora (M2-A used NDA / service / supply; M2-B
  used licence / consultancy / distribution / supply / support /
  reseller / NDA; M2-C used franchise / joint venture / SaaS
  subscription / lease / manufacturing / research collaboration /
  sponsorship / warehousing).
- **Numbering/structure — one scheme per contract, recorded as
  `numbering_scheme` in the manifest:** lettered-upper (`A.` /
  `A.1` / `A.1(a)`), title-case-unnumbered (title-case section
  headings with no number at all, and NO numbered closing section —
  a stricter shape than the M2-C SaaS contract, which had a numbered
  anchor to fall back on), section-numbered (`Section 1.
  Definitions` with `1.1` / `2.1(a)`), bare-numbered (`1
  Definitions`, no trailing period), clause-numbered-period
  (`Clause 1. Definitions` with `1.1`), article-numbered (`Article
  1` with `Article 1.1` / `Article 3.1(a)`), lettered-lower (`a.` /
  `a.1`), and mixed (`Clause N:` headings plus title-case
  unnumbered sections in the same document). Section orderings
  differ per contract (e.g. governing law last in employment,
  mid-document survival in escrow); sub-clause depths differ
  (`B.1(a)`, `2.1(a)`, `3.1(a)`).
- **Authoring method:** as in M2-B/M2-C, each expected clause is
  authored EXPLICITLY as its own record (number, heading line,
  label, body, optional table), with the section heading line
  carried on the first clause of the section. Same exact-search
  expectation method (03 §2): the builder never imports
  segmentation code.
- **Known-weak structures included deliberately, because the corpus
  must measure them:** lettered sections (upper- AND lowercase),
  title-case unnumbered headings, section headings that carry their
  own operative text (a section-body clause followed by
  sub-clauses: employment section B, publishing section 2, loan
  Article 2), nested clauses with parent-child relationships
  (`B.1(a)`, `2.1(a)`, `3.1(a)`), preambles, definitions, signature
  blocks, tables inside clauses, clauses spanning a PDF page break,
  and flowing DOCX contracts. Every such clause is authored
  independently here — no earlier corpus's failing clause is copied
  verbatim.

Corpus inventory (verified at generation time):

| Contract | Split | Kind | Scheme | Clauses |
|---|---|---|---|---|
| `m2d-employment-01` (employment) | dev | PDF | lettered-upper | 16 |
| `m2d-construction-01` (construction) | dev | DOCX | title-case-unnumbered | 15 |
| `m2d-publishing-01` (publishing) | dev | PDF | section-numbered | 15 |
| `m2d-escrow-01` (escrow) | dev | DOCX | bare-numbered | 14 |
| `m2d-transportation-01` (transportation) | test | PDF | clause-numbered-period | 15 |
| `m2d-loan-01` (loan) | test | PDF | article-numbered | 15 |
| `m2d-settlement-01` (settlement) | test | PDF | lettered-lower | 14 |
| `m2d-agency-01` (agency) | test | DOCX | mixed | 14 |
| **Total** | **4 dev + 4 test** | **5 PDF + 3 DOCX** | **8 schemes** | **118 (60 dev + 58 test)** |

- Labels covered: all 21 taxonomy labels in EACH split (verified by
  the dataset-integrity test, which asserts the full label set per
  split). DEV label counts: definitions 6, delivery 8, payment 7,
  ip 4, term 4, termination 4, governing_law 4, confidentiality 3,
  entire_agreement 2, warranties 2, liability_cap 2, indemnity 2,
  assignment 1, dispute_resolution 2, renewal 2, non_solicitation 2,
  force_majeure 1, data_protection 1, notices 1, other 1,
  survival 1. TEST label counts: payment 11, definitions 5,
  governing_law 4, notices 4, termination 4, delivery 3,
  confidentiality 3, dispute_resolution 3, term 3, assignment 2,
  entire_agreement 2, liability_cap 2, survival 2, warranties 2,
  indemnity 1, force_majeure 1, ip 1, data_protection 1,
  non_solicitation 1, other 2, renewal 1.
- Features: clauses spanning a PDF page break (employment C.1,
  publishing 4.1, transportation 2.1); tables inside clauses (PDF
  text-tables in employment C.1, publishing 4.1, loan 3.1; real DOCX
  tables in construction Payment Schedule and agency 2.1); 3 DOCX
  flowing text contracts (construction, escrow, agency); unnumbered
  sections (all 15 construction sections; agency Intellectual
  Property / Confidentiality / Assignment / Governing Law / General
  Notes / Notices / Entire Agreement); sub-clauses (`B.1(a)`,
  `2.1(a)`, `3.1(a)`); 3 deliberately ambiguous `other` regions
  (construction Working Notes, settlement c.1 Release, agency
  General Notes); signature blocks as trailing non-clause text (all
  8 contracts); sections with body text of their own plus
  sub-clauses (employment section B, publishing section 2, loan
  Article 2); one heading/body mismatch recorded as a judgement
  (settlement g.1: heading "Closing Notes", body lists duties that
  continue — labelled `survival` on the body, 02 §3.4) and one
  recorded secondary candidate (publishing 5.1: primary
  `warranties`, rival `indemnity`, 02 §4.1).

Determinism evidence: the generator was run twice in a row after
the final script edit; SHA-256s of all 9 fixture files (8 contracts
+ `manifest.json`) were byte-identical across the two runs
(`DETERMINISM-OK`).

Generator defects found and fixed BEFORE the baseline run (dataset
hygiene, same class as the M2-A §9, M2-B §12.5 and M2-C §1.6 fixes
— see §1.6): none. A pre-baseline scan of all extracted lines for
the weak-boundary trap found 0 defects (see §1.6). No corpus, label,
threshold, or classifier change was made in response to any
evaluation number.

### 1.3 Baseline results — frozen `m2c-rules-1` on `m2d-eval-1`

Run once, 2026-11-19, by workstream A after the corpus was final:
`PACTSCOPE_RUN_M2D_EVAL=1 backend/.venv/bin/python -m pytest
backend/tests/evaluation/test_m2d_independent_eval.py -q -s`
(cwd `backend/`; 2 passed — integrity + baseline). The deterministic
numbers were reproduced identically across the runs (the segmenter
and the fixtures are both frozen). No rule, label, threshold, or
dataset change was made in response to these numbers. Full printed
report is saved outside the repo at
`~/workspace/m2d-eval-run-output.txt`.

#### 1.3.1 Headline numbers

| Metric | DEV (60 clauses) | TEST (58 clauses) | Bar | DEV | TEST |
|---|---|---|---|---|---|
| Segmentation exact F1 | **0.942** (P 0.934 / R 0.950, TP 57/60) | **0.966** (P 0.966 / R 0.966, TP 56/58) | ≥ 0.70 | Pass | Pass |
| Segmentation lenient F1 (diagnostic) | 0.998 (P 0.998 / R 0.997) | 0.999 (P 0.997 / R 1.000) | — | — | — |
| Classification accuracy (exact matches) | **0.789** (45/57) | **0.839** (47/56) | ≥ 0.75 | Pass | Pass |
| Classification macro-F1 | **0.733** | **0.739** | ≥ 0.60 | Pass | Pass |
| Abstention rate | **3.3%** (2/61 predictions) | **8.6%** (5/58 predictions) | ≤ 0.25 | Pass | Pass |
| Completeness (segmented AND classified / all expected) | **0.750** (45/60) | **0.810** (47/58) | reported, no bar (§1.4) | — | — |
| Predicted segments / invalid | 61 / 0 | 58 / 0 | — | — | — |

All four carryover bars pass on BOTH splits — the first corpus on
which the frozen rules pass every bar on DEV as well as TEST. The
passes are not marginal on segmentation (F1 0.942 / 0.966 against
0.70) but classification is closer to its bars (accuracy 0.789 /
0.839 against 0.75; macro-F1 0.733 / 0.739 against 0.60).
Completeness, the stricter end-to-end figure, is 0.750 on DEV and
0.810 on TEST: about one clause in five is still not segmented AND
classified correctly. Combined across both splits (context only,
never the headline): 118 clauses, 119 predictions, TP 113, exact P
0.950 / R 0.958 / F1 0.954; accuracy 92/113 = 0.814; completeness
92/118 = 0.780; abstentions 7/119 = 5.9%.

Comparison with the earlier baselines (same frozen rules where
noted):

| Metric | M2-A TEST (`m2a-rules-2`, §11) | M2-B `m2b-eval-1` (`m2a-rules-2`, §13) | M2-C TEST (`m2c-rules-1`) | M2-D DEV (`m2c-rules-1`) | M2-D TEST (`m2c-rules-1`) |
|---|---|---|---|---|---|
| Segmentation exact F1 | 1.000 (58/58) | 0.835 (86/115) | 1.000 (58/58) | 0.942 (57/60) | 0.966 (56/58) |
| Classification accuracy | 0.983 (57/58) | 0.907 (78/86) | 0.931 (54/58) | 0.789 (45/57) | 0.839 (47/56) |
| Classification macro-F1 | 0.946 | 0.929 | 0.936 | 0.733 | 0.739 |
| Abstention rate | 1.7% (1/58) | 1.1% (1/91) | 1.7% (1/58) | 3.3% (2/61) | 8.6% (5/58) |
| Completeness | 0.983 (57/58) | 0.678 (78/115) | 0.931 (54/58) | 0.750 (45/60) | 0.810 (47/58) |

The TEST exact F1 of 0.966 is the first non-perfect TEST
segmentation score for `m2c-rules-1` — and it is concentrated in a
single new mechanism (§1.3.4), not diffuse. Classification is the
weaker side on this corpus (accuracy 0.839 vs 0.931 on the M2-C
TEST; macro-F1 0.739 vs 0.936), driven by keyword gaps the
plain-language voice exposes and by defined-term traps (§1.3.5).

#### 1.3.2 Per-contract exact segmentation

| Contract | Split | Scheme | P / R / F1 | TP |
|---|---|---|---|---|
| `m2d-employment-01` | dev | lettered-upper | 0.76 / 0.81 / 0.79 | 13/16 |
| `m2d-construction-01` | dev | title-case-unnumbered | 1.00 / 1.00 / 1.00 | 15/15 |
| `m2d-publishing-01` | dev | section-numbered | 1.00 / 1.00 / 1.00 | 15/15 |
| `m2d-escrow-01` | dev | bare-numbered | 1.00 / 1.00 / 1.00 | 14/14 |
| `m2d-transportation-01` | test | clause-numbered-period | 0.87 / 0.87 / 0.87 | 13/15 |
| `m2d-loan-01` | test | article-numbered | 1.00 / 1.00 / 1.00 | 15/15 |
| `m2d-settlement-01` | test | lettered-lower | 1.00 / 1.00 / 1.00 | 14/14 |
| `m2d-agency-01` | test | mixed | 1.00 / 1.00 / 1.00 | 14/14 |

#### 1.3.3 Per-numbering-style exact segmentation

| Style | Split | P / R / F1 | TP |
|---|---|---|---|
| lettered-upper | dev | 0.76 / 0.81 / 0.79 | 13/16 |
| title-case-unnumbered | dev | 1.00 / 1.00 / 1.00 | 15/15 |
| bare-numbered | dev | 1.00 / 1.00 / 1.00 | 14/14 |
| section-numbered | dev | 1.00 / 1.00 / 1.00 | 15/15 |
| clause-numbered-period | test | 0.87 / 0.87 / 0.87 | 13/15 |
| article-numbered | test | 1.00 / 1.00 / 1.00 | 15/15 |
| lettered-lower | test | 1.00 / 1.00 / 1.00 | 14/14 |
| mixed | test | 1.00 / 1.00 / 1.00 | 14/14 |

Six of the eight schemes score a perfect 1.00 — including the
fully-unnumbered construction contract (15/15 with no numbered
closing section to anchor on) and both lettered variants in their
other contracts. The two misses are not scheme failures: both are
the date-line mechanism in §1.3.4, which happens to strike one
lettered-upper and one clause-numbered-period contract.

#### 1.3.4 What the misses are

DEV: 3 unmatched expected clauses, 4 extra predictions. TEST: 2
unmatched expected clauses, 2 extra predictions. Lenient recall is
0.997 on DEV and 1.000 on TEST — every gold clause is fully covered
by some prediction; the boundaries are nearly right in character
terms and exactly wrong in one systematic way.

**All five misses share one mechanism: a continuation line
beginning with a day-of-month number followed by a month name is
detected as a numbered clause boundary.** The segmenter splits
exactly where the date line starts (prediction boundaries coincide
with the date lines' first characters, verified against the
extracted text):

1. **Employment C.1 (DEV, payment, best overlap 0.659).** The
   clause spans a PDF page break (flagged `span_page_break`); the
   break falls mid-sentence after "...the first payment will be
   made on", and the next page's first line is the bare date line
   `15 May 2028.` (chars 1706–1718). The segmenter emits two
   predictions: (1459, 1704) labelled `payment` and (1706, 1831)
   labelled `payment`, splitting the clause at the date line. The
   table rows that follow (`Base salary | CAD 95,000 per year` …)
   ride in the second prediction.
2. **Employment D.1/D.2 (DEV, term 0.626 / renewal 1.0).** Ordinary
   PDF wrapping at 78 chars puts `1 May 2030, unless it ends
   earlier under section E below.` at the start of a continuation
   line (chars 2227–2284). The segmenter splits there: (2129, 2226)
   labelled `term` (heading + first line of D.1) and (2227, 2526)
   labelled `renewal` (the date line + all of D.2). D.2's gold span
   is fully covered (overlap 1.0) but by a prediction that also
   carries D.1's tail, so neither clause matches exactly.
3. **Transportation 6.1/6.2 (TEST, term 0.632 / termination 1.0).**
   The same shape: the wrapped line `31 May 2029, unless it ends
   earlier under clause 6.2 below.` (chars 2799–2858) is detected
   as a boundary, splitting (2695, 2798) `term` from (2799, 3151)
   `termination`.

No other segmentation failure mode occurs. Both page-break
clauses that were NOT split at a date line matched exactly
(publishing 4.1, transportation 2.1); all five tables, all three
section-body clauses, all three `(a)` sub-clauses, and every
unnumbered section matched exactly. This is a new failure mode no
earlier corpus produced: earlier corpora dated clauses the same
way ("14 March 2028", "18 and 19 November 2028"), but no date ever
landed at the start of a continuation line mid-clause — the M2-C
pre-baseline scan caught the one near-miss of this family (a line
reading `18 and 19 November 2028, …`) and reworded it away as a
weak-boundary suspect (08 §1.6); here the same family appears in
its other polarity, creating a false boundary instead of forcing
`other`.

#### 1.3.5 What the wrong labels are

DEV: 12 wrong of 57 exact matches. TEST: 9 wrong of 56 exact
matches. Every wrong label below was checked against the keyword
rules (`_KEYWORD_RULES` / `_KEYWORD_RULES_V1`) and, where the
hand-count was ambiguous, against a direct `_classify` probe on the
gold span text — the mechanisms stated are the probed ones, not
guesses. Each pattern counts at most once per region (heading once,
body once); heading hits weigh 1, body words 1, body phrases 2;
ties go to a type with a heading hit, then to the earliest type in
taxonomy order.

- **`employ` matches the party terms (DEV, 4 of the 12).**
  `non_solicitation` gained the `employ` stem in `m2c-rules-1`
  (for "may employ any researcher"), and in an employment agreement
  "Employee" / "Employer" / "employed" appear in nearly every
  clause. Employment c03 (B, `delivery` → `non_solicitation`):
  delivery scores 2 ("carry out" phrase) and `non_solicitation`
  scores 2 (`employ` in body + in the heading "Duties of the
  Employee") — the tie breaks on the heading hit. Employment c04
  (B.1, `delivery` → `non_solicitation`), c07 (C.2, `payment` →
  `non_solicitation`) and c14 (I.1, `data_protection` →
  `non_solicitation`) have no competing keyword signal of their own
  ("will work 37.5 hours", "annual bonus … will be paid",
  "personal information" — none counted), so `employ` wins
  outright. This is the same defined-term trap class as `Provider`
  / `Licensed` / `Event` (08 §2.1 row 6–7), now firing on the
  contract's own party terms. Delivery recall on DEV is 0.38 (3/8)
  almost entirely because of it.
- **`publish` matches "Publisher" (DEV, publishing c07,
  `delivery` → `ip`).** The `ip` stem `publish` (added in
  `m2c-rules-1`) matches the defined party term "Publisher" — and
  the clause's first wrapped line, which the segmenter takes as the
  clause heading, contains it. Re-scoring with that real heading
  gives `ip` 2 (heading + body) against `delivery` 2 ("carry out"
  phrase) — the tie breaks on the heading hit. Without the heading
  hit, delivery wins 2–1.
- **Bare `event` again (DEV, escrow c06, `delivery` →
  `force_majeure`).** "On a Release Event, the Escrow Agent will
  release the Materials …" — the defined term "Release Event"
  triggers the bare `event` force_majeure keyword, the same trap as
  M2-C sponsorship c12 (`other` → `force_majeure`). Delivery has no
  hit ("release" is uncounted).
- **`fees` beats indemnity (DEV escrow c09, TEST transportation
  c08; both `indemnity` → `payment`).** "…will cover the [party]
  against any losses, costs and legal fees …" — `fees` scores
  payment 1; the indemnity wording carries no `indemnif` stem
  ("will cover" is not an indemnity keyword), so payment wins 1–0.
- **Survival-list trap (DEV escrow c14, TEST transportation c15;
  both `survival` → `liability_cap`).** "Sections 5.2
  (Confidentiality), 6.1 (Limitation of Liability) and 6.2
  (Indemnity) will continue after this Agreement ends." — the
  listed section names score `liability_cap` 3 (phrase "limitation
  of liability" 2 + word "liability" 1) against survival's 2
  ("continue after" phrase). Verified by direct probe.
- **Payment keyword gaps (TEST, loan c03 and c05; both `payment`
  → `other`).** Article 2 (section body): "The Lender will advance
  CAD 250,000 …" — "advance" is uncounted. Article 3.1: "The
  Borrower will repay the Loan in the monthly instalments … will be
  paid by direct debit …" — "repay" does not match whole-word
  `pay=`; "paid" and "instalment" are deliberately NOT keywords
  (M2-C row 7: "paid" would flip consult F.1, "instalment" was
  covered by `pay`/`interest` elsewhere). Both clauses score 0 and
  abstain as `other`/low.
- **"personal information" is invisible (DEV employment c14,
  TEST settlement c07; both `data_protection` → something else).**
  The `data_protection` keywords are "personal data", "data
  protection", "data privacy" — the plain-language voice writes
  "personal information" instead, which scores 0. Employment c14
  then loses to `employ` (above); settlement c07 ("…personal
  information shared during the dispute …") loses to
  `dispute_resolution` on the word "dispute". Data_protection
  recall is 0.00 on both splits (n=1 each).
- **"will start on" vs "starts on" (DEV, construction c06, `term`
  → `other`).** "The Works will start on 16 May 2028 and will be
  complete by 30 April 2029." — the term keyword is "starts on";
  the plain-language "will start on" does not match it, and "will
  be complete by" is uncounted. Score 0 → `other`/low.
- **No-signal inheritance (TEST, settlement c11, `term` →
  `dispute_resolution`).** f.4 ("This Agreement takes effect on the
  date it is signed and will end when the Settlement Sum is paid in
  full …") scores 0 with every keyword set ("takes effect",
  "will end" are uncounted), so it inherits the nearest earlier
  same-section clause's label — f.3 `dispute_resolution` — via the
  sibling-inheritance rule. Verified: `_classify` on the gold text
  returns `other` (score 0).
- **Termination double-phrase (TEST, agency c10, `assignment` →
  `termination`).** The unnumbered Assignment clause ends "If the
  Principal's ownership changes, the Agent may end this Agreement
  by giving 30 days' notice." — that one sentence carries TWO
  termination phrase hits ("may end" 2 + "end this agreement" 2 =
  4) against assignment's 1 ("assign", counted once per region).
  Verified by direct probe.
- **Remaining wrong labels:** construction c14 (`other` →
  `delivery` — "deliveries received" in the Working Notes scores
  delivery 1; the gold `other` region is not abstained on);
  publishing c03 (`ip` → `term` — section-body grant clause: `ip`
  1 ("publish") ties `term` 1 ("for the term of this Agreement"),
  and the earliest-type tie-break picks `term`, which precedes `ip`
  in taxonomy order; verified by probe); transportation c09
  (`force_majeure` → `termination` — "If a flood, blizzard,
  wildfire … If the event lasts more than 14 days, either party may
  end this Agreement …": `event` 1 vs "may end" + "end this
  agreement" 2).

Per-class P/R/F1 (exact matches only; n = support; classes with no
exactly-matched pair have no row):

DEV (57 matched pairs; all 21 classes have a row):

| Label | P | R | F1 | n |
|---|---|---|---|---|
| assignment | 1.00 | 1.00 | 1.00 | 1 |
| confidentiality | 1.00 | 1.00 | 1.00 | 3 |
| definitions | 1.00 | 1.00 | 1.00 | 6 |
| dispute_resolution | 1.00 | 1.00 | 1.00 | 2 |
| entire_agreement | 1.00 | 1.00 | 1.00 | 2 |
| governing_law | 1.00 | 1.00 | 1.00 | 4 |
| notices | 1.00 | 1.00 | 1.00 | 1 |
| renewal | 1.00 | 1.00 | 1.00 | 1 |
| termination | 1.00 | 1.00 | 1.00 | 4 |
| warranties | 1.00 | 1.00 | 1.00 | 2 |
| payment | 0.83 | 0.83 | 0.83 | 6 |
| liability_cap | 0.67 | 1.00 | 0.80 | 2 |
| ip | 0.75 | 0.75 | 0.75 | 4 |
| force_majeure | 0.50 | 1.00 | 0.67 | 1 |
| indemnity | 1.00 | 0.50 | 0.67 | 2 |
| term | 0.67 | 0.67 | 0.67 | 3 |
| delivery | 0.75 | 0.38 | 0.50 | 8 |
| non_solicitation | 0.33 | 1.00 | 0.50 | 2 |
| data_protection | 0.00 | 0.00 | 0.00 | 1 |
| other | 0.00 | 0.00 | 0.00 | 1 |
| survival | 0.00 | 0.00 | 0.00 | 1 |

TEST (56 matched pairs; all 21 classes have a row):

| Label | P | R | F1 | n |
|---|---|---|---|---|
| confidentiality | 1.00 | 1.00 | 1.00 | 3 |
| definitions | 1.00 | 1.00 | 1.00 | 5 |
| entire_agreement | 1.00 | 1.00 | 1.00 | 2 |
| governing_law | 1.00 | 1.00 | 1.00 | 4 |
| ip | 1.00 | 1.00 | 1.00 | 1 |
| non_solicitation | 1.00 | 1.00 | 1.00 | 1 |
| notices | 1.00 | 1.00 | 1.00 | 4 |
| renewal | 1.00 | 1.00 | 1.00 | 1 |
| warranties | 1.00 | 1.00 | 1.00 | 2 |
| payment | 0.90 | 0.82 | 0.86 | 11 |
| delivery | 1.00 | 0.67 | 0.80 | 3 |
| liability_cap | 0.67 | 1.00 | 0.80 | 2 |
| dispute_resolution | 0.60 | 1.00 | 0.75 | 3 |
| termination | 0.60 | 1.00 | 0.75 | 3 |
| assignment | 1.00 | 0.50 | 0.67 | 2 |
| survival | 1.00 | 0.50 | 0.67 | 2 |
| term | 1.00 | 0.50 | 0.67 | 2 |
| other | 0.40 | 1.00 | 0.57 | 2 |
| data_protection | 0.00 | 0.00 | 0.00 | 1 |
| force_majeure | 0.00 | 0.00 | 0.00 | 1 |
| indemnity | 0.00 | 0.00 | 0.00 | 1 |

The weakest classes on TEST are the three with recall 0.00
(`data_protection`, `force_majeure`, `indemnity` — one clause each,
all three lost to a rival keyword as described above) and `payment`
recall 0.82 (2 of 11 lost to `other` on the keyword gaps). On DEV
the weakest are `delivery` recall 0.38 (the `employ` cluster) and
`data_protection` / `other` / `survival` at 0.00 (one clause each).

#### 1.3.6 Abstentions and invalid predictions

- DEV abstentions: 2 of 61 predictions (3.3%) — construction c06
  (`term` → `other`) and escrow c02 (`delivery` → `other`). Both
  are wrong labels, not correct abstentions: no gold `other` clause
  was exactly matched on DEV (the one gold `other`, construction
  c14, was predicted `delivery`).
- TEST abstentions: 5 of 58 predictions (8.6%) — loan c03 and c05
  (`payment` → `other`), agency c01 (`delivery` → `other`), and
  the two gold `other` clauses, settlement c.1 (Release) and agency
  General Notes, both correctly abstained as `other`/low. So 2 of
  the 5 TEST abstentions are correct, 3 are wrong labels. The TEST
  abstention rate (8.6%) is the highest of any corpus run so far
  (M2-A TEST 1.7%, M2-B 1.1%, M2-C TEST 1.7%) — it is the visible
  form of the payment/delivery keyword gaps, not a collapse: the
  clauses that abstain are exactly the ones with no counted signal.
- Invalid predictions (spans outside the document text): 0 on both
  splits.

#### 1.3.7 Reading of the result

The frozen rules pass all four carryover bars on the untouched
TEST split — exact F1 0.966, accuracy 0.839, macro-F1 0.739,
abstention 8.6% — and on DEV too, which no earlier corpus achieved.
But the headline flatters the classifier more than the M2-C
headline did: completeness is 0.810 on TEST and 0.750 on DEV, so
about one expected clause in five is still not segmented AND
classified correctly, and classification on matched segments
(0.839 / 0.739) is the weakest of any corpus run. The gap is
concentrated, not diffuse: one new segmentation mechanism (date
lines at line starts, 5 of 5 misses) and a handful of keyword
mechanisms, most of them the plain-language voice exposing gaps
the "must"-voice corpora never hit ("personal information",
"advance", "repay", "deposit", "appoint"/"promote", "will start
on") plus defined-term traps the rules keep re-learning
(`employ`, `Publisher`, `Event`, `fees`). On the six schemes the
rules handle without a date line landing mid-clause, the corpus
scores 87/87 exact; title-case-unnumbered, mixed,
section-numbered, bare-numbered, article-numbered and
lettered-lower are all 1.00 in this corpus.
Nothing here was tuned on: no rule, label, threshold, or dataset
change followed from any number above. This is a same-generator vs
independent-generator measurement (§1.2), not a real-world
generalization claim: the corpus is synthetic, and no number here
says how the segmenter will score on real contracts.

### 1.4 Thresholds — written BEFORE the final gate run

The carryover bars are the M2-A §6 thresholds, recorded here before
the baseline run. They are the REFERENCE bar for this run, not a
suite gate: per the M2-B precedent (docs/m2/03 §12.2) the baseline
test (`backend/tests/evaluation/test_m2d_independent_eval.py`)
passes when the evaluation ran and its numbers were recorded, and
does NOT fail on a missed bar. The frozen rules are measured, not
fixed, in this workstream; a poor score is a valid finding, reported
plainly in §1.3 — it is NOT permission to adjust rules, labels,
thresholds, or the dataset.

| Metric | Carryover bar | Applies to |
|---|---|---|
| Segmentation exact-boundary F1 | ≥ 0.70 | TEST split (reference bar) |
| Classification accuracy on exact matches | ≥ 0.75 | TEST split (reference bar) |
| Classification macro-F1 on exact matches | ≥ 0.60 | TEST split (reference bar) |
| Abstention rate | ≤ 0.25 | TEST split (reference bar) |
| Completeness (correctly segmented AND classified / all expected) | Reported, no bar set (this is a measurement run, not a rule-change gate; no completeness floor is asserted) | TEST split (reported); DEV reported |

**Gating scope — recorded, not silent.** The carryover bars are the
held-out TEST-split bar (docs/m2/03 §6: the thresholds "apply to
the HELD-OUT TEST split"). The DEV split is evaluated and reported
in full (§1.3) but is NOT gated: DEV is development material, and
the M2-A DEV smoke run likewise scored below the bars (exact F1
0.355, accuracy 0.680, docs/m2/03 §8) — "the gate working as
designed", not a suite failure. The baseline test therefore prints
the DEV threshold comparison without asserting it, and asserts
neither split's bars. The threshold VALUES did not change.

**Do NOT adjust these after the baseline run without recording
why.** If the run misses a threshold, the report records the miss,
the cause, and nothing else — no rule fix, no dataset change, no
threshold change follows from this workstream.

### 1.5 Dataset-status table

| Dataset | Status in M3-A |
|---|---|
| `m2a-eval-1` DEV | Development (rules were developed against it in M2-A) |
| `m2a-eval-1` TEST | Previously examined (held-out in M2-A, examined in M2-B/M2-C; no longer untouched) |
| `m2b-eval-1` | Previously examined (the untouched holdout in M2-B; that status does not survive later development use) |
| `m2c-eval-1` DEV | Development (workstream B's rule-development material in M2-C) |
| `m2c-eval-1` TEST | Previously examined (the untouched holdout in M2-C; examined while designing `m2c-rules-1` — no longer untouched) |
| `m2d-eval-1` DEV | Development (future rule-development material) |
| `m2d-eval-1` TEST | **Untouched** (final evaluation material; must not be used to tune rules, thresholds, or labels) |

### 1.6 Corpus defects fixed in the generator (before the baseline run)

No generator defect was found, so no clause was reworded. What was
done, before the baseline run:

- A scan of every extracted line in all 8 contracts for the M2-A
  §8 / M2-B §12.5 / M2-C §1.6 weak-boundary trap (a wrapped
  continuation line beginning with a number-like token, which the
  segmenter's weak-boundary rule would treat as a failed split
  attempt and force the whole clause to `other`/low). The scan used
  an independent reimplementation of the documented rule (a line
  starting with a number followed by `.` or `)`, whose rest is
  empty or starts lowercase; or a bare number line) — it did not
  import segmentation code. It flagged 4 lines; all 4 are the first
  body line of a definitions clause, i.e. genuine clause-start
  lines, not wrapped continuations:
  - escrow 1.1: `1.1 "Materials" means the source code of the ...`
  - publishing 1.1: `1.1 "Work" means the novel "Winter Roads" ...`
  - transportation 1.1: `1.1 "Goods" means grain in bulk, ...`
  - loan 1.1: `Article 1.1 "Loan" means the term loan of CAD 250,000 ...`
  
  Each has the same shape as M2-C research 1.1 (`Article 1.1
  "Background IP" means ...`, 16/16 under both rule versions) and
  M2-C manufacturing 1.1 (`1.1 "Components" means ...`, detected
  under the frozen rules) — a quoted defined term after the clause
  number, which the segmenter detects as a boundary. No
  wrapped-continuation defect exists in this corpus, so nothing was
  changed.
- Two generator syntax errors (mismatched quotes on continuation
  lines in construction Definitions and escrow 1.1) were fixed in
  the script before the first successful generation; they were
  authoring typos, not corpus defects, and no clause content changed
  beyond the quote characters.
- Determinism was re-verified after the final script edit (two
  consecutive regenerations byte-identical, §1.2).
