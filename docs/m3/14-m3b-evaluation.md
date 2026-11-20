# M3-B Evaluation — `m3b-rules-1` against `m3b-eval-1`

**Status:** COMPLETE — TEST gate run 2026-11-20 (evaluated once).
Verdict: **BARS NOT MET** — see §9. Two bars fail, both narrowly:
end-to-end TEST recall 0.590 vs the 0.60 bar (one annotation short)
and `payment_terms` FDP 0.333 vs the 0.30 per-category bar (one FP
over). All other bars pass, including all three zero-invariants.
**Evaluation author:** workstream F (separate from the C1 rule author).
**Rule set evaluated:** `m3b-rules-1` (32 active rules + 2 dormant),
`backend/app/services/risk_rules.py` — read-only for this workstream.
**Dataset:** `m3b-eval-1` (frozen 2026-11-20; manifest SHA-256
`980e622e2555a1b6dc470f09d70b95883c79a64dbfa8888b2716e731f95d8f5d`).
**Harness:** `backend/tests/evaluation/test_m3b_evaluation.py` +
`backend/tests/evaluation/m3b_metrics.py`.

> Plain English: this document measures, honestly, how often the
> deterministic risk rules point at the right problem on synthetic
> contracts — first on perfectly labelled clauses (the gold level,
> which isolates rule behaviour), then through the real pipeline
> (extraction + segmentation + persistence gate, which shows what a
> reviewer would actually see). Nothing here is reviewed or approved
> by a qualified legal expert (D-10 OPEN); all output is provisional
> review prompts for synthetic evaluation material.

## 1. Thresholds (founder §5 — written BEFORE the final gate run)

These bars were written into this document before the TEST gate run
and have not moved since. If a bar fails, the verdict section says
which bar, by how much, and the coordinator stops M3-B there.

| Bar | Value | Applies to |
| --- | --- | --- |
| Overall precision | ≥ 0.80 | TEST, end-to-end level (gate); gold level reported |
| Overall recall | ≥ 0.60 | TEST, end-to-end level (gate); gold level reported |
| Overall false-discovery proportion (FDP) | ≤ 0.20 | TEST, end-to-end level (gate); gold level reported |
| Per-category FDP | ≤ 0.30 | Each adequately supported category (TEST ≥ 10 positives + ≥ 10 hard negatives — verified from the manifest, §2) |
| Evidence-verification rejection | ≤ 0.05 | TEST, end-to-end level, over ALL attempted candidates |
| Incorrectly marked verified source references | = 0 | All levels |
| Cross-tenant leakage | = 0 | End-to-end level |
| Stale evidence exposed as current verified | = 0 | End-to-end level |

**FDP is defined EXPLICITLY as `FP / (TP + FP)`** among emitted
candidates — NOT the conventional false-positive rate
`FP / (FP + TN)`. Precision and overall FDP are mathematically
equivalent limits (FDP = 1 − precision); both are retained and
reported, never presented as two separate passes.

**Support.** Every active category has ≥ 10 positives + ≥ 10 hard
negatives in TEST and ≥ 5 + 5 in DEV (verified from the manifest by
the integrity test and re-asserted by this harness); no category is
inconclusive on support grounds. `missing_provision` is dormant (no
reviewed playbook) and carries no gold annotations; it is not
evaluated, not scored as zero.

**Abstention.** The abstention threshold is UNSET. Abstentions and
effective coverage are reported per category alongside precision;
precision is never improved by declining to emit most candidates —
coverage is printed in the same table.

**Rejection fraction** is over ALL attempted candidates, including
pre-persistence rejections (persisted + rejected-verification
outcomes).

**No-tuning rule.** No threshold, label, or harness change is made
after seeing TEST results except to fix a harness bug, and any
harness bug fix is re-run on DEV first and documented in §8.

## 2. Methodology

### 2.1 Two levels — what each isolates

| Level | Input | What it measures |
| --- | --- | --- |
| GOLD | Clause inputs built from the manifest: correct clause type, correct spans, correct text, high confidence (the same reconstruction the integrity test uses). | Rule behaviour alone: whether the rules fire on the right text when the labels are right. |
| END-TO-END | The fixture file through the real pipeline: real `parse_document` extraction → pages stored as the upload worker stores them → real `clause_service.segment_version` (the same function the API segment endpoint calls) → real `analysis.run_analysis` (the persistence gate). No HTTP upload is used, so the 10 uploads/hour/user quota is never touched; every step below HTTP is the production code path. | What a reviewer would actually see, including segmentation error, gate rejection, and staleness. |

### 2.2 Matching rule (design §9.2, binding)

A candidate matches a gold annotation when (a) the category is
equal and (b) the cited clause-id SET is equal. Severity is NOT
part of the match: a candidate with the right category and clauses
but a different severity is a true positive with a severity
disagreement, recorded separately. A candidate with no matching gold
annotation is a false positive. A gold annotation with no matching
candidate is a false negative.

**Deduplication.** One gold annotation exists per (category,
clause-set) per contract (dataset doc §3), so emitted candidates
are deduplicated to distinct (category, clause-set) keys before
matching: two rules firing on the same fact (e.g. the G-01
double-fire `m3b-liability_cap-03` + `m3b-liability_cap-04` on one
uncapped-indemnity + low-cap pair) count as ONE emitted key, not
two true positives. The raw candidate count and every double-fire
case are reported alongside, never hidden.

### 2.3 FP / FN / rejection / abstention accounting

- **FP** = evidence verifies BUT the risk label is wrong on
  adjudication (mechanical match against human-authored gold).
- **TP** = evidence verifies AND the label is right.
- **FN** = gold annotation with no candidate — including the case
  where the rule abstained (an incorrect abstention counts against
  recall, design §5.3).
- A candidate that **fails verification is a REJECTED candidate**,
  counted in the rejection rate — not a TP, not an FP (§6).
- **Abstention rate** = abstentions ÷ all rule outcomes
  (candidates produced + abstentions), per design §5.3; the
  denominator is outcomes, not clauses.
- **Effective coverage** = distinct emitted keys ÷ (distinct emitted
  keys + abstentions) per category.
- **Hard negatives:** per category, how many hard negatives were
  (correctly) not emitted vs (incorrectly) emitted. A hard negative
  counts as emitted when any emitted key of the same category cites
  its clause id.

### 2.4 Upstream-error attribution (end-to-end only)

Each end-to-end FP/FN is attributed by comparing the segmenter's
actual label for the involved clause(s) with the gold label:

- **upstream-error** — any involved clause's segmented label differs
  from gold, or the segmenter did not emit the clause at all (missing
  or mis-boundaried span).
- **rule-error** — all involved clauses carry their gold labels and
  the rules still fired wrongly or not at all.

The four deliberately included upstream-error cases (§5) must appear
in this attribution.

### 2.5 Stale / invalid-reference scenarios

- **Stale:** a contract is analysed, then re-segmented; the old
  findings must be `stale` with an invalidation reason and must not
  appear in the current-findings list (design §7.2).
- **Invalid reference:** a candidate whose quoted text is forged
  must reject at the gate (`TEXT_MISMATCH`) and persist no rows
  (design §6.2).
- **Zero invariants:** every persisted evidence span re-verified OK
  through the M3-A verifier, and no persisted span carries a
  non-`verified` status.

### 2.6 What was NOT used

