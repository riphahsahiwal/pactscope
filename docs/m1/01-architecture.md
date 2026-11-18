# M1 Implementation Architecture

**Status:** Planning only (Phase L4). Nothing here is implemented.

## Summary

M1 builds one vertical slice: a signed-in reviewer uploads a PDF or
DOCX contract, the API validates it, stores the original privately,
extracts its text page by page, and shows the document in a viewer
with page navigation and extraction warnings. That is the whole of M1.

The architecture is deliberately boring. It reuses the layers that
already exist (routes → services → repositories → PostgreSQL), adds
one storage abstraction and one pure extraction function, and runs
extraction as a short background task instead of inventing a job
queue. Anything that would need a new system — a durable queue, a
worker process, OCR, a model — is explicitly deferred, with the
reason written down.

## 1. Scope

### In M1 (Selected, from the L4 authorization)

- Create a contract record and upload a PDF or DOCX version to it.
- Validate the upload (auth, tenant, size, type, signature, parser).
- Store the original privately under an opaque key; compute SHA-256.
- Extract text page by page, deterministically, with page numbers,
  character offsets within each page, and extraction-quality flags.
- Show upload progress and processing states in the UI.
- List contracts and their versions; show one document version in a
  page-aware viewer with its extraction warnings.
- Record audit events for upload, extraction completion/failure, and
  download.
- Enforce tenant isolation at the API layer and through RLS on every
  read, write, and download.

### Out of M1 (Selected)

- Clause segmentation, clause classification, retrieval, risk
  findings, the dependency graph, reports, review decisions. (M2–M5;
  document 06 sketches their inputs only.)
- OCR for scanned/image-only PDFs. A scanned document is reported as
  `needs_ocr`, not processed. (PRD §5; TESTING.md §6.)
- Local LLM inference, embeddings, vector search. (No `pgvector`
  query is added in M1; the extension stays installed but unused.)
- Batch/multi-file upload, version-to-version diffing, document
  comparison, playbooks.
- Hosted Supabase Storage. M1 stores on the local filesystem; the
  Supabase path is designed, not built (document 02 §8, Gate 2).

## 2. Where M1 sits in the target pipeline

`ARCHITECTURE.md` §6 lists 13 pipeline steps. M1 implements steps
1–5 only, and only the parts of step 5 that are extraction:

| Pipeline step | M1 coverage |
|---|---|
| 1. Authorize | Yes — existing `get_current_user` + membership check on every route |
| 2. Upload | Yes — document 02 |
| 3. Integrity (SHA-256, immutable version) | Yes |
| 4. Storage (private object) | Yes — local filesystem behind a storage interface |
| 5. Extraction (page-aware text, warnings) | Yes — document 03 |
| 6. Segmentation | No (M2) |
| 7–13. Classification → reporting | No (M2–M5) |

## 3. Components

```mermaid
flowchart LR
  U[Reviewer browser] --> WEB[Next.js web app]
  WEB --> API[FastAPI API :8001]
  API --> AUTH[Auth dependency\nlocal stub now,\nSupabase verifier at Gate 2]
  API --> SVC[Ingestion service]
  SVC --> VAL[Upload validator]
  SVC --> STORE[Storage backend\n(local filesystem in M1)]
  SVC --> EXT[Extraction service\npure function]
  SVC --> REPO[Repositories\ncontracts, documents, audit]
  REPO --> PG[(PostgreSQL :5433\nRLS via private.is_member)]
  EXT --> PAGES[document_pages rows]
  WEB --> VIEW[Document viewer\nPDF.js / text view]
```

### 3.1 New backend modules (Recommended)

All new code lives in the existing layout (`docs/AGENTS.md`
directory table). No new top-level package is created.

| Module (Recommended) | Responsibility |
|---|---|
| `backend/app/api/v1/documents.py` | Upload, version list/detail, pages, download routes. Thin handlers only. |
| `backend/app/api/v1/contracts.py` (extend) | Add `POST /contracts` (create). M1 needs a contract to upload to; M0 only implemented list/detail. |
| `backend/app/services/ingestion.py` | Orchestrates one upload: authorize → validate → store → version row → schedule extraction → audit. Owns the state machine. |
| `backend/app/services/storage.py` | `StorageBackend` protocol + `LocalFilesystemStorage`. Put/get/delete by opaque key; never exposes a filesystem path to the client. |
| `backend/app/services/extraction.py` | Pure function `parse_document(data: bytes, mime: str) -> ParsedDocument`. No I/O, no database, no network. Deterministic. |
| `backend/app/services/validators.py` | Extension/MIME/signature checks, filename sanitization, size/page-count guards. Pure functions, unit-tested. |
| `backend/app/repositories/documents.py` | Version/page queries with the membership join (defence in depth; RLS is the enforcement layer). |
| `backend/app/schemas/documents.py` | Pydantic request/response schemas for the new endpoints. |
| `backend/app/models/tables.py` (extend) | Only if migration 005 is approved (document 04): the `extraction_metadata` column and the status CHECK constraints. No other model change. |
| `backend/app/workers/` | Holds the extraction worker entry point (`extract.py`, §5 — the isolated child process). A durable queue worker is a post-M1 decision. |

