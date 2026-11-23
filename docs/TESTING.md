# Testing and Quality Strategy

**Status:** implemented testing strategy. The scaffold exists
(backend pytest, Vitest, Playwright, GitHub Actions CI); frozen
evaluation corpora and numeric acceptance thresholds are set per
milestone in §7 and in `docs/m3/` — see the per-milestone records,
not this header, for the current bars.

## 1. Testing goals

- Prevent confidentiality and tenant-isolation failures.
- Ensure source evidence survives parsing, segmentation, and analysis.
- Measure NLP and retrieval quality rather than relying on anecdotal examples.
- Verify the reviewer workflow from upload to report.
- Validate CPU/RAM performance on declared target hardware.
- Keep fixtures synthetic or properly licensed.

## 2. Test pyramid

1. **Unit tests:** parsing helpers, segmentation, normalization, retrieval ranking, relationship logic, evidence mapping, validators.
2. **Integration tests:** PostgreSQL repositories, RLS, storage policies, token verification, workers/jobs.
3. **API contract tests:** routes, schemas, status codes, authorization, pagination, and error envelopes.
4. **Frontend component tests:** upload, document viewer, clause panel, badges, finding cards, reviewer controls.
5. **End-to-end tests:** sign in → upload → inspect extraction → analyze → inspect evidence → record decision → export report.
6. **Research evaluation:** held-out contract metrics, ablations, error analysis, CPU/resource benchmarks.
7. **Security tests:** cross-tenant access, file validation, prompt-injection resilience, secret/log leakage, storage access.

## 3. Proposed tools

| Area | Candidate tool |
|---|---|
| Backend unit/integration | pytest |
| API client tests | httpx |
| Frontend unit/component | Vitest + React Testing Library |
| Browser E2E | Playwright |
| Lint/type | Ruff and mypy or selected equivalents; ESLint and TypeScript |
| DB tests | Dedicated local/test Supabase/PostgreSQL environment |
| ML evaluation | scikit-learn metrics and reproducible scripts |
| Coverage | coverage.py / pytest-cov; frontend provider TBD |

Pin tools and versions once the scaffold is created. Do not claim tests run until command output is available.

## 4. Test layout (M1, as implemented)

Backend (`backend/tests/`):