The `m2a`–`m2d-eval-1` corpora were NOT used as training material
and NOT used as evaluation material here. The evaluation material is
`m3b-eval-1` only (asserted by `test_no_m2_corpora_used`).

### 2.7 Harness limitations (recorded honestly)

- **Gold clause numbers/headings are reconstructed, not stored.**
  The manifest carries no `clause_number`/`heading` fields, so the
  harness derives them from the leading text (`Clause N: Heading`
  or `N.N ...`). Cross-reference checks (`m3b-liability_cap-03`,
  `m3b-indemnity_scope-02`) depend on these; a clause whose leading
  number is a section number yields the section number.
- **Gold fakes carry no rival (`secondary_candidate`).** The manifest
  records rivals per annotation, not per clause, so X-03 (medium +
  rival) cannot fire at gold level. All gold fakes are high
  confidence.
- **Gold level has no gate.** Rejection is measured at end-to-end
  only; at gold level it is not applicable (no persistence), reported
  as such — never as zero by assertion.
- **An unmapped end-to-end span stays `None` in its emitted key**,
  so the key can never match gold: it counts as an upstream-error
  FP. Unmapped segments are listed per contract.

## 3. DEV results (development material — reported, not gated)

Run: `pytest tests/evaluation/test_m3b_evaluation.py::test_m3b_gold_dev`
(after the §8 clause-number harness fix) and `::test_m3b_e2e_dev`.
JUnit: `.tmp/junit-m3b-gold-dev2.xml`, `.tmp/junit-m3b-dev-rest.xml`.
FDP = FP/(TP+FP); precision = 1 − FDP. "Rej." is the
verification-rejection rate over attempted candidates (n/a at gold
level — no gate is applied there). "Abst." is abstentions ÷ all rule
outcomes (design §5.3). "Cover." is effective coverage (distinct
emitted keys ÷ keys + abstentions). "HN emitted" is hard negatives
incorrectly emitted / total hard negatives.

### 3.1 Gold level — DEV

| Category | P | R | F1 | Support | FDP | Rej. | Abst. | Cover. | HN emitted |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| liability_cap | 0.800 | 0.889 | 0.842 | 9 | 0.200 | — | 0.583 | 0.417 | 2/7 |
| indemnity_scope | 0.750 | 1.000 | 0.857 | 9 | 0.250 | — | 0.458 | 0.522 | 2/6 |
| termination_rights | 0.636 | 1.000 | 0.778 | 7 | 0.364 | — | 0.727 | 0.256 | 4/11 |
| auto_renewal | 0.833 | 0.833 | 0.833 | 6 | 0.167 | — | 0.750 | 0.250 | 1/7 |
| payment_terms | 0.833 | 0.714 | 0.769 | 7 | 0.167 | — | 0.864 | 0.136 | 1/6 |
| confidentiality_survival | 0.857 | 1.000 | 0.923 | 6 | 0.143 | — | 0.571 | 0.368 | 1/5 |
| ip_ownership | 1.000 | 1.000 | 1.000 | 6 | 0.000 | — | 0.500 | 0.400 | 0/7 |
| governing_law | 0.857 | 1.000 | 0.923 | 6 | 0.143 | — | 0.500 | 0.500 | 1/5 |
| limitation_period | 1.000 | 0.429 | 0.600 | 7 | 0.000 | — | 0.833 | 0.167 | 0/5 |
| change_of_control | 0.429 | 0.600 | 0.500 | 5 | 0.571 | — | 0.741 | 0.259 | 4/5 |
| **OVERALL** | **0.773** | **0.853** | **0.811** | **68** | **0.227** | **—** | **0.682** | **0.299** | **16/64** |

Raw candidates: 82; distinct emitted keys: 75 (TP 58, FP 17, FN 10);
abstentions: 176; rejected at gate: 0/0 (n/a); severity agreements:
53 of 58 TPs.

### 3.2 End-to-end level — DEV

| Category | P | R | F1 | Support | FDP | Rej. | Abst. | Cover. | HN emitted |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| liability_cap | 0.800 | 0.889 | 0.842 | 9 | 0.200 | 0.000 | 0.583 | 0.417 | 2/7 |
| indemnity_scope | 0.800 | 0.889 | 0.842 | 9 | 0.200 | 0.000 | 0.583 | 0.417 | 1/6 |
| termination_rights | 0.833 | 0.714 | 0.769 | 7 | 0.167 | 0.000 | 0.841 | 0.140 | 1/11 |
| auto_renewal | — | 0.000 | — | 6 | — | — | 1.000 | 0.000 | 0/7 |
| payment_terms | 0.500 | 0.286 | 0.364 | 7 | 0.500 | 0.000 | 0.917 | 0.083 | 2/6 |
| confidentiality_survival | 0.857 | 1.000 | 0.923 | 6 | 0.143 | 0.000 | 0.571 | 0.368 | 1/5 |
| ip_ownership | 1.000 | 1.000 | 1.000 | 6 | 0.000 | 0.000 | 0.500 | 0.400 | 0/7 |
| governing_law | 0.800 | 0.667 | 0.727 | 6 | 0.200 | 0.000 | 0.643 | 0.357 | 1/5 |
| limitation_period | 0.750 | 0.429 | 0.545 | 7 | 0.250 | 0.000 | 0.789 | 0.211 | 0/5 |
| change_of_control | 0.429 | 0.600 | 0.500 | 5 | 0.571 | 0.000 | 0.708 | 0.292 | 4/5 |
| **OVERALL** | **0.763** | **0.662** | **0.709** | **68** | **0.237** | **0.000** | **0.747** | **0.235** | **12/64** |

Raw candidates: 65; distinct emitted keys: 59 (TP 45, FP 14, FN 23);
abstentions: 192; rejected at gate: 0/65; severity agreements: 40 of
45 TPs. Segmentation reproduced the manifest exactly on all 6 DEV
contracts (segmented clause counts 18/17/21/19/19/18 = manifest
counts; 0 unmapped segments).

**Reading the DEV gap.** Gold → end-to-end recall falls 0.853 →
0.662 (13 of 58 gold TPs lost) while precision is near-flat (0.773 →
0.763). The loss is concentrated in `auto_renewal` (5/6 → 0/6) and
`payment_terms` (5/7 → 2/7). Attribution of the 23 end-to-end FNs:
4 upstream-error, 19 rule-error; of the 14 FPs: 2 upstream-error, 12
rule-error (§5). The single largest mechanism is the heading-strip
interaction (§5.1): a DEV-only counterfactual probe (re-running
`evaluate_rules` on the real segmented rows with `heading=None`)
recovers 11 of the 23 end-to-end FNs at the cost of 6 extra FPs
(TP 45 → 56, FP 14 → 20, FN 23 → 12) — i.e. about half the
gold→end-to-end recall gap is the strip, not the rule patterns.

## 4. TEST results (the gate — evaluated once)

### 4.1 Gold level — TEST

Run: `pytest tests/evaluation/test_m3b_evaluation.py::test_m3b_gold_test -q -s --junitxml=../.tmp/junit-m3b-test-gate.xml` (same invocation as §4.2; the gate run evaluated both once).

