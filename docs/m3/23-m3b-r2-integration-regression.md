# M3-B-R2 Integration + Full Serial Regression — Workstream E

**Status:** COMPLETE, local only, uncommitted (coordinator commits).
**Branch:** `work/m3b-r2` @ `f335f59` (plus all sibling workstreams' uncommitted work).
**Date:** 2026-11-20 (evening PKT). **Author:** workstream E.
**Scope:** version-drift alignment (live references only), the m2d
frozen-baseline pin, the full serial backend regression, frontend
checks, and integrity confirmations. No new features. No TEST runs
of any kind.

> Plain English: the classifier and rule versions moved
> (`m2c-rules-1` → `m2c-rules-2`, `m3b-rules-2` → `m3b-rules-3`),
> and this workstream lined up every live reference, proved the
> frozen v1 baseline still reproduces exactly, and ran the whole
> test suite once. The suite is **not green: 11 failures, all
> version-pin fallout from the version bumps, all handed to the
> coordinator** (§6). Nothing was weakened, deleted, or relaxed to
> go green, and no product code was touched.

## 1. Files changed (this workstream only)

| File | Change |
|---|---|
| `backend/tests/evaluation/test_m2d_independent_eval.py` | The one-line pin (§2): import, segmenter call, assertion, report label. 4 lines. |
| `web/e2e/risk-candidates.spec.ts` | Diagnostics expectations `m3b-rules-2` → `m3b-rules-3`, `m2c-rules-1` → `m2c-rules-2` (lines 157, 254); sign-in `toHaveURL` wait 15 s → 30 s. |
| `web/e2e/segment-action.spec.ts` | Sign-in `toHaveURL` wait 15 s → 30 s only. |
| `docs/API.md` | Response examples (§8, §9): `rule_version` → `m3b-rules-3`, `classifier_version` → `m2c-rules-2`; §12a current-version sentence updated the same way. |
| `docs/m3/13-m3b-viewer-surface.md` | R2 version note appended to §5 (R1 history untouched). |
| `docs/m3/11-m3b-rules-implementation.md` | New §15: the `m3b-rules-3` entry (what changed vs `m3b-rules-2`, recorded in `docs/m3/21`). |
| `docs/m3/23-m3b-r2-integration-regression.md` | This document (new). |

No other files touched. In particular: no change to
`segmentation.py`, `risk_rules.py`, `analysis.py`,
`evidence.py`, fixtures, generators, evaluation harnesses
(except the m2d pin), gold labels, or frozen manifests.
`git status` after this workstream shows only these files
changed by E; the other modified/new files are siblings' work.

## 2. Task 1 — m2d harness pin + frozen v1 reproduction

`test_m2d_independent_eval.py:495` asserted
`ACTIVE_CLASSIFIER_VERSION == "m2c-rules-1"` and segmented via
`ACTIVE_CLASSIFIER_VERSION`. The active version is now
`m2c-rules-2`, so the test would fail with
`AssertionError: m2c-rules-2`. The pin (per the brief, which
overrides `docs/m3/20` §8.1's "drop the ACTIVE assertion" wording
— the assertion is kept, not deleted):

```python
from app.services.segmentation import CLASSIFIER_VERSION_V1
# M3-B-R2: pinned to the FROZEN ``m2c-rules-1`` by literal — the
# active version has moved to ``m2c-rules-2`` (docs/m3/20), and
# this test measures the frozen v1 baseline, not the live rules.
segmenter = _versioned_segmenter("m2c-rules-1")
assert CLASSIFIER_VERSION_V1 == "m2c-rules-1", CLASSIFIER_VERSION_V1
```

The report label on the next line was pinned to the literal too
(`"real (frozen m2c-rules-1, m2d baseline)"`), so the printed
report cannot mislabel the run as v2. The module docstring
(lines 14, 18–20) and the `_versioned_segmenter` docstring
(line 158) still say the classifier is called with
`ACTIVE_CLASSIFIER_VERSION` — stale wording, left untouched
under the one-line-pin scope; flagged in §4.

Run afterwards (explicit, per the brief):

```bash
cd backend
PACTSCOPE_RUN_M2D_EVAL=1 .venv/bin/python -m pytest \
  tests/evaluation/test_m2d_independent_eval.py -q -s -p no:cacheprovider
```

Exit 0; 2 passed (integrity + baseline), 0 failed. The recorded
v1 baselines reproduce **exactly**:

| Split | Recorded (`docs/m3/20` §7) | Re-run here |
|---|---|---|
| m2d DEV (60) | F1 0.942 / acc 0.789 / compl 0.750 | **0.942 / 0.789 / 0.750** (45/60; macro-F1 0.733, abstention 0.033) |
| m2d TEST (58) | F1 0.966 / acc 0.839 / compl 0.810 | **0.966 / 0.839 / 0.810** (47/58; macro-F1 0.739, abstention 0.086) |

All four carryover bars pass on TEST (F1 0.966 ≥ 0.70,
accuracy 0.839 ≥ 0.75, macro-F1 0.739 ≥ 0.60, abstention
0.086 ≤ 0.25). This agrees with C's independent re-run
(`docs/m3/20` §4, `.tmp/eval_r2.py`) and with `docs/TESTING.md`
(macro-F1 0.739, abstention 8.6%). The frozen v1 code path is
untouched by the R2 changes.

## 3. Task 2 — version-drift classification

Method: before changing anything, `grep -rn` for `m3b-rules-2`
and `m2c-rules-1` over the whole tree, excluding `.git`,
`.venv`, `node_modules`, `.pgdata`, `.tmp`,
`playwright-transform-cache`, and `__pycache__` (build
artifacts, logs, and the live database files — regenerated, not
source). **292 clean hits.** Every hit is classified below as
(i) live reference — updated in §1, (ii) FROZEN historical
reference — must NOT be touched, or (iii) version-selection
parameter — must keep old versions available.

### 3.1 (i) Live references — updated

| File | Lines | Change |
|---|---|---|
| `web/e2e/risk-candidates.spec.ts` | 157, 254 | Diagnostics expectations → `m3b-rules-3` / `m2c-rules-2` (§1). Line 157's regex names no classifier version, so only the rule set changed there. |
| `web/e2e/risk-candidates.spec.ts`, `web/e2e/segment-action.spec.ts` | 61, 51 | Sign-in `toHaveURL(/\/dashboard/)` wait 15 s → 30 s. Same evidence as F's change in the other specs (`docs/m3/22` §2.4/§3.3: dashboard navigation stalled past 15 s under contention; the 30 s wait passes the same test). No other wait changed. |
| `docs/API.md` | 192–193, 244, 247 | Response examples (§8 run, §9 finding): `rule_version` → `m3b-rules-3`, `classifier_version` → `m2c-rules-2`. |
| `docs/API.md` | 364 | §12a clause-object sentence describes the CURRENT version, so it was updated too: "`m2c-rules-2` as of M3-B-R2; rows segmented earlier carry `m2a-rules-2` or `m2c-rules-1`". |
| `docs/m3/13-m3b-viewer-surface.md` | §5 | R2 note appended: live versions are now `m3b-rules-3` / `m2c-rules-2`; the 15-clause / 11-candidate counts in the paragraph are R1 ground truth recorded under `m3b-rules-2` / `m2c-rules-1` and are NOT re-asserted here. R1 text untouched. |
| `docs/m3/11-m3b-rules-implementation.md` | new §15 | R2 entry for `m3b-rules-3` (PT-04 positive-evidence requirement, IP-01/IP-03 ownership vocabulary, DEV results, classifier registration). Full record: `docs/m3/21`. |
| `backend/tests/evaluation/test_m2d_independent_eval.py` | 495 (+ import, label) | The pin (§2). |

### 3.2 (ii) FROZEN historical references — NOT touched

| File / area | Lines | Why frozen |
|---|---|---|
| Frozen manifests `backend/tests/fixtures/m3b-eval/manifest.json` (4 hits incl. `rule_set_version`), `m3b-r1-eval/manifest.json:8225`, `m3b-r2-eval/manifest.json:11416` | — | Manifests record the version evaluated against. The R2 manifest correctly still records `m3b-rules-2` — the dataset was authored against it (`docs/m3/19` §1, §9). Never touch. |
| Frozen version constants + preserved v1 code paths in `backend/app/services/segmentation.py` (18 hits: `CLASSIFIER_VERSION_V1 = "m2c-rules-1"`, `new_rules` branching, v1-only heading/section-body comments) | 68, 80, 110, 148, 296, 652, 775, 869, 894, 921, 1019, 1099, 1118, 1159, 1794–1798, 1944, 1996 | The v1 implementation is preserved and runnable by design (`docs/m3/20` §3, §15.1). Editing a comment would not change behaviour, but the brief forbids touching `segmentation.py`. |
| `backend/app/services/risk_text.py:2` | 2 | Provenance comment: "(M3-B-R1, `m3b-rules-2`)". Historical. |
| Historical reports `docs/m3/15` (5), `docs/m3/16` (13), `docs/m3/17` (2), `docs/m3/01` (13), `docs/m2/08` (14), `docs/m2/03:770`, `docs/m3/03`, `docs/m3/04`, `docs/m3/06`, `docs/m3/09` (2), `docs/m3/12` | — | R1/M2/M3-A records: what was true when written (e.g. `docs/m3/16` §7 table "Registry pin UPDATED to `m3b-rules-2`"; `docs/m2/08` §2 new-rules gate tables). Rewriting history would falsify the record. |
| `docs/m3/18` (12), `docs/m3/20` (15), `docs/m3/21` (11), `docs/m3/22` (6) | — | The R2 audit/change/fix/verification docs themselves: v1/v2 appear as before/after comparators, baselines, and the drift F recorded (`docs/m3/22` §3.3 quotes the stale `m3b-rules-2` strings as evidence). `docs/m3/20:717–720` describes the m2d pin this workstream applied (see §2 note). |
| `docs/PLAN.md` (8), `docs/MEMORY.md` (3), `docs/m2/README.md` (4), `docs/m3/README.md` (3), `docs/ARCHITECTURE.md` (1), `docs/TESTING.md` (3) | — | Standing records of completed rounds (M2-C, M3-A, M3-B-R1). `docs/TESTING.md:67` still describes the m2d test correctly in substance (frozen v1 baseline; exact TEST numbers 0.966/0.839/0.739/8.6% — reproduced in §2). |
| `docs/m3/07` design doc (7) and `docs/m3/11` R1 sections (lines 1, 4, 259, 262, 472) | — | Design/record text from M3-A/M3-B-R1. `docs/m3/11`'s title and header still name `m3b-rules-2` as the document's original subject; the live version is now recorded in the new §15 (see §4 for the header question). |
| `docs/m3/13:171` | 171 | The `m3b-rules-2` mention in the §5 ground-truth paragraph is R1 behaviour — kept, with the R2 note appended (§3.1). |
| Dataset generators `scripts/generate-m2d-eval-dataset.py` (1), `generate-m3b-eval-dataset.py` (7), `generate-m3b-r1-eval-dataset.py` (4), `generate-m3b-r2-eval-dataset.py` (4) | — | Frozen dataset generation: each records the real `m2c-rules-1` segmentation per clause, and the gold triggers were read from `m3b-rules-2` ("reference only"). Regenerating against new versions would rewrite frozen corpora. |
| V1 behaviour pins in tests: `tests/unit/test_segmentation_m2c.py` (2), `tests/unit/test_segmentation_m2c_r2.py:8, 12, 207–208, 233` (v1 preservation asserts, incl. `CLASSIFIER_VERSION_V1 == "m2c-rules-1"` and the full `KNOWN_CLASSIFIER_VERSIONS` tuple), `tests/evaluation/test_m2c_independent_eval.py:494–570` (gate comments; the code itself follows `ACTIVE_CLASSIFIER_VERSION` and now measures v2 — `docs/m3/20` §4) | — | These prove the frozen path reproduces. The m2c gate comments still call `m2c-rules-1` "the active version" — stale wording, harmless (code is version-agnostic), not this workstream's file. |
| `tests/unit/test_evidence_verifier.py:74, 97, 375, 401`, `tests/unit/test_risk_rules.py:35, 1445`, `tests/unit/test_risk_text.py:35`, `tests/unit/test_risk_rules_pt04_ip.py:14, 28` | — | Fixture data and comments: unit tests construct references/clauses under `m2c-rules-1` deliberately (e.g. the STALE-when-version-changed case needs a v1 reference). See also §3.3. |
| Spent-corpus harness selection: `tests/evaluation/test_m3b_evaluation.py:112, 1068`, `test_m3b_r1_evaluation.py:3, 115, 1251`, `test_m3b_r1_dataset.py:114`, `test_m3b_r2_dataset.py:115, 121`, `test_m3b_r2_eval.py:39–40, 62, 1374` | — | The spent corpora are evaluated under `m2c-rules-1` by design (their gold was authored against it); the manifest asserts pin the frozen `rule_set_version`. See §3.3. |
| `docs/m2/01:547, 576, 584, 709, 718` (§14 M2-C record + §15.1 sequencing note) | — | §14 records M2-C as it happened. The §15.1 sequencing note (line 718) records the pre-D state — `risk_rules` tuple without `m2c-rules-2` — as a sequencing note; D has since applied the patch (`docs/m3/21` §5). Historical, not a live instruction. |
| `docs/m3/19:19, 328, 382, 526, 656–663` | — | R2 corpus freeze record: authored against `m3b-rules-2`; the freeze-time gate blocker (v2 installed but unregistered) is now resolved by D's registration. |

### 3.3 (iii) Version-selection parameters — must keep old versions available

| File / area | Lines | Why it must keep old versions |
|---|---|---|
| `backend/app/services/risk_rules.py:76` | 76 | `KNOWN_CLASSIFIER_VERSIONS = ("m2a-rules-2", "m2c-rules-1", "m2c-rules-2")` — the registration tuple. Old versions must stay selectable or historical evaluations and re-segmentation provenance break. |
| `backend/app/services/segmentation.py:148` | 148 | `CLASSIFIER_VERSION_V1 = "m2c-rules-1"` — the preserved-version constant the m2d pin now asserts against. |
| `tests/evaluation/test_m3b_r2_eval.py:154–155` | 154–155 | `CLASSIFIER` / `RULE_VERSION` env vars with defaults `m2c-rules-1` / `m3b-rules-2`. The gate selects the new versions via env (`docs/m3/20` §8.3); the defaults must keep working for the old-version runs. |
| `docs/m3/19:577–578` | 577–578 | Same harness env-var defaults, documented. |
| `tests/evaluation/test_m3b_evaluation.py:112`, `test_m3b_r1_evaluation.py:115` | — | `CLASSIFIER = "m2c-rules-1"` — the spent harnesses select v1 explicitly so their DEV numbers stay comparable. |
| `tests/integration/test_migration_009.py:106, 171, 227, 500`, `test_migration_009_rls.py:510, 526`, `tests/integration/test_analysis_runs.py:154`, `tests/integration/test_evidence_verifier.py:396` | — | Fixture rows inserted with an explicit `m2c-rules-1` version (migration verification, RLS battery, run tests). Fixture data, not live pins — the rows are meant to carry v1. |
| `tests/integration/test_analysis_gate.py:182` | 182 | `_engine_evaluation` passes `classifier_version="m2c-rules-1"` to `evaluate_rules` — a version-selection parameter. (It is also part of the §6 Group B cause: the fixture manifest at line 192 must match the rows' version.) |
| `docs/m3/07:589, 1152`, `docs/m3/12:247` | — | Design-doc "known versions" lists (`m2a-rules-2` / `m2c-rules-1`). The code's tuples already include v2; the design lists are stale — see §4 (coordinator question, not this workstream's files). |

### 3.4 Excluded from the 292

`.tmp/` (F's Playwright logs, `.tmp/eval_r2.py` + output — scratch
probes and logs that quote the old strings as evidence),
`playwright-transform-cache-0/` (compiled spec output),
`.pgdata/` (live database files), `__pycache__` (compiled
bytecode). None is source; all regenerate.

## 4. Live references NOT in the brief's list — handed to the coordinator

These hits are live (they will fail against the current backend)
but do NOT fit the §3.1 list, so per the brief they were NOT
changed. The coordinator decides.

1. **"Segmented N clauses using `m2c-rules-1`" — 9 live E2E
   expects.** `web/e2e/segment-action.spec.ts:182, 211, 238, 294,
   325, 348, 379` (7) and `web/e2e/risk-candidates.spec.ts:134,
   332` (2). The segment action displays
   `state.result.classifier_version` (`web/src/components/segment-action.tsx:258`),
   and the service passes the active version explicitly
   (`clause_service.py` — C's diff: "passes the active version
   explicitly"), so a fresh segmentation now displays
   `m2c-rules-2`. F's trial (`docs/m3/22` §3.3) passed these
   expects because the tree still segmented under v1 at trial
   time (its diagnostics line showed `Classifier m2c-rules-1`);
   on the final tree they will fail the same way the
   diagnostics line did. The matching header comments
   (`segment-action.spec.ts:23`, `risk-candidates.spec.ts:18`)
   name `m2c-rules-1` as the grounded expectation and should
   move with the asserts. The Vitest component tests
   (`segment-action.test.tsx`, `candidates-panel.test.tsx`) are
   NOT affected — they render mocked payloads naming
   `m2c-rules-1` (frozen mock data; Vitest 63/63 in §5).
2. **`docs/m2/01:371`** — the §5 clause-object spec still says
   "`classifier_version` (active rules version — `m2c-rules-1`
   as of M2-C; earlier rows carry `m2a-rules-2`)". C updated the
   header (line 4: "`m2c-rules-2` (active as of M3-B-R2)") but
   not this sentence. Same class as `docs/API.md:364`, which
   this workstream did update. C's file, not E's.
3. **Design-doc known-version lists** — `docs/m3/07:589`
   (P-01: "`m2a-rules-2` or `m2c-rules-1`") and `docs/m3/12:247`
   (P-02: same pair). The code's `KNOWN_*` tuples already
   include `m2c-rules-2`; the design lists do not. Design docs,
   not E's files.
4. **`docs/m3/11` header** — title and line 4 still name
   `m3b-rules-2` as the document's subject; the live version is
   recorded in the new §15. The brief said "R2 entry ONLY", so
   the header was left as the R1 record. Coordinator may want a
   header touch.
5. **Stale docstrings in the pinned file** —
   `test_m2d_independent_eval.py` module docstring (lines 14,
   18–20) and `_versioned_segmenter` docstring (line 158) still
   say the classifier is called with
   `classifier_version=ACTIVE_CLASSIFIER_VERSION`. Left under
   the one-line-pin scope; a docstring-only follow-up.

## 5. Task 3 — full serial regression counts

Backend suite command (serial, single run, no other pytest
running — verified with `ps` before starting):

```bash
cd backend
env -u PACTSCOPE_RUN_M3B_TEST -u PACTSCOPE_RUN_M3B_R1_EVAL -u PACTSCOPE_RUN_M3B_R2_EVAL \
  TMPDIR=~/workspace/pactscope/.tmp \
  PACTSCOPE_RUN_M2B_EVAL=1 PACTSCOPE_RUN_M2C_EVAL=1 PACTSCOPE_RUN_M2D_EVAL=1 \
  PACTSCOPE_RUN_HELDOUT_EVAL=1 \
  PACTSCOPE_M3B_R2_CLASSIFIER_VERSION=m2c-rules-2 \
  PACTSCOPE_M3B_R2_RULE_VERSION=m3b-rules-3 \
  .venv/bin/python -m pytest tests/ -p no:cacheprovider \
  --junitxml=/home/hatch/workspace/m3b-r2-e-junit.xml
```

Env-var reasoning (recorded because the brief's "all gate env
vars set" needs it spelled out): the M2B/M2C/M2D/HELDOUT gates
were SET so the frozen-baseline and DEV evaluations actually
execute instead of skipping; the three TEST gates
(`PACTSCOPE_RUN_M3B_TEST`, `PACTSCOPE_RUN_M3B_R1_EVAL`,
`PACTSCOPE_RUN_M3B_R2_EVAL`) were explicitly UNSET — each
guards a TEST evaluation the coordinator owns. The R2 harness
version vars were set to the installed versions
(`m2c-rules-2` / `m3b-rules-3`) per `docs/m3/20` §8.3, or its
DEV tests fail the `_require_rule_version` assert on the
defaults. The spent-m3b TEST gate added in R1
(`test_m3b_evaluation.py:95–101`) correctly skipped those two
tests with the var unset — the R1 accidental-execution gap is
closed; no `--deselect` was needed. Counts below are from the
exit code + JUnit XML, not the piped summary line.

| Suite | Command | Executed | Passed | Failed | Skipped | Result |
|---|---|---|---|---|---|---|
| Backend full suite (serial) | `pytest tests/` | 713 | 696 | **11** | 6 | **EXIT 1** (516.73 s) |
| `ruff check` (all files incl. `migrations/`) | `ruff check .` | — | — | 0 | — | clean, exit 0 |
| `ruff format --check` (all files incl. `migrations/`) | `ruff format --check .` | 147 files | 147 formatted | 0 | — | clean, exit 0 |
| `mypy` (configured: `app/`, excludes `tests/` + `migrations/`) | `mypy .` | 64 source files | — | 0 | — | clean, exit 0 |
| `pip-audit` | `.venv/bin/pip-audit` | — | — | 0 vulns | — | "No known vulnerabilities found", exit 0 |
| Frontend typecheck | `npm run typecheck` | — | — | 0 | — | clean, exit 0 |
| Frontend lint | `npm run lint` | — | — | 0 | — | clean, exit 0 |
| Vitest | `npm test` | 63 (9 files) | 63 | 0 | 0 | exit 0 (27.46 s) |
| Production build | `npm run build` | — | — | — | — | exit 0 |

The 6 backend skips are exactly the 6 TEST-gate tests
(`test_m3b_gold_test`, `test_m3b_e2e_test`,
`test_m3b_r1_gold_test`, `test_m3b_r1_e2e_test`,
`test_m3b_r2_gold_test`, `test_m3b_r2_e2e_test`) — no TEST ran
in this workstream. The 1 warning is the pre-existing
Starlette `httpx` deprecation in `fastapi/testclient` (also in
R1). R1's final full suite was 621 passed / 8 skipped / 0
failed; the executed count grew to 713 with the R2 additions
(new classifier/rule unit tests, R2 harness + dataset tests,
provenance tests, M2C/M2D/HELDOUT gates now executing).

Environment notes: `pip-audit` was not installed in the venv
(`No module named pip-audit`); installed into the project venv
only (`pip install pip-audit`, 2.10.1 — the console script
`.venv/bin/pip-audit` works; `python -m pip-audit` still
reports the module missing, an oddity of this venv, so the
console script is the working invocation). `mypy tests/`
as a directory is refused by the project's own `exclude`
(`tests/`, `migrations/` in `pyproject.toml`); an explicit
single-file check of the pinned file shows 5 pre-existing
errors at lines 129/152/179 (+2 in `test_segmentation_eval.py`)
— none on the lines this workstream changed, and the
configured gate (`mypy .`) is clean.

## 6. Failure triage — all 11 to the coordinator

All 11 failures are version-pin fallout from the C/D version
bumps (`docs/m3/20` §8.1 flagged this class as "PENDING —
full-suite run"). None is in a file this workstream owns, none
indicates a product defect, and none was fixed, weakened,
deleted, or relaxed here. Full tracebacks:
`~/workspace/m3b-r2-e-fullsuite.log`; JUnit:
`~/workspace/m3b-r2-e-junit.xml`.

### Group A — stale active-version pins (7 tests)

Freshly segmented rows now carry `m2c-rules-2` (the service
stamps the active version); the tests assert `m2c-rules-1`.
The service behaves correctly. Same mechanical update as the
m2c bump precedent: assert the new active version, not a
weakening.

| Test | File:line | Evidence |
|---|---|---|
| `test_segment_then_list_filter_paginate_and_read` | `tests/api/test_clause_endpoints.py:112` | `assert 'm2c-rules-2' == 'm2c-rules-1'` on the segment response |
| `test_analyze_happy_path` | `tests/integration/test_analysis_api.py:72` | Same, on the run (rule pin already updated to `m3b-rules-3` by D) |
| `test_get_finding_happy_and_cross_tenant` | `tests/integration/test_analysis_api.py:287` | Same, on the finding |
| `test_correct_span_persists_verified` | `tests/integration/test_analysis_gate.py:294` | Same, on the finding (the gate itself persisted correctly) |
| `test_p05_manifest_records_versions_and_hashes` | `tests/integration/test_analysis_runs.py:215` | Same, on the run manifest |
| `test_segment_persists_clauses_with_exact_spans` | `tests/integration/test_clauses.py:103` | `all(c.classifier_version == "m2c-rules-1")` → False (spans/types/parents all still exact) |
| `test_stale_after_resegmentation_new_shape_and_audit` | `tests/integration/test_evidence_verifier.py:389` | Same, on the audit events (the STALE assertions in this test PASSED — only the version assert failed) |

### Group B — stale fixture manifest version → gate STALE (4 tests, all `test_analysis_gate.py`)

`_make_running_run` (line 192) hardcodes the run manifest
`"classifier_version": "m2c-rules-1"`, while the clause rows
now carry `m2c-rules-2`. The gate's version-binding check
(`backend/app/services/analysis.py`, classifier binding in
`_gate_candidate_inner`) correctly rejects the candidate as
STALE before reaching the specific check — the gate is working
as designed (evidence bound to a different classifier version
IS stale; `docs/m3/07` §CLASSIFIER_VERSION_CHANGED). The
fixture manifest (and the `_engine_evaluation` call at line
182) must be updated to `m2c-rules-2` so the tests exercise
their intended rejection:

| Test | Line | Expected → got |
|---|---|---|
| `test_forged_quoted_text_rejects_whole_candidate` | 336 | `TEXT_MISMATCH` → `STALE` |
| `test_critical_single_span_rejects` | 478 | `CRITICAL_SINGLE_SPAN` → `STALE` |
| `test_critical_same_span_twice_rejects` | 510 | `CRITICAL_SINGLE_SPAN` → `STALE` |
| `test_exclusion_recheck_at_gate_time` | 574 | `CLAUSE_EXCLUDED` → `STALE` |

Recommended coordinator action (both groups, 11 tests): the
same mechanical version-pin update as the m2c bump precedent
— assert/fixture the new active version `m2c-rules-2` in the
5 files (`test_clause_endpoints.py`, `test_analysis_api.py`,
`test_analysis_gate.py` lines 182/192/294,
`test_analysis_runs.py`, `test_clauses.py`,
`test_evidence_verifier.py`). No product-code change is
indicated by any failure. After the pins land, the suite
should be re-run once (serial, same env) to confirm green —
that re-run is the coordinator's, not this workstream's.

## 7. Task 4 — integrity confirmations

### Migration head

First `alembic current` attempt failed on BOTH databases with
`psycopg.errors.InsufficientPrivilege: permission denied for
table alembic_version` — the app role (`DATABASE_URL`) cannot
read `alembic_version`. That is least-privilege working as
designed, not a defect. Re-ran with the superuser URL (the
route `tests/conftest.py` uses for migrations):

```bash
# DATABASE_URL=<superuser URL with dbname pactscope_dev / pactscope_test>
.venv/bin/alembic current
```

| Database | Result |
|---|---|
| `pactscope_dev` | `009_m3b_risk_findings (head)`, exit 0 |
| `pactscope_test` | `009_m3b_risk_findings (head)`, exit 0 |

Migration 009 is still the DB head on dev AND test. No
migration was created or applied in this workstream.

### Original seventeen RLS policies

Method (M3-B): the exact snapshot queries from
`test_migration_007.py::_policy_snapshot_with_clauses` /
`test_migration_compatibility.py::_policy_snapshot` — policy
name, table, command, roles, `USING`, `WITH CHECK` expressions
— dumped on both DBs and compared against the recorded
`EXPECTED_17` name set (`test_migration_008.py:54–72`).
Snapshot saved to `~/workspace/m3b-r2-e-policies-dev.json`.

| Check | Result |
|---|---|
| 17-set count on dev | 17, name set == `EXPECTED_17` |
| 17-set count on test | 17, name set == `EXPECTED_17` |
| Dev vs test policy bodies | **byte-identical** (0 differing keys) |
| `private.is_member` invariant (every expression uses it, none uses `auth.is_member`) | 0 violations on both DBs |
| Total policies (17 original + 17 from 009) | 34 on both DBs |

The original seventeen RLS policies are unchanged. The
migration-009 policy tests also passed in the full suite
(`test_migration_009.py` 8/8, `test_migration_009_rls.py` 4/4,
`test_migration_008.py` 6/6, `test_migration_007.py` 5/5,
`test_migration_compatibility.py` 8/8).

### Protections — existing tests, run serially in the full suite

No new tests were written; no gap was found that required one.

| Protection | Evidence (full-suite JUnit) |
|---|---|
| Evidence verifier | Unit 32/32 passed; integration 12 tests, 11 passed — the 1 failure is only the §6 Group A version assert in `test_stale_after_resegmentation_new_shape_and_audit` (its STALE assertions passed). `test_binding_stale_when_classifier_version_changed` passed. |
| Tenant isolation | `test_rls_tenant_isolation` 6/6, `test_negative_identity` 17/17 (incl. `test_rls_blocks_uncontextualised_reads`), `test_clauses::test_tenant_isolation_at_db_level` passed, `test_analysis_api` cross-tenant 404s passed, `test_classifier_version_provenance_r2` 2/2 passed. |
| Idempotency | `test_analysis_runs::test_idempotency_same_inputs_same_run` passed; `test_clauses::test_resegment_is_idempotent` passed; `test_corpus_seed_is_idempotent` passed; `test_009_partial_unique_index_run_idempotency` passed; `test_extraction_is_idempotent_for_non_queued` passed. |
| STALE invalidation | `test_m3b_stale_after_resegmentation`, `test_m3b_r1_stale_after_resegmentation`, `test_m3b_r2_stale_after_resegmentation` all passed; `test_resegmentation_invalidation` 8/8 (incl. `test_classifier_version_change_resegmentation_stales_findings`, `test_byte_identical_resegmentation_stales_findings`); `test_analysis_gate::test_stale_clause_rejects` passed; `test_analysis_runs::test_resegmentation_creates_new_run` and `test_resegmentation_mid_run_blocks_then_stales` passed. |
| Concurrent-run protections | `test_analysis_runs::test_concurrent_same_version_analyses_return_one_run` passed; `test_resegmentation_invalidation::test_concurrent_segmentation_blocks_on_version_lock` and `test_concurrent_analysis_and_resegmentation` passed; `test_ingestion::test_concurrent_duplicate_uploads_create_one_version` passed; `test_extraction_pipeline::test_three_concurrent_extractions_all_complete` and `test_extraction_semaphore_caps_concurrent_workers` passed. |

## 8. Open items for the coordinator

1. **11 failing tests (§6)** — version-pin updates in 5
   test files (Group A pins + Group B fixture manifest), then
   one serial re-run to confirm green. No product change
   indicated.
2. **9 live E2E "Segmented … `m2c-rules-1`" expects (§4.1)** —
   will fail the final Playwright run on the current backend
   unless updated to `m2c-rules-2`. Not in this workstream's
   scoped list; needs a coordinator decision before the gate run.
3. **§4.2–4.5** — `docs/m2/01:371`, design-doc known-version
   lists (`docs/m3/07`, `docs/m3/12`), `docs/m3/11` header,
   m2d docstrings. Cosmetic follow-ups, no test impact.
4. **Fresh TEST gate** — untouched by this workstream (all 6
   TEST tests skipped; no TEST numbers produced or recorded).
   The coordinator owns it.
5. **Scratch evidence (not repo files):**
   `~/workspace/m3b-r2-e-drift-grep.txt` (the 292-hit grep),
   `~/workspace/m3b-r2-e-m2d.log`, `~/workspace/m3b-r2-e-fullsuite.log`,
   `~/workspace/m3b-r2-e-junit.xml`,
   `~/workspace/m3b-r2-e-policies-dev.json`,
   `~/workspace/m3b-r2-e-{ruff-check,ruff-format,mypy,mypy-m2d,pip-audit,typecheck,lint,vitest,build,alembic-dev,alembic-test}.log`.