### 3.2 New frontend modules (Recommended)

| Module (Recommended) | Responsibility |
|---|---|
| `web/src/app/contracts/page.tsx` | Contract library (list, status badges, empty state). |
| `web/src/app/contracts/[id]/page.tsx` | Contract detail: metadata, version list, upload entry point. |
| `web/src/app/contracts/[id]/documents/[versionId]/page.tsx` | Document viewer page. |
| `web/src/components/upload-dropzone.tsx` | Dropzone + file picker, client-side pre-checks, progress. |
| `web/src/components/upload-progress.tsx` | Upload + processing status, polling, retry/re-upload actions. |
| `web/src/components/document-viewer.tsx` | Page rendering, navigation, extraction-quality banner, text view. |
| `web/src/lib/api.ts` (extend) | Typed client functions for the new endpoints; reuses the existing `ApiError` envelope handling. |

No new state-management library in M1. Server state is fetched per
page; upload progress is local component state; processing status is
polled (API.md §14). (Recommended; a server-state library is a
post-M1 decision, per ARCHITECTURE.md §10.)

## 4. Request flows

### 4.1 Upload (Recommended)

1. Browser `POST /api/v1/contracts/{contract_id}/documents` with
   `multipart/form-data` (`file`, optional `version_note`) and a
   `Bearer` token. (API.md §7.)
2. `get_current_user` verifies the token; `require_organization_member`
   confirms membership in the contract's organization (404 otherwise —
   never 403, so existence is not disclosed; SECURITY.md §4).
3. The ingestion service validates the upload in the order fixed by
   document 02 §2 (auth → tenant → size → extension/MIME/signature →
   parser probe). The first failure stops the flow and returns the
   matching error code; nothing is stored.
4. SHA-256 is computed while the bytes are read.
5. Duplicate check (Recommended), inside the upload transaction
   and under the contract-row lock (document 04 §3), so two
   simultaneous identical uploads cannot both pass it:
   - If the same contract already has a version with the same
     SHA-256 whose extraction is `ready` or `partial`, the upload
     is idempotent — the API returns **200** with the existing
     `document_version_id` and `duplicate: true`. Nothing is
     stored and no new version is created.
   - If the latest same-hash version `failed`, a new version is
     allowed (re-processing path, so a fixed parser can re-process
     a previously failing file).
   - If a same-hash version is `queued` or `processing`, the API
     returns **409** `CONFLICT` — a version of this file is
     already being processed; retry after it finishes.
   The rule is enforced in the service layer, not by a database
   unique constraint (document 04 §2.4).
6. The storage backend writes the bytes under an opaque key
   (`<version_uuid>.<ext>`).
7. One `document_versions` row is created (`extraction_status =
   "queued"`, `page_count = NULL`), the contract status moves
   to `uploaded`, and audit events `document.uploaded` and
   `document.version_created` are written in the same transaction.
   If any step fails, the stored file is deleted (compensating
   cleanup); no orphan file and no orphan row remain.
8. The API returns **202** with `document_version_id`, `status:
   "queued"`, and `sha256` (API.md §7), and schedules extraction as
   a FastAPI background task that spawns an isolated worker process
   (see §5 — the task orchestrates; the worker parses).
9. The browser polls `GET /documents/{id}` until `extraction_status`
   is `ready`, `partial`, or `failed`.

### 4.2 Extraction (Founder-approved subprocess design, 2026-11-18)

1. The background task loads the version row, sets
   `extraction_status = "processing"`, and spawns the extraction
   worker as an isolated child process (see §5), passing only the
   stored file path and a temp output path. The worker has no
   database access and receives no credentials.
2. The worker runs the pure `parse_document()` function in its own
   process and writes its result (page rows as JSON) to the temp
   output path. The parent enforces the 60-second deadline
   (SIGTERM to the worker's process group at expiry, SIGKILL after
   a 5-second grace) and waits for (reaps) the child.
