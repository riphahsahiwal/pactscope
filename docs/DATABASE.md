# Database Design

**Selected direction:** dedicated Supabase PostgreSQL project.  
**Status:** implemented on the local development/test databases —
Alembic is the sole migration authority; migrations 001–010 are
implemented and applied to dev/test (see §7); 34 RLS policies
(see §6). Hosted Supabase is NOT configured (Gate 2 deferred, not
authorised); the schema below is the logical design plus the
implemented deviations recorded per table in §4.

## 1. Database principles

- Every customer-owned record is organization-scoped, directly or through a verified parent relationship.
- Original documents and generated reports are held in private object storage; the database stores opaque object keys and metadata, never public permanent URLs.
- Model outputs are immutable per analysis run.
- Human review decisions are stored separately from model-generated findings.
- Findings and graph relationships must trace to evidence spans in the correct document version.
- Use UUID primary keys and UTC timestamps.
- Use migrations for every schema change.
- Test RLS and backend authorization together; neither is a substitute for the other.
- Keep confidential document content out of audit metadata and application logs.

## 2. Storage and identity choices

| Concern | Direction | Status |
|---|---|---|
| Relational data | Supabase PostgreSQL | Selected direction |
| Authentication | Supabase Auth (`auth.users`) | Selected direction; configuration TBD |
| Vector data | pgvector | Extension available in the local cluster (pgvector 0.6.0, verified M0); no embedding model selected and no vector index implemented — retrieval is keyword-only (M3-A) |
| Full-text search | PostgreSQL FTS (`tsvector` + GIN) | Proposed |
| Original files/reports | Private Supabase Storage bucket or separate private object storage | Local private filesystem storage implemented in M1 (opaque keys, 0600/0700); Supabase Storage still a candidate for the hosted environment |
| Temporary files | Ephemeral worker scratch space | Proposed; delete after processing |
| Graph | Clause relationship rows; NetworkX in memory | Proposed; no separate graph database for MVP |
| Schema migrations | One chosen workflow: Alembic or Supabase CLI migrations | **Alembic selected — sole migration authority** (migrations 001–010, see §7). Do not maintain two histories |
| User identity | Supabase-managed `auth.users` | Do not create a parallel password table |

## 3. Logical entity relationship diagram

```mermaid
erDiagram
  AUTH_USERS ||--o{ ORGANIZATION_MEMBERS : joins
  ORGANIZATIONS ||--o{ ORGANIZATION_MEMBERS : has
  ORGANIZATIONS ||--o{ CONTRACTS : owns
  CONTRACTS ||--o{ DOCUMENT_VERSIONS : versions
  DOCUMENT_VERSIONS ||--o{ DOCUMENT_PAGES : contains
  DOCUMENT_VERSIONS ||--o{ CLAUSES : extracts
  CLAUSES ||--o{ CLAUSE_EMBEDDINGS : embeds
  DOCUMENT_VERSIONS ||--o{ EVIDENCE_SPANS : contains
  CONTRACTS ||--o{ ANALYSIS_RUNS : analyzes
  ANALYSIS_RUNS ||--o{ RISK_FINDINGS : produces
  RISK_FINDINGS ||--o{ FINDING_EVIDENCE : cites
  EVIDENCE_SPANS ||--o{ FINDING_EVIDENCE : referenced_by
  CLAUSES ||--o{ CLAUSE_RELATIONSHIPS : source
  CLAUSES ||--o{ CLAUSE_RELATIONSHIPS : target
  ORGANIZATIONS ||--o{ PLAYBOOKS : owns
  PLAYBOOKS ||--o{ PLAYBOOK_RULES : defines
  RISK_FINDINGS ||--o{ REVIEW_DECISIONS : reviewed
  ORGANIZATIONS ||--o{ AUDIT_EVENTS : records
```

`auth.users` is managed by Supabase Auth. It is referenced by `organization_members` and user/audit fields; do not duplicate its password or token store.

## 4. Proposed tables

Field names are logical proposals. Exact SQL types, enum strategy, deletion behavior, and indexes must be reviewed before migration.

### `organizations`

- `id UUID PK`
- `name TEXT NOT NULL`
- `slug TEXT NOT NULL UNIQUE`
- `settings JSONB NOT NULL DEFAULT '{}'`
- `created_at`, `updated_at TIMESTAMPTZ NOT NULL`

### `organization_members`