- `unit/test_upload_validators.py` — validation chain order, ZIP bounds, hostile filenames (13 tests).
- `unit/test_extraction_units.py` — `parse_document`/`probe_document` on in-memory PDF/DOCX (17 tests).
- `unit/test_ingestion_state.py` — status machine + stale-job reset (9 tests).
- `integration/test_storage_local.py` — local filesystem storage, perms, traversal (5 tests).
- `integration/test_retention_storage.py` — retention deletes stored objects after commit (2 tests).
- `integration/test_ingestion.py` — upload orchestration, concurrent duplicates, 409 rule, rollback (6 tests).
- `integration/test_extraction_pipeline.py` — end-to-end extraction, timeout/crash/cleanup, concurrency bound (11 tests).
- `integration/test_migration_005.py` / `test_migration_006.py` — scratch-DB migration verification (2 + 3 tests).
- `integration/test_fixture_accuracy.py` — gold-fixture exact-match, unicode, mixed quality (7 tests).
- `api/test_document_endpoints.py` — every M1 endpoint, rejections, tenant negatives, rate limits, log-leak (37 tests).
- `api/test_contract_endpoints.py` — contracts + audit-events endpoint (incl. M1 additions).
- `integration/test_migration_compatibility.py` — L1 guarded chain (8 tests, head now 007).
- `integration/test_migration_007.py` — M2-A scratch-DB migration verification: policy set 14 → 17, zero drift, round-trip, member/non-member writes (5 tests).
- `integration/test_clauses.py` — M2-A clause persistence: span reconstruction, invalid offsets rejected, re-segmentation idempotency, tenant isolation as `pactscope_app` (6 tests).
- `unit/test_segmentation.py` — M2-A pure segmentation/classification rules (19 tests).
- `api/test_clause_endpoints.py` — M2-A clause API: auth, cross-tenant 404s, 409 on non-ready versions, list/filter/pagination (5 tests).
- `api/test_upload_disconnect.py` — M2-A server-observed mid-upload disconnect: no version row, no stored file, no audit events (2 tests).
- `unit/test_m2a_long_fixtures.py` — M2-A 25/50/100-page fixtures: manifest/hash/limits, extraction vs manifest, clause-rich structure (9 tests).
- `evaluation/test_segmentation_eval.py` — M2-A deterministic baseline evaluation on dataset `m2a-eval-1` (6 tests: DEV gate, held-out gate gated on `PACTSCOPE_RUN_HELDOUT_EVAL=1`, harness checks).
- `evaluation/test_m2b_independent_eval.py` — M2-B independent evaluation on corpus `m2b-eval-1` (gated on `PACTSCOPE_RUN_M2B_EVAL=1`; dataset-integrity checks run ungated, the frozen-rules evaluation runs only with the variable set).
- `evaluation/test_m2b_comparison.py` + `evaluation/comparison_helpers.py` — M2-B rules-vs-TF-IDF comparison gate (gated on `PACTSCOPE_RUN_M2B_EVAL=1`; retrains TF-IDF in-test from DEV only, never loads the inspection artifact; helper unit tests run ungated).
- `evaluation/test_tfidf_training.py` + `unit/test_tfidf_classifier.py` — M2-B TF-IDF trainer/classifier: deterministic retrain, config match, no-leakage (TEST/m2b never fitted), pure-function behaviour.
- `integration/test_parent_clause_invariant.py` — M2-B parent-clause invariant: cross-version / cross-tenant / dangling parents rejected (422, rolled back), page text byte-identical through segmentation, persisted spans reconstruct exactly. M2-C extended it to 17 tests: nested 4-level chains, cycles (self / 2- / 3-), cross-contract parents, re-segmentation shape change, direct-SQL residual pins.
- `evaluation/test_m2c_independent_eval.py` — M2-C third corpus `m2c-eval-1` (gated on `PACTSCOPE_RUN_M2C_EVAL=1`): dataset-integrity checks run ungated; the frozen `m2a-rules-2` baseline test asserts the carryover bars on TEST only (DEV reported, not asserted — thresholds apply to the held-out TEST split per `docs/m2/03` §6); the final gate test (a) reproduces A's baseline numbers exactly through the versioned adapter and (b) runs `m2c-rules-1` asserting the TEST bars plus the completeness floors (TEST ≥ 0.517, DEV ≥ 0.367) — it pins the exact measured F1/completeness values, so any future rule change must update them deliberately.
- `evaluation/test_m2d_independent_eval.py` — M3-A fourth corpus `m2d-eval-1` (gated on `PACTSCOPE_RUN_M2D_EVAL=1`): dataset-integrity checks run ungated; the frozen `m2c-rules-1` baseline test asserts the carryover bars on TEST (exact F1 0.966, accuracy 0.839, macro-F1 0.739, abstention 8.6%, completeness 0.810). No rule changes in M3-A — the corpus is evaluation-only.
- `integration/test_migration_008.py` — M3-A migration 008: same-version composite FK, self-parent CHECK, deferred acyclic trigger; invalid-fixture battery (cross-version, cross-contract, cross-tenant, nonexistent, self-parent, 2-cycle, 3-cycle) rejected at the DB level as `pactscope_app`; policy set 17 → 17 byte-identical; upgrade/downgrade/upgrade round-trip (6 tests, scratch-verified first).

### Evidence verifier coverage (M3-A)

