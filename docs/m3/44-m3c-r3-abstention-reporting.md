# 44 — M3-C-R3 abstention reporting + determinism (F-19 workstream B)

F-19 workstream B (D-05/D-06). Branch
`work/m3-closure-hardening-b`, from main `14a7b24`. No score,
threshold, label, corpus, schema, endpoint, or migration change:
this only reports what a run already produced, and orders the
diagnostic lists deterministically.

## 1. Authoritative reason-code inventory

Taxonomy: `docs/m3/07-m3b-risk-design.md` §5.1 (A-01–A-08).
Emission sites verified by code search (2026-11-23):

| Reason | Meaning (§5.1) | Emitted by | Location |
|---|---|---|---|
| `A-01/X-01` | Excluded: `other` clause type | `_exclusion_reason` | `backend/app/services/risk_rules.py`, `analysis.py` (gate-time re-check) |
| `A-01/X-02` | Excluded: low confidence | `_exclusion_reason` | same |
| `A-01/X-03` | Excluded: medium confidence, contested rival | `_exclusion_reason` | same |
| `A-01/X-07` | Excluded: parent still carries sub-clause listing markers | `_exclusion_reason` | same |
| `A-01/X-08` | Excluded: unparseable number | rule call sites (`m3b-liability_cap-04`, `m3b-auto_renewal-02`) | `risk_rules.py` |
| `A-01/X-09` | Excluded: touched page failed/needs_ocr/unknown quality | `_exclusion_reason` | same |
| `A-02` | Insufficient signal | every non-firing rule, per clause | `risk_rules.py` (all rule functions) |
| `A-03` | Ambiguous structure (parent/sub-clause split) | **NOT emitted by any rule** — defined only | taxonomy §5.1; named only in the `known`-reasons sets in `tests/unit/test_risk_rules.py` |
| `A-04` | Conflicting evidence | **NOT emitted** — `m3b-limitation_period-01` is defined to fire on inconsistency, so A-04 never arises (`risk_rules.py` §2) | taxonomy §5.1; same test sets |
| `A-05` | Critical on one span | emitting rules (single-span critical) | `risk_rules.py` |
| `A-06` | Threshold unappliable (number/currency/units) | emitting rules | `risk_rules.py` |
| `A-07` | Version mismatch | **NEVER an abstention row** — raised as fail-closed `ValueError` (`evaluate_rules`, P-02/P-05) | `risk_rules.py` (`_validate_versions`) |
| `A-08` | No survival-labelled clause states a survival obligation (CS-01, `m3b-rules-4`) | `m3b-confidentiality_survival-01` | `risk_rules.py` |

Sub-codes never emitted as standalone reasons: `X-04` (subsumed
by X-01/X-02), `X-05` (persistence-gate span check, not an
abstention), `X-06` (mechanism — the recorded reason is the
second clause's underlying `A-01/X-0n`), `X-10` (registry
dormancy, no row). The engine never invents a reason: the report
lists only reasons present in the run's rows.

## 2. Counting semantics (read this before summing anything)

Implemented in `tests/evaluation/m3b_metrics.py`
(`tally_abstentions`, `build_abstention_report`):

- The unit counted is one abstention ROW (one rule outcome with
  `outcome = 'abstained'`). Every row carries exactly one reason
  string and exactly one category.
- `abstentions_by_reason` and `abstentions_by_category` are two
  alternative partitions of the SAME row total. Each sums to the
  total abstention count. They must never be added together.
- The partitions are exclusive per row but NOT per (rule,
  clause): one rule may record two rows for the same clause under
  different reasons (e.g. `A-01/X-08` + `A-06` on one
  unparseable number). A by-reason count is therefore a ROW
  count, not a distinct-clause count.
- `build_abstention_report(..., total_abstentions=...)`
  reconciles: it raises `ValueError` if the row count disagrees
  with the harness's `overall.abstentions`.

## 3. What the harness now exposes

In `backend/tests/evaluation/test_m3c_r3_eval.py`, every gold and
end-to-end run stores `extra["abstention_report"]` in
`.tmp/m3c-r3-eval-results.json` (and prints the by-reason line),
with stable field names:

```json
{
  "source": "engine | persisted_outcomes",
  "raw_candidates": 232,
  "emitted_findings": 202,
  "abstentions": 431,
  "rejected_verification": 0,
  "abstentions_by_reason": {"A-01/X-08": 6, "A-02": 425},
  "abstentions_by_category": {"payment_terms": 102, "...": "..."},
  "versions": {"rule_version": "m3b-rules-4", "classifier_version": "m2c-rules-7"},
  "analysis_run_ids": ["<uuid>", "..."],
  "attempted_candidates": 13
}
```

