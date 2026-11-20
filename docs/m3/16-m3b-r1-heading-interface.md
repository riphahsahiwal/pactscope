# M3-B-R1 Heading Interface — `m3b-rules-2`

**Status:** IMPLEMENTED on branch `work/m3b-r1` (interface commit
`43f767b`; evidence commit — this doc, the §6 test updates, and
the `docs/m3/11` contract update — to follow in the same branch).
**Workstream:** B (heading-strip interface fix — the FIRST fix of
the M3-B-R1 round, so workstream C starts from commit `43f767b`).
**Rule set:** `m3b-rules-2` (was `m3b-rules-1` in M3-B).
**Segmentation:** UNCHANGED — no change to `segmentation.py`, no
classifier version change, no migration. The fix is engine-side
only (`risk_rules.py` + new `risk_text.py`).

> Plain English: the clause splitter stores the first sentence of
> a clause as its "heading", and the rules used to delete that
> heading before looking for risky patterns — which deleted the
> very words the rules need ("shall renew automatically", "20
> days' written notice"). Now the rules read the whole clause and
> only delete a heading when it is a real title like "Termination".

## 1. The defect (recap)

The segmenter's `_split_heading_body` stores, for a single-line
DOCX sub-clause, the first sentence (up to 200 chars) as the
clause's `heading`; on PDF the heading is the clause's first LINE
and the break can fall mid-phrase (`docs/m3/14` §5.1, §6.5). The
engine's `_operative_text` then stripped that heading occurrence
from the text before matching. All three `auto_renewal` rules
recorded A-02 on such clauses; `auto_renewal` was 0/10 end-to-end
in TEST (gold 0.900); GL-03 0/3. Seventeen of the twenty gold true
positives lost end-to-end in M3-B were this one interaction.

The DEV counterfactual probe (re-running `evaluate_rules` on the
real segmented rows with `heading=None`) recovers 11/23 DEV FNs
at the cost of 6 extra FPs — so the strip was doing real work and
a one-line deletion is not the fix.

## 2. The interface decision

**Matchable text is the full clause text. The heading is never
deleted from matchable text UNLESS it is a genuine title.**

A rule may not fire on heading text alone — but "heading alone"
now means a genuine title, determined structurally by
`is_title_heading` in the new module
`backend/app/services/risk_text.py`, not by the segmenter's
`heading` field (which conflates titles with body text).
`_operative_text` in `risk_rules.py` is now a thin wrapper
delegating to `risk_text.operative_text`; all ~40 rule call sites
are untouched, and no rule pattern, vocabulary, regex, amount
parser, or threshold was touched (workstream C owns those).

A heading is a genuine title iff ALL of the following hold
(`risk_text.py`, documented there in full):

1. Short: at most 40 characters. Every genuine section title in
   `m3b-eval-1` is at most 23 characters; the shortest body
   heading observed is 61 characters (PDF first-line fragment).
2. No sentence punctuation (`.`): titles do not contain periods.
3. No finite verb (closed set: auxiliaries plus finite forms
   that cannot appear in a noun phrase — "agrees", "renews",
   "pays"; the nouns are "agreement", "renewal", "payment").
   Deliberately NOT included: participles/adjectives that appear
   in titles ("payable" in "Fees payable on delivery",
   "governing" in "Governing Law").
4. A small fraction of the clause: under half the clause text.
   A heading that constitutes half or more of the clause IS the
   clause's substance (the guard for a verbless fragment that is
   the whole clause, e.g. "USD 100 per month").
5. Followed in the clause text by a boundary (end of text, line
   break, sentence-ending period, or title punctuation `— - : (`).
   A title is followed by a boundary; body text continues
   mid-sentence after the stored fragment.

