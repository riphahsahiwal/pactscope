# Test Strategy and Acceptance Criteria

**Status:** Planning only (Phase L4). No M1 test is written here;
this document specifies what M1 must test and what "done" means,
in measurable terms. Thresholds marked **Target** are goals to be
validated during M1, not results — no threshold is claimed as
achieved before it is measured.

## Summary

M1 is accepted when a reviewer can upload a real PDF and a real
DOCX, watch extraction finish, open the document page by page, and
see honest warnings where extraction is incomplete — and when every
wrong input (wrong type, oversized, encrypted, corrupt, another
tenant's file) fails safely without leaking anything. The strategy
below is the test pyramid from `TESTING.md` §2, applied to M1
only: unit tests for the pure functions, integration tests for the
database and storage, API contract tests for every endpoint,
component tests for the UI, and Playwright end-to-end tests for the
whole journey. Security tests are not a separate phase; they are
part of every layer.

## 1. Measurable acceptance criteria

Each criterion names how it is measured. "Measured" means a test
exists and its output is recorded; a criterion with no test is not
met.

### 1.1 Ingestion

| # | Criterion | Measurement |
|---|---|---|
| AC-01 | A valid text PDF uploads, extracts, and opens in the viewer. | Playwright E2E on the gold PDF fixture (§4): upload → `ready` → viewer shows all pages. |
| AC-02 | A valid DOCX uploads, extracts, and opens in text view. | Same E2E on the gold DOCX fixture; the version has exactly one page row containing the full text (a DOCX has no pages — document 03 §4.3). |
| AC-03 | SHA-256 stored equals the SHA-256 of the uploaded bytes. | API test: upload a known file, compare the returned hash with a locally computed hash. |
| AC-04 | Re-uploading the identical file to the same contract is idempotent. | API test: second upload returns 200 with the existing version id and `duplicate: true`; version count unchanged. Uploading the same bytes while the first version is still `queued`/`processing` returns 409 `CONFLICT` (document 01 §4.1). |
| AC-05 | Re-uploading the identical file after a failed extraction creates a new version. | API test: fail a version (corrupt-after-probe fixture), re-upload the same bytes, expect a new version number. |
| AC-06 | Every upload writes `document.uploaded` + `document.version_created` audit events with content-free metadata. | Integration test: events exist; metadata contains no document text (assert on the JSON). |

### 1.2 Extraction accuracy and page integrity

| # | Criterion | Measurement |
|---|---|---|
| AC-07 | Page text matches the gold fixture on **≥ 99% of pages** (Target) for text PDFs built from the corpus. | Unit/integration test: per-page exact-match rate over the gold fixtures; failures listed page by page. If the target is missed, the report names the cause (e.g. ligatures) instead of lowering the bar silently. |
| AC-08 | Page numbers are correct and in order on every fixture. | Same test: `page_number` sequence equals the fixture manifest; no missing or duplicated pages. |
| AC-09 | Extraction is reproducible: same bytes + same pipeline version → byte-identical page rows. | Integration test: extract twice into two versions, compare all page rows (text, quality, metadata except timestamps). |
| AC-10 | Character offsets are consistent within each page. | Unit test: for every page, `0 ≤ start_char ≤ end_char ≤ len(text)` for any span computed from the page's text. Offsets are defined within each page's text and are not stored (document 04 §1). |
| AC-11 | Unicode is preserved: a fixture with accented characters, £/€ amounts, § references, and an em dash round-trips exactly. | Gold fixture test with the Unicode page from §4. |

### 1.3 Invalid-file rejection

| # | Criterion | Measurement |
|---|---|---|
| AC-12 | Unsupported extension, wrong MIME, and signature mismatch are all rejected with 415. | API tests, one per case (renamed `.exe` → `.pdf`, PDF bytes with `.docx` extension, text file with `.pdf` extension). |
| AC-13 | A file over 10 MiB is rejected with 413 before parsing. | API test with an 11 MiB file; assert the parser is never invoked (spy on the parse entry point) and the response arrives without a full extraction attempt. |
| AC-14 | A file over 100 pages is rejected with 413 naming the page limit. | API test with a 101-page generated PDF. |
| AC-15 | An encrypted PDF is rejected with 422 `ENCRYPTED_DOCUMENT`. | API test with a password-protected fixture; assert no password is requested and no file is stored. |
| AC-16 | A corrupt/truncated PDF and a corrupt DOCX each produce a safe failure (422 at upload or `failed` version), never a 500 with a stack trace. | API + integration tests; response body asserted to contain no path, no traceback, no document text. |
| AC-17 | An empty (0-byte) file is rejected with 422. | API test. |
| AC-18 | A valid file that extracts 0 characters and contains no images is marked `failed` (`EMPTY_EXTRACTION`), never `ready`. (A file whose pages all contain images is `partial` with `needs_ocr` pages — AC-19.) | Integration test with the empty-extraction fixture. |
| AC-19 | A scanned/image-only PDF is marked `partial` with all pages `needs_ocr`, and the viewer shows the OCR banner. | Integration + Playwright tests. |

### 1.4 Tenant isolation

| # | Criterion | Measurement |
|---|---|---|
| AC-20 | User A cannot upload to user B's contract (404, no existence leak). | API negative test, both directions. |
| AC-21 | User A cannot read user B's version, pages, or download (404, body contains no trace of B's data). | API negative tests; assert the response body does not contain B's contract title or filename. |
| AC-22 | User A cannot retry extraction on user B's version. | API negative test. |
| AC-23 | Without any token, every M1 endpoint returns 401 with the `UNAUTHENTICATED` envelope. | API tests. |
| AC-24 | All M1 database checks run as `pactscope_app` (never superuser). | The L3-5 regression test already asserts the app engine's role; M1 adds the same assertion to the new ingestion integration tests. |