- `source: "engine"` (gold level): rows are in-memory engine
  abstentions — the gold level persists nothing, so
  `analysis_run_ids` is `[]` and there is no
  `attempted_candidates`.
- `source: "persisted_outcomes"` (end-to-end level): rows are
  the persisted `risk_rule_outcomes` rows of each contract's
  analysis run (reason snapshotted while the session is open),
  reconciled against `overall.abstentions`; `analysis_run_ids`
  lists the runs. `raw_candidates` is the harness's existing
  definition (persisted `candidate` outcome rows, post-gate);
  `attempted_candidates` is the engine count that reached the
  gate (candidates + rejected) so the two are never confused.
- Precision/recall/F1/FDP/grading are untouched: the report
  reads counts the harness already computed.

DEV gold sample (real run, 2026-11-23, `m3b-rules-4` /
`m2c-rules-7`): raw 232, emitted 202, abstentions 431,
rejected 0, P/R/F1 1.000/1.000/1.000, support 202;
by reason `A-01/X-08=6, A-02=425`; by category
`payment_terms=102, change_of_control=69,
confidentiality_survival=54, ip_ownership=48,
auto_renewal=36, termination_rights=36, indemnity_scope=30,
governing_law=19, liability_cap=19, limitation_period=18`
(each breakdown sums to 431). Only `A-02` and `A-01/X-08`
occur at gold level — gold clauses are high-confidence and
correctly labelled, so no exclusion reason fires there; absent
reasons are not listed.

## 4. Determinism

Defect: `MatchResult.fn_keys` / `fp_keys` are `set`s; the
harness built the false-negative / false-positive lists by
iterating them, so list order varied between interpreter runs
(`PYTHONHASHSEED`). Fix: sort on stable identification fields
only — category, clause ids, annotation id (FN) / rule ids
(FP) — in `m3b_metrics.sorted_gold_keys` /
`sorted_emitted_keys`, applied at every FN/FP list build in
the R3 harness plus a final sort of the combined split-level
lists. No diagnostic information is dropped (ordering only);
scores unchanged. Repeated-run equality is demonstrated in the
workstream B report (DEV gold JSON byte-identical across
`PYTHONHASHSEED=1` vs `2`; DEV end-to-end FN lists compared
byte-wise modulo run UUIDs).

Out of scope, deliberately untouched: the frozen historical
harnesses (`test_m3b_evaluation.py`, `test_m3b_r1_evaluation.py`,
`test_m3b_r2_eval.py`, `test_m3c_eval.py`,
`test_m3c_r1_eval.py`, `test_m3c_r2_eval.py`) still iterate
`fn_keys`/`fp_keys` sets — they are frozen evidence for
superseded rule versions. The helpers in `m3b_metrics.py` are
importable if the coordinator approves applying the same sort
there; that is a follow-up, not part of this workstream.

## 5. API / UI note for PQ-03 (STOPPED part — decision required)

What the API can serve TODAY (no change):

- `GET /analysis-runs/{run_id}/outcomes` (`RunOutcomesOut`):
  totals + per-rule counts + per-category abstention rates.
  No per-reason aggregate.
- `RiskRuleOutcomeOut` carries `abstention_reason` per row —
  but NO list endpoint returns it. There is no API route that
  serves per-row outcomes at all.

Consequence: the UI cannot display truthful per-reason
abstentions from the current API. Doing so requires ONE of:

- (a) an additive `abstentions_by_reason` /
  `abstentions_by_category` field on `RunOutcomesOut`
  (response-schema change, aggregation in
  `backend/app/api/v1/analysis.py::get_run_outcomes`), or
- (b) a new per-row outcomes list endpoint returning
  `RiskRuleOutcomeOut` rows (new endpoint; the UI would tally
  client-side).

Both are outside this workstream's authority (F-19: no new API
endpoint, no schema change; PQ-01 deferred to M5). STOPPED:
no API work was done. The per-reason data exists in the DB
(`risk_rule_outcomes.abstention_reason`, CHECK-constrained)
and in the harness JSON above — the missing piece is only the
serving shape, which needs a founder/coordinator decision
between (a) and (b). Until then the UI must NOT show
per-reason breakdowns for live runs; it may show only what
`RunOutcomesOut` already serves (totals, per-rule counts,
per-category abstention rates).

## 6. Tests

- `backend/tests/unit/test_abstention_reporting.py` (9 tests,
  pure, no DB): sort order-independence, partition sums,
  row-vs-clause counting, absent reasons never invented,
  report fields, reconciliation failure, gold-level shape.
- Targeted harness runs: DEV gold + DEV end-to-end (see
  workstream B report for commands, counts, exit codes).
