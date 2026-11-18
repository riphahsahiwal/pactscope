# Secure Upload and Storage Design

**Status:** Planning only (Phase L4). Nothing here is implemented.

## Summary

Upload is the most dangerous surface M1 adds: a stranger's file
enters the system and gets parsed. The design treats every upload as
hostile until proven otherwise. Validation happens in a fixed order —
identity first, cheap checks before expensive ones, and the parser is
the last gate, not the first. The original file is stored under an
opaque key the client never sees, and it is only ever served back
through an authorized API endpoint. Nothing about the design depends
on the client behaving well.

## 1. Recommended limits

All limits below are **Recommended**, not approved. Each is a founder
decision (document 09, D-01–D-03). The two existing settings are kept
because no evidence justifies changing them for a local-only M1.

| Limit (Recommended) | Value | Why this value |
|---|---|---|
| Max file size | **10 MiB** (`max_upload_bytes`, existing) | Covers real commercial contracts (a 100-page text PDF is typically 1–3 MiB) while bounding parser CPU/RAM and disk. Raising it is cheap later; lowering it after users depend on it is not. |
| Max page count | **100 pages** (`max_document_pages`, existing) | A 100-page agreement is already large for a first-pass review; larger documents are split by the reviewer in M1. The parser probe counts pages before full extraction, so an over-limit file is rejected cheaply. |
| Concurrent extractions | **2 per API process** | Bounds CPU/RAM on one local machine; uploads beyond that wait in `queued`. |
| Extraction wall-clock budget | **60 seconds per document** | Text extraction at these sizes takes seconds; 60 s catches pathological files (deep nesting, huge tables) without punishing normal ones. |
| Upload rate | **10 uploads/hour per user** | Stops bulk abuse of a local demo; high enough that a real reviewer never notices it. Only uploads that pass validation (202/200) count; rejected uploads (4xx) do not. |
| Concurrent uploads (HTTP) | **2 in flight per user** | Same bound as extractions; a third concurrent upload gets 429 `RATE_LIMITED`. |
| Filename display length | **120 characters** | Long names are truncated for display only; the stored key never uses the name. |

What is deliberately **not** limited in M1: total storage per
organization (local disk, single user, synthetic data — a quota is a
post-M1 decision, document 09 D-11); number of versions per contract
(each version is a deliberate reviewer action).

## 2. Validation chain (Recommended, fixed order)

Cheap checks first, parser last. The first failure stops the flow;
the client gets one error code, and nothing is stored.

1. **Authentication.** `get_current_user` verifies the Bearer token
   (local stub now; Supabase verifier at Gate 2). Failure: 401
   `UNAUTHENTICATED`. No application code reads file bytes before
   this step. (The framework may spool the multipart body to disk
   first, but nothing is parsed or stored until auth passes.)
2. **Tenant authorization.** The contract must exist and belong to
   an organization the caller is a member of. Failure: 404
   `RESOURCE_NOT_FOUND` — the same response as for a nonexistent
   contract, so existence is never disclosed. `require_organization_member`
   exists for exactly this check (SECURITY.md §4).
3. **Request size.** `Content-Length` must be present and satisfy
   `0 < length ≤ max_upload_bytes`, so a 0-byte file is rejected
   here; the multipart parser is configured with the same cap so a
   lying header cannot smuggle a larger body. An upload without
   `Content-Length` (chunked transfer) is rejected 413
   `FILE_TOO_LARGE`, since the size cannot be verified before
   buffering — browsers send `Content-Length` for multipart form
   uploads. Failure: 413 `FILE_TOO_LARGE`. The received bytes are
   checked again against the cap before parsing.
4. **Extension allowlist.** The client filename's extension must be
   `.pdf` or `.docx` (case-insensitive). Anything else — `.doc`,
   `.docm`, `.rtf`, `.txt`, `.zip`, no extension — is rejected:
   415 `FILE_TYPE_NOT_ALLOWED`. The extension is a first filter
   only; it proves nothing by itself.
5. **Declared MIME allowlist.** The multipart part's MIME must be
   `application/pdf` or
   `application/vnd.openxmlformats-officedocument.wordprocessingml.document`.
   Failure: 415. The declared MIME is client-controlled and is never
   trusted on its own.
6. **Content signature (magic bytes).** The first bytes of the file
   are inspected server-side (document 03 §2 names the detection
   library):
   - PDF: bytes start with `%PDF-` (versions 1.0–2.0 accepted).
   - DOCX: bytes start with `PK\x03\x04` (a ZIP container) **and**
     the ZIP contains `word/document.xml` (the WordprocessingML main
     document part). A ZIP that is not a DOCX
     (e.g. a renamed `.zip`, `.xlsx`, `.pptx`) is rejected.
   
   A mismatch between extension/MIME and signature is rejected with
   415, even if each individually looks valid. This is the check
   that catches a renamed executable or a script with a `.pdf`
   extension.
