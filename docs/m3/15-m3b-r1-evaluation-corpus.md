# M3-B-R1 risk evaluation dataset `m3b-r1-eval-1`

**Status: FROZEN 2026-11-20.** The dataset is complete and frozen.
Nothing in it changes after this date except a genuine manifest error,
fixed with a dated note here *before* the coordinator's evaluation
runs — never after seeing evaluation scores. The `m3b-eval-1` corpus
is spent and is never used here: no import, no fixture read, no clause
copied from it (asserted by `test_no_m2_or_m3b_corpora_used`).

**Plain summary.** Twelve synthetic New Zealand contracts (six for
development, six held out for final evaluation) carry 335 gold-labelled
clauses, 198 gold risk annotations and 172 hard negatives across the
ten active risk categories. Every support target the founder set is
met: at least 10 positives and 10 hard negatives per active category
in TEST, at least 5 + 5 in DEV. Five upstream-error cases are recorded
in the manifest and verified on the real segmenter; the DEV
end-to-end run surfaced further upstream mislabels, documented in §7
and left out of the frozen manifest. No rule code was run or imported
to produce any gold annotation.

## 1. Thresholds (frozen, unchanged from M3-B)

Written here and in the harness docstring (`test_m3b_r1_evaluation.py`)
**before** any gate run. The coordinator's TEST gate uses these bars;
DEV numbers in §9 are development material, not a gate.

| Bar | Value |
| --- | --- |
| Overall precision | ≥ 0.80 |
| Overall recall | ≥ 0.60 |
| Overall FDP (FP / (TP + FP)) | ≤ 0.20 |
| Per-category FDP (adequately supported categories) | ≤ 0.30 |
| Evidence-verification rejection | ≤ 0.05 |
| Incorrectly verified refs | 0 |
| Cross-tenant leakage | 0 |
| Stale-as-current | 0 |
| Abstention threshold | UNSET — abstentions + coverage reported per category |

Matching: same category + same clause-id SET; severity is NOT part of
matching. Abstention rate = abstentions ÷ all rule outcomes.
Effective coverage = distinct emitted keys ÷ (keys + abstentions).
Rejection fraction is over ALL attempted candidates. The TEST harness
tests are skipped unless `PACTSCOPE_RUN_M3B_R1_EVAL=1` is set; the
workstream that authored this corpus never set it and never ran them.

## 2. Voice (the sixth voice)

New Zealand parties, NZD amounts, 2029 dates, New Zealand governing
law (Auckland, Wellington and Christchurch courts; Sydney and
Melbourne as foreign forums for the GL-03 pairs). The drafter's voice
is plain business: the operative verb is "must", sentences are short,
defined terms are few, cross-references read lowercase "clause 4.2" /
"schedule 2". Numbering is `1.` / `1.1` with `1.1(a)` sub-clauses in
most contracts, and unnumbered ALL-CAPS descriptive headings in the
same corpus (D4 SaaS in DEV, T5 franchise in TEST). Section orderings
and sub-clause depths differ per contract. All parties, terms, amounts,
dates and clause bodies are invented fresh; no text is copied from any
earlier corpus, and no earlier corpus's failing clause is copied
verbatim. The generator fails on any forbidden token (`SGD`,
`Singapore`, `Pte. Ltd.`, `Merlion`, `Raffles`) — the Singapore voice
cannot leak in.

## 3. Contract inventory

Two contracts of each type — one DEV, one TEST. Splits are by
CONTRACT, never by clause rows (AGENTS.md rule 12). 6 PDF + 6 DOCX,
mixed across DEV and TEST.

| Contract | Type | Kind | Split | Clauses | Annotations | Hard negatives | Pages |
| --- | --- | --- | --- | --- | --- | --- | --- |
| m3b-r1-nda-01 | nda | pdf | dev | 19 | 15 | 10 | 2 |
| m3b-r1-service-01 | service | docx | dev | 18 | 8 | 9 | 1 |
| m3b-r1-supply-01 | supply | pdf | dev | 21 | 17 | 8 | 3 |
| m3b-r1-saas-01 | saas | docx | dev | 22 | 12 | 9 | 1 |
| m3b-r1-franchise-01 | franchise | pdf | dev | 26 | 15 | 12 | 3 |
| m3b-r1-distribution-01 | distribution | docx | dev | 26 | 11 | 12 | 1 |
| **DEV total** | | | | **132** | **78** | **60** | |
| m3b-r1-nda-02 | nda | pdf | test | 23 | 18 | 11 | 3 |
| m3b-r1-service-02 | service | docx | test | 25 | 17 | 9 | 1 |
| m3b-r1-supply-02 | supply | docx | test | 38 | 25 | 20 | 1 |
| m3b-r1-saas-02 | saas | pdf | test | 39 | 25 | 20 | 3 |
| m3b-r1-franchise-02 | franchise | docx | test | 41 | 23 | 24 | 1 |
| m3b-r1-distribution-02 | distribution | pdf | test | 37 | 12 | 28 | 3 |
| **TEST total** | | | | **203** | **120** | **112** | |
| **Dataset total** | | | | **335** | **198** | **172** | |