`backend/tests/unit/test_evidence_verifier.py` (32 tests, pure functions, no DB/network): every rejection class with a concrete fixture (`INVALID_OFFSET` ×5, `MISSING_PAGE` ×2, `TEXT_MISMATCH` ×2, `STALE`/`CROSS_TENANT`/`WRONG_VERSION`/`WRONG_DOCUMENT` binding checks), `OK` including page-break-spanning and DOCX single-page spans, label independence (wrong label + intact span verifies as text without endorsing the label; correct label + corrupted span fails), `build_reference` round-trip, and an AST import check proving the core uses no network or file I/O. `backend/tests/integration/test_evidence_verifier.py` (12 tests, as `pactscope_app`): OK after segmentation, cross-tenant rejection at the DB level, wrong-version/wrong-document rejection, stale-after-resegmentation (same-shape and new-shape full cycles), verifier-modifies-nothing (byte-compare), and audit events on re-segmentation carrying the classifier version. Run: `cd backend && TMPDIR=~/workspace/pactscope/.tmp .venv/bin/python -m pytest tests/unit/test_evidence_verifier.py tests/integration/test_evidence_verifier.py -q` — 44 passed.

### Deterministic retrieval coverage (M3-A)

`backend/tests/unit/test_retrieval.py` (16 tests): ranking tiers and ordinal tie-breaking, determinism (same inputs twice → byte-identical JSON), zero-result and ambiguous-result handling, snippet exactness. `backend/tests/api/test_retrieval_endpoints.py` (9 tests): tenant authorization, version scoping, cross-tenant 404, cross-document boundary, 401/422 cases. `backend/tests/evaluation/test_retrieval_benchmark.py` (1 test): labelled query set `m3-retrieval-1` (41 queries) against the frozen `m2c-eval-1` TEST split — Recall@5 1.0000, Recall@10 1.0000, MRR 0.9878, nDCG@10 0.9897 (binary relevance; measurements, not gates). Run: `cd backend && TMPDIR=~/workspace/pactscope/.tmp .venv/bin/python -m pytest tests/unit/test_retrieval.py tests/api/test_retrieval_endpoints.py tests/evaluation/test_retrieval_benchmark.py -q` — 26 passed.

### M3-B / M3-C / R1 / R2 / R3 evaluation and regression coverage

- `backend/tests/evaluation/test_m3b_evaluation.py` + `test_m3b_dataset.py` — M3-B frozen corpus `m3b-eval-1` (Singapore voice) and its TEST gate (12 bars); verdict NOT COMPLETE (recall 0.590, `payment_terms` FDP 0.333). `m3b_metrics.py` is the shared harness helper.
- `backend/tests/evaluation/test_m3b_r1_evaluation.py` + `test_m3b_r1_dataset.py` — M3-B-R1 corpus `m3b-r1-eval-1` (NZ voice); verdict NOT COMPLETE (per-category FDP fails on `termination_rights` / `payment_terms`).
- `backend/tests/evaluation/test_m3b_r2_eval.py` + `test_m3b_r2_dataset.py` — M3-B-R2 corpus `m3b-r2-eval-1` (Australian voice); verdict PASS, all bars met. `m3b_r1_metrics.py` / `m3b_r2_metrics.py` are the per-round harness helpers.
- `backend/tests/evaluation/test_m3c_eval.py` — M3-C corpus `m3c-eval-1` (Ireland voice, 14 test functions); verdict NOT COMPLETE — per-category FDP fails on `confidentiality_survival` 0.400 vs ≤0.30 (12/12 FPs upstream).
- `backend/tests/evaluation/test_m3c_r1_eval.py` — M3-C-R1 corpus `m3c-r1-eval-1` (14 test functions, 3 TEST-gated); frozen TEST gate passed all 10 bars, but the round FAILED on regression (CS recall 0.333 TEST / 0.444 DEV; Playwright 30/36). Full record `docs/m3/33`.
- `backend/tests/evaluation/test_m3c_r2_eval.py` — M3-C-R2 corpus `m3c-r2-eval-1`; frozen TEST gate 11/12 — CS recall 0.778 (14/18) vs 0.80 bar. Full record `docs/m3/34`.
- `backend/tests/evaluation/test_m3c_r3_eval.py` — M3-C-R3 corpus `m3c-r3-eval-1` (14 test functions; Nigeria voice); frozen TEST gate 12/12 PASS on candidate `ae1131e` (CS recall 1.000, indemnity 1.000, e2e 199/0/2). The corpus is SPENT — the gate must never be re-run for tuning. Full record `docs/m3/39`.
- `web/e2e/risk-candidates.spec.ts` — analysis-run candidate/abstention counts in the viewer (gold NDA: 10 candidates / 13 abstentions under `m2c-rules-7` + `m3b-rules-4`); 7 journeys. `web/e2e/segmentation-quality.spec.ts` — segmentation-quality diagnostic bands and viewer warning (M3-C). Full browser suite on the merged tree: 36/36 (2026-11-23).
- `backend/tests/integration/test_migration_009.py`, `test_migration_009_rls.py`, `test_migration_010.py` — scratch-DB verification for migrations 009 (M3-B risk tables, 17 → 34 RLS policies) and 010 (M3-C-R1 `secondary_candidate` column, 34 → 34 policies).