- `id UUID PK`
- `organization_id UUID FK -> organizations.id NOT NULL`
- `user_id UUID FK -> auth.users.id NOT NULL`
- `role TEXT CHECK IN ('owner','admin','reviewer','viewer') NOT NULL`
- `created_at TIMESTAMPTZ NOT NULL`
- Unique `(organization_id, user_id)`

### `contracts`

- `id UUID PK`
- `organization_id UUID FK -> organizations.id NOT NULL`
- `title TEXT NOT NULL`
- `contract_type TEXT` — initial values may include `nda`, `service_agreement`, `vendor_supply`, `other`, `unknown`
- `counterparty_name TEXT NULL` — sensitive; access-controlled
- `governing_law TEXT NULL` — extracted/user-specified text, not a legal conclusion
- `status TEXT CHECK` — e.g. `draft`, `uploaded`, `processing`, `ready`, `failed`, `archived`
- `created_by UUID FK -> auth.users.id`
- `created_at`, `updated_at TIMESTAMPTZ NOT NULL`
- Optional `deleted_at TIMESTAMPTZ` only after deletion semantics are approved

### `document_versions`

- `id UUID PK`
- `contract_id UUID FK -> contracts.id NOT NULL`
- `version_number INTEGER NOT NULL`
- `original_filename TEXT` — metadata only; never use as storage path
- `storage_bucket TEXT NOT NULL`
- `storage_object_key TEXT NOT NULL`
- `mime_type TEXT NOT NULL`
- `file_size_bytes BIGINT CHECK (file_size_bytes > 0)`
- `sha256 CHAR(64) NOT NULL`
- `page_count INTEGER NULL`
- `extraction_status TEXT` — CHECK `queued`/`processing`/`ready`/`partial`/`failed` (migration 005, M1)
- `extraction_metadata JSONB NOT NULL DEFAULT '{}'` — pipeline version, parser name + version, duration, warning counts, error code (migration 005, M1)
- `created_by UUID FK -> auth.users.id`
- `created_at TIMESTAMPTZ NOT NULL`
- Unique `(contract_id, version_number)` and `(storage_bucket, storage_object_key)`

### `document_pages`

- `id UUID PK`
- `document_version_id UUID FK -> document_versions.id NOT NULL`
- `page_number INTEGER CHECK (page_number > 0)`
- `text_content TEXT`
- `extraction_quality TEXT` — CHECK `good`/`partial`/`empty`/`needs_ocr`/`failed` (migration 005, M1)
- `metadata JSONB` — extraction warnings/positions; do not place secrets here
- Unique `(document_version_id, page_number)`

### `clauses`

