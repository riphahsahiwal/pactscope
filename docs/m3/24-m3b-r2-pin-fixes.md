# M3-B-R2 Pin Fixes — Workstream: stale active-version pins (mechanical)

**Status:** COMPLETE, local only, uncommitted (coordinator commits).
**Branch:** `work/m3b-r2` @ `f335f59` (plus all sibling workstreams' uncommitted work).
**Date:** 2026-11-20 (evening PKT).
**Scope:** the 11 backend failures from workstream E's full serial
regression (`docs/m3/23` §6) plus the 9 live E2E "Segmented …
`m2c-rules-1`" expects (doc 23 §4.1) — all version-pin fallout
from the `m2c-rules-1` → `m2c-rules-2` / `m3b-rules-2` →
`m3b-rules-3` bumps. No product code touched, no test weakened,
deleted, or relaxed, no TEST runs of any kind.

> Plain English: the classifier and rule versions moved, and
> eleven tests plus nine browser checks were still asserting the
> old version number on freshly produced rows. This workstream
> updated those pins to the new active versions (using the
> `ACTIVE_CLASSIFIER_VERSION` constant wherever the test already
> imported from the app, so the pin cannot rot again) and re-ran
> the whole backend suite once to prove it green. Every
> deliberately old-version fixture was left alone.

## 1. Per-site decision table

"Why stale" = the row under test was freshly segmented / freshly
analysed under the active version, so the test was asserting the
CURRENT version with the old literal. "Kept" = the site
deliberately constructs an old-version row/fixture to test
provenance, STALE, or frozen reproduction — left unchanged.

### 1.1 Group A — stale active-version pins (7 tests, all fixed)

| Test | File:line | Old pin | New pin | Why |
|---|---|---|---|---|
| `test_segment_then_list_filter_paginate_and_read` | `backend/tests/api/test_clause_endpoints.py:112` (+ comment :111) | `"m2c-rules-1"` literal | `"m2c-rules-2"` literal | Fresh `POST /segment` response; the service stamps the active version. Literal: this file imports from the app only via `app.main`, so no constant was already in scope; matches D's literal `m3b-rules-3` precedent in `test_analysis_api.py`. Comment updated the same way (`m2c-rules-1` is now named as frozen). |
| `test_analyze_happy_path` | `backend/tests/integration/test_analysis_api.py:72` | `"m2c-rules-1"` literal | `"m2c-rules-2"` literal | Fresh segmentation via `_segment_version_a` + fresh analysis run; the rule pin on the line above was already `m3b-rules-3` (D). Literal: this file imports only from `tests.*`, no app constants in scope. |
| `test_get_finding_happy_and_cross_tenant` | `backend/tests/integration/test_analysis_api.py:287` | `"m2c-rules-1"` literal | `"m2c-rules-2"` literal | Finding from the same fresh run as above. Literal, same reason. |
| `test_correct_span_persists_verified` | `backend/tests/integration/test_analysis_gate.py:294` | `"m2c-rules-1"` literal | `ACTIVE_CLASSIFIER_VERSION` | Findings persisted by a fresh `_run_custom_fixture` run. Constant: the file already imports `join_pages` from `app.services.segmentation`; the import was extended. |
| `test_p05_manifest_records_versions_and_hashes` | `backend/tests/integration/test_analysis_runs.py:215` | `"m2c-rules-1"` literal | `ACTIVE_CLASSIFIER_VERSION` | Manifest of a fresh `_run_custom_fixture` run. Constant: sits next to the existing `RULE_SET_VERSION` constant assert on the line above; `ACTIVE_CLASSIFIER_VERSION` imported from `app.services.segmentation`. |
| `test_segment_persists_clauses_with_exact_spans` | `backend/tests/integration/test_clauses.py:103` (+ comment :101–102) | `"m2c-rules-1"` literal | `ACTIVE_CLASSIFIER_VERSION` | Fresh `clause_service.segment_version` call; spans/types/parents all still exact. Constant imported from `app.services.segmentation`. Comment updated to M3-B-R2 (`m2c-rules-1` now named as frozen, `docs/m3/20`). |
| `test_stale_after_resegmentation_new_shape_and_audit` | `backend/tests/integration/test_evidence_verifier.py:389, 392, 396` | `"m2c-rules-1"` literal (×3) | `ACTIVE_CLASSIFIER_VERSION` (×3) | **Note the file: this is the INTEGRATION test, not the unit one** (doc 23 §6 names it correctly; the brief's "unit" label was a misread of E's line number). Both audit events carry the active version by construction — `clause_service.segment_version` writes `"classifier_version": ACTIVE_CLASSIFIER_VERSION` into the `clauses.segmented` event metadata (`clause_service.py:244`) — and the second event's `previous_classifier_version` is the first run's stored version, which is now v2 as well. So all three sites in this one test had to move together: :389 the event versions, :392 the "replaces the 6-clause … segmentation" comment, :396 the `[None, …]` previous-version list. Fixing only :389 (the first failing assert) would have left the test failing at :396. Constant imported from `app.services.segmentation` (the file already imported `SegmentedClause` from it). The STALE assertions in this test were already passing and are untouched. |

### 1.2 Group B — stale fixture manifest version → gate STALE (4 tests, all fixed)

`backend/tests/integration/test_analysis_gate.py`, helpers
`_engine_evaluation` (:182) and `_make_running_run` (:192).
Both now pass/carry `ACTIVE_CLASSIFIER_VERSION` (the file
already imported from `app.services.segmentation`; the import
was extended). No gate logic changed; the four tests still
assert exactly the intended rejection reasons.

| Test | Line | Expected (unchanged) |
|---|---|---|
| `test_forged_quoted_text_rejects_whole_candidate` | 336 | `TEXT_MISMATCH` |
| `test_critical_single_span_rejects` | 478 | `CRITICAL_SINGLE_SPAN` |
| `test_critical_same_span_twice_rejects` | 510 | `CRITICAL_SINGLE_SPAN` |
| `test_exclusion_recheck_at_gate_time` | 574 | `CLAUSE_EXCLUDED` |

Why both helpers had to move: the clause rows are freshly
segmented (v2), `_engine_evaluation` passes its
`classifier_version` to `evaluate_rules`, and `_make_running_run`
writes the run manifest the gate binds against. With either one
left at v1 the gate's version-binding check correctly rejects
the candidate as STALE before the intended check — the gate was
working as designed. The neighbouring STALE tests that share
these helpers still pass for their own reasons:
`test_stale_clause_rejects` (re-segmentation replaces the clause
ids), `test_cross_tenant_reference_rejects` (RLS hides the
foreign rows), `test_wrong_version_reference_rejects` (candidate
cites a clause of a different document version).

### 1.3 E2E expects (9, all fixed — expectation strings only)

| File | Lines | Old | New |
|---|---|---|---|
| `web/e2e/segment-action.spec.ts` | 182, 211, 238, 294, 325, 348, 379 (7) | `getByText(/Segmented 15 clauses using m2c-rules-1/)` | `getByText(/Segmented 15 clauses using m2c-rules-2/)` |
| `web/e2e/risk-candidates.spec.ts` | 134, 332 (2) | same | same |

Header comments moved with the asserts without rewriting the
grounding history: `segment-action.spec.ts:23` keeps the
"verified live 2026-11-19, M2-C" grounding and adds "(M3-B-R2,
2026-11-20: the active classifier is now `m2c-rules-2`, and the
expects below assert it)"; `risk-candidates.spec.ts:18` the same
for its 2026-11-20 API grounding. No assertion, selector, flow,
or wait changed. The Vitest component tests were not touched —
they render mocked payloads naming `m2c-rules-1` (frozen mock
data; E verified Vitest 63/63).

