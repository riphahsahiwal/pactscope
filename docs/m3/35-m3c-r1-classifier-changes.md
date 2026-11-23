# M3-C-R1 workstream C — classifier `m2c-rules-4`: indemnity / confidentiality / liability-cap correction

Branch `work/m3c-r1-c`, 2026-11-21. Fixes the LABEL (not just the contest) for the
M3-C indemnity→confidentiality mislabels. No TEST-set evaluation was run by this
workstream; all numbers below are DEV only (`m3c-eval-1` DEV, `m3b-r2-eval-1` DEV,
`m2a`–`m2d` DEV, R1 DEV).

## 1. Summary

M3-C verdict: NOT COMPLETE — `confidentiality_survival` FDP 0.400 vs ≤0.30 (12/12 FPs
upstream, indemnity→confidentiality); `indemnity_scope` recall 0.250 (4/16);
`liability_cap` recall 0.414. Gold-level P=R=F1=1.000, so the rules are fine on
correct labels; the classifier label was wrong.

Under `m2c-rules-4`, on DEV:

- indemnity→confidentiality mislabels: m3c DEV 6 → 0, R2 DEV 2 → 0 (8/8 target
  clauses fixed, including the pivot `m3c-nda-02-c19` and the R2 delivery tie
  `m3b-r2-supply-01-c16`).
- m3c DEV end-to-end: P/R/F1 0.895/0.789/0.838 → 0.995/0.938/0.966
  (TP/FP/FN 153/18/41 → 182/1/12), FDP 0.105 → 0.005.
  Per-category: `liability_cap` 0.706/0.414/0.294 (12/5/17) → 1.000/1.000/0.000
  (29/0/0); `indemnity_scope` 1.000/0.250/0.400 (4/0/12) → 1.000/1.000/0.000
  (16/0/0); `confidentiality_survival` 0.600/1.000/0.400 (18/12/0) →
  1.000/1.000/0.000 (18/0/0). All other categories unchanged.
- R2 DEV end-to-end: 0.891/0.873/0.882 → 0.928/0.940/0.934 (131/16/19 → 141/11/9),
  FDP 0.109 → 0.072. Gold identical (0.955/0.980/0.967).
- R1 DEV: gold 78/0/0 and e2e 71/0/7 — identical to v3 on the same head (see §7.4).
- Boundaries unchanged on every DEV corpus (see §4). No other matched clause's
  label changed on m3c DEV or R2 DEV (see §2.4).

## 2. The v4 changes as built

All three mechanisms are classification-only, deterministic, and v4-gated
(`patterns is _KEYWORD_PATTERNS_V4`); v1/v2/v3 code paths are untouched and frozen.
Design basis: `docs/m3/32` (workstream A root-cause) causes #1–#3, ranked in that
order; taxonomy `docs/m2/02` §2.9/§2.10/§4.1.

### 2.1 Indemnity subject test — cause #1 (no operative-effect test)

New `_subject_override` test (4th in the fixed first-match order, after notices,
before ip) in `backend/app/services/segmentation.py`, v4-only. An operative
cover-promise — an indemnify / hold-harmless verb plus a loss/claim/cost/liability
object within 80 chars (crossing newlines via `[\s\S]`) — beats any topic word,
however the keywords scored it (including a higher scorer, e.g. ip 2 vs indemnity 1).

- Verb pattern: `\b(indemnif(?:y|ies|ied|ying)|hold\w*\s+harmless)\b`. Noun forms
  ("indemnity", "indemnification") are deliberately excluded — they are already
  keywords; the test needs an operative verb.
- Position guards on the full lowercased text: the verb must precede any
  secrecy-duty verb (confidentiality-first + indemnity-second stays confidentiality)
  and any cap statement (cap-first = cap; cap AFTER the verb = indemnity carrying
  its own cap, taxonomy §2.10). Placed after notices (a notice-method clause is
  not re-labelled) and before ip (indemnity with a trade-mark trigger stays
  indemnity, taxonomy §2.11 exclusion).