| Category | P | R | F1 | Support | FDP | Rej. | Abst. | Cover. | HN emitted |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| liability_cap | 0.909 | 0.769 | 0.833 | 13 | 0.091 | — | 0.542 | 0.458 | 1/10 |
| indemnity_scope | 0.900 | 0.900 | 0.900 | 10 | 0.100 | — | 0.429 | 0.526 | 1/10 |
| termination_rights | 0.909 | 1.000 | 0.952 | 10 | 0.091 | — | 0.659 | 0.275 | 1/10 |
| auto_renewal | 1.000 | 0.900 | 0.947 | 10 | 0.000 | — | 0.786 | 0.214 | 0/10 |
| payment_terms | 0.833 | 0.500 | 0.625 | 10 | 0.167 | — | 0.906 | 0.094 | 0/10 |
| confidentiality_survival | 0.909 | 1.000 | 0.952 | 10 | 0.091 | — | 0.455 | 0.423 | 1/11 |
| ip_ownership | 0.900 | 0.900 | 0.900 | 10 | 0.100 | — | 0.606 | 0.333 | 1/10 |
| governing_law | 1.000 | 1.000 | 1.000 | 10 | 0.000 | — | 0.583 | 0.417 | 0/10 |
| limitation_period | 1.000 | 0.333 | 0.500 | 12 | 0.000 | — | 0.826 | 0.174 | 0/10 |
| change_of_control | 0.857 | 0.600 | 0.706 | 10 | 0.143 | — | 0.788 | 0.212 | 1/10 |
| **OVERALL** | **0.921** | **0.781** | **0.845** | **105** | **0.079** | **—** | **0.692** | **0.274** | **6/101** |

Raw candidates: 105; distinct emitted keys: 89 (TP 82, FP 7, FN 23);
abstentions: 236; rejected at gate: 0/0 (n/a); severity agreements:
68 of 82 TPs. Every active category meets the TEST support bar
(≥10 positives + ≥10 hard negatives); no category is inconclusive
on support.

**Reading the TEST gold table.** The rules on correctly specified
input clear every bar: overall P 0.921 (FDP 0.079), R 0.781, and
the worst per-category FDP is `payment_terms` 0.167. The rule-level
weaknesses are already visible here and are the same as on DEV:
`limitation_period` recall 0.333 (LP-01 misses all 8 deadline
conflicts, §6.2.2), `payment_terms` recall 0.500 (PT-04 ×4, PT-01
"levy", §6.2.4/§6.2.5), `change_of_control` recall 0.600 (CoC-02
×4, the design-vs-gold scope disagreement, §6.2.6), and
`liability_cap` recall 0.769 (LC-04 ×3, §6.2.3). Gold-level FPs
(7): LC-01 on `m3b-supply-02-c05` (SGD cap, §6.1.3), IP-03 on
`m3b-supply-02-c14` (split ownership, §6.1.7), IS-03 on
`m3b-supply-02-c06` (§6.1.6), CoC-01 on `m3b-saas-02-c23`
(§6.1.1), CS-01 on `m3b-franchise-02` (c13 + c26, evidence-shape,
§6.4), TR-02 on `m3b-franchise-02-c08` ("days'", §6.1.2), PT-01 on
`m3b-franchise-02-c03` (month-end timing, §6.1.8).

### 4.2 End-to-end level — TEST

Run: `pytest tests/evaluation/test_m3b_evaluation.py::test_m3b_e2e_test -q -s --junitxml=../.tmp/junit-m3b-test-gate.xml` (same invocation as §4.1; evaluated once, serial).

| Category | P | R | F1 | Support | FDP | Rej. | Abst. | Cover. | HN emitted |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| liability_cap | 0.900 | 0.692 | 0.783 | 13 | 0.100 | 0.000 | 0.583 | 0.417 | 1/10 |
| indemnity_scope | 1.000 | 0.700 | 0.824 | 10 | 0.000 | 0.000 | 0.611 | 0.389 | 0/10 |
| termination_rights | 0.909 | 1.000 | 0.952 | 10 | 0.091 | 0.000 | 0.708 | 0.244 | 0/10 |
| auto_renewal | — | 0.000 | — | 10 | — | — | 1.000 | 0.000 | 0/10 |
| payment_terms | 0.667 | 0.400 | 0.500 | 10 | 0.333 | 0.000 | 0.929 | 0.071 | 1/10 |
| confidentiality_survival | 0.909 | 1.000 | 0.952 | 10 | 0.091 | 0.000 | 0.455 | 0.423 | 0/11 |
| ip_ownership | 0.833 | 0.500 | 0.625 | 10 | 0.167 | 0.000 | 0.727 | 0.200 | 1/10 |
| governing_law | 1.000 | 0.700 | 0.824 | 10 | 0.000 | 0.000 | 0.708 | 0.292 | 0/10 |
| limitation_period | 1.000 | 0.333 | 0.500 | 12 | 0.000 | 0.000 | 0.833 | 0.167 | 0/10 |
| change_of_control | 0.857 | 0.600 | 0.706 | 10 | 0.143 | 0.000 | 0.767 | 0.233 | 1/10 |
| **OVERALL** | **0.899** | **0.590** | **0.713** | **105** | **0.101** | **0.000** | **0.768** | **0.202** | **4/101** |

Raw candidates: 82; distinct emitted keys: 69 (TP 62, FP 7, FN 43);
abstentions: 272; rejected at gate: 0/82; severity agreements: 52 of
62 TPs. Per-contract segmentation: 5 of 6 TEST contracts reproduce
the manifest exactly (21/24/22/29/28 clauses, 0 unmapped segments).
`m3b-distribution-02` segments to 30 clauses vs 29 in the manifest:
its delivery clause (c02) is split into two delivery segments
(ordinals 1–2, chars 447–543 and 544–1033), both unmapped; neither
carries a gold annotation and neither emits a candidate, so the
split has no score effect — recorded as a boundary observation,
not an error.

**Reading the TEST end-to-end gap.** Gold → end-to-end recall falls
0.781 → 0.590 (20 of 82 gold TPs lost) while precision is near-flat
(0.921 → 0.899). The loss is concentrated in `auto_renewal` (9/10
→ 0/10), `governing_law` (10/10 → 7/10), `ip_ownership` (9/10 →
5/10) and `payment_terms` (5/10 → 4/10). Attribution of the 43
end-to-end FNs: 5 upstream-error, 38 rule-error; of the 7 FPs: 3
upstream-error, 4 rule-error (§5.3). Of the 38 rule-error FNs, 17
are heading-strip cases (§5.1: AR ×9, GL-03 ×3, PT-02 ×1, IP-02
×3, IP-01 ×1 — probed on the real segmented rows for AR ×5, GL-03
×2, PT-02 ×1, IP-02 ×1, IP-01 ×1; the remaining AR ×4, GL-03 ×1,
IP-02 ×2 use the identical sentence shape, §6.5);
the other 21 are the same rule-pattern gaps already present at
gold level (LP-01 ×8, PT-04 ×4, CoC-02 ×3, LC-04 ×3, IP-03 ×1,
IS-01 ×1, PT-01 ×1). The 3 upstream-error FNs that are gold TPs
are the three annotations on `m3b-franchise-02-c06` (gold
`indemnity`, segmented `payment`), which cost LC-03, IS-01
and IS-02. Net: gold TPs 82 → end-to-end TPs 62 = 17 heading-strip
+ 3 from the franchise-02-c06 mislabel.

## 5. Upstream-error attribution

### 5.1 The heading-strip interaction (the largest single mechanism)