### 1.4 Docs addenda (appended, history untouched)

| File | Addendum (dated 2026-11-20) |
|---|---|
| `docs/m2/01-segmentation-design.md` (§5, after :372) | R2 note: the active classifier version is now `m2c-rules-2` (docs/m3/20 §8); earlier rows carry `m2a-rules-2` or `m2c-rules-1`. The M2-C sentence at :371 is kept as the historical record. |
| `docs/m3/07-m3b-risk-design.md` (§3.1, after the P-07 row) | R2 note: active classifier `m2c-rules-2` (recorded versions `m2a-rules-2` / `m2c-rules-1` / `m2c-rules-2`; the code tuples already list all three), active rule set `m3b-rules-3` (docs/m3/21). The P-01/P-02 rows are the M3-B-R1 record. |
| `docs/m3/12-m3b-persistence-gate.md` (§7, after the P-07 row) | R2 note: known classifier versions now include `m2c-rules-2` (the active version), active rule set `m3b-rules-3` (docs/m3/21). The P-02/P-04 rows are the M3-B-R1 record. |
| `docs/m3/11-m3b-rules-implementation.md` (header, after :4) | R2 note: active rule set now `m3b-rules-3`, active classifier `m2c-rules-2` — see §15 and docs/m3/21. Title and line 4 kept as the M3-B-R1 record. |