- No first-operative-sentence requirement (sentence-splitting on lowercased text
  is fragile against numbered prefixes like "7."). Residual, documented: an
  ip/other-duty-first + indemnity-second clause resolves to indemnity with the
  rival recorded — genuinely contested per taxonomy §4.1, not a silent collapse.

DEV evidence (attestation probe, `~/workspace/r1c-scratch/attest_v3.txt`):
the probe pattern fires on 8/8 indemnity-gold and 0/455 other DEV clauses across
both corpora. All 16 indemnity-gold DEV matched clauses contain an indemnify verb
+ loss/claim object in the first operative sentence; attested max verb→object gap
~54 chars (80-char window has headroom). "hold harmless" occurs ONLY in
indemnity-gold clauses on DEV (8 m3c matched; 0 elsewhere in m3c+R2 matched; 0
anywhere in the m2a–m2d/R1/M3-B fixture manifests). No liability_cap-gold DEV
clause mentions indemnif/indemnity/hold harmless.

### 2.2 Secrecy-duty gate for the bare `confidential` stem — cause #3

New `_apply_v4_confidentiality_gate` in `_classify_v2`, applied after `_score_types`
and before winner selection, v4-only. The `confidential` stem scores only when the
clause states a secrecy duty (`_SECRECY_DUTY_RE`: `keep … confidential/secret`
within 120 chars; `(must|shall|will|should) not (disclose|reveal|use|share|publish|
divulge|communicate)`; `not (to)? (disclose|…)`; `never (disclose|…)`; `duty of
confidence`; `(safeguard|protect) … (confidential|confidentiality)` within 40;
`treat … as confidential`). Other confidentiality keywords ("non-disclosure",
"proprietary information", "secret") keep credit. "shall not apply" is deliberately
NOT a duty verb (an exceptions sentence states no duty). The duty search uses the
full clause text (heading included); the confidentiality row is re-matched excluding
"confidential" when no duty is present.

DEV evidence (duty probe, `~/workspace/r1c-scratch/probe_duty.py`): the duty
pattern covers 50/50 confidentiality-gold DEV clauses (m3c 18/18, R2 12/12, m2c
3/3, m3b 7/7, R1 10/10; m2b has 0 conf-gold DEV clauses) and blocks 0
indemnity-gold clauses (no duty match before the indemnify verb anywhere).

### 2.3 "hold harmless" as an indemnity phrase keyword — cause #3

Added to `_KEYWORD_RULES_V4` only (derived from V2): `"hold harmless"`, phrase,
weight 2 in body. DEV evidence as in §2.1.

### 2.4 Mechanism independence (counterfactual probe)

`~/workspace/r1c-scratch/probe_mech.py` — base = full v3 `_classify_v2`; each
counterfactual toggles ONE mechanism; replicas verified 0 mismatches vs real
`_classify_v2` for both v2 and v4 patterns. On m3c + R2 DEV matched clauses:

| Mechanism alone | Target clauses fixed (of 8) | Other matched clauses' labels changed |
|---|---|---|
| Secrecy-duty gate | 7/8 (all except R2 supply-01-c16 delivery tie — no `confidential` stem there) | 0 |
| Indemnity subject test | 8/8 (incl. delivery tie) | 0 |
| "hold harmless" keyword | 6/8 (the six m3c c19s; not R2 c12 which lacks it, not R2 c16) | 0 |
| Full v4 | 8/8 | 0 |

The three mechanisms are redundant by design: each alone fixes most targets and
none disturbs any other matched clause. (An earlier flawed probe version dropped
ALL subject tests in its counterfactuals and falsely reported "breaks" — discarded;
the corrected probe above is authoritative.)

## 3. Hard negatives — results per §4 shape

All shapes are tested explicitly in `backend/tests/unit/test_segmentation_m2c_r4.py`
(38 tests; §5 of that file; fresh synthetic wording, invented parties Northgate
Logistics Ltd / Harbourlight Trading Ltd / Kestrel Foods Ltd — never copied from
any corpus). All 38 pass under v4; 34 fail under v3 (red-green verified).

- **(a) Confidentiality clauses mentioning liability** → `confidentiality`.
  Pass. The liability mention scores nothing that beats the secrecy duty.