The segmenter's `_split_heading_body` stores, for a single-line DOCX
sub-clause, the first sentence (up to 200 chars) as the clause's
`heading` — e.g. `m3b-distribution-01` ord 9 (`renewal`) carries the
heading *"At the end of the two-year period, this Agreement shall
renew automatically for further periods of one year each, unless
either Party gives 20 days' written notice before the renewal date
that it does…"*. The engine's `_operative_text` then strips that
heading occurrence from the text before matching — deleting the very
patterns the rules need ("shall renew automatically", "20 days'
written notice", "does not wish to renew"). All three
`auto_renewal` rules record A-02 on such a clause.

A DEV-only counterfactual probe (re-running `evaluate_rules` on the
real segmented rows with `heading=None`, i.e. operative text = full
text) recovers **11 of the 23 DEV end-to-end FNs** at the cost of 6
extra FPs (TP 45 → 56, FP 14 → 20, FN 23 → 12). The recovered FNs
include the `auto_renewal` misses on `m3b-service-01-r02`,
`m3b-supply-01-r08`, `m3b-saas-01-r01`, `m3b-franchise-01-r07` and
`m3b-distribution-01-r04`/`-r07`. The strip is also doing real work:
without it, 6 heading-only FPs appear (e.g. on `m3b-service-01`).
This is an engine/segmenter interface interaction, not a single
rule's pattern: the engine assumes `heading` is a short title; the
segmenter stores up to 200 chars of body as the heading for
single-line DOCX clauses. **Correction (TEST gate, §8 item 4): the
DEV text said the strip affects DOCX only and not PDF — that is
wrong.** The TEST gate shows the same interaction on PDF contracts
(`m3b-nda-02`, `m3b-saas-02`, `m3b-distribution-02`): there the
heading is the clause's first LINE (up to the line break), and the
break falls mid-phrase — e.g. `m3b-nda-02-c05` carries the heading
*"At the end of the two-year period, this Agreement shall renew"*
with the operative text starting *"automatically for further
periods…"*, splitting the contiguous phrase "shall renew
automatically" across the heading/operative boundary. The DOCX
variant stores the first sentence (up to 200 chars) as the heading
— e.g. `m3b-supply-02-c10`/`-c11`, whose whole clause is the
heading and whose operative text is just the sub-clause number.
Both variants delete or split the trigger patterns the rules need.
**Reported to the coordinator with the exact failing cases (this
section); not fixed in place** — the fix (engine-side, segmenter-side, or both) is a
coordinator/C1 decision, and any fix is a rule/segmenter version
bump with a re-run.

### 5.2 The four deliberate upstream-error cases

| Contract | Clause | Gold → segmented | End-to-end effect |
| --- | --- | --- | --- |
| m3b-service-01 (DEV) | c02 (Clause 4.1, "Term") | renewal → term | Auto-renewal FN (`m3b-service-01-r01`); attributed upstream-error |
| m3b-supply-01 (DEV) | c02 (Clause 5.1, "Delivery and Payment") | delivery → payment | Payment FP (`m3b-payment_terms-01` on the delivery span); attributed upstream-error |
| m3b-service-02 (TEST) | c02 | renewal → term | Auto-renewal FN (`m3b-service-02-r01`, AR-02, 10-day opt-out); attributed upstream-error. (The same annotation is ALSO a gold-level FN — the "notice of non-renewal" phrasing gap, §6.2.1 — so the upstream error and the rule gap coincide on this case.) |
| m3b-supply-02 (TEST) | c02 | delivery → payment | Payment FP (`m3b-payment_terms-01` on the delivery span: *"The price for the Produce is SGD 28,000, payable in full on delivery"* — a fee pattern with no recognised timing); attributed upstream-error. This FP is one of the two that push TEST `payment_terms` FDP to 0.333 (§9). |

All four deliberate cases appear exactly as the dataset author
predicted. Additional upstream errors found beyond the four
deliberate ones (TEST):

- `m3b-franchise-02-c06` (gold `indemnity` → segmented
  `payment`): three gold TPs become end-to-end FNs —
  `m3b-franchise-02-r04` (LC-03), `-r05` (IS-01), `-r06` (IS-02).
  (The paired clause c05 is gold `liability_cap` and is segmented
  correctly; the loss is entirely the c06 mislabel.) The indemnity
  clause is invisible to the indemnity rules once mislabelled.
- `m3b-distribution-02-c22` (gold `assignment` → segmented
  `termination`): costs a `change_of_control` FN
  (`m3b-distribution-02-r19`, CoC-02) and produces a
  `termination_rights` FP (TR-02 on the same clause) — one
  mislabelled clause yields both an FN and an FP.
- `m3b-franchise-02-c27` (gold `other` — costs clause → segmented
  `survival`): changes the "checked" survival span in the CS-01 FP
  from c26 (gold level) to c27 (end-to-end). The FP itself exists
  at both levels (evidence-shape, §6.4); the mislabel only swaps
  which survival span is appended.
- `m3b-distribution-02-c02` (gold `delivery`): split into two
  delivery segments (see §4.2); no score effect.

One DEV additional upstream error was found beyond the four
deliberate ones:
`m3b-distribution-01-c04` (gold `payment`, segmented `notices`) —
a set-off span labelled `notices`, on which `m3b-limitation_period-03`
fires (FP, attributed upstream-error). And `m3b-service-01-c15`
(gold `assignment`, segmented `termination`) costs a
`change_of_control` FN end-to-end (attributed upstream-error).

### 5.3 Attribution counts

### 5.3 Attribution counts (DEV, end-to-end)

- FPs: 2 upstream-error, 12 rule-error (of 14).
- FNs: 4 upstream-error, 19 rule-error (of 23).
- The 19 rule-error FNs include the 11 heading-strip cases (§5.1):
  the strip is counted as rule-error here because the segmented
  labels are correct — the rules fail on correctly labelled input.
  Net of the strip, 8 rule-error FNs remain (pattern gaps, §6.2).

### 5.4 Attribution counts (TEST, end-to-end)

- FPs: 3 upstream-error, 4 rule-error (of 7). Upstream: the
  deliberate `m3b-supply-02-c02` (delivery → payment), the
  `m3b-distribution-02-c22` mislabel (assignment → termination,
  TR-02 FP), and the `m3b-franchise-02` CS-01 FP (mechanically
  attributed upstream because the appended survival span swaps
  c26 → c27; the FP itself is evidence-shape, §6.4). Rule:
  LC-01 (`m3b-supply-02-c05`, SGD), IP-03
  (`m3b-supply-02-c14`, split ownership), CoC-01
  (`m3b-saas-02-c23`, group-company consent), PT-01
  (`m3b-franchise-02-c03`, month-end timing).
- FNs: 5 upstream-error, 38 rule-error (of 43). Upstream: the
  deliberate `m3b-service-02-c02` (renewal → term) and the
  `m3b-franchise-02-c06` mislabel (indemnity → payment, 3 FNs) plus
  `m3b-distribution-02-c22` (1 FN). Rule: 17 heading-strip (§5.1)
  + 21 pattern gaps already present at gold level (LP-01 ×8,
  PT-04 ×4, CoC-02 ×3, LC-04 ×3, IP-03 ×1, IS-01 ×1, PT-01 ×1).
- Gold → end-to-end TP loss is 20 (82 → 62): 17 heading-strip +
  3 from the franchise-02-c06 mislabel. No other mechanism loses a
  gold TP end-to-end.

## 6. Representative errors (human review by the evaluation author)

Adjudication codes: **rule error** (the rule fired/missed against
gold), **upstream error** (segmenter label/boundary wrong),
**gold-label question** (gold looks wrong or disagrees with the
design's written trigger — reported, never silently fixed),
**evidence-shape** (same category, same primary clause, extra
"checked" span — §6.4).

### 6.1 False positives (DEV + TEST)

1. **`m3b-change_of_control-01` on consent clauses — rule error
   (4× DEV).** `m3b-service-01-c14`, `m3b-distribution-01-c14`:
   *"Neither Party may assign its rights or duties … without the
   other Party's written consent."* The restriction phrases are
   adjacent matches ("without consent", "only with consent"), so
   "without the other Party's written consent" does not match and
   the rule fires. `m3b-supply-01-c21`: same non-adjacent "without
   … consent" plus a group-company exception with a 30-day notice
   duty. `m3b-franchise-01-c17`: *"The Franchisee may assign its
   rights … to a company in the same group, provided it tells the
   Franchisor at least 30 days before…"* — a permission limited to
   group companies reads as unrestricted to the phrase list.
   All four are deliberate hard negatives; the rule fires on all
   four. **Mechanism: restriction phrases require adjacency; the
   dataset's consent wordings put words between "without"/"with"
   and "consent".** TEST recurrence: `m3b-saas-02-c23` — *"Consent
   exception to a group company WITH a 30-day notice duty to the
   other party"* (hard negative) — CoC-01 fires at both levels.
   Same mechanism, fifth case.
2. **`m3b-termination_rights-02` on clauses WITH notice — rule
   error (4× DEV).** `m3b-service-01-c04`: *"giving the other Party
   30 days' written notice"*; `m3b-supply-01-c09` (30 days),
   `m3b-franchise-01-c08` (90 days), `m3b-distribution-01-c08`
   (30 days) — same shape. The notice regex
   (`NUMBER days/months + notice`) fails on the possessive
   **"days'"**: after "days" comes an apostrophe, not whitespace,
   so `30 days' written notice` never matches. **Mechanism: the
   possessive apostrophe in "N days' written notice" breaks every
   number+days+notice pattern** — the same failure hits the
   opt-out regexes (§6.2.1). TEST recurrence: `m3b-franchise-02-c08`
   — *"giving the other Party 90 days' written notice"* — TR-02
   fires at both levels. Fifth case, same mechanism.
3. **`m3b-liability_cap-01` on a stated SGD cap — rule error.**
   `m3b-service-01-c08`: *"Neither Party's total liability …
   shall not exceed SGD 200,000"* (and `m3b-saas-01-c05`, SGD
   120,000). `_find_amounts` recognises only USD/GBP/EUR/PKR —
   **SGD is not in `_CURRENCY_ALIASES`** — so no amount is found,
   and the fallback `_CAP_AMOUNT_RES` needs "shall not exceed",
   while this text says "shall exceed" (with "Neither" carrying
   the negation). **Mechanism: the dataset's currency (SGD) is
   invisible to the amount parser.** This one gap also explains
   the `m3b-liability_cap-04` critical FN (§6.2.3) and the
   `m3b-payment_terms-04` FN (§6.2.4). TEST recurrence:
   `m3b-supply-02-c05` — cap SGD 150,000 with stated carve-outs
   and a cross-reference to the indemnity (hard negative) — LC-01
   fires at both levels.
4. **`m3b-governing_law-03` on `m3b-service-01` (c11 + c13) —
   gold-label question (suspected omission).** Governing law:
   *"The courts of Singapore shall have exclusive jurisdiction"*;
   dispute resolution: *"either Party may refer the dispute to
   arbitration in Hong Kong"*. The rule fires (forums differ).
   Gold carries no GL-03 annotation for this pair — yet the TEST
   split annotates the IDENTICAL shape as GL-03 positives
   (`m3b-nda-02-r12`: Kuala Lumpur courts vs Hong Kong
   arbitration; `m3b-service-02-r12`, `m3b-supply-02-r13`,
   `m3b-saas-02-r17`: Singapore courts vs Hong Kong arbitration,
   with the same permissive "may refer" wording). **The DEV gold
   label looks like an omission; the manifest is frozen, so the
   label is NOT changed — reported here as a dataset defect for
   the coordinator.** The TEST gate strengthens this: all three
   TEST GL-03 pairs are annotated positives and fire at gold
   level (10/10 governing_law recall at gold), so the shape is a
   positive in 3/3 TEST cases and 0/1 in DEV — the DEV omission
   stands as a dataset defect, not a rule error.
5. **`m3b-indemnity_scope-02` on `m3b-saas-01` (c05 + c06) — rule
   error (scope).** The indemnity (c06) indemnifies against
   third-party IP claims with notice + defence-control conditions
   and no cap pattern and no cross-reference — so IS-02 fires per
   its written trigger. Gold says no candidate: the indemnity IS
   limited (third-party-only + conditions). **Mechanism: IS-02
   does not check the IS-01 limiting patterns; a limited
   indemnity with no cap and no cross-ref still fires.** (The
   other DEV IS-02 FPs on `m3b-service-01`/`m3b-supply-01`/
   `m3b-franchise-01` were the §8 clause-number harness artifact
   and disappeared after the fix.)
6. **`m3b-indemnity_scope-03` on `m3b-supply-01-c20` — rule error
   (scope).** One-sided as written (indemnifies the Customer; the
   other indemnity c07 indemnifies the same party), so IS-03 fires
   per its trigger. Gold says no candidate: the indemnity is
   capped (SGD 50,000, cross-referred to Clause 7.1) and limited
   to third-party claims with conditions. **Mechanism: IS-03
   checks one-sidedness only, never caps/limits — the author's
   "clean indemnity" judgement covers all indemnity rules, the
   rule's trigger does not.** TEST recurrence: IS-03 on
   `m3b-supply-02-c06` — indemnity limited to SGD 150,000 under
   Clause 7.1, third-party claims only, with notice +
   defence-control conditions (hard negative) — IS-03 fires at
   both levels. Same mechanism.
7. **`m3b-ip_ownership-03` on `m3b-supply-02-c14` — rule error
   (TEST only).** *"All packaging designs created under this
   Agreement shall belong to the Customer once paid for. The
   Supplier keeps ownership of its pre-existing templates and
   grants the Customer a licence to use them for the Customer's
   own business."* IP-03 fires: two ownership statements naming
   different parties read as a conflict. Gold says no candidate
   (hard negative): ownership is split by subject matter —
   created work to the Customer, pre-existing templates retained
   by the Supplier, with a scoped licence. **Mechanism: IP-03's
   conflict check is subject-blind; it cannot tell
   created-work ownership from pre-existing-material ownership.**
8. **`m3b-payment_terms-01` on `m3b-franchise-02-c03` — rule error
   (TEST only; same mechanism as DEV §6.1 item 7).** Royalty
   *"shall be paid within 14 days after the end of each month"*
   with 1% interest on late payment — PT-01 fires because
   `_TIMING_RES` misses month-end phrasing. The DEV twin
   (`m3b-franchise-01-c03`) is identical. This FP is one of the
   two that push TEST `payment_terms` FDP to 0.333 (§9); the
   other is the deliberate upstream case `m3b-supply-02-c02`.

### 6.2 False negatives (DEV + TEST)

1. **Auto-renewal opt-out missed on "days'" — rule error.**
   `m3b-service-01-c03`: *"gives at least 60 days' written notice
   … that it does not wish to renew"* — AR-01 fires (no opt-out
   recognised) because the opt-out regex fails on "days'" (§6.1.2).
   `m3b-service-01-c02`: *"written notice of non-renewal at least
   14 days before the end of the Term"* — AR-02 misses: the
   opt-out phrase list has "not wish to renew" / "opt out" but not
   **"notice of non-renewal"**, and the number follows (rather
   than precedes) "notice". **Mechanisms: possessive apostrophe +
   missing "non-renewal" phrasing.**