- `id UUID PK`
- `document_version_id UUID FK -> document_versions.id NOT NULL`
- `parent_clause_id UUID NULL FK -> clauses.id`
- `clause_number TEXT NULL`
- `heading TEXT NULL`
- `clause_type TEXT NULL`
- `text_content TEXT NOT NULL`
- `start_page INTEGER`, `end_page INTEGER`
- `start_char INTEGER NULL`, `end_char INTEGER NULL` — offset coordinate system **defined and implemented in M2-A** (`docs/m2/01`): version-level concatenated text, `document_pages` joined in page order with a single `"\n"` separator; `join_pages()` is the single source of truth; clause `text_content` equals `concatenated[start_char:end_char]` exactly. DOCX: one page row, offsets within the single flowing text; no pagination invented.
- `ordinal INTEGER NOT NULL`
- `classification_confidence TEXT NULL` — CHECK `high`/`medium`/`low` (migration 007, M2-A). **Deviation from this proposal recorded:** the proposal sketched `REAL NULL`; the implemented column is a TEXT label — a deterministic uncertainty score, never a probability (RULES.md §7).
- `classifier_version TEXT NULL` — e.g. `m2a-rules-2` (M2-A)
- `secondary_candidate TEXT NULL` — CHECK over the same 21-label taxonomy list as `clause_type` (migration 010, M3-C-R1, X-03 Option A, 2026-11-21; `docs/m3/34-m3c-r1-x03-persistence.md`): the classifier's runner-up label (tie / close contest / subject-test override), populated at persist time from `SegmentedClause.secondary_candidate` and NOTHING else. Valid ONLY under the row's `classifier_version` (no second version column — a rival from `m2c-rules-2` may not be the rival under `m2c-rules-3`); re-segmentation overwrites it, never merges it (rows are deleted and re-inserted, so a vanished rival becomes NULL). NULL means "no rival recorded" (every pre-R1 row) or "the classifier produced no rival" — never "classification proven unambiguous", and never fabricated. Set ONLY by the server-side persist path (`clause_service.validate_secondary_candidates` fails the whole operation before the transaction when a rival falls outside the taxonomy); no API input accepts it. A model artefact, not evidence — never shown as a finding on its own. No backfill.
- `created_at TIMESTAMPTZ NOT NULL`
- Unique `(document_version_id, ordinal)`; CHECKs for page/offset ranges; indexes `(document_version_id, ordinal)` and `(document_version_id, clause_type)`; RLS enabled with SELECT/INSERT/DELETE policies via `private.is_member` (migration 007, M2-A; no UPDATE policy — re-segmentation deletes + re-inserts in one transaction). **Implemented and applied** to the local dev/test databases (2026-11-18, founder-authorized M2-A); verified on a seeded scratch DB first (policy set 14 → 17 with zero drift on the old fourteen, upgrade/downgrade/upgrade round-trip, member/non-member writes).
- **Parent invariant (M2-B, 2026-11-19, `docs/m2/01` §13; enforced in the database by migration 008, M3-A, 2026-11-19):** a clause's `parent_clause_id`, when set, must resolve to a clause row in the SAME `document_version` (same contract, same tenant). Enforced at TWO layers: the service layer — `clause_service.validate_parent_links`, called by `segment_version` before commit, the only write path for clause rows; a violation raises a generic 422 and rolls the whole operation back — and the database layer (migration 008): the same-version composite FK `(document_version_id, parent_clause_id)` REFERENCES `clauses (document_version_id, id)` (DEFERRABLE INITIALLY DEFERRED, replacing 007's existence-only self-FK), the self-parent CHECK (`parent_clause_id IS NULL OR parent_clause_id <> id`), and the deferred constraint trigger `trg_clauses_parent_acyclic` with a recursive ancestor walk (plain invoker-rights function, not SECURITY DEFINER, so RLS applies to its reads; a cross-tenant parent is rejected by the FK, whose check bypasses RLS). Direct app-role SQL is now rejected for every invalid parent shape (cross-version, cross-contract, cross-tenant, nonexistent parent, self-parent, 2-cycle, 3-cycle — battery in `backend/tests/integration/test_migration_008.py`); the M2-C residual pins in `test_parent_clause_invariant.py` were inverted when 008 landed. The upgrade refuses invalid existing data loudly (pre-checks raise before any DDL; never repairs or deletes). Residual, stated explicitly: no DB constraint binds a superuser — a superuser can disable or drop the trigger (and the FK); a superuser's accidental bad write fails while they stand. No runtime detector exists; the audit queries in `docs/m2/01` §13 (cross-version parents, self-parents, cycles via a recursive walk) find every violation class. Full detail in `docs/m3/02-database-parent-integrity.md`.

### `clause_embeddings`

- `id UUID PK`
- `clause_id UUID FK -> clauses.id NOT NULL`
- `embedding_model TEXT NOT NULL`
- `embedding_dimension INTEGER NOT NULL`
- `embedding VECTOR(n)` — `n` fixed to the selected model's dimension in the chosen schema design
- `created_at TIMESTAMPTZ NOT NULL`
- Unique `(clause_id, embedding_model)`
- Choose vector index/operator class after benchmark. Do not mix incompatible dimensions/models in one vector column without an explicit schema strategy.

### `analysis_runs`

- `id UUID PK`
- `contract_id UUID FK -> contracts.id NOT NULL`
- `document_version_id UUID FK -> document_versions.id NOT NULL`
- `status TEXT CHECK IN ('queued','running','completed','failed','cancelled')`
- `pipeline_version TEXT NOT NULL`
- `configuration JSONB NOT NULL`
- `model_manifest JSONB NOT NULL` — model, prompt/template, rule, embedding, and retrieval versions
- `started_at`, `completed_at TIMESTAMPTZ NULL`
- `error_code TEXT NULL` — no raw document text or secrets
- `created_by UUID FK -> auth.users.id`
- `created_at TIMESTAMPTZ NOT NULL`

