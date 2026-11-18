# Database and Migration Proposal

**Status:** Planning only (Phase L4). Migration 005 below is a
**proposal**. It is not written, not applied, and not tested. Applying
it is M1 work and needs the founder's M1 approval.

## Summary

M1 needs almost no schema change. The six tables from migration 001
already hold everything an upload-and-extraction slice requires:
contracts, versions with hashes and storage keys, pages with text and
quality flags, and audit events. One small migration (005) is
genuinely necessary: pin the status value sets with CHECK constraints
and add one JSONB column so every extracted page can be traced to the
exact pipeline that produced it. Everything else M1 needs is
application logic, not schema. No new table, no new index, and no RLS
policy change is proposed.

## 1. How the existing tables support M1

All column facts below are verified against migration 001 and
`backend/app/models/tables.py` at commit `649f88e`.

### `contracts`

M1 uses the row as the upload target and the status summary.

- `title`, `contract_type`, `counterparty_name`, `governing_law` —
  set at creation (`POST /contracts`, new in M1) and shown in the
  library and viewer. No M1 change.
- `status` — M1 moves it through `draft → uploaded → processing →
  ready | failed` (document 01 §6). The CHECK constraint from
  migration 001 already allows these values. The status is a
  summary of the latest version's extraction status, maintained by
  the ingestion service. No schema change.
- `deleted_at` — exists in the model; deletion semantics are not
  part of M1 (see §5).

### `document_versions`

M1 uses every column already present:

| Column | M1 use |
|---|---|
| `version_number` | Assigned by the service as `max + 1` for the contract, inside the upload transaction (see §3 for the race rule). Unique `(contract_id, version_number)` already enforced. |
| `original_filename` | Sanitized display name only (document 02 §4). Never a path. |
| `storage_bucket` | Logical bucket name; `"pactscope-documents"` in M1 (local root stands in for the bucket). |
| `storage_object_key` | Opaque key `<version_uuid>.<ext>` (document 02 §5). Unique `(storage_bucket, storage_object_key)` already enforced. |
| `mime_type` | Verified MIME (`application/pdf` or the DOCX MIME). |
| `file_size_bytes` | Exact byte count received; `CHECK (file_size_bytes > 0)` already enforced. |
| `sha256` | `CHAR(64)` hex of the exact bytes received. Drives the duplicate rule (document 01 §4.1). |
| `page_count` | NULL until extraction finishes, then the parsed page count. |
| `extraction_status` | The state machine (document 01 §6). Free `TEXT` today — migration 005 pins the value set (§2). |
| `created_by`, `created_at` | Audit trail; unchanged. |

### `document_pages`

M1 writes one row per extracted page:

| Column | M1 use |
|---|---|
| `page_number` | 1-based, from the parser, in document order. `CHECK (page_number > 0)` already enforced. Unique `(document_version_id, page_number)` already enforced. |
| `text_content` | Normalized extracted text for that page (document 03 §4). May be empty for a blank or image-only page; an empty page is a quality signal, not an error by itself. |
| `extraction_quality` | Per-page flag: `good`, `partial`, `empty`, `needs_ocr`, `failed`. Free `TEXT` today — migration 005 pins the value set (§2). |
| `metadata` JSONB | Per-page extraction detail: character count, warning codes, and the normalization policy (`NFC`). Offsets are defined within the page's text and are not stored separately. Never secrets, never paths. |

Note the deliberate absence: `document_pages` has **no `created_at`
column** and no per-page offset columns. Page text is the unit of
truth; character offsets are defined *within* each page's normalized
text, and cross-page offsets are computed by concatenation in
document order (document 03 §4). No offset table is proposed for M1;
M2 (segmentation) may add one if clause spans need it.

### `audit_events`

M1 writes the five event types specified in document 02 §10
(`document.uploaded`, `document.version_created`,
`document.extraction_completed`, `document.extraction_failed`,
`document.downloaded`). The table already supports them: `event_type`
is free text, `metadata` is JSONB under the allowlist rule (ids,
sizes, hashes, error codes — never content). No schema change.

### `organizations`, `organization_members`