All M3-C-R1/R2/R3 corpora are SPENT. A future fix round needs a fresh corpus; no spent TEST set may be used for tuning.
- `unit/test_segmentation_m2c.py` — M2-C unit tests for the new heading/section/parent rules (19 tests; frozen `m2a-rules-2` behaviour pinned alongside).
- `web/e2e/clause-panel.spec.ts` — M2-C Playwright: panel order/labels/confidence, click-to-source-page navigation, keyboard navigation, DOCX without invented pages, cross-tenant 404, no overflow at 360/768/1024/1280 (5 tests, run against live API + dev server + seeded dev DB).
- `web/e2e/segment-action.spec.ts` — M3-A workstream E Playwright: happy path (gold NDA → 15 clauses, `m2c-rules-1`, panel lists 15 in order); confirm-replace (Cancel sends no segment POST, Replace sends one, all clause IDs change, count stays 15); error + retry (intercepted exact-409 envelope → plain-language message with no CONFLICT/409 text, retry succeeds); double-click → one segment request; cross-tenant → no action and no panel; no overflow at 360/768/1024/1280, including with the confirm dialog open at 360 px (6 tests; `beforeAll` warm-up + 120 s per-test timeout — cold Turbopack compiles otherwise exceed the 30 s default on the first tests).
- `web/src/components/__tests__/segment-action.test.tsx` — M3-A workstream E Vitest: 11 tests (direct first segmentation, processing/disabled + double-click single-POST, confirm text + Cancel/focus/Replace behaviour, Escape, 409 plain message + retry, network failure, 404 count fetch renders nothing, no edit/approve/reject/risk controls, `segmentErrorMessage` units).

Frontend (`web/src/`): component tests live beside their components
(`upload-dropzone.test.tsx`, `upload-progress.test.tsx`,
`app/contracts/page.test.tsx`, plus the M0 dashboard/sign-in/button
tests). E2E (`web/e2e/`): `smoke.spec.ts` (M0) +
`upload-viewer.spec.ts` (M1: PDF/DOCX happy paths, oversized,
wrong-type, encrypted, scanned banner, abort, keyboard, viewports).

## 5. Test data and fixtures

- Generate synthetic NDA, service agreement, supplier agreement, and addendum documents.
- Include numbered clauses, unnumbered headings, nested numbering, tables, cross-references, defined terms, and malformed structures.
- Include valid text PDFs, DOCX, scanned PDFs, encrypted PDFs, oversized files, corrupt files, and files with extension/signature mismatch.
- Maintain expected page text and manually checked clause/evidence spans for a small gold fixture set.
- Keep fixtures free of real client names, signatures, addresses, and confidential terms.
- Store dataset source, license, access date, terms, and transformation provenance separately. Do not put restricted dataset contents in a public repository.