**Implemented in M3-B (migration 009, 2026-11-20; full detail in
`docs/m3/10-m3b-schema.md`):** `id`, `document_version_id` (ON DELETE
CASCADE), `contract_id` (ON DELETE CASCADE), `status` (DEFAULT
`'queued'`), `error_code`, `model_manifest` (content enforced by the
service layer — rule/classifier/taxonomy/rubric/verifier versions,
document + page-text hashes, run purpose, D-10 record, playbook
choice; see design §8.1.6), `input_fingerprint` TEXT NOT NULL (the
deterministic fingerprint of the run inputs; partial unique index on
`(document_version_id, input_fingerprint) WHERE status =
'completed'` — two completed runs with identical inputs cannot both
exist, a failed run may be retried), `created_at`, `completed_at`.
**Not implemented:** `pipeline_version`, `configuration`,
`started_at`, `created_by` — pipeline identity lives in
`model_manifest` and the actor is recorded in audit events. RLS
enabled; SELECT/INSERT/DELETE plus the narrow UPDATE policy for
status transitions only (USING `status IN ('queued','running')` +
membership, WITH CHECK `status IN ('running','completed','failed',
'cancelled')`); grants to `pactscope_app`. Indexes
`(document_version_id, created_at)` + the partial unique index.

### `clause_relationships`

- `id UUID PK`
- `analysis_run_id UUID FK -> analysis_runs.id NOT NULL`
- `source_clause_id UUID FK -> clauses.id NOT NULL`
- `target_clause_id UUID FK -> clauses.id NOT NULL`
- `relationship_type TEXT NOT NULL` — candidate taxonomy: `references`, `defines`, `modifies`, `overrides`, `exception`, `survival`, `depends_on`, `potential_conflict`, `same_obligation`, `potentially_limits`
- `directional BOOLEAN NOT NULL DEFAULT false`
- `rationale TEXT NOT NULL`
- `confidence REAL NULL` — not a probability unless calibrated
- `status TEXT CHECK IN ('proposed','accepted','rejected','uncertain')`
- `created_at TIMESTAMPTZ NOT NULL`
- Check `source_clause_id <> target_clause_id`; unique `(analysis_run_id, source_clause_id, target_clause_id, relationship_type)`

### `risk_findings`

- `id UUID PK`
- `analysis_run_id UUID FK -> analysis_runs.id NOT NULL`
- `contract_id UUID FK -> contracts.id NOT NULL`
- `primary_clause_id UUID NULL FK -> clauses.id`
- `risk_category TEXT NOT NULL`
- `severity TEXT CHECK IN ('informational','low','medium','high','critical','unrated')`
- `title TEXT NOT NULL`
- `explanation TEXT NOT NULL`
- `suggested_review_question TEXT NULL`
- `confidence REAL NULL` — uncertainty score unless calibration proves probability interpretation
- `source_method TEXT` — e.g. `rule`, `classifier`, `retrieval`, `model`, `graph`
- `review_status TEXT CHECK IN ('unreviewed','accepted','rejected','edited','uncertain')`
- `created_at TIMESTAMPTZ NOT NULL`

**Implemented in M3-B (migration 009, 2026-11-20; full detail in
`docs/m3/10-m3b-schema.md`):** all of the above plus the design §8.1.1
additive columns — `document_version_id` UUID NOT NULL FK (ON DELETE
CASCADE), `rule_id` / `rule_version` / `taxonomy_version` /
`rubric_version` / `classifier_version` TEXT NOT NULL,
`severity_rationale` TEXT NOT NULL, `candidate_status` TEXT NOT NULL
DEFAULT `'proposed'` (CHECK in `proposed`/`verified`/`rejected`/
`uncertain`/`stale`/`invalidated` — the last three states except
`proposed` are unreachable in M3-B, forward compatibility with M5),
`invalidation_reason` TEXT NULL (CHECK in `RESEGMENTED`/
`BOUNDARY_CHANGED`/`CLASSIFIER_VERSION_CHANGED`/`CLAUSE_REMOVED`/
`CLAUSE_RETYPE`, set iff `candidate_status = 'stale'` by table
CHECK), `evidence_verification_status` TEXT NOT NULL DEFAULT
`'verified'` (CHECK in `verified`/`failed`/`needs_review` — a
persisted candidate is always `'verified'` at persistence).
**Deviations from this proposal recorded:** `confidence` is a TEXT
label (`high`/`medium`/`low`), NOT NULL, DEFINED as the primary
source clause's `classification_confidence` at run time — a
deterministic uncertainty label, never a probability (same
deviation as `clauses`, migration 007). FK delete behaviour:
run/contract/version CASCADE; `primary_clause_id` ON DELETE SET
NULL (re-segmentation nulls the link; the finding survives as stale
history). No DB unique constraint on candidates (duplicate handling
is a service-layer rule the DB cannot express — see `docs/m3/10`
§4). RLS enabled; SELECT/INSERT/DELETE plus the narrow UPDATE
policy for the invalidation path only (USING `candidate_status =
'proposed'` + membership, WITH CHECK `candidate_status IN
('stale','invalidated')` + the stale/reason tie); grants to
`pactscope_app`. Indexes `(analysis_run_id, severity, review_status)`,
`(contract_id, candidate_status)`, `(rule_id, rule_version)`.