### 1.5 Failure recovery and versioning

| # | Criterion | Measurement |
|---|---|---|
| AC-25 | Retrying extraction on a `failed` version succeeds on the same stored bytes (no re-upload). | Integration test: fail via a stubbed parser error, then retry with the parser fixed; version becomes `ready`. |
| AC-26 | A version stuck in `processing` is reset to `failed` (`STALE_JOB`) on startup. | Unit test for the reset function with a seeded stale row. |
| AC-27 | A failed upload leaves no stored file and no version row. | Integration test: force a failure after the storage write (stubbed), then assert no file and no row; run the storage sweep in dry-run mode and assert zero orphans. |
| AC-28 | Two simultaneous uploads to one contract produce versions 1 and 2 in order. | Integration test with two concurrent upload calls (the `FOR UPDATE` rule, document 04 §3). |
| AC-29 | Upload cancellation (client aborts mid-body) leaves no version row, no stored file, and no upload audit events. | API test `backend/tests/api/test_upload_disconnect.py`: a live uvicorn server receives a truncated multipart body over a real socket — the server observes `http.disconnect` after a fraction of the declared bytes and FastAPI answers 400 — and the test asserts no version row, no stored file, and no `document.uploaded` / `document.version_created` events. The Playwright test covers the client-side abort-before-send case only (M2-A, 2026-11-18). |

### 1.6 Evidence and audit integrity

| # | Criterion | Measurement |
|---|---|---|
| AC-30 | Every page row belongs to the version it was extracted from; no page row references another version. | Integration test: foreign keys + a query asserting page counts per version match the manifest. |
| AC-31 | No log line and no audit metadata contains document text, an excerpt, a token, or a filesystem path. | Log-capture test (caplog) over an upload + extraction + download run, asserting absence of fixture marker strings; audit-metadata JSON asserted content-free. |
| AC-32 | `extraction_metadata` records pipeline version, parser name + version, and duration for every finished version. | Integration test. |

### 1.7 Browser, accessibility, responsive

| # | Criterion | Measurement |
|---|---|---|
| AC-33 | Upload → processing → viewer journey passes in Playwright on Chromium (desktop 1280 px). | E2E (§5). |
| AC-34 | Upload, library, detail, and viewer have no horizontal overflow at 360 px, 768 px, 1024 px, and 1280 px. | Playwright viewport checks. |
| AC-35 | Upload and viewer are fully keyboard-operable; focus is visible; status changes are announced in a live region. | Playwright keyboard walkthrough + component tests with `user-event`; manual check recorded in the M1 report. |
| AC-36 | Viewer text is available as structured text to a screen reader (not canvas-only). | Component test asserting the text view renders page text in the DOM. |

### 1.8 CPU, memory, processing limits

| # | Criterion | Measurement |
|---|---|---|
| AC-37 | Extraction wall-clock per document is measured and reported by size class (≤20 pages, 21–100 pages). **Target:** p95 < 10 s for ≤20 pages, p95 < 60 s for 21–100 pages. Targets are to be validated, not promised; if missed, the M1 report says so and states the measured numbers. | Benchmark script (M1, §6) run on the documented VM; results recorded in the M1 report. |
| AC-38 | Peak RSS during extraction of the largest fixture is measured and reported, per worker process. No threshold is set in advance; the number informs whether the 512 MB RLIMIT_AS ceiling (document 01 §5) needs tuning. | Same benchmark run. |
| AC-39 | The 60-second extraction timeout fires: the parent kills the worker (SIGTERM, then SIGKILL after the 5-second grace) and marks the version `failed` (`EXTRACTION_TIMEOUT`) — never successful. | Integration test with a stubbed slow worker; assert the worker process is gone and the version is `failed`. |
| AC-40 | With 2 extraction workers running, a third upload waits in `queued` (does not start a third worker). | Integration test with stubbed slow workers and the semaphore. |
| AC-44 | A worker that crashes (non-zero exit, signal death) marks its version `failed` (`WORKER_CRASHED`), writes no partial page rows, and leaves no orphan process. | Integration test with a worker stubbed to exit non-zero / die by signal; assert process table clean afterwards. |
| AC-45 | Forced termination cleans up: after a timeout kill and after a worker crash, the worker's temp files are gone and no child process remains. | Integration test asserting temp-dir removal + no surviving child PIDs after each case. |