- **(b) Indemnities involving confidential information** → `indemnity`, no rival.
  Pass. The subject test fires on the verb + loss object; the defined-term
  "Confidential Material" no longer scores without a duty.
- **(c) Indemnification for disclosure or data incidents** → `indemnity`, rival
  `data_protection`, overridden. Pass. The operative verb wins; the rival is
  recorded, not hidden.
- **(d) Both indemnity and confidentiality provisions in one clause** — per
  taxonomy §4.1 (exactly one primary type, rival in `secondary_candidate`,
  tie never high-confidence): secrecy-first → `confidentiality`, rival
  `indemnity`, medium; indemnity-first → `indemnity`, rival `confidentiality`,
  medium. Pass, both directions. The clause is NOT collapsed to one label by
  accident: the primary follows the first operative duty (position guard, §2.1)
  and the other duty survives as the rival at medium confidence.
- **(e) Definitions and exceptions without operative obligations** — a definitions
  clause is undisturbed (its label is decided by the "means" verb, not by the
  defined term); a standalone exceptions fragment scores 0 → `other`/low at
  segment level (the pre-existing zero-score quirk: `_classify_v2` returns the
  taxonomy-first type on score 0, which `segment_document` never surfaces —
  it takes the inheritance branch instead). Pass.
- **(f) Indemnity clauses containing ordinary confidentiality vocabulary** →
  `indemnity`. Pass.
- **(g) Liability caps and indemnity carve-outs** (taxonomy §4.1 worked overlap):
  a cap citing indemnity → `liability_cap` (subject test does not fire — no
  operative indemnify verb before the cap); a cap with an indemnity carve-out →
  `liability_cap`; an indemnity with its own cap (cap AFTER the verb) →
  `indemnity` (subject test fires). Pass, all three.
- **(h) Multi-clause references involving indemnity and liability limits** →
  `["indemnity", "liability_cap"]` (two clauses, one label each). Pass.

No §4 shape breaks under v4; no trade-off with counts appears.

## 4. Boundary no-change proof

`~/workspace/r1c-scratch/probe_diff.py` (v3 vs v4 span sets per contract) and the
harness runs below. Clause boundaries (exact spans) are IDENTICAL v3 vs v4 on:

- m3c DEV: P=0.9804 R=0.9363 F1=0.9579, TP 250/267, 255 predicted — identical.
- R2 DEV: P=0.9752 R=0.9657 F1=0.9704, TP 197/204, 202 predicted — identical.
- R1 DEV: exact spans 132/132 — identical.
- m2a–m2d DEV probe (`eval_r1_v4.py`): v4 == v3 on every split.
- Synthetic 6-clause boundary doc in the new unit tests: spans identical v3 vs v4;
  only the indemnity label changes (v3 `[…, "confidentiality", …]` →
  v4 `[…, "indemnity", …]`).

Exactly 11 matched-clause changes on m3c + R2 DEV, all label/rival only, no span
change: 8 target indemnity fixes + 3 survival clauses losing a spurious
confidentiality rival (label unchanged: m3c saas-01-c38, franchise-01-c40, R2
saas-01-c28 — survival/None/medium). c19s go confidentiality/indemnity/medium →
indemnity/None/high (numbered) or /medium (unnumbered); R2 supply-01-c16 goes
delivery/indemnity/medium → indemnity/delivery/medium.

Observation, frozen reproduction only (NOT tuning — no TEST decision was taken from
it): on the m2a–m2d TEST splits, v4 == v3 except m2c TEST completeness 0.931 →
0.948 (+1 clause, same TP=58, boundaries identical). Attribution:
`m2c-lease-01-c11`, gold indemnity, v3 `liability_cap` → v4 `indemnity` — the
"Clause 5. Insurance and Liability … must indemnify the Lessor against any claim…"
clause, fixed by the intended subject-test mechanism (the "Insurance and Liability"
heading outscored indemnity under v3). Recorded here so the coordinator's gate
sees it; it was not used to design or tune anything.

## 5. Rival-generation change

`secondary_candidate` semantics are unchanged (in-memory field; workstream D
persists it; E consumes it). WHEN a rival is produced changes in two ways, both
measured on DEV:

- Rivals that existed only because the label was wrong disappear with the fix:
  m3c DEV rival present 54 → 46, rival==gold 6 → 0, rival-on-correct 48 → 46;
  R2 DEV rival present 50 → 48, rival==gold 3 → 1, rival-on-correct 47.
  rival==gold is 0 on m3c because the 6 clauses that used to carry a correct rival
  now carry the correct PRIMARY — the rival is gone because the contest is
  resolved, not because rivals are suppressed.
- The one remaining R2 rival==gold is `m3b-r2-service-01-c15` (gold `liability_cap`,
  predicted `payment`, rival `liability_cap`) — a pre-existing mislabel the heading
  double-count amplifies (see §8); the rival is correct there.
- 3 survival clauses lose a spurious confidentiality rival (label unchanged, §4).
- The delivery tie now records its rival on a CORRECT label (R2 supply-01-c16:
  indemnity/delivery/medium) — the rival is preserved where the contest is real.

The rival is still NOT blindly trusted: 46/46 (m3c) and 47/48 (R2) rival-carrying
clauses are correctly labelled with a genuine runner-up. Unit tests cover this
(termination/notices 1–1 tie keeps termination + rival notices;
confidentiality/term tie keeps confidentiality + rival term; correctly-labelled
clauses keep their primary under v4).

## 6. Version registry record

All three §15.1a places, plus the new v4-only flags:

1. `backend/app/services/segmentation.py`: `CLASSIFIER_VERSION_V3 = "m2c-rules-3"`
   (now frozen); `ACTIVE_CLASSIFIER_VERSION = "m2c-rules-4"`;
   `KNOWN_CLASSIFIER_VERSIONS` now the 5-tuple
   `("m2a-rules-2", "m2c-rules-1", "m2c-rules-2", "m2c-rules-3", "m2c-rules-4")`;
   new `_KEYWORD_RULES_V4` / `_KEYWORD_PATTERNS_V4`; new `_SECRECY_DUTY_RE`,
   `_INDEMNITY_VERB_RE`, `_INDEMNITY_CAP_GUARD_RE`,
   `_apply_v4_confidentiality_gate`; `_subject_override(..., indemnity_test:
   bool = False)` with the new test 4 (old tests 4–8 renumbered 5–9);
   `segment_document` flags: `new_rules` (v1+v2+v3+v4), `new_rules_v2` (v2+v3+v4),
   `new_rules_v3` (v3+v4: page-boundary guard + uncertainty flags),
   `new_rules_v4` (v4 only). `SegmentedClause.secondary_candidate` docstring:
   "m2c-rules-2 only" → "m2c-rules-2 and later"; `uncertainty_flags` docstring:
   "m2c-rules-3 only" → "m2c-rules-3 and later".
2. `backend/app/services/risk_rules.py`: `KNOWN_CLASSIFIER_VERSIONS` gains
   `"m2c-rules-4"` — one tuple entry only, registration, not a rule change.
   Workstream E owns all other `risk_rules.py` changes and is told by this doc
   and the workstream-C report.
3. `docs/m2/01-segmentation-design.md`: §5 (v3 → frozen, v4 entry added) + new §17.

## 7. Verification (DEV only)

### 7.1 m3c DEV harness under v4 — 4/4 pass

`PACTSCOPE_M3C_CLASSIFIER_VERSION=m2c-rules-4 PACTSCOPE_M3C_RULE_VERSION=m3b-rules-3`
(JUnit `~/workspace/r1c-scratch/m3c-dev-v4.xml`):

- Gold: OVERALL 1.000/1.000/1.000 (unchanged).
- Segmentation: exact F1 0.958 (unchanged), classification accuracy 0.944 → 0.968,
  macro-F1 0.916 → 0.951, completeness 0.884 → 0.906 (242/267); abstentions 6
  (2.4%); targeted unnumbered-PDF family F1 0.867 (unchanged).
