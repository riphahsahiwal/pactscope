# M3-B-R1 Pattern-Gap Fixes — Workstream C Evidence (`m3b-rules-2`)

**Status:** IMPLEMENTED, committed on `work/m3b-r1` in five parts
(`e8fd830`, `ce15379`, `9596230`, `c028b35`, `b4a73f1`).
**Scope:** `backend/app/services/risk_rules.py` (patterns only),
`backend/tests/unit/test_risk_rules.py` (21 new regression tests,
all red-green), `docs/m3/11` §13–§14.
**Method:** each fix was developed against the failure analysis in
`docs/m3/14` §6 plus the DEV gold inputs it had to match; each new
regression test failed on the pre-fix code first. No TEST split was
run, no gold label was changed, no threshold was moved.

> Plain English: the M3-B evaluation found the rules missing real
> risks (false negatives) and flagging clean clauses (false
> positives) for mechanical reasons — a currency the parser did
> not know, an apostrophe in "days'", a deadline written without
> the word "within". This document records, fix by fix, what
> changed and what it did to the DEV scores.

## 1. Overall before/after (DEV only)

Baselines are the `m3b-rules-2` code after workstream B's
heading-strip fix, before any workstream C fix. "m3b DEV" is
`m3b-eval-1` DEV (68 gold annotations); "fresh DEV" is
`m3b-r1-eval-1` DEV. Workstream A updated the fresh manifest
mid-round (71 → 78 DEV annotations, 7 added — the LP-03, IP-01
and indemnity cases in §5); fresh numbers before that update
are against the 71-annotation draft and are marked †.

| Level | Before (B) | After C (final) |
|---|---|---|
| m3b DEV gold | TP 58 / FP 17 / FN 10 — P 0.773, R 0.853, F1 0.811 | TP 66 / FP 4 / FN 2 — P 0.943, R 0.971, F1 0.957 |
| m3b DEV e2e | TP 56 / FP 21 / FN 12 — P 0.727, R 0.824, F1 0.772 | TP 62 / FP 6 / FN 6 — P 0.912, R 0.912, F1 0.912 |
| fresh DEV gold | TP 60 / FP 20 / FN 11† — P 0.769, R 0.845, F1 0.805 | TP 78 / FP 0 / FN 0 — P 1.000, R 1.000, F1 1.000 |
| fresh DEV e2e | TP 52 / FP 14 / FN 19† — P 0.788, R 0.732 (first measured after Group 8) | TP 62 / FP 5 / FN 16 — P 0.925, R 0.795, F1 0.855 |

Precision was not bought by declining to emit: TP counts rose on
every level (m3b gold 58 → 66, m3b e2e 56 → 62, fresh gold
60 → 78), and final coverage (share of gold annotations the
engine attempts at all) is 0.707 (m3b gold) and 0.727 (fresh
gold) — no category was silenced to improve precision.

The remaining m3b DEV gold gaps (FP 4, FN 2) are all disputed
cases (§14 of `docs/m3/11`): IS-03 ×2, GL-03 ×1, CS-01 ×1 (FPs);
CoC-02 ×2 (FNs). No fix in this round addresses them, by design.

**FDP budget.** No fix pushed any per-category FDP above 0.30 on
DEV at gold level (worst: m3b indemnity 0.182, fresh 0.000). One
e2e exception: fresh DEV `termination_rights` FDP 0.385 (5
TR-02 FPs on segmentation-split clauses). It is not caused by any
fix in this round — it was 0.385 at the first e2e measurement
(after Group 8) and is unchanged since; the rule is identical at
both levels (gold TR FDP 0.000) and the split is upstream
segmentation, out of this workstream's scope. See §6.

## 2. Per-group deltas (gold level)

Measured after each group on both DEVs. Fresh numbers marked †
are against the 71-annotation draft manifest.

| Group | Fix | m3b gold TP/FP/FN | fresh gold TP/FP/FN |
|---|---|---|---|
| — | Baseline (B) | 58 / 17 / 10 | 60 / 20 / 11† |
| 1 | Currency audit + "days'" | 55 / 10 / 13 | 59 / 13 / 12† |
| 8 | TR negation + holders | 59 / 10 / 9 | 63 / 13 / 8† |
| 2 | LP-01 forms + LP-02 posting | 63 / 10 / 5 | 68 / 14 / 3† |
| 3 | PT-01 timing + levy | 64 / 9 / 4 | 77 / 5 / 1 |
| 4 | PT-04 bare currency | 65 / 9 / 3 | 78 / 5 / 0 |
| 5 | AR non-renewal | 66 / 9 / 2 | 78 / 5 / 0 |
| 6 | CoC consent / notice duty | 66 / 5 / 2 | 78 / 1 / 0 |
| 7 | IS-02 reverse cross-ref | 66 / 4 / 2 | 78 / 1 / 0 |
| 9 | IP-03 statements | 66 / 4 / 2 | 78 / 0 / 0 |
| 10 | IS-01 (no code change) | 66 / 4 / 2 | 78 / 0 / 0 |