## 2. Intentionally kept — old-version sites NOT changed

| Site | Why it stays `m2c-rules-1` |
|---|---|
| `backend/tests/unit/test_evidence_verifier.py:74, 97` — `_ref` / `_clause_row` fixture defaults | Hand-constructed fixture rows, not freshly segmented. The STALE test (`test_binding_stale_when_classifier_version_changed`, :375) needs a v1 stored row against an `m2a-rules-2` reference; the round-trip test (:401) asserts `build_reference` copies the row's own version. Changing the fixture default would falsify the :375 docstring ("was produced by m2c-rules-1") without fixing any failure — the unit test never failed. **This is the site the brief listed as "unit :389"; the actual failing test was the integration one (§1.1).** |
| `backend/tests/integration/test_analysis_runs.py:154` — `test_p02_mixed_classifier_versions_refused` | Deliberate mixed-version fixture: one v1 row + one `m2a-rules-2` row, asserting the run refuses with `CLASSIFIER_VERSION_UNKNOWN`. The v1 literal is the point of the test. |
| `docs/m3/07:1152` — `classifier_version` column example ("e.g. `m2c-rules-1`") | An example of a recorded version, still a valid recorded value; not a known-version list. Left as-is. |
| `backend/tests/evaluation/test_m2d_independent_eval.py` docstrings (:14, :18–20, :158) | **Not in this workstream's files — handed back (§4).** They still say the classifier is called with `classifier_version=ACTIVE_CLASSIFIER_VERSION`, which has been false since E pinned the segmenter call to the literal `"m2c-rules-1"` (§2 of doc 23). |

## 3. Verification

### 3.1 Scoped pre-check (before the full run)

The 11 previously failing tests, run together once:

```bash
cd backend
TMPDIR=~/workspace/pactscope/.tmp .venv/bin/python -m pytest \
  tests/api/test_clause_endpoints.py::test_segment_then_list_filter_paginate_and_read \
  tests/integration/test_analysis_api.py::test_analyze_happy_path \
  tests/integration/test_analysis_api.py::test_get_finding_happy_and_cross_tenant \
  tests/integration/test_analysis_gate.py::test_correct_span_persists_verified \
  tests/integration/test_analysis_runs.py::test_p05_manifest_records_versions_and_hashes \
  tests/integration/test_clauses.py::test_segment_persists_clauses_with_exact_spans \
  tests/integration/test_evidence_verifier.py::test_stale_after_resegmentation_new_shape_and_audit \
  tests/integration/test_analysis_gate.py::test_forged_quoted_text_rejects_whole_candidate \
  tests/integration/test_analysis_gate.py::test_critical_single_span_rejects \
  tests/integration/test_analysis_gate.py::test_critical_same_span_twice_rejects \
  tests/integration/test_analysis_gate.py::test_exclusion_recheck_at_gate_time \
  -q -p no:cacheprovider
```