- E2E DEV: OVERALL 0.995/0.938/0.966, TP/FP/FN 182/1/12 (v3: 0.895/0.789/0.838,
  153/18/41), FDP 0.005 (was 0.105). Per-category v3→v4: liability_cap
  0.706/0.414/0.294 (12/5/17) → 1.000/1.000/0.000 (29/0/0); indemnity_scope
  1.000/0.250/0.400 (4/0/12) → 1.000/1.000/0.000 (16/0/0);
  confidentiality_survival 0.600/1.000/0.400 (18/12/0) → 1.000/1.000/0.000
  (18/0/0); termination_rights, auto_renewal, limitation_period,
  change_of_control unchanged at 1.000; payment_terms unchanged 1.000/0.909
  (20/0/2); ip_ownership unchanged 0.950/0.792 (19/1/5); governing_law unchanged
  1.000/0.615 (8/0/5).
- Attribution: FP upstream 13 / rule 5 → upstream 1 / rule 0; FN upstream 41 /
  rule 0 → upstream 12 / rule 0. The 1 remaining FP is ip_ownership
  (m3c-franchise-01, upstream-error, unmapped ip segment); the 12 remaining FNs
  are the known segmentation losses (payment/ip/governing-law merges), NOT
  classification. Per-contract e2e recall v4: nda 1.000, service 1.000, supply
  1.000, saas 0.781, franchise 0.844, distribution 1.000 (v3: 0.844/0.853/0.844/
  0.625/0.719/0.844).