3. On success (worker exits 0 and the result file is valid) the
   parent writes one `document_pages` row per PDF page — a DOCX
   version is a single row (page 1) containing the full text,
   because a DOCX has no pages (document 03 §4.3) — sets
   `page_count` and `extraction_status = "ready"` (or `"partial"`
   if any page is empty/suspicious — document 03 §5), moves the
   contract to `ready`, and writes `document.extraction_completed`.
4. On failure (non-zero exit, signal death, timeout kill, or a
   missing/invalid result file) the parent sets
   `extraction_status = "failed"` and stores a short error code
   (never the document text, never a stack trace) in
   `extraction_metadata` — `EXTRACTION_TIMEOUT` for a deadline kill,
   `WORKER_CRASHED` for other worker deaths, `PARSER_ERROR` for
   parse failures — moves the contract to `failed`, and writes
   `document.extraction_failed`. The stored original is kept, so
   the user can retry extraction or re-upload. **An incomplete
   extraction is never marked successful.**
5. Partial failure is not possible by construction: page rows are
   written in one transaction with the status update. A crash
   mid-write rolls back; the version stays `processing` until the
   startup reset (§5) marks it failed. A killed worker's temp
   files are removed by the parent's cleanup (§5).

### 4.3 Reading pages and downloading (Recommended)

- `GET /documents/{id}/pages` returns page rows in page order
  (`page_number`, `text_content`, `extraction_quality`, `metadata`).
  Paginated (`limit` default 20, max 100) because a 100-page document
  must not return all its text in one response.
- `GET /documents/{id}` returns version metadata (filename, MIME,
  size, SHA-256, page count, extraction status, timestamps). It never
  returns the storage key or a filesystem path.
- `GET /contracts/{id}/documents` lists the contract's versions in
  version order (`version_number`, filename, extraction status,
  page count, SHA-256, `created_at`). Same auth + membership checks
  as the upload; 404 for a contract outside the caller's tenant.
- `POST /documents/{id}/retry-extraction` re-runs extraction on the
  same stored bytes (no re-upload). Valid only from `failed`
  (**409** `CONFLICT` otherwise); returns **202** with the version
  id and status `queued`. Same auth + membership checks; a user
  cannot retry another tenant's version (document 07, AC-22).
  The retry writes `document.extraction_completed` or
  `document.extraction_failed` when the re-run finishes, like any
  other extraction. No signed URLs and no direct storage URLs
  exist in M1.

## 5. Synchronous vs. asynchronous extraction (Founder-approved, 2026-11-18)

**Approved design:** accept the upload synchronously (validation +
store + version row, 202), then extract in an **isolated child
process**. FastAPI `BackgroundTasks` is used for orchestration only
(spawning and supervising the worker); document parsing itself
happens outside the API process.

Why a subprocess, and what it costs:

- A2 proved the 60-second budget **cannot be forcibly enforced
  in-process**: a waiting thread's timeout only abandons waiting
  (the worker kept running to completion), and a single
  pathological page measured 9.8 seconds on its own. Forcible
  interruption works only at a process boundary (demonstrated in
  A2: subprocess `terminate()`, returncode -15). Cooperative
  per-page checks are a secondary safeguard, not the enforcement
  mechanism.
- **Worker entry point (Recommended):** a small worker script
  (e.g. `backend/app/workers/extract.py`, run as
  `python -m app.workers.extract`) that takes an input path and an
  output path as arguments, runs the pure `parse_document()`
  function, and writes page rows as JSON to the output path. It
  imports only the extraction module — no database access, no
  settings, no credentials.
- **Spawn and kill (Recommended):** the parent spawns the worker
  with `subprocess.Popen(..., start_new_session=True)` so the
  worker is its own process-group leader. On deadline the parent
  sends SIGTERM to the whole process group, then SIGKILL after a
  5-second grace (`extraction_worker_kill_grace_seconds`) if
  anything survives, and waits for (reaps) the child — no zombies,
  no abandoned workers.
- **Isolation (Recommended):** the parent passes a minimal
  environment (PATH + PYTHONPATH only — no `DATABASE_URL`, no
  `LOCAL_AUTH_JWT_SECRET`, no other secret) and a dedicated temp
  directory as the worker's only writable location; the worker's
  only input is the stored file path. Isolation is by
  construction (minimal env + no database code in the worker
  module), not by OS sandboxing — M1 tests assert the spawned
  environment carries no credential variables.