Unchanged in M1. The ten RLS policies and the `private.is_member()`
helper are unchanged: every M1 query runs as `pactscope_app` with
the tenant context set, exactly as in M0–L3. No policy references a
new table or column, so no policy migration is needed.

## 2. Proposed migration 005 (the only schema change)

**File (proposed):**
`backend/migrations/versions/005_m1_extraction_metadata.py`,
revision `005_m1_extraction_metadata`, down revision
`004_move_is_member_to_private`. Alembic remains the sole migration
authority; the migration is written and tested only during M1, on a
scratch database first, under the same CI migration check that
covers 001–004.

### 2.1 What it adds

1. **`document_versions.extraction_metadata` JSONB, `NOT NULL
   DEFAULT '{}'`.** Records, per version: `pipeline_version`
   (e.g. `"m1-extraction-1"`), parser library name + version,
   extraction duration in milliseconds, warning counts by code, and
   — on failure — the short `error_code` (`EMPTY_EXTRACTION`,
   `EXTRACTION_TIMEOUT`, `STALE_JOB`, `PARSER_ERROR`). This is the
   reproducibility record (ARCHITECTURE.md principle 7): any page
   text can be traced to the exact code that produced it. The
   column is `NOT NULL` with a constant default, so adding it is a
   metadata-only operation on PostgreSQL 16 (no table rewrite).
2. **CHECK constraint on `document_versions.extraction_status`.**
   Allowed values: `queued`, `processing`, `ready`, `partial`,
   `failed`. The constraint is added with `NOT VALID` first and
   validated afterwards, so existing rows are checked without
   locking the table for writes longer than necessary; the L3 corpus
   rows use `complete`/`pending`, which are **not** in the M1 set —
   see §2.3, which handles that migration of seed data explicitly.
3. **CHECK constraint on `document_pages.extraction_quality`.**
   Allowed values: `good`, `partial`, `empty`, `needs_ocr`,
   `failed`. Same `NOT VALID` then `VALIDATE` pattern.

### 2.2 Draft SQL (proposal, not applied)

```sql
-- upgrade (proposed)
ALTER TABLE document_versions
  ADD COLUMN extraction_metadata JSONB NOT NULL DEFAULT '{}';

ALTER TABLE document_versions
  ADD CONSTRAINT ck_document_versions_extraction_status
  CHECK (extraction_status IN ('queued','processing','ready','partial','failed'))
  NOT VALID;
ALTER TABLE document_versions
  VALIDATE CONSTRAINT ck_document_versions_extraction_status;

ALTER TABLE document_pages
  ADD CONSTRAINT ck_document_pages_extraction_quality
  CHECK (extraction_quality IN ('good','partial','empty','needs_ocr','failed'))
  NOT VALID;
ALTER TABLE document_pages
  VALIDATE CONSTRAINT ck_document_pages_extraction_quality;
```

```sql
-- downgrade (proposed, local-only; hosted recovery is re-running
-- `upgrade head`, never downgrading — the L1 rule)
ALTER TABLE document_pages
  DROP CONSTRAINT ck_document_pages_extraction_quality;
ALTER TABLE document_versions
  DROP CONSTRAINT ck_document_versions_extraction_status;
ALTER TABLE document_versions
  DROP COLUMN extraction_metadata;
```

### 2.3 The seed-data wrinkle (must be handled in M1, not ignored)

The L3 corpus seeds `document_versions.extraction_status` with
`complete` (4 versions) and `pending` (1 version), and its pages
carry no `extraction_quality` values at all (NULL). Those values are
outside the migration 005 value sets, so a bare CHECK constraint
would fail validation against the seeded dev database.

**Recommended handling:** migration 005's upgrade first remaps the
seed values in the same transaction — `complete → ready`,
`pending → queued` — and sets NULL page qualities to `good` where
the page has text and `empty` where it does not. The remap is a
data migration over synthetic seed rows only, it is written out
explicitly in the migration (no silent `UPDATE` without a comment),
and the M1 tests assert the remapped values on a seeded scratch
database. The corpus fixtures themselves do not change; only the
status labels on their rows do. This keeps the L3 corpus usable as
M1's starting test data (document 07 §3) instead of forcing a
re-seed.