### `evidence_spans`

- `id UUID PK`
- `document_version_id UUID FK -> document_versions.id NOT NULL`
- `clause_id UUID NULL FK -> clauses.id`
- `page_number INTEGER NOT NULL`
- `start_char INTEGER NULL`, `end_char INTEGER NULL`
- `quoted_text TEXT NOT NULL`
- `source_kind TEXT` — e.g. `extracted_text`, `reviewer_annotation`
- `verification_status TEXT CHECK IN ('verified','failed','needs_review')`
- `created_at TIMESTAMPTZ NOT NULL`

**Implemented in M3-B (migration 009, 2026-11-20; full detail in
`docs/m3/10-m3b-schema.md`):** all of the above plus the design §8.1.2
additive columns — `end_page` INTEGER NOT NULL (both pages are 1 for
DOCX, diverging from design §4.1's "NULL for DOCX"),
`verifier_version` TEXT NOT NULL, `verified_at` TIMESTAMPTZ NOT NULL,
`reconstruction_hash` CHAR(64) NULL, `rule_id` TEXT NULL.
**Deviations from this proposal recorded:** `start_char` /
`end_char` are NOT NULL (a span always names its offsets); CHECKs
`page_number > 0`, `end_page >= page_number`, `start_char >= 0`,
`end_char > start_char` (mirroring migration 007); `source_kind`
NOT NULL DEFAULT `'clause_span'` with a CHECK in (`clause_span`,
`extracted_text`, `reviewer_annotation`) — the first is the M3-B
value, the other two are this proposal's vocabulary, retained as
allowed values. FK delete behaviour: version CASCADE; `clause_id`
ON DELETE SET NULL (re-segmentation nulls the link; the span keeps
its offsets + quoted text as the historical record). RLS enabled;
SELECT/INSERT/DELETE (no UPDATE — spans are immutable); grants to
`pactscope_app`. Index `(document_version_id, clause_id)`.

### `finding_evidence`

- `finding_id UUID FK -> risk_findings.id NOT NULL`
- `evidence_span_id UUID FK -> evidence_spans.id NOT NULL`
- `evidence_role TEXT NULL`
- Composite primary key `(finding_id, evidence_span_id)`

**Implemented in M3-B (migration 009, 2026-11-20; full detail in
`docs/m3/10-m3b-schema.md`):** as proposed, with both FKs ON DELETE
CASCADE and `evidence_role` CHECK in (`supporting_span`,
`absence`, `combination_span`) per design §8.1.3 — `absence` is
dormant in M3-B. RLS enabled; SELECT/INSERT/DELETE via the finding
→ contract join (no UPDATE — join rows are immutable); grants to
`pactscope_app`. Index on `evidence_span_id`.

### `risk_rule_outcomes` (NEW in M3-B — no §4 proposal existed)

**Implemented in M3-B (migration 009, 2026-11-20; exactly per
design §8.1.5, full detail in `docs/m3/10-m3b-schema.md`):** `id`
UUID PK; `analysis_run_id` UUID NOT NULL FK (ON DELETE CASCADE);
`document_version_id` UUID NOT NULL FK (ON DELETE CASCADE);
`rule_id` / `rule_version` TEXT NOT NULL; `clause_id` UUID NULL FK
(ON DELETE SET NULL); `outcome` TEXT NOT NULL CHECK in
(`candidate`, `abstained`, `rejected_verification`);
`finding_id` UUID NULL FK (ON DELETE CASCADE); `candidate_category`
TEXT NOT NULL; `abstention_reason` TEXT NULL (A-01…A-07 code plus
sub-code); `verification_failure_code` TEXT NULL; `created_at`.
CHECKs: `finding_id` set iff `outcome = 'candidate'`;
`abstention_reason` set iff `outcome = 'abstained'`;
`verification_failure_code` set iff `outcome =
'rejected_verification'`. No contract text in any column
(content-free by construction). RLS enabled; SELECT/INSERT/DELETE
(no UPDATE — outcomes are immutable run records); grants to
`pactscope_app`. Indexes `(analysis_run_id, rule_id)`,
`(analysis_run_id, outcome)`, `(document_version_id, rule_id)`.

### `review_decisions`

- `id UUID PK`
- `finding_id UUID FK -> risk_findings.id NOT NULL`
- `reviewer_user_id UUID FK -> auth.users.id NOT NULL`
- `decision TEXT CHECK IN ('accept','reject','edit','uncertain')`
- `reviewer_note TEXT NULL`
- `previous_status TEXT NULL`
- `created_at TIMESTAMPTZ NOT NULL`

Treat decisions as append-only history. If the product allows editing a prior decision, write a new event rather than deleting the old record.

**NOT created in M3-B (founder §8; see `docs/m3/10-m3b-schema.md`
§2):** no approval/rejection decisions exist in M3-B, so
migration 009 does not create this table and no decision rows can
exist. It arrives with M5, together with the decisions API. The
`review_status` column on `risk_findings` stays `'unreviewed'` in
M3-B.

### `playbooks` and `playbook_rules` (deferred feature)

- `playbooks`: `id`, `organization_id`, `name`, `contract_type`, `version`, `is_active`, timestamps.
- `playbook_rules`: `id`, `playbook_id`, `rule_key`, `description`, `rule_config JSONB`, `severity_default`, `enabled`.
- Rules must be versioned; do not silently change the meaning of prior analysis runs.

### `audit_events`

- `id UUID PK`
- `organization_id UUID NOT NULL`
- `actor_user_id UUID NULL FK -> auth.users.id`
- `event_type TEXT NOT NULL`
- `resource_type TEXT NULL`
- `resource_id UUID NULL`
- `metadata JSONB` — allowlisted metadata only; no contract body, excerpts, secrets, tokens, or signed URLs
- `created_at TIMESTAMPTZ NOT NULL`

## 5. Indexes and integrity constraints

Candidate indexes to confirm with query plans:

- `contracts(organization_id, status, updated_at DESC)`
- `document_versions(contract_id, version_number DESC)`
- `document_pages(document_version_id, page_number)`
- `clauses(document_version_id, ordinal)` and `clauses(document_version_id, clause_type)`
- GIN index for PostgreSQL full-text search where implemented
- `risk_findings(analysis_run_id, severity, review_status)`
- `evidence_spans(document_version_id, page_number)`
- `clause_relationships(analysis_run_id, source_clause_id, target_clause_id)`
- Vector index selected after measuring corpus size and retrieval behavior

Use foreign keys and check constraints for valid page/offset ranges, severity/status values, and source/target relationships. Prefer restrictive deletion behavior until retention and cascade semantics are approved.

## 6. Tenant isolation and RLS

- Enable RLS on every table exposed through Supabase client APIs.
- Policies derive membership from the SECURITY DEFINER
  `private.is_member()` helper (migration 004), which reads
  membership via `auth.uid()` and `organization_members`. No policy
  may call `auth.uid()` directly: on hosted Supabase the app role
  cannot execute it (42501, no `USAGE` on the `auth` schema).
- Users must not read or mutate another organization's contracts, versions, pages, clauses, embeddings, findings, graph edges, reports, or storage objects.
- Fourteen policies as of M1 (migration 006, 2026-11-18): the original
  ten plus `document_versions_insert`, `document_versions_update`,
  `document_pages_insert`, `document_pages_delete` — the M1 write
  paths. Without them the app role could SELECT versions/pages but
  not write them (an UPDATE matched zero rows). No version DELETE or
  page UPDATE policy exists: the application never deletes a version
  (retention is a superuser script) and never updates a page row (a
  retry deletes and re-inserts).
- **Seventeen policies as of M2-A (migration 007, 2026-11-18):** the
  fourteen above plus `clauses_select`, `clauses_insert`,
  `clauses_delete` — the clause write paths, all using the same
  `private.is_member` predicate via the version→contract join. No
  clause UPDATE policy exists: re-segmentation deletes and re-inserts
  in one transaction, so UPDATE is never needed.
- **Parent invariant (M2-B, 2026-11-19, `docs/m2/01` §13; database-enforced by migration 008, M3-A, 2026-11-19):** enforced in the service layer (`clause_service.validate_parent_links`) AND in the database (same-version composite FK, self-parent CHECK, deferred acyclic trigger) — RLS alone cannot express "parent row is in the same version", and service validation alone does not bind direct database writers. No policy was added, removed, or changed by 008: the policy set stays seventeen, verified byte-identical. The M2-C residual (direct app-role SQL could insert a cross-version parent and a self-parent; a superuser UPDATE could create a 2-cycle) is CLOSED for every non-superuser writer; the superuser caveat remains (a superuser can disable or drop the trigger). Detection is by the audit queries in `docs/m2/01` §13; no runtime detector exists. Full detail in §4 and `docs/m3/02-database-parent-integrity.md`.
- **Thirty-four policies as of M3-B (migration 009, 2026-11-20):** the seventeen above plus seventeen new ones on the five risk tables (`docs/m3/10-m3b-schema.md` §5) — SELECT/INSERT/DELETE on all five, plus two narrow UPDATE policies: `risk_findings_update` (USING `candidate_status = 'proposed'` + membership, WITH CHECK `candidate_status IN ('stale','invalidated')` + the stale/reason tie) for the invalidation path, and `analysis_runs_update` (USING `status IN ('queued','running')` + membership, WITH CHECK `status IN ('running','completed','failed','cancelled')`) for run-status transitions. Every policy calls `private.is_member` (the UPDATE policies carry the membership predicate in their USING clause — a status-only USING would have let any member update any tenant's row; caught by the migration's own fail-closed verification). No UPDATE policy on `evidence_spans`, `finding_evidence`, or `risk_rule_outcomes` (immutable). **Residual, stated honestly:** RLS cannot compare OLD vs NEW column values, so neither narrow policy can prevent an UPDATE that also changes other columns in the same statement — the service layer is the only writer and its functions update only the columns they own (tested); a compromised app-role session could change more, which is the same trust-boundary residual as everywhere else (`pactscope_app` is the trust boundary). Full detail in `docs/m3/10` §5 and `docs/SECURITY.md`.
- **Still thirty-four policies as of M3-C-R1 (migration 010, 2026-11-21):** migration 010 adds only the nullable `secondary_candidate` column + taxonomy CHECK to `clauses` (X-03 Option A, `docs/m3/34-m3c-r1-x03-persistence.md`) — no policy added, removed, or changed; the column rides the existing `clauses_select` / `clauses_insert` / `clauses_delete` policies (grants are table-level, so no new grant was needed). Verified byte-identical before/after on scratch, dev, and test; member/non-member and cross-tenant behaviour for the new column proven as the app role.
- Backend service-role access bypasses RLS. Keep its key only in server/worker secrets and enforce tenant authorization in the application layer for every operation.
- Storage bucket policies must scope objects to authorized organization resources.
- Add negative tests for cross-tenant reads, writes, updates, deletes, and downloads for every resource family.

## 7. Migrations and schema ownership

Alembic was selected as the sole schema migration authority before
the first migration (Supabase CLI migrations were not adopted).

Do not operate both as competing migration histories. Commit migration files. Never manually change a production schema without a corresponding migration. Test clean database creation and forward upgrades in CI. Prefer forward fixes; destructive rollback requires backup and explicit review.

Migration 005 (M1: `extraction_metadata` JSONB on
`document_versions` plus CHECK constraints on the extraction
status/quality value sets; seed labels remapped `complete → ready`,
`pending → queued`) and migration 006 (M1: the four RLS write
policies above) are **implemented and applied** to the local dev/test
databases (2026-11-18, founder-authorized M1). Both were verified
against seeded scratch databases first (remap asserted, ten/fourteen
policy sets compared with zero drift, upgrade/downgrade/upgrade
round-trips). Migration 007 (M2-A: `clauses` table + three RLS
policies, see §4) is **implemented and applied** the same way
(2026-11-18, founder-authorized M2-A; scratch-verified first, policy
set 14 → 17 with zero drift on the old fourteen). Migration 008 (M3-A: same-version composite FK + self-parent CHECK + deferred acyclic trigger for the parent invariant, see §4) is **implemented and applied** the same way (2026-11-19, founder-authorized M3-A; scratch-verified first — 16/16 invalid/valid-fixture battery, policy set 17 → 17 byte-identical, upgrade/downgrade/upgrade round-trip). Migration 009 (M3-B: the five risk tables `analysis_runs`, `risk_findings`, `evidence_spans`, `finding_evidence`, `risk_rule_outcomes` + seventeen RLS policies, see §4/§6) is **implemented and applied** the same way (2026-11-20, founder-authorized M3-B; scratch-verified first — policy set 17 → 34 with zero drift on the old seventeen, member/non-member writes as the app role, CHECK rejection battery, clause-delete nulls-links battery, version-delete cascade battery, run-idempotency partial-index battery, §8.4 audit queries, upgrade/downgrade/upgrade round-trip, seeded dev data byte-identical; full detail in `docs/m3/10-m3b-schema.md`). Migration 010 (M3-C-R1: nullable `secondary_candidate` column + taxonomy CHECK on `clauses`, X-03 Option A, see §4/§6) is **implemented and applied** the same way (2026-11-21; scratch-verified first — policy set 34 → 34 with zero drift, CHECK rejection battery, member/non-member writes as the app role, upgrade/downgrade/upgrade round-trip, seeded 009 data byte-identical with all rivals NULL, persistence/lifecycle battery; full detail in `docs/m3/34-m3c-r1-x03-persistence.md`). Alembic is the sole migration authority.

## 8. Concurrency and analysis history

- MVP is online-only; no offline client database/sync is specified.
- Keep analysis runs immutable; create a new run for changed model/rules/configuration.
- Prevent accidental duplicate active jobs for the same document version/configuration where appropriate.
- Use optimistic concurrency for mutable metadata/playbook settings.
- Preserve conflicting reviewer decisions as separate history entries rather than silently overwriting another reviewer's action.

## 9. Retention, deletion, backups, and privacy

Retention duration, legal hold, account/organization deletion, backup retention, and data residency for **real client data** are **TBD**. Before real client use:

- define retention by data class (original files, extracted text, derived findings, reports, audit events, logs, backups);
- implement authorized deletion of database rows and object-storage keys;
- define legal-hold exceptions and document them;
- account for backups and their expiry;
- preserve only non-content audit metadata needed to record deletion;
- verify provider backup/restore capabilities and data region;
- perform and document a restore drill;
- obtain appropriate privacy/legal review for intended markets.

**Local synthetic data (Phase L3, 2026-11-18) — decided and implemented:**

- Baseline seed fixtures (dev seed + synthetic corpus) are preserved
  forever; retention never deletes a baseline record.
- Temporary synthetic test records older than 30 days are deleted by
  `scripts/retention.py` (dry-run by default; `--apply` to delete).
  Cleanup runs only against a PactScope database (name pattern + live
  schema-marker probe) and can never touch PayableFix or CaseThread.
- Local backups live in `backups/` (gitignored), at most 30 days and
  10 files, each verified immediately (`pg_restore --list` + SHA-256
  manifest). No credential ever appears in a backup report or log.
- The local restore drill covers three domains separately: (A) the
  application database via `pg_dump` into a scratch database,
  (B) local authentication recreated from the seed sources (the drill
  deletes the restored copy's auth users first, proving the
  recreation path — the hosted equivalent, where Auth is not in a
  dump), and (C) the corpus fixture files verified by SHA-256.
  This is a local equivalent only; it does not establish recovery of
  real Supabase Auth or Storage.

## 10. Seed data

Use synthetic organizations, users, and contracts only. Seed taxonomy/risk/relationship definitions only after the initial schema is approved. Never seed actual client contracts, secrets, production identities, or restricted dataset content. Keep seed scripts idempotent and development-only.

**Synthetic corpus (Phase L3, 2026-11-18):** `backend/app/seed/corpus.py`
defines 3 synthetic organisations, 4 synthetic users, and 3 contracts
— an NDA (3 pages, 2 versions), a master services agreement (5 pages,
1 version), a supply agreement (4 pages, 2 versions) — 19 pages in
total, with document versions (page counts, SHA-256, file sizes,
statuses) and 11 audit events. Page texts live in
`backend/app/seed/corpus_texts.py` (single source of truth, every page
headed with the synthetic notice); the fixture files under
`backend/app/seed/fixtures/` and `manifest.json` are materialised from
them by `scripts/seed-corpus.py generate` and verified by SHA-256
before seeding. Record ids are deterministic (`uuid5` over a fixed
namespace), so seeding is idempotent. No upload, extraction, clause
classification, or risk analysis is implemented in L3.
