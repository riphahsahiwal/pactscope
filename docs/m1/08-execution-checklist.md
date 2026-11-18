# M1 Execution Checklist

**Status:** Planning only (Phase L4). This checklist is the execution
order for M1 **if the founder approves M1**. It is not authorization
to start. No step below has been performed.

## How to use this checklist

- Work top to bottom. A step's exit criterion must be met before the
  next step starts; a failed check stops the line (RULES.md §10: do
  not merge with failing required checks).
- Every step names the document that specifies it. If the code and
  the document disagree, stop and fix the document first — the
  document is the contract.
- "Verify" always means: run the command, record the output, and
  keep the evidence for the M1 report. A step without evidence is
  not done.
- The founder's stop points are marked **FOUNDER GATE**. Work does
  not pass a gate without his explicit approval in this chat.

## Phase A — Setup and dependencies

| # | Step | Exit criterion |
|---|---|---|
| A1 | Read documents 01–07 and the current `ARCHITECTURE.md`, `DATABASE.md`, `API.md`, `SECURITY.md`, `TESTING.md`, `DESIGN.md`. Note anything that contradicts this package. | Contradictions listed in the M1 report (or "none"); package corrected before coding. |
| A2 | **FOUNDER GATE — D-04/D-09.** Confirm the library stack from document 03 (PDF parser, DOCX parser, signature detection, viewer). If the founder picks a different option, update document 03 first. | Founder approval of the stack **and the D-05 malware-scanning decision** recorded in this chat. **PASSED 2026-11-18** — A2 validation accepted; D-01–D-09 and D-11–D-13 approved; ZIP ratio corrected to 100× and subprocess extraction approved (see A3 note). |
| A3 | Add the approved libraries to `backend/pyproject.toml` (direct deps) and `backend/requirements.lock` (pinned), and the viewer library to `web/package.json` + `package-lock.json`. Follow RULES.md §3: license reviewed, maintenance confirmed, vulnerabilities checked, CPU/RAM assessed, versions pinned. **A3 scope (founder, 2026-11-18):** run `npm audit` against the actual proposed tree + lockfile in an environment with working registry-audit access FIRST; pin only after the audit passes. Incorporate the approved 100× ZIP ratio and the subprocess extraction design (document 01 §5). Do not begin the upload/storage/extraction/viewer implementation in A3. | `npm audit` output recorded and reviewed (no unresolved high/critical findings); `pip install -r requirements.lock` and `npm ci` succeed from clean checkouts; no unpinned version. |
| A4 | Record the dependency decision (why each library, license, version) in `docs/MEMORY.md` and document 03's decision table. | Decision table complete with versions and licenses. |

## Phase B — Backend: storage and validators

| # | Step | Exit criterion |
|---|---|---|
| B1 | Implement `services/storage.py`: `StorageBackend` protocol + `LocalFilesystemStorage` (atomic write via temp + rename, opaque keys, 0600/0700 permissions). Add `storage/` to `.gitignore`. Build `scripts/storage-sweep.py` (dry-run report, document 02 §7) and extend the retention script to cover uploaded test files (document 04 §5). | Unit tests: put/get/delete/exists, atomic rename, path-traversal key rejected, permissions asserted. Sweep dry-run reports zero orphans on a clean tree. |
| B2 | Implement `services/validators.py`: extension/MIME allowlists, magic-byte signature checks (PDF `%PDF-`, DOCX ZIP + `word/document.xml` member), filename sanitizer, size/page guards, ZIP decompression bounds. | Unit tests for every case in document 02 §2–§3 and §6, including hostile filenames and the ZIP-bomb fixture. |
| B3 | Add the new settings from document 01 §7 to `core/config.py` (storage root/backend, concurrency, timeout, stale-job, rate limit). Keep `max_upload_bytes` and `max_document_pages` at their existing values. | Settings load in local/test; a wrong value fails startup validation (pydantic), not silently. |

## Phase C — Backend: upload endpoint and ingestion service

| # | Step | Exit criterion |
|---|---|---|
| C1 | Implement `POST /contracts` (create metadata) in `api/v1/contracts.py` + service + schema. M1 uploads need a contract to target. | API tests: create returns 201; cross-tenant create is scoped to the caller's organizations; validation errors use the envelope. |
| C2 | Implement `services/ingestion.py`: upload orchestration in the document 02 §2 order, SHA-256, duplicate rule, version-number assignment under `FOR UPDATE` lock, compensating delete on failure, audit events. | Integration tests AC-03–AC-06, AC-27, AC-28. |
| C3 | Implement `POST /contracts/{id}/documents` (202) and `GET /contracts/{id}/documents` in `api/v1/documents.py`. Wire `BackgroundTasks` orchestration that spawns the extraction worker process (document 01 §5) with the 2-worker semaphore. | API tests AC-01–AC-02 (upload path), AC-12–AC-17, AC-20, AC-23; concurrency test AC-40. |
| C4 | Implement the startup stale-job reset (document 02 §8). | Unit test AC-26. |

## Phase D — Backend: extraction, pages, download

