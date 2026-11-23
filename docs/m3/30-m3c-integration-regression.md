# M3-C · 30 — Integration regression: version pins, pipeline-version bump, provenance & STALE

- **Status:** implemented; full regression green (§5.2) with one
  diagnosed run-1 failure and one pre-existing `ruff format`
  item outstanding (§7)
- **Owner workstream:** E (regression, version pins, pipeline-version bump, provenance & STALE)
- **Date:** 2026-11-21
- **Branch:** `work/m3c` (repo `~/workspace/pactscope`; coordinator commits)
- **References:** `docs/m3/28-m3c-segmentation-fix.md` (C's fix; §6.1 the open
  `PIPELINE_VERSION` item, §9.4 the remaining pins), `docs/m3/29-m3c-segmentation-quality.md`
  (D's diagnostic), `docs/m2/01-segmentation-design.md` §15.1a/§16 (registration),
  `~/workspace/your_files/pactscope-m3b-r2-completion-report-2026-11-20.md` §11/§12
  (the regression bar this workstream holds)

## 0. Summary in plain English

Three things, all mechanical, no behaviour change beyond what C already
landed:

1. The last version pins that still said `m2c-rules-2` now say
   `m2c-rules-3` (two integration-test assertions, ten Playwright
   expects plus two header comments). The pins still fail on a stale
   or wrong version — they were updated, not weakened.
2. The extraction pipeline version is bumped from
   `m1-extraction-1` to `m3c-extraction-1`, because the extractor
   now behaves differently (it inserts blank lines at layout-detected
   paragraph breaks). Leaving the old version would have claimed an
   identical pipeline while producing different output — a provenance
   defect. Every site that stamped or asserted the old value was
   updated; a regression test now fails the suite if the old literal
   ever comes back.
3. The full regression suite, the provenance/STALE checks, and the
   RLS policy set are re-verified under the bumped versions, with
   counts in §5. Nothing else changed.

## 1. Version pins closed (C's §9.4 open item)

Pattern followed exactly from C's `test_version_constants` fix
(docs/m3/28 §9.1): pin the new active version literally, keep the
frozen versions listed, correct stale comments the same way. The
frozen listing itself lives in `test_version_constants` (already
fixed by C); these two tests assert the response echoes the active
version, so the literal pin is the right form here.

### 1.1 `backend/tests/integration/test_analysis_api.py` (lines 72, 287)

| Line | Before | After |
|---|---|---|
| 72 (`test_analyze_happy_path`) | `assert body["classifier_version"] == "m2c-rules-2"  # M3-B-R2 classifier fixes` | `assert body["classifier_version"] == "m3c-rules-3"  # M3-C classifier fixes` |
| 287 (`test_get_finding_happy_and_cross_tenant`) | same `m2c-rules-2` assertion | same `m3c-rules-3` assertion |

Proof: the file solo, serial, quiet DB — **12 tests, 0 failures,
0 errors, 0 skipped** (JUnit `~/workspace/m3c-e-scratch/analysis-api.xml`).
Before this fix the file was 12 tests / 2 failures / 0 errors, exactly
as C reported (docs/m3/28 §9.4).

### 1.2 Playwright expects (10 expects + 2 header comments = 12 sites)

| File | Sites updated |
|---|---|
| `web/e2e/risk-candidates.spec.ts` | lines 136, 256, 334 (expects) + line 19 header comment |
| `web/e2e/segment-action.spec.ts` | lines 184, 213, 240, 296, 327, 350, 381 (expects) + line 24 header comment |

All now assert `m2c-rules-3` (`"Segmented 15 clauses using
m2c-rules-3"`, `"Classifier m2c-rules-3"`). The header comments said
"the active classifier is now `m2c-rules-2`" — updated to `m2c-rules-3`
so the comment cannot go stale again while the expects move. The
expects are still literal: a stale or wrong version fails them.

Note on the count: the brief said "11 literal expects". The tree
contains 10 expects (3 + 7, exactly C's §9.4 list) plus the 2 header
comments that name the version, i.e. 12 literal sites; all 12 were
updated and `grep -rn "m2c-rules-2"` over both files now returns
nothing.

Proof (targeted verification only — the full Playwright run is the
coordinator's gate, and these runs are NOT claimed as a clean
full-suite pass):

- `segment-action.spec.ts`: **6 passed / 0 failed** (1.9 min)
- `risk-candidates.spec.ts`: **7 passed / 0 failed** (2.0 min)
- API on :8001 (started for these runs, stopped afterwards), web dev
  server auto-started by the Playwright config on :3001.
- Upload quota: the dev DB held 5 gold-nda uploads in the rolling
  hour before these runs, all from `synthetic-operator-a`
  (meridian-owner); the two specs add 4 (a) / 5 (b) / 4 (c) uploads,
  so no user exceeded the 10/hour limit (a peaks at 9/10).

## 2. `PIPELINE_VERSION` bump: `m1-extraction-1` → `m3c-extraction-1`

Coordinator decision: BUMP (C left it unchanged, docs/m3/28 §6.1).
The bump is a one-line change plus the deliberate ripple — no
extraction behaviour changed, no migration (extraction metadata is
JSONB; no schema change).

### 2.1 Every site changed

| # | Site | Change |
|---|---|---|
| 1 | `backend/app/services/extraction.py:37` | `PIPELINE_VERSION = "m3c-extraction-1"` (the constant itself; the one line this workstream owns in that file) |
| 2 | `backend/app/services/ingestion.py:492` | hardcoded fallback `"m1-extraction-1"` → the imported `PIPELINE_VERSION` constant (already imported at line 45, used at line 388) |
| 3 | `backend/app/services/ingestion.py:572` | stale-job failure metadata `"pipeline_version": "m1-extraction-1"` → `PIPELINE_VERSION` |
| 4 | `backend/tests/unit/test_extraction_units.py:60` | `assert result.pipeline_version == "m3c-extraction-1"` |
| 5 | `backend/tests/integration/test_extraction_pipeline.py:158` | `assert row["metadata"]["pipeline_version"] == "m3c-extraction-1"` |
| 6 | `backend/tests/api/test_document_endpoints.py:162` | `assert version["extraction_metadata"]["pipeline_version"] == "m3c-extraction-1"` |
| 7 | `docs/m2/01-segmentation-design.md` §16 | the "PIPELINE_VERSION stays `m1-extraction-1`" bullet replaced with the bump record (this workstream, this doc) |
| 8 | `docs/m1/03-extraction.md` §4.6 | M3-C note added: bumped to `m3c-extraction-1`; the bump rule extends to PDF layout handling |
| 9 | `docs/m1/03-extraction.md:180` | dataclass comment now `"m3c-extraction-1" (M3-C; was "m1-extraction-1" for M1)` |

Sites 2–3 are outside the nominal owned-file list (`ingestion.py`
was not assigned to this workstream). They are changed here because
Task 2 requires every site to be updated deliberately, C's §6.1 named
exactly these two fallbacks as the ripple, and leaving them would
defeat the bump: a new upload taking the fallback path would still
stamp `m1-extraction-1` on `extraction_metadata`, i.e. the provenance
defect the bump exists to fix. Both now reference the constant rather
than a second literal, so a future bump cannot go stale there. The
coordinator can revert these two lines if it disagrees — the rest of
the bump does not depend on them.

### 2.2 Deliberately NOT changed

- `docs/m1/01-architecture.md:381` and
  `docs/m1/04-database-migrations.md:104` — `"e.g. \"m1-extraction-1\""`
  examples in the frozen M1 spec docs. They are examples of the
  field's shape, not pins; left as history.
- `docs/m3/28-m3c-segmentation-fix.md` (§6.1, §11) — C's frozen
  record of the decision as it stood; not rewritten.
- No other extraction behaviour; no migration.

After the change, `grep -rn "m1-extraction-1"` over the repo (excluding
`.venv` / `node_modules`) returns only: the three sites above, the two
`"e.g."` examples, C's frozen doc, and this workstream's own regression
test (which names the old literal as the forbidden value it pins
against — see §4).

### 2.3 Determinism proof (new version)

Same bytes + new pipeline version → byte-identical page rows. Each
fixture extracted twice; SHA-256 of the concatenated page texts
compared (probe `~/workspace/m3c-e-scratch/determinism_probe.py`;
the same check is a test in `test_m3c_regression.py`):

| Fixture | Pipeline version | SHA-256 (first 16) run 1 = run 2 | Layout breaks inserted |
|---|---|---|---|
| `m1/gold-nda.pdf` (3 pp.) | `m3c-extraction-1` | `30af8d7c1c69da42` = | 13 |
| `m1/gold-supply.pdf` (4 pp.) | `m3c-extraction-1` | `a81920ed4b7ad5d3` = | 14 |
| `m1/unicode.pdf` (1 p.) | `m3c-extraction-1` | `de578bb09ef22be7` = | 0 |
| `m3c-eval/m3c-nda-01.pdf` (5 pp., DEV) | `m3c-extraction-1` | `17aaba54fb69c26c` = | 61 |
| `m3c-eval/m3c-supply-01.pdf` (5 pp., DEV) | `m3c-extraction-1` | `e84295f0e0a69614` = | 47 |
| `m3c-eval/m3c-saas-01.pdf` (5 pp., DEV) | `m3c-extraction-1` | `aca120b4a4a65e37` = | 52 |
| `m3c-eval/m3c-franchise-01.pdf` (5 pp., DEV) | `m3c-extraction-1` | `56eb1b7133ec9b33` = | 54 |

All 7 fixtures: identical across the two extractions. The gold
fixtures gain blank lines (13/14) exactly as C recorded in docs/m3/28
§7.5; the m3c DEV PDFs gain 47–61 each (typeset paragraph spacing).
`encrypted.pdf` is excluded (non-deterministic by design; it raises
`EncryptedDocument`).

### 2.4 Stored-text / offset self-consistency

On the same 7 re-extracted fixtures, every v3 clause span
reconstructs its exact text from the stored pages:
`validate_spans(clauses, joined.text)` passes for every fixture, and
all clause rows carry `classifier_version == "m2c-rules-3"`
(`test_m3c_regression.py::test_spans_reconstruct_stored_text_after_bump`).

## 3. Watch item — DEV targeted unnumbered-PDF family F1 0.867 (report, do NOT fix)

**Prominent, as briefed:** C reports the m3c DEV targeted
unnumbered-PDF family segmentation at **P=0.935, R=0.809, F1=0.867
(TP 72/89)** under v3, improving v2 (0.861, 71/89) by exactly **+1
span** (docs/m3/28 §7.3). The structural gate (≥0.90) applies to
TEST, not DEV — so this fails nothing yet.

Per-case triage (docs/m3/28 §7.3, C's reference): the +1 span is on
`m3c-franchise-01` — a page-break artefact splits a paragraph into a
sentence-fragment block that `_is_heading_like_block` mistakes for a
heading; under v3 the artefact blank line is skipped, the clean break
passes, and the paragraph splits correctly. The cost case is on the
same contract: spans (7336, 7563) + (7565, 7698) are two gold clauses
under v2 but merge into one not-gold span under v3, because the
genuine paragraph break coincides exactly with a page end (page 5
starts at 7565) and the page-boundary guard cannot distinguish it
from a join artefact. Net on franchise-01: +3 gold − 2 gold = +1 TP.
The merged clause is flagged U5.

No further fix was attempted here: C is done, and DEV tuning beyond
the frozen fix is the coordinator's decision.

## 4. New regression tests (`backend/tests/integration/test_m3c_regression.py`)

13 tests, all passing (see §5 for the run). Red-green verified per
`verification-before-completion`: before the Task 1/2 edits the file
ran **13 tests / 4 failures / 0 errors** — exactly the four
pipeline-version tests (`test_pipeline_version_is_m3c_extraction_1`,
`test_no_stale_pipeline_version_literal_in_code_or_tests`,
`test_extraction_deterministic_under_new_pipeline_version`,
`test_spans_reconstruct_stored_text_after_bump`); after the edits,
**13/13 pass**. The other 9 tests passed in both runs (they pin
behaviour that was already correct under v3).

| Test | What it pins |
|---|---|
| `test_pipeline_version_is_m3c_extraction_1` | `PIPELINE_VERSION == "m3c-extraction-1"`; v3 in both `KNOWN_CLASSIFIER_VERSIONS` tuples |
| `test_no_stale_pipeline_version_literal_in_code_or_tests` | no `m1-extraction-1` literal under `backend/app` or `backend/tests` (this file itself excluded — it names the old value as the forbidden literal) |
| `test_extraction_deterministic_under_new_pipeline_version` | 7 fixed fixtures, two extractions each, SHA-256 identical + new version recorded |
| `test_spans_reconstruct_stored_text_after_bump` | `validate_spans` passes on all 7 re-extracted fixtures; all rows v3 |
| `test_m2a_m2d_frozen_v1_reproduces_recorded_baselines` | v1 reproduces all 7 recorded baselines exactly (§4.1) |
| `test_m2a_m2d_frozen_v2_reproduces_recorded_baselines` | v2 reproduces all 7 recorded baselines exactly (§4.1) |
| `test_m2a_m2d_v3_no_regression_vs_v2` | v3 == v2 on all 7 splits (§4.1) |
| `test_r1_r2_dev_baselines_unchanged_under_v3` | R1 DEV 132/132, R2 DEV 197/204 under v2 and v3 (§4.2) |
| `test_v3_clauses_carry_v3_and_frozen_versions_stay_selectable` | v1/v2/v3 stamp their own version; `ACTIVE_CLASSIFIER_VERSION == "m2c-rules-3"` |
| `test_risk_engine_rejects_unregistered_version_fail_closed` | P-02: `evaluate_rules` raises `ValueError` for `m9-rules-9` and `""`; accepts v3 (empty evaluation) |
| `test_v2_findings_keep_version_after_v3_resegmentation` | v2 findings keep v2 fields, go `stale`/`RESEGMENTED`, clause links nulled; new rows v3 (§4.3) |
| `test_byte_identical_resegmentation_under_v3_stales_findings` | byte-identical re-segmentation under v3 stales findings; no silent reattachment (§4.3) |
| `test_migration_009_and_original_rls_policies_unchanged` | 34 policies; original 17 (table, policy) pairs + 009's 17 pinned (§4.4) |

### 4.1 Historical reproduction (m2a–m2d)

Each harness's own `evaluate_split` (real `segment_document`,
version adapter; frozen harnesses NOT edited — the same probe C
used, `~/workspace/m3c-scratch/eval_m3c.py`). Exact F1 /
completeness, DEV + TEST splits as frozen-harness reproduction only
(no tuning decisions from TEST):

| Split | v1 (recorded) | v1 (re-run) | v2 (recorded) | v2 (re-run) | v3 (re-run) |
|---|---|---|---|---|---|
| m2a dev | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| m2a test | 1.000 / 0.983 | 1.000 / 0.983 | 1.000 / 0.983 | 1.000 / 0.983 | 1.000 / 0.983 |
| m2b eval | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| m2c dev | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| m2c test | 1.000 / 0.931 | 1.000 / 0.931 | 1.000 / 0.931 | 1.000 / 0.931 | 1.000 / 0.931 |
| m2d dev | 0.942 / 0.750 | 0.942 / 0.750 | 1.000 / 0.817 | 1.000 / 0.817 | 1.000 / 0.817 |
| m2d test | 0.966 / 0.810 | 0.966 / 0.810 | 1.000 / 0.845 | 1.000 / 0.845 | 1.000 / 0.845 |

v1 reproduction: PASS. v2 reproduction: PASS. v3 no-regression: PASS.
(C's §7.1 table, re-verified by the tests above.)

### 4.2 R1 / R2 DEV baselines (real extraction + segmentation)

- **R1 DEV:** v3 132/132 exact spans, 132/132 classification,
  completeness 1.000 — identical to v2 and recorded.
- **R2 DEV:** v3 197/204 exact spans, 185/197 classification,
  completeness 0.907 — identical to v2 and recorded.

### 4.3 Provenance & STALE under v3

- Clauses segmented under v3 carry `classifier_version ==
  "m2c-rules-3"`; analysis runs record the correct version
  (pinned by `test_analysis_api.py` §1.1 and the provenance test
  below).
- Risk engine rejects unregistered versions fail-closed (P-02):
  `evaluate_rules` raises `ValueError: unknown classifier version`
  for `m9-rules-9` (the API maps it to 422
  `CLASSIFIER_VERSION_UNKNOWN`); empty string rejected likewise.
- Previously persisted findings are NOT silently reinterpreted: a
  finding produced under v2 keeps its v2 version fields
  (`classifier_version`, `rule_id`, `rule_version`, `title`) after
  a v3 re-run; only its lifecycle state changes
  (`stale`/`RESEGMENTED`, clause links nulled). New clause rows
  carry v3; a new analysis run produces NEW finding ids.
- STALE lifecycle under v3: byte-identical re-segmentation stales
  all findings bound to old clause IDs in the same transaction;
  clause content stays idempotent (fresh ids only); no silent
  reattachment (new run → new ids, old rows stay stale).

### 4.4 Migration 009 compatibility + RLS policies

- Both DBs verified directly at migration `009_m3b_risk_findings`
  (`alembic_version` on `pactscope_dev` and `pactscope_test`).
- **34 total policies** on the shared test DB: the original 17
  (table, policy) pairs unchanged, plus migration 009's 17 — name
  set and pairs pinned in the test, zero drift. This holds the
  M3-B-R2 bar (§11: 17 original + 17 from 009 = 34).
- The full migration-009 battery (`test_migration_009.py`,
  `test_migration_009_rls.py`, `test_migration_compatibility.py`)
  runs inside the full suite (§5); any failure there is reported
  separately, not re-implemented here.

### 4.5 Evidence verification, critical spans, tenant isolation, idempotency, concurrency

Not re-implemented: the existing suites covering these run inside
the full backend suite (§5) and their per-file counts are recorded
there — `test_evidence_verifier.py`, `test_rls_tenant_isolation.py`,
`test_analysis_runs.py` (idempotency), `test_resegmentation_invalidation.py`
(concurrency / version-row lock), `test_classifier_version_provenance_r2.py`.
Any failure in them is reported to the coordinator with the exact
failure (none outstanding at the time of writing — see §5).

## 5. Full regression (serial, quiet DB)

Backend suite run from `backend/` as `python -m pytest tests/ -q
-p no:cacheprovider`, serial, quiet DB (`ps` checked first, no
orphaned pytest/uvicorn at any point). Gate env vars set:
`PACTSCOPE_RUN_M2B_EVAL=1`, `PACTSCOPE_RUN_M2C_EVAL=1`,
`PACTSCOPE_RUN_M2D_EVAL=1` (DEV baseline evaluations). TEST gates
left UNSET: `PACTSCOPE_RUN_M3B_TEST`,
`PACTSCOPE_RUN_M3B_R1_EVAL`, `PACTSCOPE_RUN_M3B_R2_EVAL`,
`PACTSCOPE_RUN_M3C_EVAL`, `PACTSCOPE_RUN_HELDOUT_EVAL` — no TEST
evaluation was run by this workstream.

### 5.1 Run 1 — harness defaults (exit 1; the failure is diagnosed, not hidden)

**805 tests, 790 passed / 5 failed / 0 errors / 10 skipped, exit 1,
555.6 s** (JUnit `~/workspace/m3c-e-scratch/full-backend.xml`).

All 5 failures are one root cause, all in
`tests/evaluation/test_m3b_r2_eval.py` (DEV tests using `eval_seed`):
`test_m3b_r2_e2e_dev`,
`test_m3b_r2_stale_after_resegmentation`,
`test_m3b_r2_invalid_reference_rejected`,
`test_m3b_r2_cross_tenant_isolated`,
`test_m3b_r2_zero_incorrectly_verified_refs`. Each fails in the
harness's own guard `_require_classifier_active()` (line 216):

> `AssertionError: requested classifier version 'm2c-rules-2' !=
> segmenter ACTIVE_CLASSIFIER_VERSION 'm2c-rules-3': end-to-end
> cannot segment with the requested version. Set
> PACTSCOPE_M3B_R2_CLASSIFIER_VERSION='m2c-rules-3' to run the
> installed segmenter, or wait for workstreams C/D.`

Cause: C's v3 bump made the R2 harness's default classifier
(`m2c-rules-2`, line 157) stale against the installed ACTIVE
(`m2c-rules-3`). This is NOT caused by this workstream's changes
(no production code the harness touches was modified here beyond
the version bump itself, which is C's). The harness file was NOT
edited: its defaults are deliberately the previous versions
(docs/m2/01 §15.1a — "an unselected run silently measures the old
ones"), and explicit selection is the designed path — C's own
§7.2 runs the R2 harness DEV with
`PACTSCOPE_M3B_R2_CLASSIFIER_VERSION=m2c-rules-3` and the harness's
error message prescribes exactly that. So run 2 re-ran the full
suite with the documented selection (a configuration fix, not a
workaround, and not a test change).

### 5.2 Run 2 — corrected invocation (exit 0; the authoritative run)

Same command plus
`PACTSCOPE_M3B_R2_CLASSIFIER_VERSION=m2c-rules-3`.

**805 tests, 795 passed / 0 failed / 0 errors / 10 skipped, exit 0,
583.5 s** (JUnit `~/workspace/m3c-e-scratch/full-backend-r2.xml`).
The 5 R2 e2e DEV tests pass under v3; the 10 skips are exactly the
10 TEST-gate tests (listed in §5.3), so no TEST evaluation ran.

Total grew 713 (M3-B-R2 report §11) → 805: the new m3c evaluation
tests, D's diagnostic tests, C's unit tests, and this workstream's
13 regression tests.

### 5.3 The 10 skipped tests (all TEST-gated, all left skipped)

- `test_m3b_evaluation::{test_m3b_gold_test, test_m3b_e2e_test}`
- `test_m3b_r1_evaluation::{test_m3b_r1_gold_test, test_m3b_r1_e2e_test}`
- `test_m3b_r2_eval::{test_m3b_r2_gold_test, test_m3b_r2_e2e_test}`
- `test_m3c_eval::{test_m3c_gold_test, test_m3c_e2e_test, test_m3c_segmentation_test}`
- `test_segmentation_eval::test_held_out_evaluation`

### 5.4 Per-file counts (run 2; the §4.5 suites)

| Suite | Passed / failed / errors / skipped |
|---|---|
| `test_evidence_verifier.py` (evidence verification) | 44 / 0 / 0 / 0 |
| `test_rls_tenant_isolation.py` (tenant isolation) | 6 / 0 / 0 / 0 |
| `test_analysis_runs.py` (idempotency) | 18 / 0 / 0 / 0 |
| `test_resegmentation_invalidation.py` (STALE + concurrency / version-row lock) | 8 / 0 / 0 / 0 |
| `test_classifier_version_provenance_r2.py` (provenance v1→v2) | 2 / 0 / 0 / 0 |
| `test_migration_009.py` + `test_migration_009_rls.py` + `test_migration_compatibility.py` | 8 + 4 + 8 / 0 / 0 / 0 |
| `test_m3c_eval.py` (m3c DEV; 3 TEST tests skipped) | 11 / 0 / 0 / 3 |
| `test_m3c_regression.py` (this workstream) | 13 / 0 / 0 / 0 |
| `test_segmentation_m3c.py` (C) + `test_extraction_layout_m3c.py` (C) | 18 + 7 / 0 / 0 / 0 |
| `test_segmentation_quality.py` (D) + `test_segmentation_quality_api.py` (D) | 34 + 6 / 0 / 0 / 0 |
| `test_analysis_api.py` (pins, §1.1) | 12 / 0 / 0 / 0 |
| `test_extraction_units.py` + `test_extraction_pipeline.py` + `test_document_endpoints.py` (pipeline pins) | 18 + 11 + 45 / 0 / 0 / 0 |

Every other file in the run is also 0 failed / 0 errors (full
per-file table in the JUnit XML; 67 test files total).

### 5.5 Static checks, audit, frontend (all exit 0 unless noted)

| Check | Command | Result |
|---|---|---|
| `ruff check` | `.venv/bin/ruff check app/ tests/ migrations/` | **clean, 0 errors, exit 0** — after fixing 3 F401 unused imports in this workstream's own new file (`test_m3c_regression.py:414/416/417`, leftovers from drafting) |
| `ruff format --check` | `.venv/bin/ruff format --check app/ tests/ migrations/` | **NOT clean: 4 files would be reformatted** (see §7) — `app/services/extraction.py`, `app/services/segmentation.py`, `tests/unit/test_extraction_layout_m3c.py`, `tests/unit/test_segmentation_m3c.py`. All four are C's files with pre-existing format drift; none of the drift is in this workstream's lines. This workstream's own files ARE format-clean (`test_m3c_regression.py` formatted; `ingestion.py` formatted — its one hunk was caused by this workstream's edit shortening the fallback line to exactly 100 chars, and was fixed by collapsing it) |
| `mypy` | `.venv/bin/mypy app` | **clean: "Success: no issues found in 67 source files", exit 0** (64 files at M3-B-R2; +3 from C/D services) |
| `pip-audit` | `.venv/bin/pip-audit -r requirements.lock` | **clean: "No known vulnerabilities found", exit 0** |
| TypeScript | `npm run typecheck` (web/) | **exit 0** |
| ESLint | `npm run lint` (web/) | **exit 0** |
| Vitest | `npm test` (web/) | **73 passed / 0 failed, 10 files, exit 0** |
| Production build | `npm run build` (web/) | **exit 0** |

Targeted Playwright verification (NOT a full-suite pass — see §1.2):
`segment-action.spec.ts` 6/6, `risk-candidates.spec.ts` 7/7. The
full Playwright run remains the coordinator's gate.

## 6. Environment notes (2026-11-21)

- **DB:** cluster running on the pgserver fallback binaries (VM
  replacements wiped apt PostgreSQL again; `scripts/db-start.sh`
  is currently broken — it hardcodes `/usr/lib/postgresql/16/bin`).
  Both DBs verified at migration `009_m3b_risk_findings` before
  the runs. No apt reinstall attempted (coordinator-owned; an
  install may start a system cluster on 5432). DB access via
  repo-root `.env`, superuser password derived from
  `DATABASE_URL_SUPERUSER` and exported as `PGPASSWORD` before
  `psql`.
- **Quiet DB:** `ps` checked before every DB run; no orphaned
  pytest/uvicorn processes found at any point in this workstream.
  All DB suites run serially, alone. (Workstream B was running
  concurrently in the tree but held no pytest process during this
  workstream's DB runs; B's files were not touched and B's TEST
  gate was not run.)
- **Ports:** API 8001 (started for the targeted Playwright runs,
  stopped afterwards — the tree was left as found, with nothing
  listening on 8001/3001), web 3001 (Playwright webServer),
  DB 5433. PayableFix on port 3000 was never touched.
- **Scratch:** `~/workspace/m3c-e-scratch/` (JUnit XMLs, probe
  scripts, Playwright logs, API log). `/tmp` not used (512 MB
  tmpfs).
- **Full suite ran twice** (§5.1/§5.2): run 1 with harness
  defaults (5 R2 e2e DEV failures, diagnosed as the stale
  `m2c-rules-2` harness default vs installed ACTIVE v3); run 2
  with `PACTSCOPE_M3B_R2_CLASSIFIER_VERSION=m2c-rules-3`
  (green). No harness file was edited.
- **No commit / push / branch switch** by this workstream (the
  coordinator commits). No migration created. No production upload
  limits or security controls changed. No test weakened, deleted,
  or relabelled to go green.

## 7. Open items / failures

1. **`ruff format --check`: 4 files would be reformatted** (exit
   non-zero on the check; `ruff check` itself is clean). The files
   are `app/services/extraction.py` (the `breaks = {...}` set
   comprehension, ~line 217), `app/services/segmentation.py`,
   `tests/unit/test_extraction_layout_m3c.py`, and
   `tests/unit/test_segmentation_m3c.py` — all C's files, all
   pre-existing format drift that this workstream's one-line
   changes did not cause (verified via `ruff format --diff`: no
   hunk touches this workstream's lines except the `ingestion.py`
   fallback, which was fixed). NOT reformatted here: reformatting
   C's files is outside this workstream's owned files. Coordinator
   decision: reformat them (one `ruff format` on the four files)
   or accept the drift.
2. **R2 harness default still `m2c-rules-2`**: any future full-suite
   run must set `PACTSCOPE_M3B_R2_CLASSIFIER_VERSION=m2c-rules-3`
   (as run 2 here) or the 5 R2 e2e DEV tests fail closed in
   `_require_classifier_active` (§5.1). Whether the harness
   default itself should move to v3 is a coordinator / harness-owner
   decision — this workstream did not edit the frozen harness.
   The coordinator's TEST-gate run must use the same selection.
3. **TEST not evaluated** — the m3c TEST gate (`test_m3c_gold_test`,
   `test_m3c_e2e_test`, `test_m3c_segmentation_test`) and all other
   TEST-gate tests were left skipped, as briefed. The DEV
   targeted-family F1 0.867 watch item (§3) stands for the
   coordinator's attention before the gate.
4. **Nothing else outstanding.** No failure in this workstream's
   owned files remains unfixed; no test was weakened, deleted, or
   relabelled to go green; no migration was created; no production
   upload limit or security control was changed.