> **Amendment 2026-11-23 (F-19 Workstream C, C-12 — UNRESOLVED, both
> accounts preserved):** the "FP upstream 13 / rule 5" attribution above
> disagrees with the M3-C completion report §5, which records the same
> M3-C DEV FP attribution as **12 upstream / 5 rule** ("Attribution
> (recorded per FP/FN in the results JSON): FP 12 upstream-error / 5
> rule-error; FN 37 upstream-error / 0 rule-error"). Neither number has
> been changed here: the disagreement was already flagged as unresolved
> in the R1 completion report §14 item 8, and no re-derivation was
> attempted. A future reader must not pick one number by fiat;
> resolution needs a re-attribution from the recorded results JSON by
> a coordinator, not a doc edit. Recorded in `docs/MEMORY.md` §10.
>
> **Resolution 2026-11-23 (F-19 coordinator, C-12 — RESOLVED): both
> accounts are correct, for different runs.** The M3-C report's 12/5
> is the judged M3-C DEV run (classifier `m2c-rules-3`, rules
> `m3b-rules-3`; report §5 table sums to 156/17/37, and 12 + 5 = 17,
> so its attribution is internally consistent — the 12 are the
> confidentiality FPs, all upstream; the 5 are the liability_cap
> rule-error FPs; ip_ownership FP = 0 in that run). The 13/5 in §7.1
> above is the R1 workstream's re-run of the same harness under
> classifier **`m2c-rules-4`** (see the env header of this section);
> its per-category v3 numbers sum to 153/18/41, and 13 + 5 = 18, so
> that attribution is also internally consistent — the 13th upstream
> FP is the ip_ownership FP (m3c-franchise-01, unmapped ip segment).
> The FN side agrees the same way: 41 vs 37, a difference of 4 =
> ip_ownership (5 vs 4) + governing_law (5 vs 2). Every difference
> between the two tables is confined to ip_ownership and
> governing_law, the categories the m2c-rules-4 change touched. The
> apparent contradiction was a mislabelled comparison: §7.1's
> parenthetical "v3" numbers are not the judged M3-C run. No number
> in either record is changed by this resolution.

### 7.2 R2 DEV harness under v4 — 2/2 pass

(JUnit `~/workspace/r1c-scratch/r2-dev-v4.xml`.) Gold OVERALL 0.955/0.980/0.967,
support 150 — identical to v3. E2E OVERALL 0.928/0.940/0.934, support 150
(v3: 0.891/0.873/0.882). Per-category e2e v3→v4: liability_cap 0.727/0.667/0.696 →
0.880/0.917/0.898 (16/6/8 → 22/3/2); indemnity_scope 0.909/0.667/0.769 →
0.933/0.933/0.933 (10/1/5 → 14/1/1); confidentiality_survival 0.778/0.875/0.824 →
0.875/0.875/0.875 (14/4/2 → 14/2/2); termination_rights, auto_renewal,
ip_ownership, governing_law unchanged at 1.000; payment_terms unchanged
0.933/1.000; limitation_period and change_of_control unchanged (0.929/0.929 and
0.833/0.833).

> **Note 2026-11-23 (F-19 Workstream C, C-14 — explained, not a live
> contradiction):** the R2 DEV v4 e2e figure above is 141/11/9 (11 FPs),
> while `docs/m3/36` §3 Variant C records R2 as 141/10/9 (10 FPs).
> Both stand: the §7.2 runs evaluated with X-03 dormant (rivals not
> yet persisted when they ran), while Variant C evaluates with X-03
> live and removes one R2 `liability_cap` FP (the LC-02 single-fires
> pair `{service-c08, c24}`). See `docs/m3/36` §3.4 for the full
> reconciliation. Do not "fix" either number. Recorded in
> `docs/MEMORY.md` §10.

### 7.3 m2a–m2d + R1 DEV probe under v4 — no regression

Probe `~/workspace/r1c-scratch/eval_r1_v4.py` (`~/workspace/r1c-scratch/eval_r1_v4.json`):
v4 == v3 on every m2a–m2d DEV split; frozen-version reproduction passes (v1 and v2
reproduce their recorded baselines exactly). R1 DEV v4: exact 132/132, correct
132/132, completeness 1.000 — identical to v3.

### 7.4 R1 DEV harness under v4 — 2/2 pass

`PACTSCOPE_RUN_M3B_R1_EVAL=1`, `test_m3b_r1_gold_dev` + `test_m3b_r1_e2e_dev`
(JUnit `~/workspace/r1c-scratch/r1-dev-v4.xml`). Gold 78/0/0 (1.000/1.000/1.000).
E2E 71/0/7 (1.000/0.910/0.953). The e2e figure is IDENTICAL to v3 run on the same
head: the same two tests were re-run in a temp worktree at `c779c92` (v3 ACTIVE +
D merge, no v4) and produced byte-identical numbers (71/0/7, same 7 annotations).
The 7 FNs are all `rule-error` with `segmented_labels == gold_labels` on every
involved clause (notices, confidentiality, termination, assignment, renewal) —
a rule-side effect, not a classifier effect; R1 segmentation is 132/132 under
both versions. The 78/0/0 recorded in `~/workspace/pactscope/.tmp/m3b-r1-eval-results.json`
is stale: written 2026-11-20 22:37 UTC, before the M3-C head and before D's merge.
Workstream E owns the 7 rule-error FNs.

### 7.5 Unit tests

- New `backend/tests/unit/test_segmentation_m2c_r4.py`: 38 tests, 38/38 pass under
  v4 (JUnit `~/workspace/r1c-scratch/r4-green.xml`; post-format re-run
  `r4-green-postfmt.xml` also 38/38). Red phase: 34 fail on v3, 4 pass
  (frozen-only tests) (`r4-red.xml`).
- Existing segmentation unit files (`test_segmentation.py`,
  `test_segmentation_m2c.py`, `test_segmentation_m2c_r2.py`, `test_segmentation_m3c.py`,
  `test_segmentation_quality.py`): 131 tests. v3 baseline on the same head
  (`c779c92` temp worktree): 130 pass / 1 fail. v4: 125 pass / 6 fail
  (JUnit `~/workspace/r1c-scratch/seg-existing-v4.xml` vs `seg-existing-v3.xml`).
  The 6 are: 1 pre-existing D-caused failure (see §9.2) + 5 v4-triggered
  (4 pure version pins + 1 diagnostic version gate, see §9.1/§9.3). No other
  test changed outcome.
- API spot checks under v4: `test_clause_endpoints.py::
  test_segment_then_list_filter_paginate_and_read` PASSES (asserts ACTIVE);
  `test_analysis_api.py` 11/13 pass, exactly the 2 known pin failures (§9.1).
  (JUnit `~/workspace/r1c-scratch/api-v4.xml`; 13 tests, 0 errors.)
- `ruff check` + `ruff format --check` over `app/ tests/ migrations/` in the
  worktree: clean (161 files formatted). The 3 findings were all in this
  workstream's own files (E501 on the lengthened `risk_rules.py` tuple line;
  2 import-sort findings in the new test file) and were fixed with ruff's
  autofix/format on those files only.