- **Memory and output bounds (Recommended):** the worker's output
  is bounded by the input caps (≤100 pages, ≤10 MiB input). A
  per-worker RSS ceiling is applied with
  `resource.setrlimit(RLIMIT_AS, ...)` in the child's preexec
  (Recommended default 512 MB — a proposal to validate in M1; A2
  measured ≤47 MB peak for in-cap inputs). Honestly stated:
  RLIMIT_AS is an approximate ceiling on Linux, not a hard
  guarantee; if the worker exceeds it, allocation fails and the
  worker dies, which the parent treats as a crash (`failed`,
  never successful).
- **Cleanup (Recommended):** the parent removes the worker's temp
  output directory in a `finally` block on completion, timeout,
  and crash. The storage-sweep dry-run (document 02 §7) also
  lists temp files older than 1 hour, so leftovers are visible
  even if a code path misses one.
- **Concurrency guard (Approved):** at most **2** worker processes
  run at once (a semaphore in the ingestion service). A third
  upload waits in `queued` until a slot frees. This bounds CPU/RAM
  on the single local machine; the limit is a setting, not a
  hardcoded constant.
- The honest limitation is restart-safety: if the API process dies
  mid-extraction, the version row stays `processing` forever. M1
  closes that hole with a startup reset: on boot, any version stuck
  in `processing` whose `created_at` is more than 15 minutes old is
  moved to `failed`
  with error code `STALE_JOB`, and the user can retry from the UI.
  (`document_versions` has no `updated_at` column — document 04 §1.
  `created_at` is the upload time and extraction starts within
  seconds of it, so it is the correct staleness clock.)
  (Recommended; the reset is a small, tested startup step, not a
  background sweeper.) Worker death while the API is alive is
  detected immediately by the parent (non-zero exit / signal), not
  by this reset.
- A durable queue becomes required — not optional — when any of
  these become true: multi-process/multi-host deployment, OCR
  (minutes-long jobs), or a founder requirement for
  restart-proof jobs. That decision is recorded in document 09
  (D-07) and is post-M1.

## 6. State machines (Recommended)

### `document_versions.extraction_status`

Values (the CHECK constraint is proposed in migration 005,
document 04 §2):

```text
queued → processing → ready
                   → partial     (some pages empty/suspicious; still viewable)
                   → failed      (no usable text, or parser error)
processing → failed              (startup stale-job reset, code STALE_JOB)
failed → queued                  (user retries extraction; new attempt, same version)
```

`page_count` is NULL until extraction finishes. `ready` and
`partial` both mean "the viewer can open this document";
`partial` additionally shows the extraction warning banner
(document 05 §7).

### `contracts.status`

M1 uses five of the existing values: `draft`, `uploaded`,
`processing`, `ready`, `failed`. `archived` is unchanged (manual
action, out of M1). The contract status follows its latest version:

| Latest version status | Contract status |
|---|---|
| `queued` | `uploaded` |
| `processing` | `processing` |
| `ready` | `ready` |
| `partial` | `ready` (the document is viewable; warnings are shown) |
| `failed` | `failed` |

A second upload to a `ready` contract moves it back to `uploaded`,
then through `processing` to the new version's outcome — the
contract status always reflects the latest version, never an older
one. The contract status is derived from its latest version's
extraction status by the ingestion service; it is a summary, not a
second source of truth.

## 7. Configuration (Recommended additions)

New settings in `backend/app/core/config.py` (all with safe local
defaults; no secret has a real default):

| Setting (Recommended) | Default | Meaning |
|---|---|---|
| `storage_backend` | `"local"` | `"local"` in M1; `"supabase"` only after Gate 2 |
| `storage_local_root` | `<repo>/storage` | Local storage root; gitignored (document 02 §5) |
| `max_upload_bytes` | `10_485_760` (existing) | Keep; document 02 §1 |
| `max_document_pages` | `100` (existing) | Keep; document 02 §1 |
| `max_concurrent_uploads` | `2` | In-flight HTTP uploads per user (document 02 §1) |
| `max_concurrent_extractions` | `2` | Worker processes running at once (§5) |
| `extraction_timeout_seconds` | `60` | Wall-clock budget per document, enforced by the parent on the worker process (§5) |
| `extraction_worker_kill_grace_seconds` | `5` | Grace between SIGTERM and SIGKILL on timeout (§5) |
| `extraction_worker_max_rss_mb` | `512` | Recommended; per-worker RSS ceiling via RLIMIT_AS (§5); validate in M1 |
| `stale_processing_minutes` | `15` | Startup reset threshold (§5) |
| `max_uploads_per_hour_per_user` | `10` | Upload rate limit (document 02 §6) |