**Why contracts run 18–41 clauses, not ~15.** The founder's support
targets (10 positives + 10 hard negatives per active category across
six TEST contracts) force dense contracts: a single clause can host at
most one positive per category, so reaching ten positives per category
needs many dirty clauses per contract. The support targets govern over
the ~15-clause aim.

**Files.** Generator: `scripts/generate-m3b-r1-eval-dataset.py`.
Fixtures + manifest: `backend/tests/fixtures/m3b-r1-eval/` (one file
per contract plus `manifest.json`). Integrity test:
`backend/tests/evaluation/test_m3b_r1_dataset.py`. Harness:
`backend/tests/evaluation/test_m3b_r1_evaluation.py` +
`backend/tests/evaluation/m3b_r1_metrics.py` (same definitions as
M3-B §2; the metrics module is a verbatim copy of `m3b_metrics.py`
with an updated docstring).

## 4. Support table (positives / hard negatives)

Targets: TEST 10 / 10, DEV 5 / 5 per active category (founder §5).
All targets met; no category is short, so nothing is inconclusive
on support grounds.

| Category | DEV | TEST |
| --- | --- | --- |
| liability_cap | 8 / 6 | 17 / 10 |
| indemnity_scope | 9 / 5 | 14 / 11 |
| termination_rights | 9 / 8 | 10 / 18 |
| auto_renewal | 6 / 8 | 11 / 12 |
| payment_terms | 7 / 6 | 10 / 10 |
| confidentiality_survival | 6 / 7 | 10 / 10 |
| ip_ownership | 8 / 5 | 12 / 11 |
| governing_law | 6 / 5 | 10 / 10 |
| limitation_period | 13 / 5 | 16 / 10 |
| change_of_control | 6 / 5 | 10 / 10 |

(The generator's support report is the authority for this table, and
the integrity test asserts every cell against its target.)

Counting rule: one gold annotation per (category, clause-id-set) per
contract — two annotations with the same category and the same clause
set would be indistinguishable to the adjudicator (design §9.2), so
single-span rules sharing a clause yield only one positive per clause.
Severity is the review-priority label of the firing rule: gold uses
critical (3 annotations — the LC-04 critical cap+indemnity+fees
triples in D3, T2 and T4), high (83), medium (68) and low (44).
`informational` and `unrated` occur in no `m3b-rules-2` rule and are
unused in gold. All annotation severities were audited against the
rule registry (AST audit, 0 mismatches).

## 5. Gold conventions and ambiguity cases

Gold follows the design's written triggers (`docs/m3/07` §2), not the
author's judgement and not M3-B's gold readings where they diverge.
Where a trigger is ambiguous, gold follows the design's letter and
the case is recorded here.