## 6. Core acceptance test matrix

| Area | Scenario | Expected result |
|---|---|---|
| Upload | Valid PDF | Accepted, hash stored, private object created |
| Upload | Valid DOCX | Accepted and parseable |
| Upload | Unsupported extension/signature mismatch | Rejected safely |
| Upload | Oversized file | Rejected before expensive parsing |
| Extraction | Multi-page PDF | Page references preserved |
| Extraction | Scanned PDF | Marked partial/needs OCR; not falsely complete |
| Extraction | Malformed/encrypted file | Explicit failure and safe message |
| Clauses | Nested numbering | Hierarchy retained where detected |
| Evidence | Citation to a finding | Exact source version/page/span resolves |
| Evidence | Fabricated/altered excerpt | Rejected by verification gate |
| Analysis | New model or rule version | New immutable run |
| Graph | Cross-clause relation | Typed edge with evidence and provenance |
| Review | Accept/reject/uncertain | Actor, time, and decision history recorded |
| Tenant | User A requests User B's contract | Denied without leaking content or existence |
| Storage | Unauthorized object access | Denied |
| Report | Authorized reviewer downloads report | Correct version, disclaimer, source references |
| Logging | Error contains sensitive input | Contract text/token absent from logs |
| Prompt injection | Contract contains hostile instructions | Treated as data; no tool/action execution |

## 7. ML and research evaluation

### Dataset governance

Before use, record dataset title/version, source URL, license, access date, terms, permitted use, annotation schema, transformations, and redistribution restrictions. CUAD, ContractNLI, ACORD, and other sources are candidates only until verified individually. Public download availability does not itself grant training or redistribution rights.

### Split strategy

- Split by contract/document, not random clause rows.
- Keep near-duplicate templates and related versions in the same split where possible.
- Freeze the test set before model or prompt tuning.
- Record preprocessing, taxonomy, and annotation versions.
- Use qualified domain reviewers for gold labels where possible.
- Report limitations if the test set is small or jurisdictionally narrow.

### M3-C evaluation corpus (`m3c-eval-1`)

The M3-C corpus (`backend/tests/fixtures/m3c-eval/`, generator
`scripts/generate-m3c-eval-dataset.py`, harness
`backend/tests/evaluation/test_m3c_eval.py`, full record
`docs/m3/27`) is the eighth independent voice (Ireland: Irish Ltd
companies, EUR with USD as second currency, 2031 dates, Irish
governing law): 12 contracts, 531 clauses, 387 risk annotations, 236
hard negatives, DEV/TEST split by contract (6 + 6). PDFs are typeset
with real layout signals (three paragraph-gap / heading-styling
families); every PDF contract has a clause spanning a page break.
Thresholds are unchanged from M3-B (overall precision ≥ 0.80, recall
≥ 0.60, overall FDP ≤ 0.20, per-category FDP ≤ 0.30, rejection ≤
0.05, three zero-invariants) plus the prospective M3-C structural
gate (no adequately supported TEST contract with zero end-to-end
recall; targeted unnumbered-PDF family exact-boundary F1 ≥ 0.90).
TEST is gated behind `PACTSCOPE_RUN_M3C_EVAL=1` and was evaluated
once + verification re-run with zero code changes (identical numbers):
gold P=R=F1 1.000; end-to-end P 0.902 / R 0.808 / FDP 0.098;
segmentation exact F1 0.979; targeted family F1 0.936; structural
gate passes — but per-category FDP FAILS (`confidentiality_survival`
0.400 vs ≤0.30, 12/12 FPs upstream). Verdict NOT COMPLETE. The TEST
split is spent: no tuning on it, no re-evaluation for a fix round.

### Metrics

