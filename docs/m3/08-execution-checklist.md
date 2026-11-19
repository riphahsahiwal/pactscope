# M3-A · Execution Checklist

**Founder authorization:** 2026-11-19 19:48 PKT. **STOP after M3-A**
— no M3-B, hosted Gate 2, or deployment without explicit approval.

## Workstreams (all complete)

| # | Workstream | Owner files | Status |
|---|---|---|---|
| A | Fourth independent corpus + frozen evaluation | `scripts/generate-m2d-eval-dataset.py`, `backend/tests/fixtures/m2d-eval/`, `backend/tests/evaluation/test_m2d_independent_eval.py`, `docs/m3/01` | Complete |
| B | Database-level parent integrity (migration 008) | `backend/migrations/versions/008_m3a_parent_integrity.py`, `backend/tests/integration/test_migration_008.py`, `docs/m3/02` | Complete |
| C | Evidence verifier + lifecycle | `backend/app/services/evidence.py`, verifier tests, `docs/m3/03`, `docs/m3/04` | Complete |
| D | Deterministic retrieval baseline | `backend/app/services/retrieval.py`, `backend/app/api/v1/retrieval.py`, retrieval tests + `m3-retrieval` queries, `docs/m3/05` | Complete |
| E | Viewer Segment clauses action | `web/src/components/segment-action.tsx`, viewer page, segment-action tests, `docs/m3/06` | Complete |
| F | M3-B risk-detection design (planning only) | `docs/m3/07` | Complete |
| — | Coordinator integration | Shared-doc updates, `docs/m3/README.md`, this checklist, audit-event enrichment (C's proposal, accepted), F/C reconciliation (`07` §4.6.1), final serial gate, M3-A report | Complete |

## Sequencing notes (deviations from the brief's suggestion, recorded)

- The brief suggested §2 strictly before §3/§4. Workstreams B and C
  ran in parallel instead, with exclusive file ownership (B alone
  owned `clause_service.py`; C was forbidden from editing it and
  routed its audit-event proposal through the coordinator). The
  final serial gate re-ran everything on the merged tree, so any
  trigger/verifier interaction would have surfaced there. No such
  interaction occurred.
- The audit-event enrichment (C's proposal: `previous_clause_count`,
  `previous_classifier_version`, `resegmentation` on
  `clauses.segmented`) was ACCEPTED by the coordinator at
  integration: it is the §4(d) requirement (record the version
  change, not just the new state), it is additive, and C's lifecycle
  test was extended to assert the new keys. No other coordinator
  code change was made.

## Gates (all run serially by the coordinator on the final commit)

Backend (from `backend/`, `TMPDIR` under the repo):

```bash
PACTSCOPE_RUN_HELDOUT_EVAL=1 PACTSCOPE_RUN_M2B_EVAL=1 \
PACTSCOPE_RUN_M2C_EVAL=1 PACTSCOPE_RUN_M2D_EVAL=1 \
.venv/bin/python -m pytest -q --junitxml=<path> -p no:cacheprovider
.venv/bin/ruff check app/ tests/ migrations/
.venv/bin/ruff format --check app/ tests/ migrations/
.venv/bin/mypy app/
.venv/bin/pip-audit -r requirements.lock
```

Frontend (from `web/`, `TMPDIR` under the repo):

```bash
npm run typecheck && npm run lint && npm test && npm run build
npx playwright test   # live API :8001 + dev server :3001 + seeded dev DB; warm servers first
```

Reference bars (recorded BEFORE the final run; never moved to pass):

- Segmentation/clause evaluation: exact F1 ≥ 0.70, matched-only
  accuracy ≥ 0.75, macro-F1 ≥ 0.60, abstention ≤ 0.25 (held-out TEST
  splits). Completeness is reported, not barred (M2-B precedent).
- Retrieval benchmark numbers are measurements, not gates.
- A miss on the fourth corpus is a finding, not a failure to hide;
  no rule, label, threshold, or dataset change was made in response
  to any evaluation number in M3-A.

## Verification rules applied

- Every test count from a fresh SERIAL run on the final commit
  (executed / failed / skipped separately — JUnit XML is the source
  of truth; pytest's piped summary line is unreliable).
- No concurrent backend suites against the shared test DB.
- Migration 008 verified on scratch DBs first (invalid-fixture
  battery, policy comparison, upgrade/downgrade/upgrade) before
  dev/test application.
- CI green on the pushed commit (backend + frontend jobs).
- No test skipped, weakened, or deleted to go green. No new
  dependency was added in M3-A (`pip-audit` clean on the unchanged
  lockfile).