### 2.4 What is deliberately NOT in migration 005

| Considered | Decision (Recommended) | Reason |
|---|---|---|
| A new `ingestion_jobs` table | **No** | The version row's `extraction_status` plus the startup stale-job reset (document 02 §8) covers M1's job state. A jobs table is justified only with a durable queue (post-M1). |
| New indexes | **No** | `ix_document_versions_contract (contract_id, version_number)` and `ix_document_pages_version (document_version_id, page_number)` already exist (verified in `models/tables.py`). M1's queries use exactly those prefixes. |
| `UNIQUE (contract_id, sha256)` | **No** | Would block re-processing a previously failed file with a fixed parser. The duplicate rule is enforced in the service layer with an explicit re-processing path (document 01 §4.1). |
| A `storage_path` column | **No** | `storage_bucket` + `storage_object_key` already identify the object. A filesystem path must never be stored — it leaks deployment layout and breaks the Supabase mapping. |
| `extraction_status` on `contracts` | **No** | `contracts.status` already exists and is the summary. Two status columns would drift. |
| RLS policy changes | **No** | No new table, no new column referenced by any policy, no change to `private.is_member()`. The M1 tests re-run the L1 ten-policy comparison to prove zero drift. |
| Per-page offset columns | **No** | Offsets are per-page by definition in M1 (see §1). M2 decides whether clause spans need stored offsets. |

## 3. Concurrency rule: version numbers (Recommended)

Two simultaneous uploads to the same contract must not both compute
`version_number = max + 1` and collide on the unique constraint.
The ingestion service takes a row lock on the parent contract
(`SELECT ... FOR UPDATE`) inside the upload transaction before
computing the next version number. The loser of a race waits for the
lock instead of failing with a 409. This is a one-line rule with a
targeted test (two concurrent uploads to one contract produce
versions 1 and 2, in order).

## 4. Local vs. hosted (Gate 2) notes

- Migration 005 touches only the `public` schema. It writes nothing
  to `auth`, calls no Supabase-managed function, and needs no
  superuser-only construct. It is hosted-compatible by construction
  (the same standard the L1 guards enforce).
- The `extraction_metadata` JSONB and the CHECK constraints behave
  identically on hosted Supabase PostgreSQL.
- Storage keys (`<version_uuid>.<ext>`) map 1:1 onto Supabase
  Storage object keys in the `pactscope-documents` bucket; no
  database change is needed when the storage backend flips.
- RLS policies are unchanged by 005, but they must still be
  re-verified against the hosted `auth.uid()` implementation before
  any hosted data is used (the standing Gate 2 requirement,
  SECURITY.md §4).

## 5. Retention and deletion for M1 data (Recommended)

- Uploaded M1 test documents are synthetic test data. They follow
  the L3 retention rule for temporary synthetic records: deletable
  after 30 days, baseline corpus fixtures never deleted.
- **No delete endpoint is built in M1.** Deleting a version means
  deleting a database row *and* its stored object, plus deciding
  soft vs. hard delete and the `document.deleted` audit event. That
  is a real design decision (document 09, D-11) and M1 does not
  pre-empt it. In M1, test-upload cleanup is manual (developer
  removes the row and the object) or via the retention script
  extended to cover uploaded test files (document 08, step B1).
- Real client data retention, deletion, legal hold, and data
  residency remain TBD (DATABASE.md §9, PRD OQ-01/OQ-03). Nothing
  in M1 decides them.
## 6. What M1 must not change

- Migrations 001–004 are never edited. (The L1 amendment to 001's
  stub block remains the single founder-approved exception.)
- The ten RLS policies, `private.is_member()`, and
  `private.current_user_id()` are untouched.
- The `auth` schema stub, the local JWT stub, and the Supabase JWT
  verifier are untouched; route wiring of the verifier is a Gate 2
  step, not an M1 step.
- No table is created for clauses, embeddings, analysis runs,
  findings, or graph edges in M1. Those schemas stay as proposals
  in DATABASE.md §4 until M2–M5.