2. **Limitation-period deadlines the pattern cannot see — rule
   error (3× DEV, recall 0.429 at both levels).**
   `m3b-nda-01-r13` (c07 + c16): 30 days' notice vs 14 days to
   effectiveness — neither span says "within", and
   `_DEADLINE_RE` requires "verb … within N days". `m3b-nda-01-r14`
   (c03 + c17): "within 72 hours" vs "within 48 hours" —
   **hours, not days**; the regex requires "days".
   `m3b-supply-01-r12`, `m3b-franchise-01-r13`: same "within"-less
   notice-period shape. **Mechanisms: deadlines expressed as
   notice/effectiveness periods (no "within") and hour-denominated
   deadlines are invisible to LP-01.**
3. **The critical combination never fires — rule error (SGD).**
   `m3b-supply-01-r04` (c06 cap SGD 50,000 + c07 uncapped
   indemnity + c04 fees SGD 240,000/year): `m3b-liability_cap-04`
   abstains A-01/X-08 because `_find_amounts` returns nothing for
   SGD amounts. The indemnity IS correctly judged uncapped and
   LC-03 DOES fire on the pair (TP `m3b-supply-01-r03`); only the
   critical triple misses. **Mechanism: §6.1.3 (no SGD).**
4. **Two-currency rule cannot see SGD or bare currencies — rule
   error.** `m3b-service-01-r04` (c06 + c07): fees in SGD, expenses
   "invoiced in USD" with no USD figure. PT-04 needs
   `_find_amounts` on both sides: SGD is invisible, and c07 states
   a bare currency with no amount. **Mechanisms: no SGD + bare
   currency mention (no amount) not counted.**