- **TR-01 second condition — the intent reading.** The design's
  letter says one party-name present, the other absent. M3-B's gold
  precedent shows the convention is the *intent* reading: the exit
  right belongs to one party only, and naming the other party as
  notice recipient, breach subject or condition subject does not
  break it (M3-B's TR-01 positives name both parties that way).
  What defeats TR-01 is a second termination clause naming the other
  party's SPECIFIC exit right. A generic either-party breach-exit
  clause does NOT defeat it (M3-B precedent: a supply clause is
  TR-01 even though the next clause gives "the other party" a breach
  exit). Applied: T1 c08, T3 c16 and T5 c14 are NOT TR-01 (each has
  a partner clause naming the other party's exit: T1 c09, T3 c17,
  T5 c15 — those partners are TR-02, medium); D1 c07, D3 c11/c12,
  D4 c20, D5 c08/c10, T4 c21 and T6 c37 ARE TR-01.
- **IS-03 — no cap condition.** The design letter is "indemnity
  clause whose beneficiary pattern is one-sided as written: the
  indemnified party is named and no reciprocal indemnity clause
  exists in the version". There is NO cap condition, although the
  rule's name suggests one. Capped or limited indemnities with a
  one-sided beneficiary ARE IS-03 (added on D2 c10, D4 c09, D6 c10,
  T3 c15, T6 c11, T6 c12; merged into the existing IS-01 annotation
  on D1 c10, T1 c12, T2 c10 and T3 c14, severity stays high).
  Reciprocal indemnities correctly defeat IS-03 (D3 c07, D5 c13,
  T4 c13, T5 c13 are hard negatives).
- **IP-01 — second-clause reading.** Ownership of created work with
  no pre-existing-material pattern. Added on D3 c10, T3 c23 and
  T5 c22 (Customer/Buyer/Franchisee owns delivery dockets / brand).
  The IP-03 pairs on the same contracts (D3 {c09,c10}, T3 {c22,c23},
  T5 {c21,c22}) are different clause-sets and stand.
- **LP-03 — any `notices` clause with no address/method pattern.**
  Added on D3 c17 and D3 c18 (claim clauses under "12. Claims",
  gold label `notices`) and D5 c25 (72-hour notify clause). All
  other notices clauses were audited; the rest already had LP-03
  or carry an address/method.
- **CoC-02 — the design's letter.** An exit right counts if it is
  in "a termination clause of the same version" — there is no
  CoC-specific qualifier. So a CoC-pattern clause plus a general
  termination clause containing "may end" + notice is a HARD
  NEGATIVE, not a CoC-02 positive (D6 clause 25 (9.4) and T5 clause
  32; notes cite this section). CoC-02 exit detection follows the
  implementation's "may end" / "may terminate" check — "has the
  right to terminate this agreement" does NOT block CoC-02 (D2's
  termination clauses use that form; T6 clause 36 too).
- **Evidence-shape convention.** Gold annotates the PAIR when a
  cap/survival clause exists in the version (e.g. D1 IS-02 [9,8],
  LC-03 [8,9]), single-span only when no second clause exists. Pair
  partners follow the rule code's loop behaviour: IS-02 partner =
  LAST cap clause; LC-03 partner = FIRST uncapped indemnity, fired
  once per cap clause; CoC-02 partner = LAST termination clause;
  GL-03 partner = FIRST dispute clause; LP-02 partner = FIRST
  notices clause with a deemed value, fired once per termination
  clause.
- **"Notice of non-renewal" is AR-02 positive** (M3-B precedent).
- **"Levy" is a fee pattern** (PT-01 positive per the design letter;
  the rule abstains A-02 on it — a designed FN shape).
- **TR-03 vs payment-for-work-done.** "Pay for all work done /
  goods delivered" in an either-party termination clause is NOT
  TR-03 — those clauses stay hard negatives for termination_rights
  (D2 c05, T2 c06, T3 c18, T4 c23, T5 c16, T6 c18; confirmed by DEV
  gold TR precision/recall 1.000 and the rule's `either party`
  abstention).
- **Duplicate (category, clause-set) pairs are merged** (one gold
  key per pair, severity = max): D3 TR-01+TR-02 [10], D4 CS-01+CS-03
  [11] and TR-01+TR-02 [19], T1 TR [8], T3 TR [16], T5 TR [14]
  (the last three are TR-02 only after the TR-01 fix in §11).

## 6. Coverage gaps (dormant categories)

- `missing_provision` — DORMANT in M3-B-R1 (no reviewed playbook
  exists). No gold annotations for it anywhere.
- `m3b-governing_law-01` (absence rule) — DORMANT (the M3-A evidence
  verifier has no absence support). No gold annotation for it.
- **m3b-r1-distribution-01 has no governing-law clause at all.** Its
  missing governing law is recorded in the manifest as a
  `coverage_gap` ("governing_law-01 dormant: absence not evaluated"),
  NOT as a gold annotation. `missing_provision-01` is recorded as a
  coverage gap on the same contract.

## 7. Upstream-error cases

### 7.1 Recorded in the manifest (verified, not invented)

Five cases, each verified by running the real `m2c-rules-1`
segmenter on the full fixture; the generator asserts each one on
every run and fails loudly if the segmenter ever labels one
correctly.