| # | Step | Exit criterion |
|---|---|---|
| D1 | Implement `services/extraction.py`: pure `parse_document()` per document 03 (page-aware text, normalization, quality flags, warnings, pipeline version). No I/O, no DB, no network in this module. | Unit tests AC-07–AC-11 on the gold fixtures; reproducibility test AC-09. |
| D2 | Implement the extraction worker + parent supervision: worker entry point (`app/workers/extract.py`, pure parse, JSON result file); parent spawn (own process group, minimal env with no credentials, RLIMIT_AS), 60 s deadline with SIGTERM then SIGKILL after the 5 s grace, reap + temp cleanup, failure codes (`EXTRACTION_TIMEOUT` / `WORKER_CRASHED` / `PARSER_ERROR`); page rows + status in one transaction, audit events. | Integration tests AC-18, AC-19, AC-39, AC-44, AC-45; retry test AC-25. |
| D3 | Implement `GET /documents/{id}`, `GET /documents/{id}/pages` (paginated), `GET /documents/{id}/download` (authorized stream + audit event), and `POST /documents/{id}/retry-extraction`. | API tests AC-21, AC-22, AC-30, AC-32; download serves the exact uploaded bytes (hash check). |
| D4 | Wire the contract status summary (`draft → uploaded → processing → ready | failed`) from the latest version. | Integration test: status follows the version through each transition. |

## Phase E — Migration 005

| # | Step | Exit criterion |
|---|---|---|
| E1 | Write migration 005 per document 04 §2 (JSONB column, two CHECK constraints, seed-value remap `complete → ready`, `pending → queued`). | Migration applies to a seeded scratch DB; remapped values asserted; RLS ten-policy comparison shows zero drift. |
| E2 | Update `models/tables.py` to match (column + constraints in the model). | `mypy` clean; model and migration agree (alembic `check` / autogenerate diff empty). |
| E3 | Run the full upgrade/downgrade/upgrade cycle on a clean scratch DB (CI migration job covers this). | AC-42 green. |

## Phase F — Frontend: API client, library, upload UI

| # | Step | Exit criterion |
|---|---|---|
| F1 | Extend `web/src/lib/api.ts` with typed functions for the new endpoints (upload with progress callback, version list/detail, pages, download, retry). Reuse `ApiError` and the error envelope. | Typecheck clean; unit tests for error mapping. |
| F2 | Build the contract library (`/contracts`) and contract detail (`/contracts/[id]`) per document 05 §5–§6, including filters, pagination, empty state, and the version table. | Component tests; Playwright library journey. |
| F3 | Build the upload dropzone + progress components per document 05 §3–§4 (pre-checks, confirm button, cancel, polling, retry). | Component tests for every state; E2E upload journey AC-01/AC-02. |

## Phase G — Frontend: document viewer

| # | Step | Exit criterion |
|---|---|---|
| G1 | Build the viewer page per document 05 §7 (document pane, pages panel, quality banner, text view fallback). DOCX shows the labelled text view. | Component tests; E2E viewer journey; AC-36 (screen-reader text). |
| G2 | Responsive + accessibility pass per document 05 §9 (viewports, 200% zoom, keyboard walkthrough, live regions, reduced motion). | AC-34, AC-35; issues recorded and fixed, not waived. |

## Phase H — Fixtures and benchmarks

| # | Step | Exit criterion |
|---|---|---|
| H1 | Write `scripts/generate-m1-fixtures.py` and generate the fixture inventory (document 07 §3.2) from the corpus text; commit fixtures + manifest. | Every fixture's manifest entry verified (SHA-256, page count, expected text). |
| H2 | Write `scripts/bench-extraction.py`; run it on the documented machine; record wall time + peak RSS per size class. | AC-37/AC-38 numbers in the M1 report, including any missed target stated plainly. |

## Phase I — Full verification gate

| # | Step | Exit criterion |
|---|---|---|
| I1 | Run the complete gate from scratch: backend suite, ruff + format + mypy, frontend typecheck + lint + component tests, production build, Playwright suite, CI migration check. | Every check green; exact counts in the M1 report. |
| I2 | Run the acceptance criteria AC-01–AC-45 and record each as pass/fail with its evidence (test name + output). Any failure is fixed or explicitly listed as an unresolved limitation — never silently dropped. | Acceptance table complete in the M1 report. |
| I3 | Live smoke: start the API + web app, sign in with a seeded user, upload the gold PDF and DOCX, watch them reach `ready`, open the viewer, download the original, verify the hash. | Smoke steps recorded with observed results. |
| I4 | **FOUNDER GATE — M1 completion.** Submit the M1 completion report (results, commit, CI run, unresolved items). Stop; do not begin M2. | Founder acceptance in this chat. |

## Phase J — Documentation updates (part of the M1 exit, not an afterthought)

| # | Step | Exit criterion |
|---|---|---|
| J1 | Update `ARCHITECTURE.md` §3/§6 (parsing libraries selected, pipeline steps 2–5 implemented, background-task limitation noted), `API.md` §5 (endpoints implemented with real shapes), `DATABASE.md` §4/§6 (migration 005, status value sets), `TESTING.md` §4 (M1 test files real), `PLAN.md` §2/§5 (Phase 1 Ingestion done, with evidence), `MEMORY.md` (dated entry), `DESIGN.md` if any token/component changed. | Each doc's claim matches the shipped code; no "planned" feature described as done. |
| J2 | Update `docs/m1/README.md` status line: M1 implemented, commit hash, report path. | Status line accurate. |

## Do-not list (applies to every phase)

- No OCR, no LLM inference, no embeddings, no clause analysis, no
  risk scoring, no graph, no report generation.
- No migration other than 005; never edit 001–004.
- No new runtime dependency without the RULES.md §3 review (A3).
- No hosted resource, no Supabase project change, no CaseThread or
  PayableFix change.
- No real client contracts in fixtures, logs, screenshots, or bug
  reports. Synthetic data only.
- No test skipped, weakened, or deleted to make the suite green.
  A failing test is a finding, not an inconvenience.
