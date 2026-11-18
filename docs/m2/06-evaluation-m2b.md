# M2-B · 06 — Rules vs TF-IDF Comparison: Design, Thresholds, Results, Verdict

**Comparison:** frozen deterministic rules classifier `m2a-rules-2` vs TF-IDF
experiment `m2a-tfidf-1`
**Status:** Design + thresholds + verdict rule written BEFORE the run
(2026-11-19). Results, rare-class analysis, latency, and verdict added
after the run — see §§6–9.
**Owner workstream:** C (comparison)
**Founder authorization:** 2026-11-19 02:35 PKT, §3 (compare the frozen
rules classifier against the TF-IDF classifier on exactly the same
frozen test material; verdict + activation recommendation).
**References:** docs/m2/03 §5 (metric definitions — reused exactly),
§6 (M2-A thresholds, the reference bar), §11 (M2-A TEST: rules
1.000 / 0.983 / 0.946), §12 (freeze record + reference bar),
§13 (independent eval: rules on `m2b-eval-1` — exact F1 0.835,
accuracy 0.907, macro-F1 0.929, abstention 1.1%); docs/m2/07
(TF-IDF design, incl. §5 abstention-rule discrepancy); docs/m2/02
(21 labels; D-10 expert reviewer still OPEN — taxonomy provisional).

> Standing warning (03 §1 / 02 §5): the annotations are provisional.
> No label here is legally validated. All content is synthetic and
> invented; no real contracts, names, or terms appear. No number here
> is a real-world generalization claim.

## 0. Summary in plain English

**Verdict: INCONCLUSIVE — TF-IDF is not shown to be better or worse
than the rules classifier under the rule written before the run
(§2.2), so the rules classifier is RETAINED and TF-IDF is NOT
activated.** The headline numbers look like a TF-IDF loss, but the
loss is concentrated in exactly the two labels TF-IDF was never
trained on, and everywhere else the two classifiers are within a
clause or two of each other — with TF-IDF actually fixing every one
of the rules' errors on the independent corpus.

Concretely: on the same-generator TEST split the rules win clearly
(accuracy 0.983 vs 0.914, macro-F1 0.946 vs 0.837). On the
independent `m2b-eval-1` corpus the rules win on macro-F1 (0.929 vs
0.841) but only by ONE clause on accuracy (78/86 vs 77/86) — inside
the 0.03 "noise margin" written into the verdict rule — so the
pre-written WORSE condition fails on the accuracy leg, and the
verdict is INCONCLUSIVE rather than WORSE. TF-IDF's nine
independent-corpus errors split into seven that are structurally
impossible for it (the labels `assignment` and `renewal` have ZERO
training examples — it cannot predict them) and two ordinary
mistakes; it fixes all eight of the rules' errors on that corpus.
On the 19 labels it could possibly have learned, TF-IDF scores
77/79 on the independent corpus against the rules' 71/79 — ahead,
not behind. The honest reading is that the comparison measures a
training-data gap, not a modelling gap. TF-IDF also abstains far
too often to be usable as-is: under the harness 0.5 rule it abstains
on 100% of predictions on both materials (its highest confidence
anywhere is 0.477), and under its own 0.15 rule it declines on 48%
of independent-corpus inputs — most of them inputs it had labelled
correctly. Latency does not decide anything: both classify a clause
in well under a millisecond at the median on this VM.

## 1. Comparison design

### 1.1 Test material — frozen, exactly the same for both classifiers

Two materials, reported SEPARATELY, never blended into one number:

| Material | Contracts | Clauses | Character |
|---|---|---|---|
| (i) `m2a-eval-1` TEST split | 4 | 58 | Same generator the rules were developed against (same-generator generalization) |
| (ii) `m2b-eval-1` eval split | 7 | 115 | Separately authored generator, new numbering schemes (independent-generator check) |

Both classifiers classify the FROZEN segmenter's spans (`m2a-rules-2`
boundaries) on each contract. The segmenter runs ONCE per contract;
its spans are the input to both classifiers. Segmentation is identical
by construction for both — the gate test asserts it (TF-IDF echoes
every span unchanged; segmentation exact P/R/F1 must be the same for
both classifiers on each split; if they differ, the harness is broken
— stop and report).

### 1.2 Protocol

- **Rules classifier:** the segmenter's own output label per span
  (`SegmentedClause.clause_type`, confidence word mapped low 0.3 /
  medium 0.7 / high 0.9 per 03 §5.4). The label already includes the
  frozen rules' ambiguity and parent-inheritance logic.
- **TF-IDF classifier:** the segmenter's spans sliced from the
  extracted joined text (heading + body, exactly as the segmenter
  produced them) are passed to `classify_segments(segments, model)`
  (`backend/app/ml/tfidf_classifier.py`, workstream B's module,
  read-only here). Spans are echoed unchanged; only the label,
  confidence, and abstention flag are new.
- **TF-IDF model:** RETRAINED inside the gate test from the committed
  training data (deterministic, seed 42, config from
  `backend/tests/evaluation/m2b-tfidf-config.json`, training data =
  `m2a-eval-1` DEV only, 57 clauses). The inspection artifact
  (`backend/tests/fixtures/m2b-tfidf/model.joblib`) is NOT loaded in
  the gate test. Nothing is fit on TEST or on `m2b-eval-1`. The
  retrain is verified against B's recorded config (§3).
- **Metrics per material per classifier** (03 §5 definitions, pure
  functions imported from `test_segmentation_eval.py` — no copies):
  classification accuracy over exactly-matched pairs (§5.3),
  macro-F1, per-class precision/recall/F1 with support, confusion
  matrices, abstention behaviour, inference latency.