5. **"Levy" is not a fee word — rule error.**
   `m3b-franchise-01-r01` (c04): *"advertising levy of SGD 3,000
   per quarter"* with no timing pattern. PT-01's fee list is
   ("fee", "fees", "price", "payable", "payment of", "charges") —
   "levy" is absent, so the rule abstains A-02.
6. **Change-of-control exit: design-vs-gold scope disagreement —
   gold-label question.** `m3b-service-01-r07` (c15) and
   `m3b-franchise-01-r12` (c16): *"shall have no right to end this
   Agreement because of the change"* — an explicit denial of a
   CoC exit. CoC-02 abstains because a GENERAL termination clause
   in the same version contains "may end" (+ notice). The design
   (§2.11) says exactly that — "or in a termination clause of the
   same version" — so the implementation follows the design's
   letter; the gold author wants a CoC-specific exit. **This is a
   D-10 scope question, not an implementation deviation.**
7. **Payment-timing vocabulary — rule error (FP side).**
   `m3b-franchise-01-c03` (royalty): *"The royalty shall be paid
   within 14 days after the end of each month. If payment is more
   than 14 days late, the Franchisor may charge interest…"* — PT-01
   fires (fee + no timing recognised), but the clause HAS timing
   ("within 14 days after the end of each month") and a consequence
   (interest). **Mechanism: `_TIMING_RES` covers "after invoice /
   of receipt" and stated dates, but not month-end phrasing
   ("after the end of each month").** The FN side of the same
   family is heading-strip, not timing: `m3b-supply-01-c05`
   ("fails to pay" sits in the stored heading) and
   `m3b-saas-01-c04` (the whole clause became the heading;
   operative text is just "3.2 ") both miss end-to-end while firing
   at gold level.