7. **Parser probe.** The chosen parser attempts to open the file
   and read its structure (page count for PDF; part list for DOCX)
   without extracting text yet. Failures here — corrupt header,
   truncated file, encrypted PDF, unreadable ZIP central directory —
   are rejected with 422 `INGESTION_FAILED` (encrypted PDFs get the
   specific code `ENCRYPTED_DOCUMENT`; see §3). The probe runs
   synchronously in the upload handler. It is bounded by the 10 MiB
   file-size cap and the parser's tolerance for damaged files
   (pypdf non-strict mode); it has no separate timeout — the
   60-second budget applies to background extraction only.
8. **Page-count limit.** The probe's page count must be ≤
   `max_document_pages`. Failure: 413 `FILE_TOO_LARGE` with a
   message naming the page limit (the file itself is fine; it is
   too long for M1).
9. **Hash and store.** SHA-256 is computed over the exact bytes
   received. The duplicate rule (document 01 §4.1) is applied. The
   file is written through the storage backend (§5).

Only after step 9 does a `document_versions` row exist. A file that
fails steps 1–8 never reaches storage, never creates a row, and
never leaves a temp file behind (temp files are removed in a
`finally` block; §7).

## 3. Malformed, encrypted, damaged, empty, unsupported handling

| Input | Detection | M1 behaviour |
|---|---|---|
| Encrypted / password-protected PDF | Parser reports encryption on open | Reject at upload (probe step): 422 `ENCRYPTED_DOCUMENT`, message "This PDF is password-protected. Remove the password and upload again." M1 never attempts decryption, never asks for a password, never stores the file. |
| Corrupt PDF (bad header, bad xref) | Parser raises on open or on first page read | If the probe fails: 422 `INGESTION_FAILED` at upload. If corruption is found only mid-extraction: version `failed`, same safe message, retry offered. |
| Truncated PDF/DOCX | Parser raises, or page count disagrees with the trailer | Same as corrupt. No partial version row is left in `ready`. |
| Empty file (0 bytes) | Size check | 422 `INGESTION_FAILED` ("The file is empty."). A 0-byte file never reaches the parser. |
| Empty extraction (valid file, 0 characters, no images) | Extraction returns no text on any page and no page contains images | Version `failed` with `EMPTY_EXTRACTION`. The UI states plainly that no text could be extracted; it is never presented as a successful parse (PRD US-01). |
| Scanned / image-only PDF | Valid PDF, all pages extract 0 characters (or only whitespace) | Version `partial`, every page `needs_ocr`, viewer banner (document 05 §7). No OCR is attempted in M1. |
| Unsupported type (`.doc`, `.rtf`, `.txt`, images) | Extension/MIME/signature | 415 at upload. `.doc` (legacy Word) is explicitly unsupported in M1 — conversion is out of scope. |
| DOCX with macros (`.docm`) | Extension | 415. Macro-enabled documents are never accepted, even if the content would parse. |
| DOCX that is a ZIP bomb / has extreme compression | ZIP metadata: total uncompressed size and entry count are checked before extraction (limits in §6) | Reject at probe: 422 `INGESTION_FAILED`. Decompression never runs unbounded. |
| File with a hostile filename (`../../../etc/passwd`, `C:\...`, NUL bytes, 500 chars) | Sanitizer (§4) | The client filename is never used as a path. It is stored only as display metadata after sanitization, and it cannot influence storage, logs, or headers beyond the sanitized form. |
| PDF with embedded JavaScript / actions / forms | Parser configuration | Extraction reads text only. Embedded scripts, actions, and form data are never executed, never rendered, and never stored as anything but inert bytes in the original file. The viewer renders text/PDF pages; it does not run PDF JavaScript. |
| PDF with an extreme page count but small size | Probe page count | Rejected by the 100-page limit before extraction. |

## 4. Filename sanitization (Recommended)

The client filename is **metadata, never a path**. Rules, applied
server-side in `services/validators.py`:

- Strip any directory component (`/` and `\` and everything before
  the last separator); reject NUL bytes outright.
- Keep only the final component; if it is empty after stripping,
  use `"document"` as the display name.
- Allow Unicode letters, digits, spaces, `.`, `-`, `_`; replace any
  other character with `_`.
- Truncate the display name to 120 characters (preserving the
  extension where possible).
- The sanitized name is stored in `document_versions.original_filename`
  and shown in the UI. The storage key never contains it (§5).
- `Content-Disposition` on download uses the sanitized name with
  RFC 5987 encoding for non-ASCII characters.

## 5. Storage design (Recommended)

### Local filesystem (M1, Selected direction)

- **Backend:** `LocalFilesystemStorage` implementing the
  `StorageBackend` protocol (document 01 §8). One implementation,
  behind the interface, so the Supabase backend can replace it
  without touching the ingestion service.
- **Root:** `storage_local_root` (default `<repo>/storage`, gitignored;
  the `.gitignore` entry is part of M1). The root is created by the
  application on startup if missing; it is never inside `web/` or
  `backend/`.
- **Layout:** flat and opaque. Object key = `<version_uuid>.<ext>`
  where `<ext>` is `pdf` or `docx` derived from the *verified*
  type, not the client filename. No organization id, contract id,
  or original filename appears in the key or the path. Rationale:
  the key reveals nothing about ownership, and a leaked key alone
  grants nothing because files are only served through the
  authorized download endpoint.
- **Writes are atomic:** bytes are written to a temp file in
  `storage/tmp/` and renamed into place. A crash mid-write leaves
  either the old state or the complete file, never a half-written
  object.
- **Permissions:** files `0600`, directories `0700`, owned by the
  user the API runs as. The storage root is not served by any web
  server and is not under the Next.js `public/` directory.
- **No public URLs.** There is no URL that fetches a stored file
  without going through `GET /documents/{id}/download` with a
  verified token and membership check.

### What is stored where

| Data | Location |
|---|---|
| Original file bytes | Local storage, opaque key |
| SHA-256, size, MIME, page count, status | `document_versions` row |
| Extracted page text | `document_pages` rows (database, RLS-protected) |
| Pipeline version, parser version, timings, warnings | `document_versions.extraction_metadata` JSONB (proposed, document 04) |
| Original filename (sanitized, display only) | `document_versions.original_filename` |
| Audit trail | `audit_events` rows |

### Supabase Storage (future, Gate 2 — designed, not built)

- Logical bucket name stays `pactscope-documents` (already the
  `storage_bucket` setting). Object keys stay `<version_uuid>.<ext>`,
  so the local layout maps 1:1 onto bucket keys.
- Migration path (post-M1, needs Gate 2 approval): copy each local
  object to the bucket, verify SHA-256 on the bucket copy, flip
  `storage_backend` to `"supabase"`, keep the local copies until the
  copy is verified, then delete them. Bucket policies must scope
  objects to the owning organization the same way RLS scopes rows
  (DATABASE.md §6); the API continues to authorize every download,
  and the bucket is never public.
- Nothing in M1 writes to Supabase, and no Supabase credential is
  needed for M1.

## 6. CPU, memory, disk, and processing-time safeguards (Recommended)

| Safeguard | Mechanism |
|---|---|
| File size | Hard cap at `max_upload_bytes` enforced on `Content-Length` and again on the received bytes (a mismatch aborts the upload). |
| Page count | Hard cap at `max_document_pages`, checked at the probe before extraction. |
| Extraction time | 60-second wall-clock budget per document, enforced by the parent process on the extraction worker (SIGTERM to the worker's process group at expiry, SIGKILL after a 5-second grace); the version is marked `failed` (`EXTRACTION_TIMEOUT`). A timeout never marks an incomplete extraction successful (document 01 §5). |
| Concurrency | At most 2 extraction worker processes at once (semaphore in the ingestion service); further uploads wait in `queued`. |
| Memory | The worker process parses from one in-memory copy of the stored bytes (≤10 MiB); page text is written to the database page by page, not accumulated into one giant string. A per-worker RSS ceiling is enforced with RLIMIT_AS in the child's preexec (Recommended default 512 MB — validate in M1; A2 measured ≤47 MB peak for in-cap inputs). RLIMIT_AS is an approximate ceiling on Linux, not a hard guarantee: if the worker exceeds it, allocation fails and the worker dies, which the parent treats as a crash (`failed`, never successful). (Founder-approved subprocess design, 2026-11-18; document 09, R-04.) |
| DOCX decompression | Before extracting, the ZIP is inspected AND decompressed under enforced limits: total uncompressed size ≤ 100× the file size and ≤ 100 MiB, entry count ≤ 1,000, no entry larger than 50 MiB. The limits are enforced on the actual decompressed bytes (streaming read with a running total), not only on ZIP metadata, which can lie. Exceeding any bound rejects the file. The 100× ratio is founder-approved (2026-11-18); legitimate DOCX files measure ~24× (A2 evidence) and the test bomb measured 1,015×. |
| Disk | Storage lives on the same volume as the database in local development. No per-organization quota in M1 (single user, synthetic data). Disk-full behaviour is fail-closed: the write fails, the upload returns 500, no partial version row is created. A quota is a post-M1 decision (D-11). |
| Parser CPU | The parser runs in an isolated worker process with the parent-enforced 60-second deadline (§1) and the concurrency bound; a pathological file can hold one worker slot for at most 60 seconds plus the 5-second kill grace, then the worker is killed. |

## 7. Error handling, retry rules, and cleanup (Recommended)

- **Client errors (4xx) are not retryable.** Re-sending the same
  file returns the same rejection. The UI explains the cause and
  offers re-upload with a different file.
- **Transient failures (5xx, timeout, stale job) are retryable.**
  The viewer offers "Retry extraction" for a `failed` version,
  which re-runs extraction on the *same stored bytes* (no
  re-upload). Retrying does not create a new version.
- **Re-upload after failure** creates a new version (the old
  `failed` version stays visible as history; versions are
  immutable).
- **Failed uploads leave nothing behind.** If any step after the
  storage write fails, the ingestion service deletes the stored
  file in a `finally` block. A `scripts/storage-sweep.py` dry-run
  report (M1, test-covered) lists stored objects with no matching
  `document_versions` row and temp files older than 1 hour, so
  orphans are visible even if a code path misses one. The sweep
  never deletes on its own in M1; deletion is a manual, reviewed
  action.
- **Worker cleanup is the parent's job.** The parent removes the
  worker's temp output directory in a `finally` block on completion,
  timeout, and crash, and reaps the child process (no zombies, no
  abandoned workers). The sweep above lists leftovers older than
  1 hour if a code path misses one.
- **Partial extraction never looks complete.** Page rows and the
  status update commit in one transaction; a crash leaves the
  version in `processing`, and the startup reset (§8) marks it
  `failed`.
- **Error messages are safe.** They name the problem ("This PDF is
  password-protected") and the next action, and never include
  document text, file paths, parser internals, or stack traces.
  The error envelope follows API.md §4.

## 8. Startup stale-job reset (Recommended)

On API startup, the ingestion service runs one guarded statement:
versions in `processing` whose `created_at` is older than
`stale_processing_minutes` (15) are moved to `failed` with error
code `STALE_JOB` and an audit event. (`document_versions` has no
`updated_at` column — document 04 §1. `created_at` is the upload
time and extraction starts within seconds of it, so it is the
correct staleness clock.) It runs once per boot, touches
only PactScope's own database (the same guards as the L3 backup
tooling), and is covered by a test that seeds a stale row and boots
the reset function. Worker death while the API is alive is detected
immediately by the parent (non-zero exit / signal), not by this
reset; the reset covers only the case where the API process itself
died. This is the whole of M1's answer to "the process
died mid-extraction" — no sweeper daemon, no queue.

## 9. Threat model (summary)

| Threat | Control in this design | Residual risk |
|---|---|---|
| Path traversal via filename | Filename never used as a path; opaque UUID keys (§4, §5) | None known |
| Malicious file executed or rendered | Files are never executed; the viewer renders text/pages only; PDF JavaScript never runs (§3) | A parser vulnerability in the chosen library — mitigated by keeping the library pinned and current, and by the library review in document 03 |
| ZIP bomb (DOCX) | Pre-extraction ZIP bounds (§6) | A bomb inside the allowed bounds is bounded by the extraction timeout |
| Parser denial-of-service | Size, page, time, and concurrency caps (§1, §6); parsing runs in an isolated worker process the parent can kill | A pathological file can hold one worker slot for at most 60 s + 5 s grace; the worker has no database access and no credentials, so a parser compromise cannot reach the database |
| Cross-tenant file access | Every download re-checks membership; RLS on the version row; no direct storage URLs (§5) | None known; negative tests required (document 07) |
| Duplicate/overwrite confusion | Opaque per-version keys; immutable versions; duplicate rule is explicit (§5, document 01 §4.1) | None known |
| Log/secret leakage | No document text, excerpt, token, or path in logs or audit metadata (RULES.md §5) | Requires the log-leak test in document 07 |
| Malware in an upload | **Not scanned in M1.** See decision D-05 in document 09: ClamAV is deferred because M1 is local-only with synthetic data; a scan step is specified for the hosted milestone | Accepted for M1 only; must be revisited before any real-user upload |

## 10. Audit events (Recommended)

| Event type | When | Metadata (allowlist only) |
|---|---|---|
| `document.uploaded` | Version row created | `document_version_id`, `contract_id`, `organization_id`, `sha256`, `file_size_bytes`, `mime_type` |
| `document.version_created` | Same transaction (existing L3 event) | As above + `version_number` |
| `document.extraction_completed` | Extraction reaches `ready`/`partial` | `document_version_id`, `page_count`, `pipeline_version`, `duration_ms`, warning counts |
| `document.extraction_failed` | Extraction reaches `failed` | `document_version_id`, `error_code` (never the message text from the parser) |
| `document.downloaded` | Authorized download served | `document_version_id`, `actor_user_id` |

No audit metadata contains document text, excerpts, filenames
beyond the sanitized display name, tokens, or paths.