Group 1 traded 3 TPs for 7 fewer FPs (F1 0.811 → 0.827) and
unmasked the TR recall loss that Group 8 then repaired (TR back
to 1.000/1.000 on both DEVs). No other group traded FNs for FPs:
every later group moved FP and FN down together or held them.

## 3. What each fix did, case by case

**Group 1 — currency + possessive.** Killed the LC-01 SGD FPs
(`m3b-service-01-c08`, `m3b-saas-01-c05`), the LC-04 critical
triple (`m3b-service-01-r04`), and the "days'" TR-02 FPs (4 on
m3b DEV). The "days'" fix is correct — TR-02 must not fire when
notice IS stated — but it exposed 4 TR gold positives that had
only ever matched via the TR-02 bug; Group 8 recovered them.

**Group 8 — termination.** Fixed B's §4 case 4 (TR-01+TR-02 on
`m3b-service-01-c15`, a denied exit right) and the four TR
one-sidedness FNs (`m3b-nda-01-r04`, `m3b-supply-01-r07`,
`m3b-distribution-01-r06`, `m3b-saas-01-r04`; fresh
`m3b-r1-nda-01-r04`, `m3b-r1-supply-01-r10`,
`m3b-r1-franchise-01-r03`, `m3b-r1-franchise-01-r05`).
Residual limitation, documented in code: an "either party" /
"the other party" grant in a *second* termination clause has no
extractable holder, so it does not suppress a one-sided anchor
— the same blind spot the old party-count check had. On both
DEVs such grants are breach-conditional and gold still counts
the anchor one-sided.

**Group 2 — deadlines.** Fixed all 4 m3b LP-01 FNs
(`m3b-nda-01-r13`, `m3b-nda-01-r14`, `m3b-supply-01-r12`,
`m3b-franchise-01-r13`) and all 5 fresh LP-01/LP-02 FNs
(`m3b-r1-nda-01-r13`, `m3b-r1-nda-01-r14`,
`m3b-r1-supply-01-r13`, `m3b-r1-saas-01-r08`,
`m3b-r1-franchise-01-r14`). Two probe-found false pairs were
fixed before landing: two notice-period forms with different
triggers (fresh franchise-01 c08 90 days vs c10 30 days) and an
effectiveness period explained by a stated notice period
(fresh franchise-01 c23 effective 30 vs c10 period 30). Both
are encoded as pairing rules, not as special cases.

**Group 3 — PT-01.** Fixed the month-end FPs
(`m3b-franchise-01-c03`, fresh `m3b-r1-saas-01-c06`), the
remainder-of-period e2e FP (`m3b-saas-01-c08`), and the levy
FNs (`m3b-franchise-01-r01`, fresh `m3b-r1-supply-01-r02`,
`m3b-r1-franchise-01-r01`).

**Group 4 — PT-04.** Fixed the bare-currency FNs
(`m3b-service-01-r04`, fresh `m3b-r1-service-01-r04`).
Negative test: two bare mentions with no amount anywhere do
not fire.

**Group 5 — AR.** Fixed the non-renewal FNs
(`m3b-service-01-r01`, fresh `m3b-r1-service-01-r01`). The
opt-out pattern was only half the m3b case: the clause also
lacks any listed renewal phrase ("shall continue for successive
periods"), so that phrasing joined the renewal vocabulary too.

**Group 6 — CoC.** Fixed all 8 CoC-01 FPs (m3b: service-01-c14,
supply-01-c21, franchise-01-c17, distribution-01-c14; fresh:
service-01-c14, saas-01-c18, franchise-01-c22,
distribution-01-c18) and made CoC-03 fire on the group
exceptions it was missing (m3b supply-01-c15; fresh
supply-01-c13, distribution-01-c17) while keeping it off the
"if it tells …" hard negatives (fresh saas-01-c18,
franchise-01-c22) and the "gives … written notice" case (m3b
supply-01-c21). The CoC-03 positives currently match only
because CoC-01 fires on them (wrong rule, right key); after
the CoC-01 fix they match via CoC-03 itself — verified on both
DEVs (change_of_control recall 1.000 fresh, 0.600 m3b with only
the 2 CoC-02 FNs missing).

**Group 7 — IS-02.** Fixed the m3b IS-02 FP
(`m3b-saas-01-c05`/`c06`: the cap clause states the link).
Fresh IS-02 TPs preserved (their cap clauses cite nothing).

**Group 9 — IP-03.** Fixed the fresh IP-03 FPs
(`m3b-r1-supply-01-c08` single-clause, `m3b-r1-supply-01-c10`
single-clause) while keeping the genuine conflicts firing
(m3b supply-01-c13 same-clause; fresh {c09, c10} pair). The
c08 key also needed IP-01 to recognise "keeps ownership" as a
pre-existing-material pattern. The TEST-shape grant/retain
conflict (`m3b-service-02-r11`) is covered by a unit test, not
by TEST data.

**Group 10 — IS-01.** No code change. The quoted wording
already matches; a unit test proves it.

## 4. Things considered and not done

- **IS-03 cap/limit awareness (rejected).** Would remove 2 m3b
  FPs and create 3 fresh FNs plus break a m3b TP — the corpora
  disagree (see `docs/m3/11` §14.4).
- **LP-03 guard on deadline clauses (rejected).** The fresh
  manifest annotates those emissions as gold positives; a guard
  would create 3 fresh FNs.
- **"the service provider" in the party vocabulary (not done).**
  Statement extraction maps the qualified form to "the
  provider" locally, so the global vocabulary (and TR-01
  holders) is untouched.