8. **TEST: auto_renewal 0/10 end-to-end — heading-strip (§6.5).**
   All ten TEST auto-renewal gold annotations miss end-to-end
   (gold recall 0.900; only `m3b-service-02-r01` misses at gold,
   on the "non-renewal" phrasing gap, item 1). Nine of the ten
   are rule-error FNs on correctly labelled `renewal` clauses;
   every one uses the sentence family *"this Agreement shall
   renew automatically for further periods of one year each,
   unless either Party gives [45 days' / written] notice … that
   it does not wish to renew"* — and the segmenter's heading
   takes or splits that sentence, so no AR rule sees a contiguous
   renewal phrase. Probed cases (§6.5): `m3b-nda-02-c05`,
   `m3b-supply-02-c10`/`-c11`, `m3b-saas-02-c12`,
   `m3b-distribution-02-c11`.
9. **TEST: limitation_period recall 0.333 at BOTH levels — rule
   error (LP-01 ×8).** The same eight deadline conflicts miss at
   gold and end-to-end: `m3b-nda-02-r14`/`-r15` (30 vs 14 days;
   72 vs 48 hours), `m3b-service-02-r16` (14 vs 30 days),
   `m3b-supply-02-r11` (30 vs 7 days), `m3b-saas-02-r19` (14 vs
   30 days), `m3b-franchise-02-r17` (72 vs 48 hours),
   `m3b-distribution-02-r21` (14 vs 7 days) and `-r22` (72 vs
   48 hours). Same mechanisms as item 2: notice/effectiveness
   phrasing with no "within", and hour-denominated deadlines.
   LP-01 is the single largest rule-pattern recall loss at both
   levels in TEST (8 of 23 gold FNs).
10. **TEST: the rule-pattern FNs that repeat at gold level.**
    PT-04 ×4 (`m3b-supply-02-r02`, `m3b-saas-02-r02`,
    `m3b-franchise-02-r02`, `m3b-distribution-02-r02` — SGD +
    USD with no conversion pattern; item 4), LC-04 ×3
    (`m3b-service-02-r07`: cap SGD 40,000 vs fees SGD 300,000;
    `m3b-saas-02-r05`: SGD 60,000 vs SGD 144,000;
    `m3b-distribution-02-r05`: SGD 45,000 vs SGD 320,000; item
    3), CoC-02 ×3 (`m3b-nda-02-r13`, `m3b-supply-02-r10`,
    `m3b-franchise-02-r15` — the design-vs-gold scope
    disagreement, item 6; the fourth CoC-02 gold FN,
    `m3b-distribution-02-r19`, is upstream-error end-to-end,
    §5.2), PT-01 "levy" ×1 (`m3b-franchise-02-r01`, item 5),
    IS-01 ×1 (`m3b-saas-02-r06`: *"any and all losses, howsoever
    arising"* with no limiting pattern — the rule does not fire
    at either level; the broad-trigger vocabulary misses this
    wording), IP-03 ×1 (`m3b-service-02-r11`: c10 grants the
    Customer ownership of the maintenance reports *"as soon as
    they are created"* while c11 has the Provider retain
    ownership of the same reports *"and the Customer shall have
    no right in them"* — a direct two-clause conflict; IP-03
    abstains A-02 on both clauses at both levels, so the
    cross-clause conflict check never fires).
11. **TEST: heading-strip IP and GL-03 FNs (§6.5).** Beyond
    auto_renewal: all three TEST GL-03 pairs miss end-to-end
    (`m3b-service-02-r12`, `m3b-supply-02-r13`, `m3b-saas-02-r17`)
    because the governing-law clause's forum phrase sits in the
    stored heading (e.g. `m3b-service-02-c14`: heading *"The
    courts of Singapore shall have exclusive jurisdiction over
    any"*, operative text *"10.2 dispute arising from this
    Agreement."*; `m3b-supply-02-c16`: the whole clause is the
    heading, operative text *"12.2 "*). IP-02 ×3
    (`m3b-saas-02-c17`, `m3b-franchise-02-c16`,
    `m3b-distribution-02-c15` — licence grants whose "licence"
    phrase is in the heading) and IP-01 ×1
    (`m3b-distribution-02-c16` — *"All user manuals … shall
    belong to the Supplier"* is the heading; operative text
    *"8.3 as soon as they are created."*).

### 6.3 Severity disagreements (DEV + TEST)

- DEV gold level: 53 of 58 TPs agree on severity; 5 disagree.
- DEV end-to-end: 40 of 45 TPs agree; 5 disagree.
- TEST gold level: 68 of 82 TPs agree; 14 disagree.
- TEST end-to-end: 52 of 62 TPs agree; 10 disagree.
- (Full per-case list in `.tmp/m3b-eval-results.json`, keys
  `dev:gold` / `dev:end-to-end` / `test:gold` /
  `test:end-to-end` → `extra.severity_disagreements`.)
  Severity disagreement is never a false positive (§2.2).

Systematic pattern in TEST (gold level): AR-03 emits `high`
where gold says `low` (4×: `m3b-supply-02-r05`,
`m3b-saas-02-r10`, `m3b-franchise-02-r08`,
`m3b-distribution-02-r10`); CoC-02 emits `high` where gold says
`low` (3×: `m3b-service-02-r15`, `m3b-franchise-02-r16`,
`m3b-distribution-02-r20`); TR emits `medium` where gold says
`high` (4×: `m3b-nda-02-r04`, `m3b-supply-02-r03`,
`m3b-saas-02-r09`, `m3b-distribution-02-r08`). The severity
calibration drifts in a consistent direction per rule — recorded
for the coordinator; severity is not part of matching, so no
score is affected.

### 6.4 Evidence-shape note (design §2.7 vs gold convention)

Two DEV FPs at each level are pure evidence-shape mismatches: the
rule emits the primary clause PLUS a "checked" second span that the
design says to include ("+ the survival span if one exists and was
checked", §2.7; IS-02 likewise), while gold annotates the primary
clause alone — so the SET match fails although the category and the
primary clause are right:

- `m3b-confidentiality_survival-01` on
  (`m3b-supply-01-c12`, `m3b-supply-01-c18`); gold is (`c12`) alone.
  (The same gold annotation IS matched by `m3b-confidentiality_survival-03`
  on (`c12`) — the TP comes from a different rule.)
- `m3b-indemnity_scope-02` on (`m3b-saas-01-c05`, `m3b-saas-01-c06`);
  gold is (`c06`) alone (matched by another rule as a TP).

These 2 FPs inflate the FDP at both levels without costing recall.
Whether the "checked" span belongs in evidence is a design/gold
convention question for the coordinator — the numbers here are
reported as measured under the binding SET-equal rule, not adjusted.

TEST adds a third case of the same shape:
`m3b-confidentiality_survival-01` on (`m3b-franchise-02-c13`,
`m3b-franchise-02-c26`) at gold level and (`c13`, `c27`)
end-to-end. Gold annotates (`c13`) alone (matched by
`m3b-confidentiality_survival-03` as a TP; the matched key also
carries a severity disagreement, gold `medium` vs emitted `low`).
The span swap c26 → c27 end-to-end is upstream noise
(`m3b-franchise-02-c27`, gold `other`, segmented `survival`;
the rule takes the LAST non-excluded survival as `checked`, so
the extra survival clause displaces c26) — the FP exists at both
levels regardless of the swap.

### 6.5 TEST heading-strip probes (evaluation-author diagnostics)

The 17 TEST heading-strip FNs (§5.4) were verified by re-running
`evaluate_rules` on the real segmented rows and reading the stored
heading, operative text, and abstention reasons for each clause —
the same diagnostic method as the DEV counterfactual probe (§5.1),
but per-clause rather than a re-run with `heading=None`. Probed:

| Clause | Stored heading (abridged) | Operative text | Effect |
| --- | --- | --- | --- |
| `m3b-nda-02-c05` (AR-01) | *"At the end of the two-year period, this Agreement shall renew"* | *"3.2 automatically for further periods…"* | Renewal phrase split across the boundary; all AR rules A-02 |
| `m3b-supply-02-c10` (AR-03) | Whole clause (200-char cap) | *"9.2 ish to renew."* | All AR rules A-02 |
| `m3b-supply-02-c11` (AR-01) | Whole clause | *"9.3 "* | All AR rules A-02 |
| `m3b-saas-02-c12` (AR-01) | *"At the end of each Subscription Period, this Agreement shall renew"* | *"7.3 automatically for a further Subscription Period…"* | Renewal phrase split; all AR rules A-02 |
| `m3b-distribution-02-c11` (AR-01) | *"At the end of the two-year period, this Agreement shall renew"* | *"6.2 automatically for further periods… 45 days' notice…"* | Renewal phrase split; all AR rules A-02 |
| `m3b-service-02-c14` (GL-03) | *"The courts of Singapore shall have exclusive jurisdiction over any"* | *"10.2 dispute arising from this Agreement."* | Forum phrase in heading; GL-03 A-02 |
| `m3b-supply-02-c16` (GL-03) | Whole clause (*"The courts of Singapore shall have exclusive jurisdiction…"*) | *"12.2 "* | GL-03 A-02 |
| `m3b-service-02-c07` (PT-02) | *"If the Customer fails to pay an instalment, the Service Provider shall"* | *"6.2 send a reminder. If the Customer still does not pay…"* | Late phrase "fails to pay" in heading; PT-02 A-02 |
| `m3b-saas-02-c17` (IP-02) | *"The Provider grants the Customer a licence to use the scheduling reports"* | *"9.2 produced under this Agreement."* | "licence" in heading; all IP rules A-02 |
| `m3b-distribution-02-c16` (IP-01) | *"All user manuals created under this Agreement shall belong to the Supplier"* | *"8.3 as soon as they are created."* | Ownership phrase in heading; all IP rules A-02 |

Not individually probed (identical sentence shape to a probed
case): AR on `m3b-supply-02-c11` is probed; the remaining AR FNs
(`m3b-saas-02-c11`, `m3b-franchise-02-c10`/`-c11`,
`m3b-distribution-02-c10`) and GL-03 on `m3b-saas-02-r17` use
the same "shall renew automatically" / forum-in-heading shape;
IP-02 on `m3b-franchise-02-c16` and `m3b-distribution-02-c15`
use the same licence-grant shape as `m3b-saas-02-c17`.

## 7. Zero-invariant evidence

| Invariant | Evidence |
| --- | --- |
| Incorrectly verified source references = 0 | `test_m3b_zero_incorrectly_verified_refs`: full DEV end-to-end set re-run; all 76 persisted spans re-verified OK through the M3-A verifier (`verify_evidence` → `OK`); every span's stored `verification_status` is `verified`. Gate rejection 0/65 at DEV end-to-end. **TEST:** the same check was run against the TEST gate run's persisted findings (read-only probe mirroring the test's method, `list_findings_for_contract` + `verify_evidence` per span): **82 findings, 92 spans, all re-verified OK, 0 problems**; every span's stored `verification_status` is `verified`. Gate rejection 0/82 at TEST end-to-end. |
| Cross-tenant leakage = 0 | `test_m3b_cross_tenant_isolated`: user B's `run_analysis` on org-A's contract raises 404 `RESOURCE_NOT_FOUND`; user B's findings list for that contract is empty. |
| Stale evidence exposed as current verified = 0 | `test_m3b_stale_after_resegmentation`: after re-segmentation, the current-findings list is empty and all previously persisted findings are `stale` with an invalidation reason set. |
| Forged reference rejected, no rows | `test_m3b_invalid_reference_rejected`: a candidate with tampered `quoted_text` rejects `TEXT_MISMATCH` at the gate and adds no finding rows (finding count unchanged). |

## 8. Harness bug-fix log

1. **2026-11-20 — Gold clause-number derivation (found before the
   TEST gate run; DEV re-run).** The harness derived `clause_number`
   from the `Clause N:` section number (e.g. `7`), while the
   segmenter stores the first sub-clause number (e.g. `7.1`).
   Cross-reference checks (`m3b-liability_cap-03`,
   `m3b-indemnity_scope-02`, `m3b-confidentiality_survival-01`)
   therefore failed at gold level where they succeed on real rows.
   Fix: derive the first line-start `N.N` number, falling back to
   the section number. Verified 112/112 against the segmenter's
   stored numbers on the DEV segmented rows. DEV gold re-run after
   the fix: overall P 0.744 → 0.773, FDP 0.256 → 0.227
   (indemnity_scope FDP 0.400 → 0.250; three artifact IS-02 FPs
   removed). No rule, threshold, or label changed.
2. **2026-11-20 — `ApiError` attribute in the cross-tenant test
   (harness bug, found on first run).** The test asserted
   `excinfo.value.status`; the class carries `status_code` (and
   `code`). Fixed to `status_code == 404` + `code ==
   "RESOURCE_NOT_FOUND"`; the test then passed. No evaluation
   numbers involved.
3. **Anomaly (unexplained, not reproduced).** The FIRST end-to-end
   DEV run printed a "—" (attempted 0) rejection rate for
   `change_of_control`; four subsequent runs plus a direct count of
   `risk_rule_outcomes` (7 `candidate` rows, 0 rejected) show
   0.000 (attempted 7). All other numbers were identical across
   runs. Cause unknown; the table uses the verified value.
4. **2026-11-20 — Documentation correction to §5.1 (TEST gate;
   no harness change, no re-run).** The DEV text said the
   heading-strip interaction affects DOCX flowing-text contracts
   only and not PDF contracts. The TEST gate disproved that: the
   same interaction appears on PDF contracts (`m3b-nda-02`,
   `m3b-saas-02`, `m3b-distribution-02`), where the heading is
   the clause's first line and the line break falls mid-phrase.
   §5.1 was corrected to describe both variants (DOCX first
   sentence up to 200 chars; PDF first line), with the probed
   TEST cases. No numbers changed — the correction is to the
   mechanism description only, and it was made after seeing TEST
   results because it corrects a factual error in the report, not
   a threshold, label, or harness behaviour.

## 9. Verdict

**BARS NOT MET — M3-B cannot be marked complete on this evidence.**
The TEST gate was evaluated once, on the end-to-end level, against
the thresholds written in §1 before the run. No threshold, label,
or harness code was changed after seeing TEST results.

| Bar (founder §5) | Gate value (TEST end-to-end) | Result |
| --- | --- | --- |
| Overall precision ≥ 0.80 | 0.899 (62/69) | **PASS** |
| Overall recall ≥ 0.60 | **0.590 (62/105)** | **FAIL — by 0.010 (one annotation short of 63/105)** |
| Overall FDP ≤ 0.20 | 0.101 (7/69) | **PASS** (same limit as precision) |
| Per-category FDP ≤ 0.30 | Worst: `payment_terms` **0.333** (2/6); all others ≤ 0.167 | **FAIL — one category, by 0.033 (one FP)** |
| Evidence-verification rejection ≤ 0.05 | 0.000 (0/82) | **PASS** |
| Incorrectly marked verified source references = 0 | 0 (92 TEST spans re-verified OK, §7) | **PASS** |
| Cross-tenant leakage = 0 | 0 (scenario test, §7) | **PASS** |
| Stale evidence exposed as current verified = 0 | 0 (scenario test, §7) | **PASS** |
| Per-category TEST support ≥ 10 + ≥ 10 | All 10 categories meet it | No category inconclusive |

What the two failures are made of:

- **Recall 0.590 vs 0.60.** One annotation short. The gap is
  end-to-end, not rule-level: gold-level recall is 0.781 and
  clears the bar. The 20 gold TPs lost end-to-end are 17
  heading-strip cases (§5.1/§6.5 — above all `auto_renewal` 0/10
  and GL-03 0/3) plus 3 more (§5.2). The rule-pattern gaps that also cost recall at gold level
  (LP-01 0.333, PT-04, LC-04, CoC-02) are the same at both
  levels and are reported in §6.2; they are not what pushed the
  end-to-end figure under the bar — the heading-strip is. The
  remaining 3 lost gold TPs are the three annotations on
  `m3b-franchise-02-c06` (gold `indemnity`, segmented `payment`).
- **`payment_terms` FDP 0.333 vs 0.30.** Two FPs among six
  emitted payment candidates: one is the deliberate upstream-error
  case `m3b-supply-02-c02` (delivery span mislabelled payment),
  the other is the rule error on `m3b-franchise-02-c03`
  (month-end timing vocabulary, §6.1.8). Excluding the deliberate
  upstream case, the category FDP would be 1/5 = 0.200 and the bar
  would pass — but the bar is measured as emitted, including
  upstream error, and on that measure it fails by one FP.

What passes and matters: precision and overall FDP are strong
(0.899 / 0.101), the gate rejects nothing spuriously (0/82), and
all three zero-invariants hold on the TEST run itself (92 spans
re-verified OK; cross-tenant and stale scenarios pass). The
system does not hallucinate verified evidence and does not leak
across tenants; its failure mode is silence — missed candidates —
concentrated in one interface interaction (heading-strip) and a
small set of pattern gaps.

**Consequence.** Per the brief, the coordinator stops M3-B here
and does NOT mark it complete. The next step is a coordinator/C1
decision on the heading-strip interaction (§5.1) and the pattern
gaps (§6.2) — any fix is a rule/segmenter version bump, and the
gate must be re-run on a fresh evaluation (the TEST split has
been evaluated once and must not be re-used to tune against).
Reported to the coordinator: the heading-strip mechanism with
exact failing cases (§5.1, §6.5); the SGD amount-parser gap
(§6.1.3); the "days'" possessive failure (§6.1.2); the LP-01
deadline-pattern narrowness (§6.2.2); the CoC-02 design-vs-gold
scope question (D-10, §6.2.6); the evidence-shape convention
question (§6.4); and the suspected DEV gold-label omission for
`m3b-governing_law-03` on `m3b-service-01` (§6.1.4), now
corroborated by 3/3 TEST positives of the identical shape.