The strip direction is conservative throughout: any doubt
classifies the heading as body (no deletion). Deleting body text
loses recall; leaving a title matchable is harmless in practice
because no rule trigger is a bare title word — every trigger is a
verb phrase. That last claim is not asserted, it is measured:
leaving all 75 genuine DEV titles matchable (the naive variant)
produces ZERO additional false positives over the title guard
(§4), and the two independent title tests agree on 112/112 DEV
headings (§5).

Known residual (documented, not hidden): a short (≤ 40-char)
verbless noun-phrase fragment as a PDF first line (e.g. "The fee
for the Services" with the sentence continuing on the next line)
is classified as a title and stripped; only that fragment's own
words are lost — the continuation of the sentence stays
matchable. No such case occurs in `m3b-eval-1` DEV (§5).

## 3. Alternatives considered (with measured trade-offs)

| # | Alternative | DEV e2e result (TP/FP/FN) | Verdict |
|---|---|---|---|
| 0 | Status quo (`m3b-rules-1`, unconditional strip) | 45 / 14 / 23 | Baseline. Loses 11 recoverable TPs. |
| A | Naive strip removal (operative text = full text) | 56 / 21 / 12 | Recovers all 11 FNs; +7 FPs. Removes the heading-alone guard entirely (see §4). |
| B | **Chosen: title-only strip** (`m3b-rules-2`) | **56 / 21 / 12** | Same DEV numbers as A — because no extra FP has a title-like heading (§4) — but the heading-alone guard survives as an enforced property. |
| C | Corroboration (fire only if the trigger is corroborated outside the heading) | Not implemented | Rejected: whole-clause-as-heading TPs have NO operative text ("9.3 "), so any corroboration requirement re-breaks exactly the cases the fix must recover. The FPs and TPs are indistinguishable at the interface level (same shapes) — only rule fixes (C) separate them. |
| D | Segmenter-side fix (stop storing body text as heading) | Not implemented | Rejected for R1: it changes segmentation behaviour and the classifier's heading hint, forces a classifier version bump, and breaks `m2c-rules-1` reproducibility for comparisons. The engine-side fix solves the problem without touching segmentation (§7). |
| E | Per-rule span tracking (fire only if matched spans extend beyond the title region) | Not implemented | Rejected: rules return whole-clause evidence and do not report which spans matched; implementing it means rewriting all 32 rules' match logic, which is workstream C's scope, not an interface fix. |

The honest summary: **no interface-level mechanism beats naive on
DEV FP count**, because every extra FP's heading IS body text and
every recovered TP's heading IS body text — the two sets have the
same shapes. The FPs are rule-pattern gaps (each named in §4 with
its fix), exposed by restoring the text, not created by heading
signals. The title guard (B over A) is worth having anyway: it
keeps the design's "heading is a hint, body is the evidence"
contract enforced rather than accidental, so a future rule with a
bare-word trigger cannot fire on a title. It costs nothing
measurable on DEV.

## 4. The probe: what the strip was really doing

Re-ran the DEV counterfactual probe on the real segmented DEV
rows (`backend/tests/evaluation/test_r1_probe_tmp.py`, scratch,
DEV only): baseline TP 45 / FP 14 / FN 23 → naive TP 56 / FP 21 /
FN 12 (11 recovered, 7 extra FPs net, 0 new FNs). The same numbers
come out of the gate-level end-to-end harness after the fix (§8),
so engine-level and gate-level agree exactly.

Note on the M3-B report: `docs/m3/14` §5.1 reported the naive
probe as FP 14 → 20 (+6). This re-run gives 21 (+7). The 1-key
difference is a probe-method artifact in the original report, not
a difference in the fix: the per-contract naive FP counts here
(0+7+5+3+3+3 = 21) reconcile exactly with the gate-level
end-to-end run after the fix (distinct keys 77 = TP 56 + FP 21).

**The 8 extra FP keys (net +7 after the 1 FP the fix removes):**

| # | FP | What fires in the heading (= body text) | What fails to corroborate it | Fix needed (owner) |
|---|---|---|---|---|
| 1 | IS-03 on `m3b-service-01-c09` | "shall indemnify the Customer against losses arising from a third-party claim…" | Operative text states the cap (SGD 200,000 under Clause 7.1) + conditions — IS-03 checks one-sidedness only, never caps/limits | IS-03 cap/limit check (C; known gap `docs/m3/14` §6.1 item 6) |
| 2 | IS-03 on `m3b-supply-01-c20` | Same shape (indemnify + third-party claim) | Operative text states the cap (SGD 50,000 under Clause 7.1) + conditions — same rule gap | Same IS-03 fix (C) |
| 3 | AR-01 on `m3b-service-01-c03` | "shall renew automatically … unless either Party gives at least 60 days' written notice" | The 60-day opt-out is real but unrecognised: "days'" possessive breaks the opt-out regex, so AR-01 fires as if no opt-out existed | "days'" in opt-out regexes (C; known gap §6.2.1) |
| 4 | TR-01+TR-02 on `m3b-service-01-c15` | "the Service Provider shall have no right to end this Agreement because of the change" | The operative text is just "10.2 " — the clause is an explicit DENIAL of an exit right, which the TR rules read as an exit right (negation-blind) | Negation handling in TR rules (C; related to the CoC-02 scope question, D) |
| 5 | TR-02 on `m3b-supply-01-c09` | "Either Party may end this Agreement by giving the other Party 30 days'" | Operative text continues "written notice…" — the 30-day notice IS stated, but "days'" breaks the notice regex, so TR-02 fires as if no notice existed | "days'" in notice regexes (C; known gap §6.1.2) |
| 6 | TR-02 on `m3b-franchise-01-c08` | "…giving the other Party 90 days'" | Same: 90 days' written notice in the full text, unrecognised | Same "days'" fix (C) |
| 7 | TR-02 on `m3b-distribution-01-c08` | "…giving the other Party 30 days' written notice" | Same: 30 days' written notice in the full text, unrecognised | Same "days'" fix (C) |
| 8 | PT-01 on `m3b-saas-01-c08` | "the Customer shall pay all subscription fees for the remainder of the then-current Subscription Period" | The timing ("for the remainder of the then-current Subscription Period") is stated in the heading/body; `_TIMING_RES` misses remainder-of-period phrasing, so PT-01 fires as if no timing existed | Timing vocabulary: remainder-of-period (C) |

**The 1 FP the fix REMOVES:** IS-03 on `m3b-franchise-01-c19`
fired under the strip and stops firing with full text — the
cross-clause one-sidedness comparison changes when the partner
clause's full text is visible. The fix removes an FP as well as
adding them; net DEV FP delta is +7, not +8.

**Why each remaining new FP is acceptable (the budget
justification):** none is a heading-signal FP. In every case the
stored heading is the clause's own body text, the rule misreads
that body text because of a pre-existing pattern gap, and the
same gap already produces FPs at gold level (TR-02 "days'" ×4,
IS-03 ×2 at both levels in M3-B). The interface cannot suppress
them without suppressing the recovered TPs, which have identical
shapes. Each has a named fix above, all owned by workstream C
(or D for the CoC-02 scope question); the R1 gate is measured on
the fresh corpus, where C's pattern fixes land on top of this
interface fix. If C's fixes land as expected, 7 of the 8 (all but
#4, the negation case) disappear: the "days'" fix alone removes
4 (##3, 5, 6, 7), the IS-03 fix removes 2 (##1, 2), the timing
fix removes 1 (#8).

**Recovered FNs (11):** `m3b-nda-01-r03`, `m3b-service-01-r02`,
`m3b-service-01-r06`, `m3b-supply-01-r01`, `m3b-supply-01-r08`,
`m3b-saas-01-r01`, `m3b-saas-01-r05`, `m3b-franchise-01-r07`,
`m3b-franchise-01-r11`, `m3b-distribution-01-r04`,
`m3b-distribution-01-r07` — including all 5 DEV auto-renewal
misses. No new FNs: the naive run loses none.

## 5. Heading census (DEV segmented rows)

Pure-segmenter census over all 6 DEV contracts (112 clauses, all
with headings): **75 title-like** (guard strips them) and **37
body-like** (kept verbatim). The title guard is active on real
data, not dead code. Cross-check: the segmenter's own
`_is_title_like` agrees with `is_title_heading` on **112/112**
DEV headings — two independently specified title tests agree
everywhere on this corpus. The shortest body-like heading is 61
characters (PDF first-line fragment); the longest title-like
heading is 23 characters — the 40-character threshold sits in a
wide empty band.

## 6. Before/after interface contract

| | Before (`m3b-rules-1`) | After (`m3b-rules-2`) |
|---|---|---|
| Matchable text | Clause text minus the stored heading occurrence in the first line | Full clause text, except a genuine title heading (removed from the first line only) |
| Heading field | Read by the engine as "words to delete" | Read by the engine only to test title-likeness; stored value unchanged |
| "Heading alone never fires" | Enforced by deletion (and over-enforced: body text deleted too) | Enforced by the title test: a genuine title is still removed; body-like headings are matched in full |
| Evidence | Whole clause span (unchanged) | Whole clause span (unchanged) |
| Rule patterns / vocabularies / regexes / thresholds | — | UNCHANGED (workstream C owns them) |
| Segmentation / classifier | `m2c-rules-1` | UNCHANGED (`m2c-rules-1`; §7) |
| Determinism | Same inputs → same outputs | Same (pure functions, stdlib only, no I/O/time/randomness) |

**Consumer list — every consumer of the clause `heading` field,
and what this change does to each:**

| Consumer | What it reads | Effect of this change |
|---|---|---|
| Risk engine (`risk_rules.py`, via `_operative_text`) | `heading` + `text_content` | THE change: title-only strip instead of unconditional strip (§2). |
| Clause viewer panel (`web/src/components/clause-panel.tsx`) | `clause.heading` for the label (`clause.heading?.trim() \|\| clauseTypeLabel(...)`) | NONE — `heading` storage is unchanged; the panel shows exactly what it showed. No panel test changes. |
| Retrieval (`backend/app/services/retrieval.py`) | `heading` passed through on the retrieval result | NONE — pass-through unchanged. |
| Clause service (`backend/app/services/clause_service.py`) | `heading` stored on the clause row at segmentation | NONE — storage unchanged. |
| Classifier (`segmentation.py` `_classify`) | `heading` as a hint (weight 1) | NONE — segmentation unchanged, classifier unchanged. |
| M3-B evaluation harness (gold level) | Manifest-derived headings (section titles) | NONE measured: gold DEV numbers identical before/after (§8) — gold headings are genuine titles. |
| Existing tests asserting the old strip | `test_heading_alone_never_fires` (heading "Termination") | Still passes UNCHANGED — "Termination" is a genuine title, still stripped. No silent weakening. |
| Registry version pin (`test_risk_rules.py::test_registry_counts_and_dormant_rules`) | `RULE_SET_VERSION == "m3b-rules-1"` | UPDATED to `"m3b-rules-2"` — the version bump, not a weakened assertion (rule counts 32/2/34 unchanged). |
| Analysis API test (`test_analysis_api.py::test_analyze_happy_path`) | `body["rule_version"] == "m3b-rules-1"` | UPDATED to `"m3b-rules-2"` — the run manifest now stamps the new version (see §7). |
| No-M2-corpora test (`test_m3b_evaluation.py::test_no_m2_corpora_used`) | Asserted the frozen manifest's `rule_set_version` equals the live `RULE_SET_VERSION` | UPDATED: the manifest is frozen at `m3b-rules-1` (its SHA-256 is pinned; the literal value is also pinned by `test_m3b_dataset.py`), so the test now pins the frozen literal `"m3b-rules-1"` with a comment explaining the engine has moved to `m3b-rules-2` by design. The manifest itself is UNTOUCHED. The now-unused `RULE_SET_VERSION` import was removed. |
| Migration 009 tests | Literal `"m3b-rules-1"` in seeded historical rows | UNCHANGED — historical rows keep their version; that is correct provenance. |
| Dataset integrity test | Manifest `rule_set_version == "m3b-rules-1"` | UNCHANGED — the frozen `m3b-eval-1` manifest describes the M3-B rule set, not this engine. |

## 7. Version-bump record

- `RULE_SET_VERSION`: `m3b-rules-1` → **`m3b-rules-2`**
  (`backend/app/services/risk_rules.py`).
- The fixed engine is never presented as `m3b-rules-1`.
- Run manifest: `analysis.py` stamps `rule_version=RULE_SET_VERSION`
  on every analysis run and candidate (it reads the constant — no
  other code change was needed for the manifest path).
- Recorded in `docs/m3/11` (header + §6) and here.
- Taxonomy (0.2) and rubric (0.1) UNCHANGED.
- Segmentation / classifier: UNCHANGED — no `segmentation.py`
  change, no classifier version change, `m2c-rules-1` stays
  runnable and reproducible for comparisons (no version flag was
  needed because segmentation behaviour did not change). No
  clause row is re-stamped; no migration.
- `docs/m2/01` NOT updated: segmentation behaviour is unchanged,
  so there is nothing to record there beyond this note (this doc
  states it explicitly so a future reader does not go looking).

## 8. Verification summary

All measurements below are on branch `work/m3b-r1`, DEV material
only. **No TEST split was run** — neither `m3b-eval-1` TEST nor
the fresh `m3b-r1-eval-1` TEST (the fresh corpus has not landed
yet; see below).

### DEV end-to-end (`m3b-eval-1` DEV, gate harness)

| | Before (`m3b-rules-1`, commit `62b34fb`) | After (`m3b-rules-2`, commit `43f767b`) |
|---|---|---|
| Overall | P 0.763, R 0.662, F1 0.709; TP 45 / FP 14 / FN 23; rej. 0/65 | **P 0.727, R 0.824, F1 0.772; TP 56 / FP 21 / FN 12; rej. 0/85** |
| auto_renewal | 0/6 (R 0.000) | **5/6 (R 0.833, P 0.833)** |
| governing_law | R 0.667 | **R 1.000** |
| payment_terms | R 0.286, P 0.500 | R 0.571, P 0.571 |
| indemnity_scope | R 0.889 | R 1.000 |
| termination_rights | R 0.714, P 0.833 | R 0.857, P 0.545 |
| All other categories | — | Unchanged |

Per-category detail is in `.tmp/m3b-eval-results.json`
(`dev:end-to-end`). The 12 remaining FNs are all pattern gaps
(LP-01 ×4, CoC-02 ×2, PT-04, LC-04, PT-01 "levy" ×2, the
deliberate upstream-error AR FN, TR on a payment-typed clause) —
none is heading-strip.

### DEV gold (rules on correctly specified clauses)

IDENTICAL before and after: P 0.773, R 0.853, F1 0.811; TP 58 /
FP 17 / FN 10; every per-category cell unchanged. Gold headings
are genuine section titles, so the title guard strips them
exactly as the old strip did. Naive removal gives the identical
gold numbers too (measured, §3) — the guard's value is invariant
preservation, not a gold-level delta.

### Fresh corpus (`m3b-r1-eval-1` DEV)

PENDING — workstream A is still landing the fresh corpus: as of
this writing `backend/tests/fixtures/m3b-r1-eval/` holds 2 fixture
files (`m3b-r1-nda-01.pdf`, `m3b-r1-service-01.docx`) and no
`manifest.json` yet, and no evaluation harness for it exists in
the repo. Measurement (b) is for the coordinator's gate: once A
lands the corpus + manifest (+ harness), run its DEV split
through the same harness and compare TP/FP/FN per category
against this doc's `m3b-eval-1` DEV numbers. The fresh TEST split
must not be run for tuning.

### m2a–m2d clause evaluations (before vs after)

Run with the coordinator gates set
(`PACTSCOPE_RUN_M2B_EVAL=1`, `M2C`, `M2D`, `HELDOUT`), 18 tests,
all pass before and after. Metric output is byte-identical
except nondeterministic timing lines (TF-IDF retrain time, load
averages, latency stats):

| Evaluation | Before | After |
|---|---|---|
| M2-A dev: segmentation exact F1 / classification accuracy | 1.000 (57/57) / 1.000 | identical |
| M2-A held-out: segmentation exact F1 / classification accuracy, macro-F1 | 1.000 (58/58) / 0.983, 0.946 | identical |
| M2-C baseline (frozen `m2a-rules-2`): completeness dev / test | 0.367 (22/60) / 0.517 (30/58) | identical |
| M2-C new-rules gate (`m2c-rules-1`): completeness dev / test | 1.000 (60/60) / 0.931 (54/58) | identical |
| M2-D: completeness dev / test | 0.750 (45/60) / 0.810 (47/58) | identical |

Expected: segmentation is untouched, so these numbers cannot
move — the run is proof, not assumption. Before-output:
`.tmp/m2-evals-before.txt`; after-output: `.tmp/m2-evals-after.txt`.

### Red-green evidence (new regression tests)

`backend/tests/unit/test_risk_text.py` (32 tests): the 7
rule-level shape tests FAILED on the pre-fix code (each rule
abstained A-02 — the trigger text was deleted) and PASS on the
fixed code; the guard test passed on both. Red run used the
final corrected fixtures (full clause text including the heading,
as the segmenter stores it) against stashed pre-fix
`risk_rules.py`. The interface unit tests (title test +
operative-text construction, 24 tests) pin the new contract.

### Ruff / mypy / unit suite

- `ruff check` + `ruff format --check`: clean on all touched
  files (`risk_text.py`, `risk_rules.py`, `test_risk_text.py`,
  `test_risk_rules.py`, `test_m3b_evaluation.py`,
  `test_analysis_api.py`).
- `mypy` on `app/services/risk_text.py` +
  `app/services/risk_rules.py`: clean ("Success: no issues
  found in 2 source files").
- Unit suite (`tests/unit`): **243 passed, 0 failed** (211 at
  M3-B + 32 new).

### Full backend suite

- Collection: **586 tests** (554 at M3-B + 32 new in
  `test_risk_text.py`).
- Full run at commit `43f767b` (before the two version-pin test
  fixes below): **578 passed, 2 failed, 6 skipped**. The 2
  failures were the version pins only (`test_analyze_happy_path`
  and `test_no_m2_corpora_used`, §6); zero other failures. The 6
  skips are the pre-existing coordinator-gated evaluations
  (verified separately: exactly those 6 skip without the gate
  variables).
- After the pin fixes, both tests pass individually (2 passed),
  and the unit suite re-ran clean on the final tree (243 passed,
  §"Ruff / mypy / unit suite"). Expected final-tree tally:
  **580 passed / 6 skipped / 0 failed**.
- Caveat, stated plainly: no single clean full-suite invocation
  on the final tree completed. A second full run was killed by a
  runtime/VM restart at ~40%, and a third was stopped by this
  workstream at ~12% under heavy VM contention (a parallel
  1,820-test suite on the same VM). The pin fixes are
  assertion-only changes in test files (plus one unused-import
  removal, ruff-clean), so they cannot affect other tests — but
  the coordinator should re-run the full suite in one invocation
  to confirm the 580/6/0 tally.