## 8. Deliberately NOT changed

- **Generic taxonomy-order tie-break** — kept. 30 non-indemnity 1–1 ties on DEV
  resolve correctly today (termination/notices, confidentiality/term,
  term/renewal, renewal/notices, assignment/notices, survival/confidentiality
  with heading hit 1–0, notices/delivery); only the indemnity pairs were wrong,
  and the subject test + gate fix those without touching the tie-break.
- **Heading double-count fix — STOPPED.** Zeroing the heading region for
  body-like headings (201/447 matched DEV clauses have body-like headings) would
  flip 7 currently-CORRECT DEV winners to wrong: renewal→term ×2 (m3c nda-01-c07,
  supply-01-c07), notices→confidentiality (R2 nda-01-c21), liability_cap→payment
  (R2 supply-01-c15), indemnity→delivery (R2 supply-01-c17), notices→delivery ×2
  (R2 supply-01-c27, franchise-01-c27). c11's spurious payment rival would
  disappear, but at that cost. Evidence: `~/workspace/r1c-scratch/probe_headings.py`
  → `headings_v3.txt`. The remaining R2 mislabel `m3b-r2-service-01-c15`
  (gold liability_cap, predicted payment, rival liability_cap) is a consequence
  of this stop: the double-count amplifies the margin. It is recorded, not fixed.