### 1.9 CI regression

| # | Criterion | Measurement |
|---|---|---|
| AC-41 | Full backend suite, frontend typecheck/lint/component tests, Playwright smoke, and the CI migration check all pass on the final M1 commit. | GitHub Actions run, recorded in the M1 report. |
| AC-42 | Migration 005 upgrades and downgrades cleanly on a scratch database (local-only downgrade), and the L1 ten-policy comparison shows zero drift. | CI migration job + the policy-comparison test extended to 005. |
| AC-43 | No M1/M2-A test contacts an external host; no M1 test writes outside PactScope databases. | By inspection: tests use only localhost sockets (the M2-A disconnect test's live uvicorn server) and the local test database. CI does NOT disable the network — the "no external host" property is not enforced by CI, and the earlier wording claiming CI runs with the network disabled was false (corrected M2-A, 2026-11-18; `.github/workflows/ci.yml` contains no network restriction). Guard tests cover the database rule. |

## 2. Test pyramid for M1

| Layer | What is tested | Where (Recommended) |
|---|---|---|
| Unit | Validators (extension/MIME/signature/filename), hash, duplicate rule, Unicode normalization, quality heuristics, stale-job reset, state-machine transitions | `backend/tests/unit/test_upload_validators.py`, `test_extraction_units.py`, `test_ingestion_state.py` |
| Integration | Repositories + RLS as `pactscope_app`, storage backend (put/get/delete/atomic rename), extraction end-to-end on the test DB, migration 005, retention sweep | `backend/tests/integration/test_ingestion.py`, `test_storage_local.py`, `test_extraction_pipeline.py` |
| API contract | Every endpoint in document 01 §4: status codes, envelopes, error codes, pagination, auth, tenant negatives, rate limits | `backend/tests/api/test_document_endpoints.py` |
| Frontend component | Dropzone states, progress stepper, version table, viewer navigation, banners, error copy | `web/src/components/**/__tests__/` (Vitest + Testing Library) |
| E2E (Playwright) | Sign in → create contract → upload → processing → viewer → download; error paths (oversized, wrong type, encrypted) | `web/e2e/upload.spec.ts`, `web/e2e/viewer.spec.ts` |
| Security | Cross-tenant battery (AC-20–AC-23), filename traversal, signature spoofing, log-leak (AC-31), ZIP-bomb bounds | Across API + integration layers; no separate suite |

Existing suites stay green throughout: backend 95, frontend 5,
Playwright 4 (L3 baseline). M1 adds tests; it does not weaken or
skip existing ones.

## 3. Test data: real PDF/DOCX fixtures (not the text corpus)

The L3 corpus is **text fixtures** (19 `.txt` pages + manifest).
M1 needs **real binary test documents** built from the same source
text, so extraction is tested against real files. Distinction
(Selected): the text corpus is the *content source*; the M1 fixtures
are *rendered documents* whose expected page text is the corpus
text.

### 3.1 How fixtures are built (Recommended)

- A fixture-generation script (`scripts/generate-m1-fixtures.py`,
  M1 work) renders the corpus pages into PDF and DOCX using
  reportlab for PDF (BSD-style ReportLab open-source licence,
  actively maintained) and python-docx (already approved,
  document 03) for DOCX. reportlab is a test-only dependency — it
  is never imported by the application. The script is deterministic:
  same corpus text → same fixture bytes, with PDF creation /
  modification dates pinned to a fixed value in the generator (PDF
  writers embed timestamps by default, which would break byte
  determinism). It writes a manifest (`fixtures/manifest.json`)
  with SHA-256, page counts, and expected page text per file.
- Fixtures are committed to `backend/tests/fixtures/m1/` (synthetic
  content only; no real names or terms). Generated files are never
  hand-edited; a fixture problem is fixed in the script and the
  files regenerated.

### 3.2 Fixture inventory (Recommended)

| Fixture | Purpose | Expected result |
|---|---|---|
| `gold-nda.pdf` (3 pp, from corpus NDA v1) | Happy path, page integrity | All pages exact match |
| `gold-msa.docx` (from corpus MSA v1 — 5 logical text pages, concatenated) | DOCX paragraphs/headings/tables | Single page row; full text exact match |
| `gold-supply.pdf` (4 pp, from corpus supply v1) | Second PDF shape | All pages exact match |
| `unicode.pdf` (1 p) | Accents, £/€, §, em dash, quotes | Exact round-trip (AC-11) |
| `tables.docx` (DOCX tables + headings) | DOCX tables + headings | Table cell text present, in reading order (single page row) |
| `scanned.pdf` (2 pp, image-only) | Image-only detection | `partial`, all pages `needs_ocr` |
| `encrypted.pdf` (password-protected) | Encryption rejection | 422 `ENCRYPTED_DOCUMENT` |
| `corrupt.pdf` (truncated after page 1) | Corruption handling | 422 or `failed`, safe message |
| `corrupt.docx` (bad ZIP central directory) | Corruption handling | 422 or `failed`, safe message |
| `empty.pdf` (valid PDF, 0 pages of text) | Empty extraction | `failed` (`EMPTY_EXTRACTION`) |
| `empty.docx` (0 paragraphs) | Empty extraction | `failed` (`EMPTY_EXTRACTION`) |
| `oversized.pdf` (11 MiB) | Size limit | 413 before parsing |
| `over-pages.pdf` (101 pp) | Page limit | 413 naming the page limit |
| `renamed-exe.pdf` (PE bytes, `.pdf` name) | Signature mismatch | 415 |
| `pdf-as-docx.docx` (PDF bytes, `.docx` name) | Signature mismatch | 415 |
| `macro.docm` | Macro rejection | 415 |
| `zip-bomb.docx` (high compression ratio) | Decompression bounds | 422 at probe |
| `blank-pages.pdf` (text p.1, blank p.2, text p.3) | Mixed quality | p.2 `empty`, version `partial` |

## 4. Extraction-accuracy measurement (Recommended)

- **Gold comparison:** for each gold fixture, compare every
  extracted page against the expected page text from the fixture
  manifest. Report per-page exact match (yes/no), and for
  non-matching pages the first differing character position and a
  short diff excerpt (in the test output only, never in a user-facing
  message).
- **Page-boundary accuracy:** the extracted page count and the
  page-number sequence must equal the manifest exactly. A page split
  or merge is a failure, not a rounding error.
- **Known acceptable differences** (recorded in the test, not
  hidden): ligature expansion (ﬁ → fi) and hyphenation at line
  breaks, where the chosen library normalizes them. If the library
  produces such differences, the gold comparison normalizes both
  sides the same way and the normalization is documented in
  document 03 §4.
- **No accuracy claim without the fixture run.** The M1 report
  quotes the measured exact-match rate and the failing pages, if
  any.

## 5. Frontend and E2E coverage (Recommended)

- Component tests: every state in document 05 §3–§7 has at least
  one test (idle/drag-over/uploading/error for the dropzone;
  queued/processing/ready/partial/failed for progress; good/
  partial/empty/needs_ocr banners in the viewer).
- E2E (Playwright, Chromium, 1280 px + 360 px): the happy-path
  journey and three error journeys (oversized, wrong type,
  encrypted). E2E uses the seeded dev database and the gold
  fixtures; it never uploads a real contract.
- Accessibility checks in E2E: keyboard-only walkthrough of upload
  and viewer; `aria-live` announcements asserted; no test relies
  on colour alone to identify a state.

## 6. Performance measurement (Recommended)

- A benchmark script (`scripts/bench-extraction.py`, M1 work) runs
  extraction over the gold fixtures on the documented machine
  (record CPU, RAM, Python/library versions in the output) and
  reports per-document wall time and peak RSS. It is a measurement
  tool, not a gate that can be gamed: the M1 report publishes the
  numbers, including any missed target.
- No service-level latency promise is made in M1 (PRD §4). Targets
  in AC-37 are measurement goals for the local machine, not an SLA.

## 7. What is NOT tested in M1 (Selected)

- Clause segmentation, classification, retrieval, risk, graph,
  reports — no code exists, so there is nothing to test. Their
  test plans belong to M2–M5.
- OCR accuracy — OCR is not in M1; only the `needs_ocr` detection
  is tested (AC-19).
- Hosted Supabase behaviour (real JWKS, real pooler, real Storage
  policies) — Gate 2 only. The local matrix from L2 stands as the
  local evidence.
- Load testing beyond the concurrency caps (AC-40) — a multi-user
  load test needs a deployment that does not exist yet.