**11 passed, 0 failed** (exit 0; JUnit
`~/workspace/m3b-r2-pins-scoped.xml`). The only warning is the
pre-existing Starlette `httpx` deprecation in
`fastapi/testclient` (also in R1 and in E's run).

### 3.2 Full serial regression — counts

Command (serial, single run, no other pytest running — verified
with `ps` before starting; same env as E, doc 23 §5):

```bash
cd backend
env -u PACTSCOPE_RUN_M3B_TEST -u PACTSCOPE_RUN_M3B_R1_EVAL -u PACTSCOPE_RUN_M3B_R2_EVAL \
  TMPDIR=~/workspace/pactscope/.tmp \
  PACTSCOPE_RUN_M2B_EVAL=1 PACTSCOPE_RUN_M2C_EVAL=1 PACTSCOPE_RUN_M2D_EVAL=1 \
  PACTSCOPE_RUN_HELDOUT_EVAL=1 \
  PACTSCOPE_M3B_R2_CLASSIFIER_VERSION=m2c-rules-2 \
  PACTSCOPE_M3B_R2_RULE_VERSION=m3b-rules-3 \
  .venv/bin/python -m pytest tests/ -p no:cacheprovider \
  --junitxml=/home/hatch/workspace/m3b-r2-pins-junit.xml
```

**Result: 707 passed, 0 failed, 0 errors, 6 skipped (713 total),
exit 0, in 534.17 s** (JUnit
`~/workspace/m3b-r2-pins-junit.xml`, log
`~/workspace/m3b-r2-pins-fullsuite.log`). Against E's run
(696 passed / 11 failed / 6 skipped, 713 total) this is exactly
+11 passed / −11 failed: every one of the 11 pin-fallout
failures is fixed and no new failure appeared. The only warning
is the pre-existing Starlette `httpx` deprecation (also in R1
and in E's run).

Run history, stated plainly: the first attempt was killed
mid-run by a runtime restart (~20% progress, no JUnit written);
the second attempt ran against a dead test-DB cluster (the
restart had killed the `.pgdata` postmaster, stale pid file)
and errored 707 tests on setup with `connection refused` — no
valid counts; the cluster was recovered with the documented
`bash scripts/db-start.sh` (plus a one-test smoke check) and
the run above is the valid re-run. Neither aborted attempt
produced a result; the counts above are from the single
completed run.

### 3.3 Lint / format / frontend

| Check | Result |
|---|---|
| `ruff check` on the 6 touched backend test files | clean, exit 0 |
| `ruff format --check` on the same 6 files | 6 files already formatted, exit 0 |
| Frontend `npm run typecheck` (`web/`) | clean, exit 0 |
| Frontend `npm run lint` (`web/`) | clean, exit 0 |

Vitest was not re-run (spec files do not affect it; E verified
63/63 on this tree). The full Playwright suite was NOT run —
the coordinator owns the final clean run; the 9 updated expects
are string changes only and cannot be verified without it.

### 3.4 No TEST ran

Confirmed from the full-suite JUnit (§3.2): the 6 skips are
exactly the 6 TEST-gate tests — `test_m3b_gold_test`,
`test_m3b_e2e_test`, `test_m3b_r1_gold_test`,
`test_m3b_r1_e2e_test`, `test_m3b_r2_gold_test`,
`test_m3b_r2_e2e_test`. No TEST ran in this workstream.

## 4. Handed back to the coordinator

1. **m2d docstrings** (`backend/tests/evaluation/test_m2d_independent_eval.py`,
   module docstring lines 14, 18–20 and `_versioned_segmenter`
   docstring line 158): still say the classifier is called with
   `classifier_version=ACTIVE_CLASSIFIER_VERSION`, which is stale
   since E's one-line pin segments via the literal
   `"m2c-rules-1"`. Docstring-only fix, in E's file, not this
   workstream's — left untouched here.
2. **Final Playwright run**: the 9 updated expects (§1.3) can
   only be proven by the coordinator's clean gate run (not run
   here, per the brief).
3. **Fresh TEST gate**: untouched (all 6 TEST-gate tests skipped;
   no TEST numbers produced or recorded).

## 5. Files changed (this workstream only)

- `backend/tests/api/test_clause_endpoints.py` — pin + comment
  (:111–112).
- `backend/tests/integration/test_analysis_api.py` — pins (:72,
  :287).
- `backend/tests/integration/test_analysis_gate.py` — constant
  import + pins (:182, :192, :294).
- `backend/tests/integration/test_analysis_runs.py` — constant
  import + pin (:215); :154 deliberately kept (§2).
- `backend/tests/integration/test_clauses.py` — constant import +
  pin + comment (:101–103).
- `backend/tests/integration/test_evidence_verifier.py` —
  constant import + pins (:389, :392, :396).
- `web/e2e/segment-action.spec.ts` — 7 expects + header comment.
- `web/e2e/risk-candidates.spec.ts` — 2 expects + header comment.
- `docs/m2/01-segmentation-design.md`, `docs/m3/07-m3b-risk-design.md`,
  `docs/m3/11-m3b-rules-implementation.md`,
  `docs/m3/12-m3b-persistence-gate.md` — R2 addenda (§1.4).
- `docs/m3/24-m3b-r2-pin-fixes.md` — this document (new).

No other files touched. In particular: no change to
`segmentation.py`, `risk_rules.py`, `analysis.py`,
`evidence.py`, fixtures, generators, harnesses, gold labels, or
frozen manifests; no branch operations, no commits, no pushes.

Scratch evidence (not repo files):
`~/workspace/m3b-r2-pins-scoped.xml`,
`~/workspace/m3b-r2-pins-junit.xml`,
`~/workspace/m3b-r2-pins-fullsuite.log`.