- **Re-weighting the `indemnif` stem to 2** (A's mechanism 6, ranked last) —
  unmeasured blast radius; not needed given §2.4.
- **"cover" as a keyword** — "cover" occurs ONLY in indemnity-gold clauses on DEV
  (12 clauses, all "Cover for Loss" headings + indemnify verbs) but is generic
  per A; not added.
- **"cover … against/for … loss" as a subject-test verb form, "reimburse" /
  "defend" as indemnity verbs** — no DEV body-verb attestation (reimburse/defend
  are ambiguous and unattested as indemnity-only); not included.
- **First-operative-sentence requirement for the subject test** — fragile against
  numbered prefixes; position guards (§2.1) do the same job.
- **Boundary/splitting logic** — untouched. Any boundary change is out of scope;
  none occurred (§4).
- **X-03 alone** — not used as the fix. Per A, X-03 alone on DEV passes the FDP
  bar on the letter (CS FDP 0.400 → 0.000) while losing ~10 correct findings
  (TP 153 → 143, FN 41 → 51, indemnity recall stays 0.250). v4 fixes the label,
  so X-03 (workstream D) now guards genuinely contested clauses instead of
  masking a systematic mislabel.

Remaining mislabels (pre-existing, different mechanisms, out of scope): m3c DEV 8
(other→non_solicitation 4, payment→other 4 — score-0 inheritance); R2 DEV 10
(entire_agreement→survival 2, liability_cap→payment 1, non_solicitation→term 2,
other→non_solicitation 3, other→term 2).

## 9. Known fallout and follow-ups (coordinator-owned unless noted)

### 9.1 Version pins — coordinator-owned, do NOT edit in this branch

The version bump moves ACTIVE to v4; files pinning the literal `"m2c-rules-3"`
now fail (all are assertions on the version stamp, not on behaviour — the
underlying span/label/confidence comparisons in the same tests still pass):

- `backend/tests/unit/test_segmentation_m2c_r2.py::test_version_constants` —
  pins ACTIVE == "m2c-rules-3" and the 4-version tuple.
- `backend/tests/unit/test_segmentation_m3c.py::test_m3c_version_registered` —
  pins ACTIVE == "m2c-rules-3" and the 4-version tuple.
- `backend/tests/unit/test_segmentation_m3c.py::test_m3c_segmenter_rules_are_v2_rules` —
  fails ONLY on `b.classifier_version == "m2c-rules-3"` (line 191); the
  span/label/confidence/number/heading tuple comparison passes.
- `backend/tests/unit/test_segmentation_m3c.py::test_layout_pdf_unnumbered_sections_split_per_paragraph` —
  fails ONLY on `all(c.classifier_version == "m2c-rules-3")` (line 225); the
  label list `[confidentiality, confidentiality, payment, payment]` passes.
- `backend/tests/integration/test_analysis_api.py:72,287` — pins
  `body["classifier_version"] == "m2c-rules-3"` (docs/m2/01 §16.5 still says
  `"m2c-rules-2"` there; the file was updated to v3 pins when v3 landed and the
  §16.5 text is stale on the literal — the line numbers match). 11/13 pass;
  exactly these 2 fail, with `assert 'm2c-rules-4' == 'm2c-rules-3'`.
- `web/e2e/risk-candidates.spec.ts` and `web/e2e/segment-action.spec.ts` assert
  literal `"m2c-rules-2"` strings (per §16.5; not re-verified this round).

### 9.2 Workstream D fallout (pre-existing, not v4-caused)

- `test_segmentation_m2c_r2.py::test_secondary_candidate_is_in_memory_only`
  fails on the v3 head too (verified in the `c779c92` temp worktree: the only
  failure there, 130/131 pass). D's migration 010 added a `secondary_candidate`
  column to the persisted `clauses` table, so `hasattr(Clause,
  "secondary_candidate")` is now True. The test's premise ("X-03 still cannot
  fire on a persisted row") is superseded by D's X-03 persistence (docs/m3/34);
  D/coordinator own the update.
- **D must extend the diagnostic to v4:** `segmentation_quality.py`
  `FLAG_VERSION = "m2c-rules-3"`, `SAME_LABEL_GUARD_VERSIONS =
  ("m2c-rules-2", "m2c-rules-3")`. `test_segmentation_m3c.py::
  test_flags_agree_with_diagnostic` fails under v4 because D's diagnostic skips
  U10 recomputation for v4 clauses while the segmenter's U10 is IDENTICAL under
  v3 and v4 — proven by `~/workspace/r1c-scratch/probe_u10.py` (doc3 warranties:
  `('U10',)` under both v3 and v4; doc1 payment: `('U1',)` under both). The
  segmenter is innocent; the diagnostic's version gate is the cause.

### 9.3 Environment notes (this round)

- The `conftest.py` / alembic blocker from the start of this work (shared test DB
  at migration 010 while this branch was at head 009) was resolved by the
  coordinator's note: local `work/m3c-r1` was already at `c779c92` (D's migration
  010, `ea78304`, + coordinator head-pin 009 → 010) — `origin/work/m3c-r1` does
  NOT exist on the remote, so the merge used the local branch. Merged as
  `d2282c5` (clean, no conflicts, none of this workstream's exclusive files
  touched). The temporary copied 010 migration file was removed before the
  merge; the merge brought the real tracked file. No DB downgrade/stamp was done.
- Shared-DB contention during verification: workstream B started a DB-backed
  m3c eval run while this workstream's v3-check R1 comparison was running; both
  stalled ~6 minutes on relation locks (TRUNCATE vs SELECT). This workstream
  SIGTERMed its own comparison run (PID 23881, EXIT 143 — no DB mutation beyond
  the eval's own transactional truncate/seed), let B finish, and re-ran the
  comparison serially on a quiet DB — clean (§7.4). The coordinator's serial
  gate remains authoritative for DB-backed results.
- The full backend suite was NOT run (per brief: serial only, no full suite).

## 10. Files changed

Branch `work/m3c-r1-c` (base `work/m3c-r1` @ `1cfc0b2`, merged `work/m3c-r1` @
`c779c92` as `d2282c5`; never merged to anywhere else):

- `backend/app/services/segmentation.py` (classification logic only) — v4
  constants, rules, gate, subject test, flags.
- `backend/app/services/risk_rules.py` — one tuple entry (registration only).
- `backend/tests/unit/test_segmentation_m2c_r4.py` (new, 38 tests).
- `docs/m3/35-m3c-r1-classifier-changes.md` (this file).
- `docs/m2/01-segmentation-design.md` — §5 + new §17.

Commits: `c8a4dbd` (v4 implementation + tests), `d2282c5` (merge work/m3c-r1),
plus the docs commit carrying this file and the §5/§17 update.