| Contract | Clause | Gold label | Segmenter label | Effect |
| --- | --- | --- | --- | --- |
| m3b-r1-service-01 (DEV) | c03 (renewal) | renewal | term | Auto-renewal rules miss it end-to-end |
| m3b-r1-service-02 (TEST) | c03 (renewal) | renewal | term | Auto-renewal rules miss it end-to-end |
| m3b-r1-supply-01 (DEV) | c02 (delivery) | delivery | payment | Payment rules fire on a delivery span |
| m3b-r1-supply-02 (TEST) | c02 (delivery) | delivery | payment | Payment rules fire on a delivery span |
| m3b-r1-supply-02 (TEST) | c38 (termination, "15. Ending for non-payment") | termination | payment | Termination rules miss it end-to-end |

The first four are deliberate (planted during authoring, wording
differing between the DEV and TEST twins). The fifth, T3 c38, was
**observed during authoring, not planted**: the clause was added
pre-freeze as a TR-03+TR-04 positive and the segmenter labelled it
`payment` with high confidence even after a reword leading with the
exit right. Each case is also recorded as a hard negative for the
category the wrong label would fire, so the evaluator can tell a
deliberate-hard-negative hit from an accidental one.

### 7.2 Observed during the DEV end-to-end run (NOT in the manifest)

The manifest is frozen, so these are documented here only — gold
labels are unchanged, and no manifest entry was added. They are the
main reason DEV end-to-end recall (0.795) trails DEV gold recall
(1.000): 15 of the 16 end-to-end FNs are upstream-error, and 5 of
the 10 FPs are upstream-error (§9).

- **Force-majeure clauses segmented as `termination`** (5): D1 c15,
  D3 c20, D4 c21, D5 c26, D6 c24. Each fires a TR-02 false positive
  end-to-end (the force-majeure text contains an ending right, and
  the segmenter's `termination` label routes it to the termination
  rules). Gold hard negatives for termination_rights on these
  clauses are correct.
- **Renewal clauses segmented as `term`** (2, beyond the recorded
  D2/T2 cases): D4 c03, D5 c06. Each is an AR false negative
  end-to-end.
- **A renewal clause not segmented at all** (1): D1 c05 — no
  segmented span overlapped the expected span, so it is an AR false
  negative end-to-end with no segmenter label.
- **Termination clause segmented as `delivery`** (1): D2 c06 — a
  TR-02 false negative end-to-end, and it also breaks the CoC-02
  pair [c06, c15] (the partner clause c15 is correctly `assignment`,
  but the termination partner is invisible to the rules).
- **IP clauses segmented as `delivery`** (2): D3 c09, D3 c10 — the
  IP-03 pair and both IP-01 singles are false negatives end-to-end.
- **Notices clauses segmented as `delivery`** (4): D3 c17, D3 c18,
  D6 c20, D6 c21 — LP-03 false negatives end-to-end. (D3 c17/c18
  were noted as `delivery`-labelled in their annotation notes at
  authoring time; D6 c20/c21 were not.)
- **Notices / data-protection clauses segmented as `other`** (2):
  D5 c25 (LP-03 false negative) and D5 c24 (breaks the LP-01 pair
  [c24, c25]).

Workstream B/C owns the segmenter; this corpus's job is to make the
failure visible, not to fix it.

## 8. Failing shapes included (for the fix round)

Every shape below appears in DEV (for fix development) AND in TEST
(for the gate) with DIFFERENT clause text — same shape family,
different wording, parties and numbers, never copied verbatim
between splits.

- Auto-renewal clauses whose operative renewal phrase sits in the
  first sentence/line (the heading-strip shapes from docs/m3/14
  §6.5): D1 c05, D4 c03, D5 c06, T1 c05, T3 c04, T4 c03, T5 c03,
  T6 c03. The sibling term-headed renewal clauses (first sentence
  states the term length; the segmenter reads them as `term`) are
  D2 c03 and T2 c03 — the recorded upstream errors (§7.1).