- **Abstention is reported TWICE for TF-IDF:** (a) under the §5.4
  harness rule (`other` or confidence < 0.5) and (b) under TF-IDF's
  own 0.15 rule (the `abstained` flag from the model). Both numbers,
  side by side, with the explanation from docs/m2/07 §5: TF-IDF's
  max probabilities are diffuse (LOCO median 0.107, max 0.347), so
  under the 0.5 rule its abstention will be near 1.0. Confidences
  are NOT rescaled — rescaling would fabricate calibration the
  model does not have. For the rules classifier, abstention follows
  §5.4 as in M2-A (label `other` or confidence-word low → 0.3).

### 1.3 What this comparison is NOT

- It is NOT a pass/fail gate on either classifier in the M2-A sense
  (§6 thresholds are the reference bar for the rules classifier,
  recorded in §2, not a gate TF-IDF must pass). It is a measurement
  with a verdict.
- It does NOT change the production path: the API stays on
  `m2a-rules-2`. No code change in this workstream activates TF-IDF.
  A BETTER verdict would only PROPOSE activation at the M2-B
  completion gate, for the founder to decide.

## 2. Reference bars and verdict rule — written BEFORE the run

### 2.1 Reference bars (M2-A §6 thresholds, for the rules classifier)

| Metric | Reference bar |
|---|---|
| Segmentation exact-boundary F1 | ≥ 0.70 |
| Classification accuracy on exact matches | ≥ 0.75 |
| Classification macro-F1 on exact matches | ≥ 0.60 |
| Abstention rate | ≤ 0.25 |

Known rules results against these bars (already run by M2-A / workstream
A, not by this workstream — recorded here so the comparison has a fixed
point of reference):

| Material | Rules accuracy | Rules macro-F1 | Rules abstention |
|---|---|---|---|
| TEST (03 §11) | 0.983 (57/58) | 0.946 | 1.7% |
| `m2b-eval-1` (03 §13) | 0.907 (78/86) | 0.929 | 1.1% (1/91) |

TF-IDF context (docs/m2/07 §4–§5, LOCO on DEV only — NOT a bar, but
the honest prior): LOCO accuracy 0.596 / macro-F1 0.402; abstention
0.667 at its own 0.15 threshold; max probabilities essentially never
reach 0.5 (LOCO max 0.347).

### 2.2 Verdict rule (fixed before seeing any comparison number)

The verdict is one of BETTER / WORSE / INCONCLUSIVE, decided by this
rule applied to the per-material numbers (never a blended score):

- **BETTER** (TF-IDF stronger) iff on **both** materials: TF-IDF
  accuracy ≥ rules accuracy + 0.03 **and** TF-IDF macro-F1 ≥ rules
  macro-F1 + 0.03, **and** TF-IDF abstention under its own 0.15 rule
  ≤ 0.25 on **both** materials. (The abstention condition is part of
  "stronger": a classifier that is accurate on matched pairs but
  declines to answer most inputs is not a stronger usable classifier.)
- **WORSE** (TF-IDF weaker) iff on **both** materials: TF-IDF
  accuracy ≤ rules accuracy − 0.03 **and** TF-IDF macro-F1 ≤ rules
  macro-F1 − 0.03.
- **INCONCLUSIVE** otherwise: mixed results across materials, a win
  on one metric but not the other, or a core-metric win undermined
  by abstention > 0.25 under TF-IDF's own rule.

**Margin rationale (0.03):** the matched-pair sets are IDENTICAL for
both classifiers (same spans), so accuracy comparisons are paired:
one clause is 1/58 ≈ 0.017 on TEST and 1/86 ≈ 0.012 on `m2b-eval-1`.
A 0.03 margin is ≈ 2 clauses on TEST / ≈ 3 clauses on m2b — a minimal
"more than one-clause noise" bar. A smaller difference is noise at
this data scale, not evidence.

**Tie-break / narrative rule:** if the verdict is INCONCLUSIVE and
the two materials disagree, the `m2b-eval-1` (independent-generator)
material is the more informative reading — same-generator TEST numbers
are the weaker evidence — but it does NOT change the verdict label.
The verdict label follows the rule above only.

**Do not adjust this rule after the run.** If the numbers fall
awkwardly against it, the report records the awkwardness, not a
revised rule.

### 2.3 Activation recommendation rule (fixed in advance)

- If the verdict is WORSE: recommend RETAINING the rules classifier
  (`m2a-rules-2` stays the production path).
- If the verdict is BETTER: document the evidence and PROPOSE
  activation at the M2-B completion gate (proposal only — the
  founder decides; nothing in this workstream flips the path).
- If the verdict is INCONCLUSIVE: recommend retaining the rules
  classifier and state what additional evidence would decide it
  (e.g. more training support for rare classes, a second
  independent corpus, calibrated probabilities). Do not invent a
  verdict.

## 3. TF-IDF retrain check (inside the gate test)

The gate test retrains from DEV only and verifies, before any
comparison number is trusted:

1. Training rows are exactly the 57 DEV clauses (`m2a-eval-1` DEV
   split, 4 contracts); training support equals B's recorded table
   (`EXPECTED_DEV_SUPPORT` in `test_tfidf_training.py`).
2. Config matches the saved evaluation config
   (`m2b-tfidf-config.json`): vectorizer ngram (1, 2), sublinear TF,
   `C=2.0`, `class_weight="balanced"`, solver `lbfgs`, seed 42,
   abstention threshold 0.15.