| Component | Metrics |
|---|---|
| Clause extraction | Exact match; span precision/recall/F1; page-boundary accuracy |
| Clause classification | Per-class precision/recall/F1; macro-F1; confusion matrix |
| Retrieval | Recall@5/10, MRR, nDCG@10 |
| Graph | Edge precision/recall/F1 by relationship type; reviewer usefulness |
| Risk findings | Precision, recall, false-negative rate, per-category error analysis |
| Evidence | Verbatim existence rate, human support rate, unsupported-claim rate |
| Review UX | Task completion, median review time, reviewer agreement |
| Performance | p50/p95 latency, peak RAM, CPU utilization, timeout/failure rate |

### Required comparisons / ablations

1. Rule/keyword baseline (E1).
2. TF-IDF + Logistic Regression or Linear SVM where suitable (E2).
3. Semantic embedding retrieval (E3).
4. Hybrid retrieval + risk reasoning (E4).
5. Hybrid analysis + dependency graph + evidence verification (E5).

Run ablations that remove the graph and evidence verification to measure their independent contribution. Do not assume E5 is better until measured. Report per-class metrics and error examples, not a single headline accuracy.

### Evidence gate

The system must measure both citation existence and whether cited text actually supports the claim. The hard product rule is that unsupported evidence cannot appear as verified support in the final report. A proposed initial target is 100% verbatim citation existence and at least 90% human-judged support on the reviewed sample; revisit this target with the evaluator and do not describe it as achieved in advance.

## 8. Performance and resource tests

Run tests on documented target hardware. Record OS, CPU, RAM, model size/quantization, document page count, and concurrency. Measure:

- small, medium, and large document sizes;
- cold vs warm model runs;
- extraction time separately from analysis time;
- peak memory and CPU utilization;
- behavior when model runtime or vector search is unavailable;
- fallback to deterministic/rule-based results;
- queue delay, processing time, and retry behavior.

Set service-level targets only after measurements.

## 9. Browser/device matrix

Web-first validation:

- Windows desktop: current Chrome and Edge.
- macOS: current Safari and Chrome where available.
- Linux: current Chrome/Firefox where available.
- Responsive viewport checks for tablet and mobile layouts.

Exact supported browser versions are TBD. Native iOS/Android apps are out of MVP.

## 10. CI pipeline

Proposed pull-request checks:

1. Install dependencies from lockfiles.
2. Backend format/lint/type checks.
3. Backend unit tests.
4. Frontend lint/type checks.
5. Frontend component tests.
6. Frontend/backend build checks.
7. Migration validation against an ephemeral test database.
8. API/integration tests with synthetic data.
9. Playwright smoke tests where practical.
10. Dependency/security scan.

CI must never connect to production Supabase or use production secrets. Store test artifacts only if they contain no sensitive content.

## 11. QA checklist

- [ ] Upload validates size, type, signature, and parser behavior.
- [ ] Original document remains unchanged and private.
- [ ] Page references, offsets, and clause boundaries are audited.
- [ ] Partial extraction and unsupported scans are visible.
- [ ] Every report finding has verified evidence.
- [ ] Graph edges have provenance and reviewer feedback state.
- [ ] Human decision is separate from model output.
- [ ] Cross-tenant reads/writes/downloads are denied.
- [ ] RLS and storage policies are tested.
- [ ] Logs contain no secrets or contract body.
- [ ] Report includes disclaimer and review status.
- [ ] Keyboard navigation, focus, and graph alternative are usable.
- [ ] Empty/loading/error/partial states work.
- [ ] Tests pass from a clean environment.
- [ ] Documentation reflects actual implementation.

## 12. Debugging protocol

Capture request ID, analysis-run ID, environment, package versions, a minimal synthetic reproduction, and relevant redacted logs. Never attach real contracts, access tokens, service-role keys, unredacted signed URLs, or raw model prompts containing contract text to bug reports.