- NZD currency cases (the amount parser's currency coverage), plus
  a bare-currency mention with no amount, for PT-04: NZD caps and
  fees throughout; bare USD in D2 [c07, c08] and T3 [c07, c09];
  bare AUD in T2 [c07, c08].
- "Days'" possessive notice phrasing: D2 c04, D3 c12, D5 c10,
  D6 c04, T2 c04, T4 c05 ("30 days' written notice" — the
  notice-period regex requires number + days/months + notice
  without the apostrophe).
- "Notice of non-renewal" phrasing: D2 c03, T2 c03.
- "Within"-less deadline pairs and hour-denominated deadlines (72 vs
  48 hours): within-less pairs T1 [c08, c20] and T3 [c16, c32];
  72-vs-48-hour pairs D1 [c03, c18], D4 [c12, c14], D5 [c25, c24],
  T1 [c03, c21], T4 [c14, c17].
- Month-end timing ("within 14 days after the end of each month"):
  D4 c06, D5 c03, T3 c37, T4 c09, T5 c09, T6 c07.
- "Levy" fee wording: D3 c04, D5 c04, T3 c07.
- A critical cap+indemnity+fees triple (LC-04): D3 [c03, c05, c06],
  T2 [c07, c09, c10], T4 [c06, c11, c12].
- Deliberately ambiguous `other` regions: one per split — the
  good-faith clause in m3b-r1-saas-01 (DEV, c22) and in
  m3b-r1-distribution-02 (TEST, c36). Both segment as `other`.
  Ambiguous regions are never forced into a category.
- Clauses spanning PDF page breaks: D3 c05, D5 c03, T1 c12, T4 c12
  (flagged `span_page_break` in the generator and asserted to
  actually span).
- Cross-clause interactions: uncapped indemnity + low cap (LC-03 /
  LC-04, including the critical triples above); governing-law forum
  vs dispute-resolution forum mismatch (GL-03 in T1, T3, T4, T6 and
  D1, D3); two inconsistent deadline numbers (LP-01 pairs in D1,
  D2, D5, D6, T1, T2, T4, T5, T6).
- Hard negatives with superficially similar keywords: consent
  clauses with non-adjacent "without … consent" (the CoC-01
  adjacency gap — D2 c14, D4 c18, D5 c22, D6 c18, T2 c17, T3 c31,
  T4 c27, T5 c31/c32, T6 c21/c24); capped/limited indemnities (IS-03 positives
  §5, and reciprocal-indemnity hard negatives); split-ownership IP
  (D3 c08 — Customer owns packing designs BUT keeps its earlier
  templates; the pre-existing-material pattern defeats IP-01, and
  the rule fires IP-01+IP-03 there anyway); clauses WITH
  notice/timing that must NOT fire (e.g. D6 c20/c21 notices with
  deemed values that must not fire LP-02 without a termination
  partner).

## 9. DEV baseline results (development material, not a gate)

Measured 2026-11-20 on branch `work/m3b-r1` at HEAD `9596230`
(pattern-gap fixes parts 1–3 landed; `RULE_SET_VERSION`
`m3b-rules-2`). The harness writes results to
`.tmp/m3b-r1-eval-results.json` (scratch, not committed). TEST was
not run.

### 9.1 DEV gold level

TP 78, FP 5, FN 0, support 78; **precision 0.940, recall 1.000,
F1 0.969, FDP 0.060**. Raw candidates 95, abstentions 220
(abstention rate 0.698, coverage 0.274). Hard negatives emitted 5
of 60. Severity agreements 75 of 78; 3 disagreements, all gold-low
vs emitted-high (CoC-03 gold low vs emitted CoC-01 high on D3 c13
and D6 c17; AR-03 gold low vs emitted AR-01 high on D4 c04 — the
opt-out phrased "gives notice 45 days before" does not match the
rule's "N days notice" order). 11 double fires (two or three rules
firing on one gold key; deduped by the adjudicator).

| Category | TP | FP | FN | Support | P | R | FDP |
| --- | --- | --- | --- | --- | --- | --- | --- |
| liability_cap | 8 | 0 | 0 | 8 | 1.000 | 1.000 | 0.000 |
| indemnity_scope | 9 | 0 | 0 | 9 | 1.000 | 1.000 | 0.000 |
| termination_rights | 9 | 0 | 0 | 9 | 1.000 | 1.000 | 0.000 |
| auto_renewal | 6 | 0 | 0 | 6 | 1.000 | 1.000 | 0.000 |
| payment_terms | 7 | 0 | 0 | 7 | 1.000 | 1.000 | 0.000 |
| confidentiality_survival | 6 | 0 | 0 | 6 | 1.000 | 1.000 | 0.000 |
| ip_ownership | 8 | 1 | 0 | 8 | 0.889 | 1.000 | 0.111 |
| governing_law | 6 | 0 | 0 | 6 | 1.000 | 1.000 | 0.000 |
| limitation_period | 13 | 0 | 0 | 13 | 1.000 | 1.000 | 0.000 |
| change_of_control | 6 | 4 | 0 | 6 | 0.600 | 1.000 | 0.400 |

The 5 gold FPs are all known rule gaps, not gold errors: 4×
CoC-01 on the "without the other party's written consent"
adjacency gap (`_RESTRICTION_PHRASES` needs adjacent "without
consent"; the natural drafting inserts "the other party's
written" between the words), and 1× IP-01/IP-03 on D3 c08 (the
rule does not check pre-existing material). CoC FDP 0.400 exceeds
the §1 per-category bar on DEV — reported, not gated; it is the
fix round's clearest DEV target alongside PT (see the note below).

**Freeze-time note.** When the corpus froze (rules at the B/C
landing commit, before the pattern-gap fixes), DEV gold was TP 75,
FP 6, FN 3 (P 0.926, R 0.962, FDP 0.074): the three FNs were PT —
D2 PT-04 (NZD + bare USD), D3 and D5 PT-01 (levy) — and the sixth
FP was PT-01 on D4 c06 (month-end timing). Pattern-gap fixes parts
1–3 (PT-01 timing/levy, PT-04 bare currency) resolved all four
against the UNCHANGED frozen gold. The gold did not move; the
rules did. That is the corpus doing its job.

### 9.2 DEV end-to-end level

Real `parse_document` → real `clause_service.segment_version` →
real `analysis.run_analysis`, purpose `"evaluation"`. TP 62, FP 10,
FN 16, support 78; **precision 0.861, recall 0.795, F1 0.827,
FDP 0.139**; evidence-verification rejection 0.0. Raw candidates
83, abstentions 235 (abstention rate 0.739, coverage 0.235). Hard
negatives emitted 10 of 60. Severity agreements 59 of 62; the same
3 disagreements as gold level. Attribution: FPs 5 upstream-error /
5 rule-error; FNs 15 upstream-error / 1 rule-error.

| Category | TP | FP | FN | Support | P | R | FDP |
| --- | --- | --- | --- | --- | --- | --- | --- |
| liability_cap | 7 | 0 | 1 | 8 | 1.000 | 0.875 | 0.000 |
| indemnity_scope | 9 | 0 | 0 | 9 | 1.000 | 1.000 | 0.000 |
| termination_rights | 8 | 5 | 1 | 9 | 0.615 | 0.889 | 0.385 |
| auto_renewal | 2 | 0 | 4 | 6 | 1.000 | 0.333 | 0.000 |
| payment_terms | 7 | 0 | 0 | 7 | 1.000 | 1.000 | 0.000 |
| confidentiality_survival | 6 | 0 | 0 | 6 | 1.000 | 1.000 | 0.000 |
| ip_ownership | 5 | 1 | 3 | 8 | 0.833 | 0.625 | 0.167 |
| governing_law | 6 | 0 | 0 | 6 | 1.000 | 1.000 | 0.000 |
| limitation_period | 7 | 0 | 6 | 13 | 1.000 | 0.538 | 0.000 |
| change_of_control | 5 | 4 | 1 | 6 | 0.556 | 0.833 | 0.444 |

Reading the table: end-to-end recall is an upstream-segmentation
story, not a rule story. AR recall 0.333 (4 FNs: D1 c05
unsegmented, D2 c03 and D4 c03 and D5 c06 renewal→term) and LP
recall 0.538 (6 FNs: notices→delivery/other) are entirely
upstream. TR FDP 0.385 is the force-majeure→termination mislabels
(§7.2). CoC FDP 0.444 is the adjacency gap (rule). The single
rule-error FN is the D3 critical LC-04 triple [c03, c05, c06] —
the rule fires it at gold level but not end-to-end. PT, IS, CS and
GL are perfect end-to-end on DEV.

### 9.3 Scenario tests (DEV, all passing)

- Stale-after-resegmentation: 0 stale-as-current.
- Forged (invalid) source reference: rejected, 0 incorrectly
  verified refs.
- Cross-tenant isolation: 0 leakage (ORG_B cannot see ORG_A's
  evidence).
- Zero incorrectly verified refs across the whole DEV end-to-end
  run.
- Abstention / exclusion scenarios: X-01 implicit (no rule iterates
  `other` clauses); X-02 (low confidence → `A-01/X-02`), X-03
  (medium + rival secondary → `A-01/X-03`), X-06 via the LC-03
  second clause (carried on the FIRST clause's id), X-09 (failed
  page quality → `A-01/X-09`); plus a natural A-02 case — D6 clause
  3.3 (c07, "The Distributor must pay the Supplier in due course
  for any extra services") abstains A-02 on all four payment_terms
  rules with no candidate. X-04 is subsumed by X-01/X-02, X-05 is
  gate-only, X-07/X-09 are partially exercised, X-10 is dormant.
- `test_no_m2_or_m3b_corpora_used`: `m2a`–`m2d-eval-1` and spent
  `m3b-eval-1` are not imported or read anywhere in this corpus or
  harness.

## 10. Determinism evidence

Two consecutive regenerations produce byte-identical SHA-256s for all
13 fixture files (12 contracts + `manifest.json`). Verified by
`test_m3b_r1_dataset_determinism` in
`backend/tests/evaluation/test_m3b_r1_dataset.py`, which regenerates
twice in place and compares every file hash; it passes. The
determinism mechanism follows the M1/M2 generator pattern: PDF
creation dates and document IDs are pinned by length-preserving
replacement, DOCX zips are rewritten with fixed entry timestamps.

Manifest SHA-256 at freeze:
`74b4411360716e36da7e2743057c17436ae66dc03e9fd4d9e8d4887e5017e17c`

Dataset hash at freeze:
`61c3ff841c90be19c1a248bec114b322dcfa0e1d83debf167988382c07397d07`

Integrity test result at freeze:
`backend/.venv/bin/python -m pytest tests/evaluation/test_m3b_r1_dataset.py -q`
→ 2 passed. `ruff check` and `ruff format --check` pass on all four
owned Python files. (Pytest must run with cwd `backend/`, as CI
does; the shared conftest resolves the `migrations` path relatively.)

## 11. Authoring corrections (2026-11-20, before freeze)

These were found and fixed during the pre-freeze gold audit, before
the dataset froze. None was made after seeing any evaluation score
on TEST (no TEST evaluation has run).

- **TR-01 reading (decisive reversal).** The first audit read the
  design mechanically (one party-name present, the other absent)
  and would have removed several TR-01 annotations. Reading M3-B's
  `m3b-eval-1` fixtures showed the convention is the intent reading
  (§5): the exit right belongs to one party only, and naming the
  other party as notice recipient / breach subject / condition
  subject does not break it. Applied: T1 c08, T3 c16 and T5 c14
  lost TR-01 (each has a partner clause naming the other party's
  specific exit right; those partners are TR-02); D1 c07, D3
  c11/c12, D4 c20, D5 c08/c10, T4 c21 and T6 c37 kept TR-01. TEST
  TR then fell to 7, so three breach-triggered termination clauses
  were appended pre-freeze (T1 c23 TR-04, T3 c38 TR-03+TR-04, T5
  c41 TR-04), each with no cure period ("may end at once by giving
  written notice, and no time to fix the failure applies"). T3 c38
  turned out to be an upstream error (§7.1) — observed, not planted.
- **IS-03 additions.** The design letter has no cap condition (§5):
  IS-03 added on D2 c10, D4 c09, D6 c10, T3 c15, T6 c11, T6 c12,
  and merged into the existing IS-01 annotation on D1 c10, T1 c12,
  T2 c10 and T3 c14. The corresponding hard negatives (which
  wrongly claimed capped/limited indemnities are not IS-03) were
  removed; three new IS hard negatives were added on force-majeure
  clauses (D3 c20, T1 c19, T4 c38 — a party "is not liable for
  delay" but no party covers the other's loss).
- **IP-01 additions.** Added on D3 c10, T3 c23 and T5 c22 (§5).
- **LP-03 additions.** Added on D3 c17, D3 c18 and D5 c25 (§5).
- **Support shortfalls fixed by appending clauses** (no target
  weakened): T2 + payment clause 12.2 (c24) and courts clause
  12.3 (c25, Sydney courts — HN GL); T6 + termination clause
  14.3 (c37, "has the right to terminate … 60 days written
  notice" — TR-01 positive, and the CoC-02 pair updated [c20, c18]
  to [c20, c37] since it is now the last termination clause); D1 +
  notices clause 12.2 (c17, HN LP); D2 + notices clause 10.2
  (c18, HN LP). LP-01 firing pairs added: D6 clause 10.3 (c21,
  "notify within 7 days") + LP-01 [c19, c21]; T4 clause 12.4 (c37)
  + LP-01 [c35, c37].
- **Hard-negative / annotation collisions.** The generator rejects
  an HN whose clause is in any same-category positive (pair members
  included). Collisions fixed: D3 HN LC [2]→[3] (levy clause); T2
  HN PT [6]→[23] (new appended payment clause); T3 HN LC [12]→[14]
  (capped indemnity); T6 HN GL [26]→[28] (second dispute clause;
  the old note mislabelled clause 26 as a governing-law clause).
- **Editing incident (lesson).** An edit for T1's new clause first
  landed in D1 (an identical costs-clause anchor matched three
  locations; the first occurrence was replaced). It was removed from
  D1 and re-added to T1 with a contract-distinctive anchor. Every
  multi-match edit after that was verified to have landed in the
  intended contract.

## 12. Manifest schema and harness

Top level: `dataset_version: "m3b-r1-eval-1"`, `generator_version:
"1.0"`, `taxonomy_version: "0.2"`, `rubric_version: "0.1"`,
`rule_set_version: "m3b-rules-2"` (the version evaluated against, for
reference only), `schema_version: "0.2"`, `dataset_status` (dev =
development, test = untouched final evaluation material), `splits`
(contract ids per split), `contracts` (keyed by contract id),
`dataset_hash`.

Per contract: `id`, `filename`, `sha256`, `document_text_sha256`,
`split`, `contract_type`, `kind` (`pdf` / `docx`),
`numbering_scheme`, `size_bytes`, `page_count`, `clauses[]`,
`risk_annotations[]`, `hard_negatives[]`, `coverage_gaps[]`,
`upstream_errors[]`.

Per clause: `id`, `label`, `start_char`, `end_char`, `start_page`,
`end_page`, `expected_text`, `clause_number` (authored; null for the
two unnumbered-heading contracts), `heading` (section title for the
first clause in a section, null otherwise), `ambiguous` (bool),
`segmented_label` (the real `m2c-rules-1` label, recorded
observationally), `segmented_confidence`.

Per risk annotation: `id` (`{contract}-r{nn}`), `category`,
`clause_ids` (1–3 manifest clause ids; for cross-clause rules the
SET of clause ids), `severity` (one of critical / high / medium /
low / informational / unrated), `note` (why this category applies),
`rival` (the rival category considered, or null).

Per hard negative: `clause_id`, `category`, `note` (why gold says
no candidate, so the evaluator can classify false positives as
deliberate-hard-negative hits vs accidental).

Per coverage gap: `rule`, `note`.

Per upstream error: `clause_id`, `gold_label`, `segmented_label`
(the actual wrong label, observed on the real segmenter), `note`.

Harness: `test_m3b_r1_evaluation.py` runs the gold level (rules
against gold clause labels) and the end-to-end level (real
`parse_document` → real `segment_version` → real `run_analysis`)
for DEV ungated and for TEST behind `PACTSCOPE_RUN_M3B_R1_EVAL=1`,
plus the stale-after-resegmentation, forged-reference,
cross-tenant, zero-incorrectly-verified-refs and abstention
scenario tests, and `test_no_m2_or_m3b_corpora_used`. Deterministic
UUID namespace `EVAL_NS = 5b3b0000-0000-4000-8000-0000000000f2`
(differs from M3-B's `...f1`). Gold clause boundaries come from the
manifest's authored `clause_number` / `heading` directly, with
expected spans as character offsets into the version-level
concatenated text (the `join_pages()` convention).

## 13. Limitations

- TEST is untouched final evaluation material. The coordinator runs
  the gate; this workstream never ran TEST and never set the gate
  variable.
- DEV end-to-end recall is limited by upstream segmentation (§7.2,
  §9.2), not by the rules: 15 of 16 FNs and 5 of 10 FPs are
  upstream-error. AR and LP end-to-end recall on DEV are not
  representative of rule quality.
- The CoC-01 adjacency gap and the IP-01 pre-existing-material gap
  are rule gaps visible at gold level (DEV gold CoC FDP 0.400, IP
  FDP 0.111). They are the fix round's targets, not gold errors.
- The D3 critical LC-04 triple fires at gold level but not
  end-to-end (the single rule-error FN) — the cap/indemnity/fees
  interaction is sensitive to the segmented clause set.
- Severity disagreements (3 at each level) are all gold-low vs
  emitted-high on CoC-03/AR-03 keys where a higher-severity rule
  fires on the same span.
- No legal validation of the taxonomy (provisional v0.2, D-10
  deferred). Gold follows the design's written triggers; where the
  design is silent, the convention is recorded in §5, not asserted
  as law.
- Synthetic data only. No real contracts, no real client data, no
  new dependencies (stdlib + pinned reportlab / python-docx for
  fixture generation, test-only).