3. The retrained model matches B's recorded full-DEV fit:
   vocabulary 1,485 features, 19 classes learned.
4. Leakage re-check (same property as B's training test): the
   retrained vocabulary contains NO token that appears only in the
   TEST split or in `m2b-eval-1` (checked against the vectorizer's
   own analyzer token sets).
5. Determinism re-check: a second fit from the same DEV data + seed
   produces identical predictions on DEV.

## 4. Latency plan

- **Rules classification time:** the keyword scorer `_classify`
  (heading, body) from the frozen segmentation module, timed per
  clause with `perf_counter_ns`. This is the classification step
  proper. Reported separately as context: the full `segment_document`
  end-to-end time per contract (segmentation + classification
  together, since the production path produces the label inside
  segmentation) — never presented as the classification time.
- **TF-IDF predict time:** `classify_segments` per contract,
  INCLUDING vectorization (`vectorizer.transform` + `predict_proba`),
  timed with `perf_counter_ns`; per-clause time = contract total /
  clauses in that contract. Retrain (`fit_tfidf`) time is reported
  separately and is NOT part of inference latency.
- **Reporting:** mean / p50 / p95 per classifier, pooled across both
  test materials (58 + 86 = 144 matched clauses classified; latency
  is measured over ALL predicted segments, not only matched ones),
  plus per-material means. VM load average (`os.getloadavg()`)
  recorded before and after the measurement.
- **Scope:** these are local measurements on this VM, not production
  latency guarantees and not SLAs. Stated plainly wherever quoted.

## 5. Rare-class analysis plan

- **Support table:** for every one of the 21 labels — training
  support (DEV, from B's table), TEST support (gold clauses),
  `m2b-eval-1` support (gold clauses), rules result, TF-IDF result.
- **Per-example treatment** for `renewal`, `assignment`, and every
  other class with test support ≤ 2 in either material: every gold
  example listed with its `secondary_candidate` where present, what
  EACH classifier did (or "segmentation miss — no classification"
  where the span was not exactly matched), and a failure
  classification:
  - **data-support problem** — the classifier cannot know the label
    from its training data (TF-IDF: `renewal`/`assignment` have zero
    training support — automatic miss; any label with support < 3
    is reported-only, never learned);
  - **keyword gap** — the rules classifier's operative keyword is
    absent from the clause text, or a keyword collides with another
    label's pattern;
  - **genuine confusion** — the text genuinely supports the rival
    label (the documented `secondary_candidate` cases);
  - **segmentation miss** — the span was not exactly matched, so no
    classification happened (not a classification failure).
- **Abstention diagnosis:** for the classes where TF-IDF abstains
  heavily, say whether the abstention is a data-support problem
  (few/zero training examples) or a calibration problem (diffuse
  probabilities even on well-supported classes — B's LOCO
  max-probability median 0.107 suggests calibration is part of it).
- **Honest conclusion required:** is the comparison even meaningful
  for rare classes at this data scale? If the honest answer is "the
  data cannot distinguish the classifiers on rare classes", write
  that, with the numbers that show it.

## 6. Results — per material × per classifier

Run 2026-11-19 by workstream C: `PACTSCOPE_RUN_M2B_EVAL=1
backend/.venv/bin/python -m pytest
tests/evaluation/test_m2b_comparison.py -q -s` (cwd `backend/`; 5
passed). Full printed report saved outside the repo at
`~/workspace/m2b-comparison-run-output.txt`. The run was repeated
after a `ruff format` pass and after a VM replacement (see §10); the
deterministic metrics below are IDENTICAL across runs — only the
latency samples and the retrain time vary (see §8). The rules numbers
reproduce workstream A / M2-A exactly (03 §11, §13), which checks
the comparison harness against both known baselines.

### 6.1 Retrain check (docs/m2/06 §3 — all passed)

- Training rows: exactly the 57 DEV clauses (`m2a-eval-1` DEV, 4
  contracts); training support equals B's recorded table
  (`EXPECTED_DEV_SUPPORT`).
- Config matches the saved evaluation config: vectorizer ngram
  (1, 2), sublinear TF, `C=2.0`, `class_weight="balanced"`, solver
  `lbfgs`, seed 42, abstention threshold 0.15.
- Retrained model matches B's recorded full-DEV fit: vocabulary
  1,485 features, 19 classes learned; `assignment` and `renewal`
  absent from the class list.
- Leakage re-check: the retrained vocabulary contains NO token that
  appears only in TEST or in `m2b-eval-1` (empty leaked set).
- Determinism re-check: a second fit from the same DEV data + seed
  produces identical labels, confidences, and abstention flags on DEV.
- Retrain time 1,096.8 ms (1,402.0 ms on the first run) — not part
  of inference latency.

### 6.2 TEST split (`m2a-eval-1`, 4 contracts, 58 clauses)

Segmentation (identical for both classifiers — asserted in-test, not
assumed): exact P/R/F1 **1.000** (TP 58/58), 58 predictions, 0
invalid.

| Classifier | Accuracy (exact matches) | Macro-F1 | Abstention |
|---|---|---|---|
| Rules `m2a-rules-2` | **0.983** (57/58) | **0.946** | 1.7% (1/58, §5.4) |
| TF-IDF `m2a-tfidf-1` | 0.914 (53/58) | 0.837 | §5.4 rule: 100.0% (58/58); own 0.15 rule: 10.3% (6/58) |

Note on the denominator: docs/m2/03 §11 records the rules abstention
as "(1/57 predictions)". This run counts 1 abstention of 58
predictions (TP 58/58 requires 58 predictions); the rate is 1.7%
either way (1/57 = 1.75%, 1/58 = 1.72%), so the §11 figure is
unaffected and the "1/57" looks like a typo in §11, recorded here
rather than silently corrected there.

Per-class P/R/F1 (exact matches only; n = support):

| Label | Rules P/R/F1 | TF-IDF P/R/F1 | n |
|---|---|---|---|
| assignment | 1.00 / 1.00 / 1.00 | 0.00 / 0.00 / 0.00 | 1 |
| confidentiality | 1.00 / 1.00 / 1.00 | 0.83 / 0.83 / 0.83 | 6 |
| data_protection | 1.00 / 1.00 / 1.00 | 1.00 / 0.50 / 0.67 | 2 |
| definitions | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 4 |
| delivery | 1.00 / 1.00 / 1.00 | 1.00 / 0.75 / 0.86 | 4 |
| dispute_resolution | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 2 |
| entire_agreement | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 2 |
| force_majeure | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 2 |
| governing_law | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 2 |
| indemnity | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 1 |
| ip | 1.00 / 1.00 / 1.00 | 0.67 / 1.00 / 0.80 | 2 |
| liability_cap | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 8 |
| non_solicitation | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 1 |
| notices | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 2 |
| other | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 1 |
| payment | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 6 |
| renewal | 0.00 / 0.00 / 0.00 | 0.00 / 0.00 / 0.00 | 1 |
| survival | 1.00 / 1.00 / 1.00 | 0.50 / 1.00 / 0.67 | 1 |
| term | 0.75 / 1.00 / 0.86 | 0.75 / 1.00 / 0.86 | 3 |
| termination | 1.00 / 1.00 / 1.00 | 0.80 / 1.00 / 0.89 | 4 |
| warranties | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 3 |

Confusion (expected → predicted): rules has exactly one error,
`renewal` → `term` (`test-service-01-c15`, the M2-A-known failure).
TF-IDF has five errors: `assignment` → `termination`
(`test-nda-01-c13`), `confidentiality` → `survival`
(`test-service-02-c05`), `data_protection` → `ip`
(`test-service-01-c06`), `delivery` → `confidentiality`
(`test-service-01-c02`), `renewal` → `term`
(`test-service-01-c15`). The two classifiers' error sets overlap on
exactly one clause (the renewal case); TF-IDF fixes none of the
rules' errors here, because the rules have only the one, which
TF-IDF shares.

### 6.3 `m2b-eval-1` (7 contracts, 115 clauses)

Segmentation (identical for both classifiers — asserted in-test):
exact P 0.945 / R 0.748 / F1 **0.835** (TP 86/115), 91 predictions,
0 invalid. Classification is over the 86 exact matches.

| Classifier | Accuracy (exact matches) | Macro-F1 | Abstention |
|---|---|---|---|
| Rules `m2a-rules-2` | **0.907** (78/86) | **0.929** | 1.1% (1/91, §5.4) |
| TF-IDF `m2a-tfidf-1` | 0.895 (77/86) | 0.841 | §5.4 rule: 100.0% (91/91); own 0.15 rule: 48.4% (44/91) |

Per-class P/R/F1 (exact matches only; n = support):

| Label | Rules P/R/F1 | TF-IDF P/R/F1 | n |
|---|---|---|---|
| assignment | 1.00 / 1.00 / 1.00 | 0.00 / 0.00 / 0.00 | 4 |
| confidentiality | 1.00 / 1.00 / 1.00 | 0.75 / 1.00 / 0.86 | 3 |
| data_protection | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 2 |
| definitions | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 11 |
| delivery | 0.67 / 0.67 / 0.67 | 1.00 / 1.00 / 1.00 | 9 |
| dispute_resolution | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 3 |
| entire_agreement | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 3 |
| force_majeure | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 3 |
| governing_law | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 4 |
| indemnity | 1.00 / 0.50 / 0.67 | 1.00 / 1.00 / 1.00 | 2 |
| ip | 0.50 / 0.75 / 0.60 | 1.00 / 0.50 / 0.67 | 4 |
| liability_cap | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 3 |
| non_solicitation | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 2 |
| notices | 1.00 / 0.80 / 0.89 | 0.83 / 1.00 / 0.91 | 5 |
| payment | 1.00 / 0.78 / 0.88 | 1.00 / 1.00 / 1.00 | 9 |
| renewal | 1.00 / 1.00 / 1.00 | 0.00 / 0.00 / 0.00 | 3 |
| survival | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 3 |
| term | 0.80 / 1.00 / 0.89 | 0.57 / 1.00 / 0.73 | 4 |
| termination | 1.00 / 1.00 / 1.00 | 0.50 / 1.00 / 0.67 | 4 |
| warranties | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 | 5 |

(`other` has no row: all three gold `other` clauses were
segmentation misses, so neither classifier was scored on them —
03 §13.3.)

Confusion: the rules' 8 errors are `delivery` → {`delivery` 6,
`ip` 2, `other` 1}, `indemnity` → `delivery` 1, `ip` → `term` 1,
`notices` → `delivery` 1, `payment` → {`delivery` 1, `ip` 1}
(03 §13.3). TF-IDF's 9 errors are `assignment` → `termination` 4,
`renewal` → `term` 3, `ip` → {`confidentiality` 1, `notices` 1}.
**The two error sets are DISJOINT (0 clauses in common). TF-IDF
fixes all 8 of the rules' errors** — every one is a keyword-gap or
tie-break failure in the frozen rules (03 §13.5: licence 3.2
payment→ip, licence 4/4.1/4.2 delivery→other/ip, reseller 2.1
ip→term, reseller 6.2 indemnity→delivery, reseller 11.4
notices→delivery, supply 3.2 payment→delivery) — **and makes 9
errors of its own**, 7 of which are the structurally impossible
zero-support labels (§7).

### 6.4 Support table (all 21 labels)

Training support is DEV (B's table, docs/m2/07 §3.1); TEST / m2b
support is gold-clause counts; F1 is per-class F1 on exact matches
(`nan` = label never exactly matched, so no F1 exists).

| Label | Train | TEST | m2b | Rules F1 TEST | TF-IDF F1 TEST | Rules F1 m2b | TF-IDF F1 m2b |
|---|---|---|---|---|---|---|---|
| assignment | 0 | 1 | 4 | 1.00 | 0.00 | 1.00 | 0.00 |
| confidentiality | 5 | 6 | 5 | 1.00 | 0.83 | 1.00 | 0.86 |
| data_protection | 1 | 2 | 3 | 1.00 | 0.67 | 1.00 | 1.00 |
| definitions | 6 | 4 | 12 | 1.00 | 1.00 | 1.00 | 1.00 |
| delivery | 4 | 4 | 13 | 1.00 | 0.86 | 0.67 | 1.00 |
| dispute_resolution | 2 | 2 | 4 | 1.00 | 1.00 | 1.00 | 1.00 |
| entire_agreement | 2 | 2 | 5 | 1.00 | 1.00 | 1.00 | 1.00 |
| force_majeure | 2 | 2 | 4 | 1.00 | 1.00 | 1.00 | 1.00 |
| governing_law | 3 | 2 | 5 | 1.00 | 1.00 | 1.00 | 1.00 |
| indemnity | 1 | 1 | 3 | 1.00 | 1.00 | 0.67 | 1.00 |
| ip | 2 | 2 | 5 | 1.00 | 0.80 | 0.60 | 0.67 |
| liability_cap | 6 | 8 | 5 | 1.00 | 1.00 | 1.00 | 1.00 |
| non_solicitation | 1 | 1 | 3 | 1.00 | 1.00 | 1.00 | 1.00 |
| notices | 3 | 2 | 6 | 1.00 | 1.00 | 0.89 | 0.91 |
| other | 1 | 1 | 3 | 1.00 | 1.00 | nan | nan |
| payment | 4 | 6 | 11 | 1.00 | 1.00 | 0.88 | 1.00 |
| renewal | 0 | 1 | 3 | 0.00 | 0.00 | 1.00 | 0.00 |
| survival | 2 | 1 | 5 | 1.00 | 0.67 | 1.00 | 1.00 |
| term | 4 | 3 | 6 | 0.86 | 0.86 | 0.89 | 0.73 |
| termination | 4 | 4 | 5 | 1.00 | 0.89 | 1.00 | 0.67 |
| warranties | 4 | 3 | 5 | 1.00 | 1.00 | 1.00 | 1.00 |

### 6.5 The accuracy gap, decomposed

On `m2b-eval-1` the accuracy gap is a single clause (78 vs 77 of
86), and it decomposes cleanly. Excluding the gold
`assignment`/`renewal` pairs — a POST-HOC diagnostic, not the
verdict (the verdict rule in §2.2 is on the full label set and is
unchanged) — the picture inverts:

| Material | Pairs excl. assignment/renewal | Rules correct | TF-IDF correct |
|---|---|---|---|
| TEST | 56 | 56 (1.000) | 53 (0.946) |
| m2b-eval-1 | 79 | 71 (0.899) | 77 (0.975) |

On the 19 labels TF-IDF could possibly have learned, it trails the
rules by 3 clauses on same-generator TEST and LEADS by 6 clauses on
the independent corpus. The full-set deficit is entirely the two
zero-support labels: 7 of TF-IDF's 9 m2b errors and 2 of its 5 TEST
errors are automatic misses on labels absent from its training data.
The macro-F1 deficit is the same story in another form: `assignment`
and `renewal` contribute 0.00 each to TF-IDF's macro-F1 on both
materials, and their spillover (renewal→term, assignment→
termination) drags TF-IDF's `term` precision to 0.57 and
`termination` precision to 0.50 on m2b.

## 7. Rare-class analysis — results

### 7.1 `renewal` — every example, both materials

| Clause | Rival | Rules | TF-IDF (conf, abstained own?) |
|---|---|---|---|
| test-service-01-c15 (TEST) | — | `term` ✗ | `term` ✗ (0.157, no) |
| m2b-licence-01-c18 | `term` | `renewal` ✓ | `term` ✗ (0.101, yes) |
| m2b-dist-01-c11 | `term` | `renewal` ✓ | `term` ✗ (0.122, yes) |
| m2b-reseller-01-c12 | `term` | `renewal` ✓ | `term` ✗ (0.125, yes) |

- **TF-IDF: data-support problem, pure.** Zero training support —
  the label is absent from the model's class list, so every renewal
  clause is an automatic miss. It predicts `term` in all four cases,
  which is exactly the recorded `secondary_candidate` rival on the
  three m2b clauses. Notably, on the three m2b examples its
  confidence (0.101–0.125) falls below its own 0.15 threshold, so it
  abstains honestly: the model says it does not know, and it is
  right not to know. On the TEST example its confidence is 0.157 —
  just above the threshold — so it answers `term` and is wrong; the
  0.15 line is doing real work at one-hundredth of a point here.
- **Rules: mixed.** The TEST failure is the M2-A-known case (03
  §11): the clause defines duration and renewal together and the
  rules pick duration (`term`). That is a genuine-confusion /
  keyword case, not a data problem — the rules' renewal keyword
  exists and works: on the independent corpus the rules get all
  three renewal clauses right, including two where `term` is the
  documented rival.

### 7.2 `assignment` — every example, both materials

| Clause | Rival | Rules | TF-IDF (conf, abstained own?) |
|---|---|---|---|
| test-nda-01-c13 (TEST) | — | `assignment` ✓ | `termination` ✗ (0.096, yes) |
| m2b-licence-01-c22 | — | `assignment` ✓ | `termination` ✗ (0.072, yes) |
| m2b-supply-01-c14 | — | `assignment` ✓ | `termination` ✗ (0.084, yes) |
| m2b-support-01-c09 | — | `assignment` ✓ | `termination` ✗ (0.069, yes) |
| m2b-reseller-01-c15 | — | `assignment` ✓ | `termination` ✗ (0.084, yes) |

- **TF-IDF: data-support problem, pure.** Zero training support;
  all five examples miss, all five predict `termination`, all five
  abstain under the model's own rule (confidences 0.069–0.096 — the
  lowest in the whole run). The abstention is honest throughout.
- **Rules: 5/5 correct on both materials.** The keyword rule for
  assignment works wherever it is tested.

### 7.3 All other classes with test support ≤ 2

In `m2b-eval-1` no class besides `renewal`/`assignment` has gold
support ≤ 2 (the minimum is 3), so this subsection is TEST-only.
Support shown is gold support in TEST; training support is DEV.

| Clause | Gold (train support) | Rules | TF-IDF (conf, abstained own?) |
|---|---|---|---|
| test-nda-01-c09 | non_solicitation (1) | ✓ | ✓ (0.414, no) |
| test-nda-01-c10 | survival (2) | ✓ | ✓ (0.395, no) |
| test-nda-01-c14 | governing_law (3) | ✓ | ✓ (0.407, no) |
| test-nda-01-c15 | notices (3) | ✓ | ✓ (0.323, no) |
| test-nda-01-c16 | entire_agreement (2) | ✓ | ✓ (0.217, no) |
| test-nda-01-c17 | entire_agreement (2) | ✓ | ✓ (0.295, no) |
| test-service-01-c05 | data_protection (1) | ✓ | ✓ (0.220, no) |
| test-service-01-c06 | data_protection (1) | ✓ | `ip` ✗ (0.078, yes) |
| test-service-01-c11 | indemnity (1) | ✓ | ✓ (0.477, no) |
| test-service-01-c12 | ip (2) | ✓ | ✓ (0.328, no) |
| test-service-01-c13 | ip (2) | ✓ | ✓ (0.337, no) |
| test-service-01-c16 | dispute_resolution (2) | ✓ | ✓ (0.293, no) |
| test-service-01-c17 | dispute_resolution (2) | ✓ | ✓ (0.315, no) |
| test-supply-01-c07 | force_majeure (2) | ✓ | ✓ (0.278, no) |
| test-supply-01-c08 | force_majeure (2), rival `termination` | ✓ | ✓ (0.310, no) |
| test-supply-01-c13 | governing_law (3) | ✓ | ✓ (0.454, no) |
| test-service-02-c06 | other (1) | ✓ | ✓ `other` (0.203, yes) |
| test-service-02-c11 | notices (3) | ✓ | ✓ (0.309, no) |

(Plus the `assignment` and `renewal` rows in §§7.1–7.2, for 20 rare
rows on TEST in total. Every TEST clause in this table was exactly
matched, so both classifiers were scored on all of them.)

Failure classification for the rare rows TF-IDF misses:

- **test-service-01-c06, `data_protection` → `ip` (conf 0.078,
  abstained): data-support problem.** Training support is 1
  (reported-only, never learned). The text does say "personal data
  breach", but one example cannot teach the model the boundary
  between `data_protection` and `ip`, and the model abstains
  honestly. The rules get it right.
- **test-service-02-c06, `other` → `other` (conf 0.203, abstained):
  correct label, honest abstention.** The ambiguous
  "MISCELLANEOUS NOTES" paragraph; both classifiers label it
  `other`, and TF-IDF's own-rule abstention fires on it. This is
  the abstention rule working as designed, not a failure.

The remaining TF-IDF-only TEST errors are NOT rare classes (gold
support 4 and 6), but they belong here because they expose a
mechanism the rare-class table also shows — TF-IDF has no
parent-inheritance fallback:

- **test-service-01-c02, `delivery` → `confidentiality`: keyword
  gap.** The text ("The Supplier shall keep the storage temperature
  within the range stated in Schedule 1 and shall record it daily.")
  contains no delivery keyword at all. The rules get it right only
  through parent-label inheritance (score 0 → inherit the section
  parent's `delivery`); TF-IDF, given a span with no signal, guesses
  `confidentiality`.
- **test-service-02-c05, `confidentiality` → `survival`: genuine
  confusion.** "The duty in clause 2.1 continues for two years after
  this Agreement ends." — continuation-after-ending language reads
  as `survival` on its face. The rules get it right only through the
  same inheritance mechanism (sub-clause 2.2 under the
  confidentiality section). TF-IDF has no inheritance; it reads the
  words in front of it.

### 7.4 Abstention: data-support problem, calibration problem, or both?

Both, and they separate cleanly:

- **Data-support part:** the 7 zero-support m2b clauses and the 2
  zero-support TEST clauses all abstain under TF-IDF's own rule
  (confidences 0.069–0.157). The model declines exactly where it has
  no training data. That is the abstention rule working.
- **Calibration part:** on `m2b-eval-1` TF-IDF abstains under its own
  rule on 44 of 91 predictions (48.4%), but only 7 of those are
  zero-support clauses. On the 86 exactly-matched pairs it abstains
  on 41 — and **32 of those 41 carry the CORRECT label**. The model
  declines on nearly half the independent corpus, and more than
  three-quarters of its declines (32/41) are on clauses it had
  labelled correctly. Its probabilities are diffuse even on
  well-supported classes (m2b median max-probability 0.153, max
  0.444; TEST median 0.217, max 0.477; LOCO median 0.107) — no
  prediction anywhere reaches 0.5, which is why the §5.4 harness
  rule abstains on 100% of TF-IDF predictions on both materials.
  The price of the 0.15 threshold: on matched m2b pairs, accuracy on
  non-abstained predictions is 45/45 = 1.000 — the model is never
  wrong when it answers — but it answers only 45 of 86. On TEST the
  kept accuracy is 50/52 = 0.962 (6 abstentions: 3 correct-label,
  3 wrong-label — the threshold doing real work there, unlike on
  m2b where it mostly declines on correct answers).

### 7.5 Is the comparison even meaningful for rare classes?

**No — not for `renewal` and `assignment`, and only weakly for the
support-1/2 classes. The data cannot distinguish the classifiers
on rare classes at this scale, and the numbers say so:**

- `renewal`/`assignment`: n = 1 + 1 on TEST, 3 + 4 on m2b. TF-IDF's
  result on them (0 correct of 9) is decided BEFORE the run by the
  training data — the labels are absent from its class list. No
  comparison on these labels can rank the classifiers; it can only
  restate the support table.
- Support-1/2 classes: n = 1–2 per material per class. A single
  clause flips a class's F1 from 1.00 to 0.00 (e.g. TF-IDF's
  `data_protection` F1 0.67 on TEST rests on one clause). Nothing
  about a classifier can be concluded from n = 1.
- Where the comparison IS meaningful is the 10 learned classes
  (support ≥ 3): there the samples are 3–13 per class per material,
  and the finding is the one in §6.5 — TF-IDF trails slightly on
  TEST and leads on the independent corpus once the
  structurally-unpredictable labels are set aside. That finding
  itself rests on 56 + 79 matched pairs and should be read as
  "competitive, not proven better" — which is exactly why the
  verdict is INCONCLUSIVE and not BETTER.

## 8. Latency — results

Local measurements on this VM only — NOT production latency
guarantees, NOT SLAs. Per-clause classification time, pooled across
both test materials (149 predicted segments: 58 TEST + 91 m2b).
Rules time is the keyword scorer `_classify` per clause; TF-IDF time
is `classify_segments` per contract INCLUDING vectorization
(per-clause value = contract total / clauses in that contract, so
TF-IDF times are batch means, not per-call timings — the two
measurements are not strictly like-for-like, and the comparison
below is order-of-magnitude only). Full `segment_document` time is
reported as context (segmentation + classification together), never
as classification time. Retrain time (1,096.8 ms) is not part of
inference latency.

Final run (the run whose output is saved at
`~/workspace/m2b-comparison-run-output.txt`):

| Classifier | n | Mean (ms) | p50 (ms) | p95 (ms) | Min | Max |
|---|---|---|---|---|---|---|
| Rules `_classify` | 149 | 1.112 | 0.338 | 0.710 | 0.138 | 58.970 |
| TF-IDF `classify_segments` (incl. vectorization) | 149 | 0.179 | 0.156 | 0.238 | 0.117 | 2.477 |
| `segment_document` end-to-end per clause (context) | 11 | 1.220 | 0.419 | 6.201 | — | — |

Replication (first run, before the `ruff format` pass): rules mean
0.875 / p50 0.325 / p95 0.712 / max 35.826; TF-IDF mean 0.384 / p50
0.166 / p95 2.835 / max 2.835; segment end-to-end mean 0.950 / p50
0.426 / p95 6.237. The deterministic metrics were identical across
runs; only latency samples moved.

Reading:

- **Both classifiers are sub-millisecond per clause at the median**
  (rules 0.34 ms, TF-IDF 0.16 ms). Neither is a latency bottleneck
  at this scale, and latency does not decide this comparison.
- **The max values are single-call outliers under load, not
  representative timings.** The rules max (59.0 ms final run,
  35.8 ms first run) did not reproduce on re-measurement: a
  follow-up probe timing `_classify` clause by clause found the
  slowest call to be 5.8 ms (the whole-document consult clause,
  4,151 characters, one region) and 0.94 ms on TEST. The maxima are
  first-call / load-spike artefacts.
- **TF-IDF's p95 moved between runs (2.835 ms → 0.238 ms) because
  its per-clause values are contract-batch means of only 11
  batches.** A single slow batch moves the p95. Do not quote the
  TF-IDF p95 as a stable number; the p50 (0.16 ms both runs) is the
  stable figure.
- **Load during measurement was high.** Load average was
  (5.44, 2.17, 0.80) before and (5.24, 2.18, 0.82) after the final
  run (1-min load ~5.4: other agents' pytest suites were running on
  the shared VM at the time), and (4.86, 4.40, 4.48) → (5.35, 4.51,
  4.52) on the first run. These are noisy shared-VM measurements;
  treat every figure above as order-of-magnitude only.

## 9. Verdict + activation recommendation

### 9.1 Verdict: INCONCLUSIVE

Applying the §2.2 rule (written before the run) to the §6 numbers:

| Material | Accuracy gap (TF-IDF − rules) | Macro-F1 gap (TF-IDF − rules) | WORSE holds? |
|---|---|---|---|
| TEST | 0.914 − 0.983 = **−0.069** (≤ −0.03 ✓) | 0.837 − 0.946 = **−0.109** (≤ −0.03 ✓) | Yes |
| m2b-eval-1 | 0.895 − 0.907 = **−0.012** (inside the 0.03 margin ✗) | 0.841 − 0.929 = **−0.088** (≤ −0.03 ✓) | No — accuracy leg fails |

WORSE requires both metrics ≤ −0.03 on BOTH materials; it holds on
TEST and fails on m2b (the accuracy gap there is one clause: 77 vs
78 of 86). BETTER fails on every leg. The code verdict
(`verdict_for`, unit-tested on hand-computed cases) returns
INCONCLUSIVE, and the rule was not adjusted after the run.

The INCONCLUSIVE label is doing real work here, not hedging: the
two classifiers' headline gap is a training-data gap (§6.5, §7.5).
TF-IDF is clearly weaker where it was never trained, competitive
where it was, and unusable as-is where it must decide whether to
answer (§7.4). None of those three facts alone is a verdict; together
they are exactly the case the INCONCLUSIVE branch was written for.

### 9.2 Activation recommendation: RETAIN the rules classifier

Per §2.3, an INCONCLUSIVE verdict means: **retain `m2a-rules-2` as
the production path; do NOT activate TF-IDF.** Nothing in this
workstream changes the production path, and no activation is
proposed. The API stays on `m2a-rules-2`.

### 9.3 What additional evidence would decide it

In order of decisiveness:

1. **Training support for `assignment` and `renewal` (and more for
   the support-1/2 classes).** The 7 automatic misses are 78% of
   TF-IDF's m2b errors and the whole of its macro-F1 deficit's
   structural core. With even 3–5 training examples per label, the
   comparison would measure the classifiers instead of the support
   table. This is the single step that would most change the
   verdict — and it is a data-authoring decision (new synthetic
   contracts in the authorized training split), not a modelling one.
2. **A second independent corpus.** The most interesting finding
   here — TF-IDF ahead 77/79 vs 71/79 on learnable m2b pairs — rests
   on one independent corpus. A second separately-authored corpus
   would show whether that advantage replicates or is a one-corpus
   fluke. Until then it is "competitive, not proven better".
3. **Calibrated probabilities (or an accepted abstention policy).**
   No TF-IDF prediction anywhere reaches 0.5 confidence (max 0.477
   TEST / 0.444 m2b), so the §5.4 harness rule abstains on 100% of
   predictions, and the model's own 0.15 rule declines on 48% of
   independent-corpus inputs — mostly inputs it had right. Any
   future activation case must either recalibrate the probabilities
   or explicitly adopt a threshold policy whose decline rate the
   founder accepts; the current numbers support neither.
4. **A parent-inheritance equivalent for TF-IDF.** Two of TF-IDF's
   TEST errors (delivery 1.2, confidentiality 2.2) are clauses with
   no operative keyword that the rules save only by inheriting the
   section parent's label. A statistical classifier with no
   inheritance mechanism will keep losing exactly those clauses.

## 10. Verification (run 2026-11-19)

- `segmentation.py` SHA-256 (end of work):
  `8175e735ff1b1ea2a83adcd609e32f7997b13f8d02500618ee33b85144126d24`
  — identical to the frozen value (docs/m2/03 §12). The frozen
  classifier was never edited. No `app/` code was touched by this
  workstream (test + docs only).
- Gate test, gated run (cwd `backend/`):
  `PACTSCOPE_RUN_M2B_EVAL=1 python -m pytest
  tests/evaluation/test_m2b_comparison.py -q -s` — **5 passed**
  (4 helper unit tests + 1 gate test). Full printed report saved at
  `~/workspace/m2b-comparison-run-output.txt`.
- Skip check (no env var): `python -m pytest
  tests/evaluation/test_m2b_comparison.py -q` — 4 passed, 1 skipped
  with the clear skip reason.
- `ruff check` on new files: clean. `ruff format --check` on new
  files: clean.
- `mypy`: no `app/` code touched (nothing to check).
- Files created (this workstream only):
  `backend/tests/evaluation/test_m2b_comparison.py`,
  `backend/tests/evaluation/comparison_helpers.py`,
  `docs/m2/06-evaluation-m2b.md`. No other files edited.
- Environment incident during verification: midway through the
  verification runs a VM replacement wiped the apt PostgreSQL
  binaries, so the shared conftest DB fixture failed at setup
  (`sqlalchemy` connection error to 127.0.0.1:5433) and the re-run
  errored before any comparison code executed. Recovered by the
  documented path (AGENTS.md 2026-11-18 lesson): the cluster data
  dir (`~/workspace/pactscope/.pgdata`) and the `postgres` OS user
  had survived; the binaries were reinstalled (another agent's
  concurrent `apt-get` had already restored them — the local
  `apt-get update` hit a lock held by processes 2088/4593), then
  `bash scripts/db-start.sh` brought the cluster up on 5433. The
  gate test was then re-run on the final formatted files and passed
  (5 passed); the deterministic metrics are identical to the
  pre-incident run. This test needs no database — the failure was
  the shared conftest fixture, not the comparison — but the
  verification re-run was done through pytest properly rather than
  bypassing the fixture.