## 8. Interfaces (Recommended)

Sketches only — exact signatures are fixed during M1 implementation
against these contracts.

```python
# services/extraction.py — pure, deterministic, no I/O
@dataclass(frozen=True)
class ExtractedPage:
    page_number: int
    text: str                    # normalized text (document 03 §4)
    quality: str                 # good | partial | empty | needs_ocr
    char_count: int
    warnings: list[str]

@dataclass(frozen=True)
class ParsedDocument:
    pages: list[ExtractedPage]
    page_count: int
    warnings: list[str]
    pipeline_version: str        # e.g. "m1-extraction-1"

def parse_document(data: bytes, mime: str) -> ParsedDocument: ...
```

```python
# services/storage.py — backend behind a protocol
class StorageBackend(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def get(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...
    def exists(self, key: str) -> bool: ...
```

```python
# services/ingestion.py — orchestration (signatures indicative)
def upload_document(db, user, contract_id, filename, data, mime) -> DocumentVersion: ...
def run_extraction(db, version_id) -> None: ...
def retry_extraction(db, user, version_id) -> DocumentVersion: ...
```

Error mapping follows API.md §4: `FILE_TYPE_NOT_ALLOWED` (415),
`FILE_TOO_LARGE` (413), `INGESTION_FAILED` (422),
`RATE_LIMITED` (429), `RESOURCE_NOT_FOUND` (404, including
cross-tenant lookups), `UNAUTHENTICATED` (401). `NEEDS_OCR` is
reserved in the API.md §4 inventory but is **not returned by any
M1 endpoint**: a scanned document is reported as a `partial`
version whose pages carry quality `needs_ocr`, and the viewer shows
the OCR banner (document 03 §5.3). Error bodies never
contain document text, file paths, stack traces, or tokens.

## 9. Observability (Recommended)

- Every request carries the existing request ID (`app/core/request_id.py`);
  the ingestion service logs stage transitions (`upload received →
  validated → stored → queued → extraction started → ready/failed`)
  with the version id, byte size, page count, and durations — never
  document text, filenames beyond the sanitized display name, or
  tokens.
- Audit events (table `audit_events`, metadata allowlist only):
  `document.uploaded`, `document.version_created`,
  `document.extraction_completed`, `document.extraction_failed`,
  `document.downloaded`. Metadata holds ids, sizes, page counts,
  hashes, and error codes — never content.
- A per-version `extraction_metadata` JSONB (proposed, document 04)
  records `pipeline_version`, parser library + version, duration
  milliseconds, and warning counts, so any extracted text can be
  traced to the exact code that produced it (ARCHITECTURE.md
  principle 7, reproducibility).

## 10. Failure modes (summary; detail in document 02 §7)

| Failure | M1 behaviour |
|---|---|
| Unauthenticated / wrong tenant | 401 / 404; nothing stored, nothing leaked |
| Oversized / wrong type / bad signature | Rejected before parsing; 413 / 415 |
| Encrypted PDF | Rejected as unsupported (never attempt decryption) |
| Corrupt / truncated file | Parser error → version `failed`, safe message, retry offered |
| Empty extraction (0 chars) | Version `failed` with `EMPTY_EXTRACTION`; never shown as success |
| Scanned / image-only PDF | Version `partial`, quality `needs_ocr`, banner in the viewer; no OCR |
| Extraction timeout | Task cancelled, version `failed` (`EXTRACTION_TIMEOUT`), retry offered |
| API restart mid-extraction | Startup reset marks the version `failed` (`STALE_JOB`) |
| Storage write failure | 500, no version row, no orphan file (compensating delete) |
| Duplicate upload | Idempotent 200 with the existing version (see §4.1) |

## 11. What changes in the existing docs when M1 lands

- `ARCHITECTURE.md` §3: the Parsing row moves from "Proposed" to
  the selected libraries (document 03); §6 steps 2–5 move from
  planned to implemented, with the background-task limitation noted.
- `API.md` §5: the upload/page/download endpoints move from proposed
  to implemented, with the real response shapes.
- `DATABASE.md` §4/§6: migration 005 (if approved) and the status
  value sets; `PLAN.md` §2: Phase 1 (Ingestion) moves to done with
  evidence.
- `TESTING.md` §4: the M1+ test files become real files with results.

None of those edits happen in L4. They are M1 exit-criteria work
(document 08).