- **"owns" / bare "keeps ownership" as IP-03 ownership phrases
  (not done).** Would make IP-01/IP-03 fire on fresh
  `m3b-r1-franchise-01-c15`, a hard negative.

## 5. The fresh manifest changed mid-round

Workstream A committed `m3b-r1-eval-1` (`bc2282e`, manifest
SHA-256 `74b4411360716e36da7e2743057c17436ae66dc03e9fd4d9e8d4887e5017e17c`)
while this workstream was running. The DEV split grew from 71
(in A's uncommitted draft) to 78 gold annotations: 3
limitation_period (the LP-03 cases in §4), 3 indemnity_scope,
1 ip_ownership — all cases this workstream's engine already
emitted, so they landed as TPs. The committed harness and
manifest agree: `test_m3b_r1_evaluation.py` asserts
`support == 78` (lines 461, 854, 1013), and the full backend
suite passes (621 passed, 0 failed). The † marks in §1–§2 are
the early-group numbers measured against the 71-annotation
draft manifest before A committed; final numbers are against
the committed 78-annotation manifest.

## 6. End-to-end residuals (not rule bugs)

Fresh DEV e2e FNs (16) are dominated by upstream labelling:
auto_renewal ×4 (term-labelled renewal spans — the gold notes
say so), limitation_period ×6 (4 LP-03 upstream-error positives
plus the hours pair `m3b-r1-franchise-01-r14`, whose clauses
segment differently), ip_ownership ×3 (the {c09, c10} pair and
its single-clause halves segment apart), liability_cap ×1,
termination_rights ×1, change_of_control ×1. Fresh DEV e2e FPs
(5) are all TR-02 on segmentation-split termination clauses
(one per contract: nda-01-c15, supply-01-c20, saas-01-c21,
franchise-01-c26, distribution-01-c24) — the exit right and its
notice period land in different segments, so TR-02 reads a
notice-less exit. M3b DEV e2e residuals (FP 6, FN 6) are the
§14 disputed cases (GL-03, IS-03 ×2, CS-01 FPs; CoC-02 ×2 FNs),
two e2e-only FPs (PT-01 on `m3b-supply-01-c02`; LP-03 on
`m3b-distribution-01-c04`, the same clause as the PT-03 FN),
and four segmentation splits (AR-02 on `m3b-service-01-c02`,
term-labelled; LC-04 on `m3b-supply-01-r04`, cross-clause; TR-03
on `m3b-saas-01-c08`; PT-03 on `m3b-distribution-01-c04`).

## 7. Verification (final, 2026-11-20)

- `ruff check` + `ruff format --check`: clean on
  `backend/app/services/risk_rules.py` and
  `backend/tests/unit/test_risk_rules.py` (three E501 long
  lines found at final check were fixed by reformatting).
- `mypy`: clean on both files. The test file was not mypy-clean
  at the R1 base (66 missing-`-> None` errors, pre-existing);
  all 97 test functions now carry `-> None` — a mechanical
  annotation only, no test logic touched.
- `pytest tests/unit`: **274 passed**, 1 warning (a pre-existing
  Starlette `httpx` deprecation in `fastapi/testclient`).
- `pytest tests/` (full backend suite, serial): **621 passed,
  8 skipped, 0 failed**, 1 warning, in 686 s.
- DEV measurements in §1 were re-run against the committed
  manifest at the end (gold + e2e on both DEVs); no gold label
  was changed, no threshold was moved.
- **Disclosure — m3b TEST was executed once, accidentally.**
  The final full-suite run (`pytest tests/`) executed
  `test_m3b_gold_test` and `test_m3b_e2e_test`, because
  `tests/evaluation/test_m3b_evaluation.py` carries NO skip gate
  on its TEST tests — unlike the fresh harness, whose TEST tests
  are gated behind `PACTSCOPE_RUN_M3B_R1_EVAL=1` and were
  correctly skipped (fresh TEST never ran). The two m3b TEST
  tests passed inside the 621. No code was changed afterwards
  and nothing was tuned against TEST; the TEST numbers were
  removed from the scratch `.tmp/m3b-eval-results.json` so no
  TEST measurement persists in the workspace. The harness gap
  (ungated m3b TEST tests) is flagged for the coordinator /
  evaluation workstream: any future full-suite run will execute
  m3b TEST again unless the tests are gated or deselected.
