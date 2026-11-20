# M3-B Schema — Risk Tables and Migration 009

**Status:** IMPLEMENTED (migration 009, `009_m3b_risk_findings`),
applied to the local dev and test databases 2026-11-20. Nothing is
committed yet — the coordinator commits. No rule, service, API,
frontend, or dataset code exists because of this document; this
workstream owns the schema only.

**Plain-English summary.** Five new tables hold one risk-analysis
run and everything it produces: the run record (`analysis_runs`),
the review prompts it proposes (`risk_findings`), the exact text
spans that prove each prompt (`evidence_spans`), the links between
prompts and spans (`finding_evidence`), and a content-free record
of every rule outcome including abstentions (`risk_rule_outcomes`).
A finding is never silently moved to new text: when a document is
re-segmented, the old clause rows are deleted, the finding's
clause links null out, and the finding stays behind as stale
history. Row-level security lets a member of the owning
organisation read and write only their own organisation's rows,
and lets almost nothing be updated after it is written — the two
exceptions are the run's status (queued → running → finished) and
a finding's move to stale, each through a narrow policy the
database itself enforces. Human review decisions are NOT stored
here: there is no `review_decisions` table in M3-B.

**Sources.** Design: `docs/m3/07-m3b-risk-design.md` §8 (proposed
tables + migration plan + audit queries), §6 (persistence gate),
§7 (lifecycle), §4.1–§4.2 (evidence shape). Base proposals:
`docs/DATABASE.md` §4–§7. Patterns: `docs/m2/01` §8 (migration
007 scratch verification) and §13 (service-layer validation
precedent); migrations 007 and 008. Models:
`backend/app/models/tables.py`.

## 1. The six pre-migration checks (founder §4)

Done in order, before migration 009 was applied to dev/test.
Evidence for each is in this section; the tests that prove checks
4–6 live in `backend/tests/integration/test_migration_009.py` and
`test_migration_009_rls.py`.

### Check 1 — Final schema against the migration-008 head

`alembic heads` on a scratch database reported a single head,
`008_m3a_parent_integrity`. Migration 009's `down_revision` is
`008_m3a_parent_integrity`; the migration refuses to run unless
the pre-upgrade policy set is exactly the seventeen-policy set
(`_verify_policies` raises otherwise). The dev database was at
008 and the test database was at 008 before 009 was applied
(the test database reached 009 first only because the pytest
session fixture runs `upgrade head`).

### Check 2 — Foreign keys, delete behaviour, uniqueness, tenant ownership, status transitions

The full decision table is §3 (FKs), §4 (CHECKs/uniqueness) and
§5 (RLS/status transitions). The fixed decisions, as authorised:

- Version/contract/run FKs are ON DELETE CASCADE; clause FKs are
  ON DELETE SET NULL (§3). The one asymmetry is deliberate:
  deleting a version is a retention act and takes its findings
  with it, while deleting a clause is a re-segmentation act and
  must leave the finding standing as stale history.
- Tenant ownership is by the `contract_id` join on every table,
  or the version → contract join where there is no direct
  `contract_id` (§5). No table reaches the organisation any
  other way.
- Status transitions are closed sets enforced twice: a table
  CHECK on the value set, and a narrow UPDATE policy on the
  only two mutable transitions (§5). Every other status change
  is impossible for the app role — it either matches zero rows
  (USING fails) or raises an RLS violation (WITH CHECK fails).

### Check 3 — Historical findings retained as stale, never exposed as current

Three mechanisms, all in the schema so any future reader can use
them without trusting the service:

- `risk_findings.candidate_status` (CHECK §4) carries `stale`
  and `invalidated` alongside `proposed`; `invalidation_reason`
  is set if and only if the status is `stale` (table CHECK).
- The indexes make the distinction queryable: the current-
  findings list is `WHERE candidate_status NOT IN
  ('stale', 'invalidated')` on the `(contract_id,
  candidate_status)` index; the run's findings are on
  `(analysis_run_id, severity, review_status)`.
- The read-path default (exclude stale/invalidated) belongs to
  the API workstream; this workstream's job was the columns,
  CHECKs, and indexes that make the distinction true in the
  database. A `stale` finding's evidence spans are retained
  unchanged (offsets + quoted text), so the historical record
  shows exactly what was verified at the time.

### Check 4 — RLS policies against the least-privilege app role

All policy checks run as `pactscope_app`, never superuser
(except the scratch-DB setup itself and the §8.4 audit queries,
which are superuser by design — §7). Proved by the RLS test file:
member INSERT/SELECT/DELETE succeeds on all five tables,
non-member INSERT raises an RLS violation, non-member SELECT
returns zero rows, non-member DELETE affects zero rows, and
cross-tenant isolation holds across all five tables. The
migration itself verifies the policy set fail-closed (§6).

### Check 5 — Upgrade/downgrade behaviour on scratch databases

Upgrade 008 → 009, downgrade 009 → 008, re-upgrade 008 → 009,
on scratch databases (`test_009_upgrade_downgrade_upgrade_
round_trip`). Downgrade drops the seventeen new policies and
the five tables in reverse dependency order and restores the
seventeen-policy set; re-upgrade restores all thirty-four.
Downgrade is local-only and deliberately does not preserve data
(hosted recovery is by re-running `upgrade head`, the L1 rule).

### Check 6 — Extraction and segmentation workflows unaffected

- Seeded dev data byte-identical after migration: before
  applying 009 to dev, the dev database held 4 organisations,
  5 memberships, 201 contracts, 117 versions, 312 pages, 909
  clauses, 653 audit events; after 009 the counts are identical
  and the MD5 hashes of the version rows and the clause rows
  are unchanged (`bc345143e01c7024dc074c4f2a64cad3`,
  `f3c8f11dd31f55a3bf7ded0a1a0ee43d`). The five new tables are
  empty on dev.
- Regression suites against the migrated test database, one
  serial run, JUnit counts from the XML (never the piped
  summary): **71 passed / 0 failed / 0 skipped** across
  `test_migration_compatibility`,
  `test_clauses`, `test_parent_clause_invariant`,
  `test_evidence_verifier`, `test_migration_005`,
  `test_migration_006`, `test_migration_007`,
  `test_migration_008`, `test_migration_009`,
  `test_migration_009_rls` — including the 12 new 009 tests.
- Two pre-existing test files needed a mechanical head-move
  update to stay green, and it is recorded here rather than
  hidden: `test_migration_compatibility.py` asserted the chain
  head was `008_m3a_parent_integrity` in five places ("head is
  008 since M3-A") — updated to `009_m3b_risk_findings` ("head
  is 009 since M3-B"); `test_migration_008.py` ran three tests
  with `upgrade head` and asserted the 008 state — those three
  now pin `008_m3a_parent_integrity` explicitly, because they
  verify the 008 state, not head. This is the same head-move
  discipline M3-A applied when 008 landed. No test logic
  changed; no other file was touched for the regression.

## 2. The five tables

Migration `009_m3b_risk_findings`
(`backend/migrations/versions/009_m3b_risk_findings.py`),
models in `backend/app/models/tables.py`. All five tables are
NEW — `risk_findings` and the rest were DATABASE.md §4 proposals
only, never implemented. No other table is created or altered.

### `analysis_runs`

One risk-analysis run over a document version. Runs are
immutable records: a re-run creates a new run.

| Column | Type / constraint |
|---|---|
| `id` | UUID PK, default `gen_random_uuid()` |
| `document_version_id` | UUID NOT NULL FK → `document_versions.id`, ON DELETE CASCADE |
| `contract_id` | UUID NOT NULL FK → `contracts.id`, ON DELETE CASCADE (the RLS join path) |
| `status` | TEXT NOT NULL DEFAULT `'queued'`, CHECK in (`queued`, `running`, `completed`, `failed`, `cancelled`) |
| `error_code` | TEXT NULL (no raw document text or secrets; `DATA_INTEGRITY` is the §6.3 halt code) |
| `model_manifest` | JSONB NOT NULL (content enforced by the service layer, not a DB CHECK — §4) |
| `input_fingerprint` | TEXT NOT NULL (deterministic fingerprint of the run inputs; the service computes it, the column stores it) |
| `created_at` | TIMESTAMPTZ NOT NULL DEFAULT `now()` |
| `completed_at` | TIMESTAMPTZ NULL |

Indexes: partial unique `(document_version_id,
input_fingerprint) WHERE status = 'completed'` (run
idempotency — §4); `(document_version_id, created_at)`.

### `risk_findings`

One deterministic risk candidate — a review prompt, not a
verdict.

| Column | Type / constraint |
|---|---|
| `id` | UUID PK |
| `analysis_run_id` | UUID NOT NULL FK → `analysis_runs.id`, ON DELETE CASCADE |
| `contract_id` | UUID NOT NULL FK → `contracts.id`, ON DELETE CASCADE |
| `document_version_id` | UUID NOT NULL FK → `document_versions.id`, ON DELETE CASCADE |
| `primary_clause_id` | UUID NULL FK → `clauses.id`, **ON DELETE SET NULL** (§3) |
| `risk_category` | TEXT NOT NULL, CHECK in the 11 categories (§4) |
| `severity` | TEXT NOT NULL, CHECK in (`informational`, `low`, `medium`, `high`, `critical`, `unrated`) |
| `severity_rationale` | TEXT NOT NULL (the rule's stated reason for the severity) |
| `title`, `explanation` | TEXT NOT NULL |
| `suggested_review_question` | TEXT NULL |
| `confidence` | TEXT NOT NULL, CHECK in (`high`, `medium`, `low`) — defined in §4 |
| `source_method` | TEXT NOT NULL DEFAULT `'rule'` |
| `rule_id`, `rule_version`, `taxonomy_version`, `rubric_version`, `classifier_version` | TEXT NOT NULL (attribution; frozen/active discipline) |
| `review_status` | TEXT NOT NULL DEFAULT `'unreviewed'`, CHECK in (`unreviewed`, `accepted`, `rejected`, `edited`, `uncertain`) |
| `candidate_status` | TEXT NOT NULL DEFAULT `'proposed'`, CHECK in (`proposed`, `verified`, `rejected`, `uncertain`, `stale`, `invalidated`) |
| `invalidation_reason` | TEXT NULL, CHECK in (`RESEGMENTED`, `BOUNDARY_CHANGED`, `CLASSIFIER_VERSION_CHANGED`, `CLAUSE_REMOVED`, `CLAUSE_RETYPE`) |
| `evidence_verification_status` | TEXT NOT NULL DEFAULT `'verified'`, CHECK in (`verified`, `failed`, `needs_review`) |
| `created_at` | TIMESTAMPTZ NOT NULL DEFAULT `now()` |

Table CHECK: `(candidate_status = 'stale') =
(invalidation_reason IS NOT NULL)` — a reason exists if and
only if the finding is stale. Indexes: `(analysis_run_id,
severity, review_status)`, `(contract_id, candidate_status)`,
`(rule_id, rule_version)`.

### `evidence_spans`

One verified evidence span for a candidate — the whole clause
span, never a sub-span the rule carves out.

| Column | Type / constraint |
|---|---|
| `id` | UUID PK |
| `document_version_id` | UUID NOT NULL FK → `document_versions.id`, ON DELETE CASCADE |
| `clause_id` | UUID NULL FK → `clauses.id`, **ON DELETE SET NULL** (§3) |
| `page_number`, `end_page` | INTEGER NOT NULL — the page range; for DOCX both are 1 (§4) |
| `start_char`, `end_char` | INTEGER NOT NULL, CHECKs `start_char >= 0`, `end_char > start_char` |
| `quoted_text` | TEXT NOT NULL (must equal `concatenated[start_char:end_char]` exactly — verified by the evidence verifier before persistence, never by a DB CHECK) |
| `source_kind` | TEXT NOT NULL DEFAULT `'clause_span'`, CHECK in (`clause_span`, `extracted_text`, `reviewer_annotation`) (§4) |
| `verification_status` | TEXT NOT NULL, CHECK in (`verified`, `failed`, `needs_review`) |
| `verifier_version` | TEXT NOT NULL |
| `verified_at` | TIMESTAMPTZ NOT NULL |
| `reconstruction_hash` | CHAR(64) NULL (SHA-256 of the concatenated version text the span was verified against) |
| `rule_id` | TEXT NULL (denormalised for per-rule diagnostics) |
| `created_at` | TIMESTAMPTZ NOT NULL DEFAULT `now()` |

CHECKs: `page_number > 0`, `end_page >= page_number`
(mirroring migration 007). Index: `(document_version_id,
clause_id)`.

### `finding_evidence`

The join between a finding and one of its evidence spans.
Composite PK `(finding_id, evidence_span_id)`; both FKs ON
DELETE CASCADE. `evidence_role` TEXT NULL, CHECK in
(`supporting_span`, `absence`, `combination_span`) — `absence`
is dormant in M3-B (no absence candidates are persisted).
Index on `evidence_span_id` (so deleting a span does not
scan). Join rows are immutable (no UPDATE policy).

### `risk_rule_outcomes`

Every rule outcome — candidate, abstention, or rejected
verification — exactly per design §8.1.5. Content-free by
construction: no contract text in any column.

| Column | Type / constraint |
|---|---|
| `id` | UUID PK |
| `analysis_run_id` | UUID NOT NULL FK → `analysis_runs.id`, ON DELETE CASCADE |
| `document_version_id` | UUID NOT NULL FK → `document_versions.id`, ON DELETE CASCADE |
| `rule_id`, `rule_version` | TEXT NOT NULL |
| `clause_id` | UUID NULL FK → `clauses.id`, ON DELETE SET NULL |
| `outcome` | TEXT NOT NULL, CHECK in (`candidate`, `abstained`, `rejected_verification`) |
| `finding_id` | UUID NULL FK → `risk_findings.id`, ON DELETE CASCADE |
| `candidate_category` | TEXT NOT NULL |
| `abstention_reason` | TEXT NULL (an A-01…A-07 code plus sub-code, e.g. `A-01/X-02`) |
| `verification_failure_code` | TEXT NULL |
| `created_at` | TIMESTAMPTZ NOT NULL DEFAULT `now()` |

CHECKs: `finding_id` is set iff `outcome = 'candidate'`;
`abstention_reason` is set iff `outcome = 'abstained'`;
`verification_failure_code` is set iff `outcome =
'rejected_verification'`. Indexes: `(analysis_run_id,
rule_id)`, `(analysis_run_id, outcome)`, `(document_version_id,
rule_id)`.

### Not created: `review_decisions`

Founder §8: no approval/rejection decisions in M3-B. The
`review_decisions` table from DATABASE.md §4 is NOT created
by migration 009, and no decision rows can exist. The
`review_status` column on `risk_findings` still exists per
the §4 proposal with default `'unreviewed'`, but no API writes
it in M3-B, and `candidate_status` values `verified` /
`rejected` / `uncertain` are unreachable in M3-B — they exist
for forward compatibility with M5, when a decisions API and
the `review_decisions` table arrive together. Recorded here
and in DATABASE.md §4 so a later reader does not mistake the
column for a working review flow.

## 3. Foreign keys and delete behaviour

| FK | Behaviour | Reason |
|---|---|---|
| `analysis_runs.document_version_id` | CASCADE | Retention semantics for synthetic data: when a version is retention-deleted, its runs go with it. |
| `analysis_runs.contract_id` | CASCADE | Same; also the RLS join path. |
| `risk_findings.analysis_run_id` | CASCADE | A run's findings die with a deleted run. Runs are never deleted in production, only in tests. |
| `risk_findings.contract_id`, `.document_version_id` | CASCADE | Same retention semantics as the run. |
| `risk_findings.primary_clause_id` | **SET NULL** | CRITICAL: re-segmentation deletes clause rows. A restrictive FK would block the delete; findings must SURVIVE re-segmentation as stale records, so the clause link nulls out while the finding and its evidence spans are retained. |
| `evidence_spans.document_version_id` | CASCADE | Spans belong to the version. |
| `evidence_spans.clause_id` | **SET NULL** | Same re-segmentation reason. NULL only when the clause row is gone — a span whose clause is gone keeps its offsets + quoted text as the historical record. |
| `finding_evidence.finding_id`, `.evidence_span_id` | CASCADE | Join rows die with either side. |
| `risk_rule_outcomes.analysis_run_id`, `.document_version_id` | CASCADE | Outcomes belong to the run and the version. |
| `risk_rule_outcomes.clause_id` | **SET NULL** | Same re-segmentation reason. |
| `risk_rule_outcomes.finding_id` | CASCADE | An abstention has no finding; a candidate outcome dies with its finding. |

Verified by tests: a clause DELETE with findings present
succeeds and nulls all three clause links while the finding,
span, outcome, and evidence join survive
(`test_009_clause_delete_nulls_links_findings_survive`); a
version DELETE cascades runs and findings while the contract
survives (`test_009_version_delete_cascades_findings`, run as
superuser because version deletion is a retention script, not
an app-role operation — no `document_versions` DELETE policy
exists); a run DELETE cascades findings, outcomes, and joins
(`test_009_run_delete_cascades_findings_and_outcomes_spans_
survive`).

**Known consequence, recorded honestly:** deleting a run
orphans its evidence spans. Spans are version-level records
linked to a run only via `finding_evidence` — neither
DATABASE.md §4 nor design §8.1.2 gives `evidence_spans` a run
FK — so the spans survive a run delete as version-level
history. Runs are never deleted in production, only in tests,
so the orphaned rows are harmless; if a future design wants
spans tied to a run's lifetime, that needs a run FK and a
migration, not a silent assumption.

**No schema conflict was hit.** The schema preserves audit
history (stale findings + spans retained, never
cascade-deleted by re-segmentation) and fail-closed behaviour
(CHECKs + narrow policies) with no unsafe cascading deletes.
Nothing in §3 required a founder decision beyond the
authorised FK table.

## 4. CHECKs, uniqueness, and deviations from the proposals

### The 11 risk categories

`liability_cap`, `indemnity_scope`, `termination_rights`,
`auto_renewal`, `payment_terms`, `confidentiality_survival`,
`ip_ownership`, `governing_law`, `limitation_period`,
`change_of_control`, `missing_provision` — restated from
design §1.1, enforced by the `risk_category` CHECK. They are
PROVISIONAL until the D-10 review (design §0); the database
does not validate their legal meaning, only their spelling.

### `confidence` — definition (not a probability)

`risk_findings.confidence` is a TEXT label (`high` /
`medium` / `low`), DEFINED as the primary source clause's
`classification_confidence` at run time. It carries the
segmenter's doubt into the candidate (design §3.2 X-02/X-03
and §3.3: a medium-confidence clause with no rival is
readable, and the doubt is carried into the candidate). It is
not a probability, not a score, and never a calibrated
anything. DATABASE.md §4 sketched a REAL column; the label
follows the `clauses` precedent (migration 007), which made
the same deviation for the same reason. The service layer —
not the database — copies the value from the source clause
row at run time.

### No DB unique constraint on candidates

Deliberately none. The service-layer rule is "at most one
candidate per (run, rule_id, sorted evidence clause-id set)"
(design §6 + §9 adjudication, which matches candidates to gold
by category + clause-id SET). A DB constraint cannot express
"the sorted set of clause ids linked through a join table",
so the database does not pretend to enforce it. What the
database DOES enforce is the one uniqueness it can express:
run idempotency — the partial unique index on
`analysis_runs (document_version_id, input_fingerprint)
WHERE status = 'completed'`. Two completed runs with
identical inputs cannot both exist; a failed (or queued, or
running) run with the same fingerprint does not block a later
completed run, so a failed run may be retried
(`test_009_partial_unique_index_run_idempotency`).

### `model_manifest` — content enforced by the service layer

The migration requires the column non-NULL and nothing more.
Per design §8.1.6 the manifest must contain `rule_version`,
`rule_module_hash`, `classifier_version`, `taxonomy_version`
`0.2`, `rubric_version` `0.1`, `verifier_version`,
`document_sha256`, `page_text_hash`, `run_purpose`
(`evaluation` | `review`), `d10_review_record` (NULL for
evaluation), `missing_provision_playbook` (NULL with reason
"no playbook chosen"). A JSONB CHECK cannot express that
shape reliably, so the service layer owns it; the persistence
gate is another workstream's job.

### Deviations from DATABASE.md §4, each with a reason

| Proposal | What 009 does | Why |
|---|---|---|
| `analysis_runs.pipeline_version`, `configuration`, `started_at`, `created_by` | NOT implemented | Pipeline identity lives in `model_manifest` (rule/classifier/verifier versions); the actor is recorded in audit events, not on the run row. Design §8.1.6 proposes no new column beyond the §4 proposal, and the founder brief's column list is the implemented schema. If a later workstream needs `pipeline_version`, that is a new migration, not a silent addition. |
| `risk_findings.confidence` REAL NULL | TEXT label, NOT NULL | See the confidence definition above; follows the `clauses` precedent. |
| `risk_findings` without `document_version_id` | Added, NOT NULL, CASCADE | Design §8.1.1: the direct FK makes the evidence-version check (§4.3 step 4) a single join and lets the invalidation comparison (§7.2) run without going through the run. |
| `risk_findings` without `rule_id` / `rule_version` / `taxonomy_version` / `rubric_version` / `classifier_version` / `severity_rationale` / `candidate_status` / `invalidation_reason` / `evidence_verification_status` | All added | Design §8.1.1 additive columns. |
| `evidence_spans.start_char` / `end_char` NULL | NOT NULL | A span always names its offsets; a NULL offset cannot be verified against `join_pages()`. |
| `evidence_spans` without `end_page` / `verifier_version` / `verified_at` / `reconstruction_hash` / `rule_id` | All added | Design §8.1.2 additive columns. |
| `evidence_spans.source_kind` free text | CHECK in (`clause_span`, `extracted_text`, `reviewer_annotation`) | `clause_span` is the M3-B value (a span taken from a clause row); the other two are DATABASE.md §4's vocabulary, retained as allowed values. |
| `finding_evidence.evidence_role` free text | CHECK in (`supporting_span`, `absence`, `combination_span`) | Design §8.1.3 fixes the vocabulary; `absence` is dormant in M3-B. |
| `review_decisions` | NOT created | Founder §8 — see §2. |

### Deviations from design §8

| Design | What 009 does | Why |
|---|---|---|
| §4.1: `start_page` / `end_page` NULL for DOCX | Both NOT NULL; for DOCX both are 1 | The founder brief fixes this: a span always names its page range, and a DOCX version has exactly one page. A NULL page range would make the page-range CHECK (`end_page >= page_number`) untestable. |
| §8.1.1: "NO UPDATE policy" (invalidation via a dedicated path, general UPDATE only as a recorded design change) | Two narrow UPDATE policies (§5) | The design itself anticipates this as a recorded change. The invalidation path and the run-status path both need an UPDATE the service can actually execute; the policies are narrow, not general, and the residual is documented honestly in §5. |
| §8.1.5 `abstention_reason` CHECK in (A-01…A-07) | Only the iff-CHECK (set iff `abstained`) | The sub-code (`A-01/X-02`) makes a strict value-list CHECK impossible. The A-01…A-07 vocabulary is a service-layer convention. |
| §8.1.5: no CHECKs on `finding_id` / `verification_failure_code` | Added iff-CHECKs | The design states both as requirements ("set only when"); the database enforces them. |
| §8.4 third audit query as written | `SELECT DISTINCT f.id …` | The design's query returns one row per drifted span, so a finding with two drifted spans appears twice. DISTINCT is the correction; the test plants a two-span drift and asserts exactly one row. |

## 5. RLS — policies, grants, and the narrow-UPDATE residual

RLS is enabled on all five tables. Grants to `pactscope_app`
only. Every policy uses `private.is_member` via a join —
never `auth.uid()` directly. Policy count: **17 → 34**
(seventeen existing, seventeen new).

| Table | Policies | Join path |
|---|---|---|
| `analysis_runs` | SELECT / INSERT / UPDATE (narrow) / DELETE | `contract_id` → `contracts` |
| `risk_findings` | SELECT / INSERT / UPDATE (narrow) / DELETE | `contract_id` → `contracts` |
| `evidence_spans` | SELECT / INSERT / DELETE | `document_version_id` → `document_versions` → `contracts` |
| `finding_evidence` | SELECT / INSERT / DELETE | `finding_id` → `risk_findings` → `contracts` |
| `risk_rule_outcomes` | SELECT / INSERT / DELETE | `document_version_id` → `document_versions` → `contracts` |

Grants match the policies exactly: SELECT/INSERT/DELETE on
all five, plus UPDATE on `analysis_runs` and `risk_findings`
only. The three immutable tables have no UPDATE grant, so
even a policy mistake could not let the app role update them.

### The two narrow UPDATE policies

**`risk_findings_update`** — USING `candidate_status =
'proposed'` AND the contract-membership predicate; WITH CHECK
`candidate_status IN ('stale', 'invalidated') AND
(candidate_status = 'stale') = (invalidation_reason IS NOT
NULL)`. Only `proposed` → `stale` (with a reason) and
`proposed` → `invalidated` (with a NULL reason) are reachable,
and only by a member of the owning organisation.

Two things about this policy were fixed during verification,
and both are recorded so the next reader does not "fix" them
back:

1. **The USING clause must carry the membership predicate.**
   The first draft used a status-only USING
   (`candidate_status = 'proposed'`). The migration's own
   `_verify_policies` check — every policy must call
   `private.is_member` — caught it: a status-only USING would
   have let ANY member update ANY tenant's proposed finding.
   The membership predicate is now part of the USING clause
   on both UPDATE policies. The same applies to
   `analysis_runs_update`.
2. **The WITH CHECK restates the table CHECK instead of the
   brief's literal text.** The founder brief's literal WITH
   CHECK ("`invalidation_reason IS NOT NULL`") would make the
   `invalidated` transition unsatisfiable: the table CHECK
   requires a NULL reason for `invalidated`. The literal policy
   would have left `invalidated` unreachable by any writer,
   including the re-verification path design §7.1 requires.
   The implemented WITH CHECK preserves the intent — only
   `stale`/`invalidated` reachable, only from `proposed` —
   while keeping `invalidated` reachable. The test pins both
   transitions (`test_009_rls_narrow_update_policies`).

**`analysis_runs_update`** — USING `status IN ('queued',
'running')` AND the contract-membership predicate; WITH CHECK
`status IN ('running', 'completed', 'failed', 'cancelled')`.
The analysis service must move a run queued → running →
completed/failed/cancelled, and without this policy it could
not update status at all. Options considered and rejected:
DELETE + re-insert (runs are immutable records — re-insert
would lose the run id and its findings' FKs); a SECURITY
DEFINER function (adds a privileged path the design does not
need). A general UPDATE policy was never considered: it would
let the service rewrite a run's manifest or fingerprint, which
is exactly what immutability forbids.

### The residual, stated honestly

RLS cannot compare OLD vs NEW column values. So neither
narrow policy can prevent an UPDATE that also changes other
columns in the same statement: a `proposed` → `stale` update
could also change `severity`, `title`, or even `contract_id`
in the same statement, and the policy would still pass (the
USING clause reads the old row, the WITH CHECK reads the new
status). The service layer is the only writer, and its
invalidation function updates ONLY status + reason and its
status function updates ONLY status (+ `completed_at`) —
both pinned by tests. A compromised app-role session could
change more, which is the same trust-boundary residual as
everywhere else: `pactscope_app` is the trust boundary. The
same residual is recorded in `docs/SECURITY.md` (§4, M3-B
entry). What the database DOES guarantee: no writer can move
a finding out of `proposed` to anything but `stale` /
`invalidated`, no writer can move a run backwards, and no
writer from another tenant can touch the row at all.

### A note on error codes (for the API workstream)

An RLS policy failure raises `InsufficientPrivilege`
(42501, "new row violates row-level security policy"), not a
`CheckViolation` (23514). The two look alike in a test
expectation and mean different things: 42501 is the policy
USING/WITH CHECK failing, 23514 is a table CHECK failing.
The RLS tests pin which is which — a WITH CHECK failure is
42501 even when the table CHECK would also have rejected the
row (the policy is evaluated first).

## 6. Migration verification (fail-closed, in the migration)

`009_m3b_risk_findings.upgrade()` refuses to run unless the
pre-upgrade policy set is exactly the seventeen-policy set,
then verifies after DDL:

- `_verify_policies`: exactly 34 policies; the original
  seventeen byte-identical (same USING + WITH CHECK text);
  the seventeen new policies present by name; every policy
  calls `private.is_member`; none calls `auth.uid()`
  directly.
- `_verify_catalog`: all five tables exist with RLS enabled;
  the three clause FKs are ON DELETE SET NULL
  (`confdeltype = 'n'`); exactly 11 ON DELETE CASCADE FKs
  across the five tables; the run-idempotency partial unique
  index exists with its `status = 'completed'` predicate.

Offline mode is refused (the checks need the live catalog).
Downgrade drops the seventeen new policies and the five
tables in reverse dependency order, restoring the
seventeen-policy set; data is deliberately not preserved.

## 7. Scratch verification evidence

Scratch databases, all checks as `pactscope_app` unless
labelled superuser. Test files:
`backend/tests/integration/test_migration_009.py` (8 tests)
and `test_migration_009_rls.py` (4 tests) — **12/12 pass**,
serial, JUnit counts from the XML.

| What was verified | Result |
|---|---|
| Policy set 17 → 34, zero drift on the original 17; every policy calls `private.is_member`, none calls `auth.uid()` | PASS |
| Five tables: columns in DDL order, RLS on, grants (SELECT/INSERT/DELETE all five; UPDATE only on the two narrow-policy tables) | PASS |
| CHECKs reject invalid category / severity / confidence / review / candidate / verification / run-status / outcome / role / source-kind values, invalid offsets/pages, stale-without-reason, proposed-with-reason, stale-with-bad-reason, and outcome rows whose nullable columns do not match their outcome | PASS |
| Partial unique index: two completed runs with identical inputs cannot coexist; a failed/queued run with the same fingerprint does not block a later completed run | PASS |
| Clause DELETE with findings present succeeds; clause links null out; finding, span, outcome, and evidence join survive | PASS |
| Version DELETE (superuser retention delete) cascades runs + findings; contract survives | PASS |
| Run DELETE cascades findings/outcomes/joins; version-level spans survive (known consequence, §3) | PASS |
| Upgrade/downgrade/upgrade round-trip restores 17 then 34 policies | PASS |
| Seeded 008 data byte-identical after 009 (versions/pages/clauses/contracts) | PASS |
| Member INSERT/SELECT/DELETE per table; non-member INSERT raises RLS violation, SELECT 0 rows, DELETE 0 rows | PASS |
| Narrow UPDATEs: proposed→stale with reason, proposed→invalidated with NULL reason, queued→running→completed, queued→failed all pass; stale→proposed and completed→queued fail with 0 rows; severity-change, stale-without-reason, invalidated-with-reason, running→queued all fail (RLS violation) | PASS |
| Cross-tenant isolation on all five tables; B cannot UPDATE A's finding (0 rows); B's own run visible to B only | PASS |
| §8.4 audit queries (superuser by design): failed-verification candidates = 0, critical with < 2 spans = 0, proposed with drifted clause = 0 — each query also shown to DETECT a planted violation, so the zero-row assertions are not vacuous | PASS |

Two test-authoring gotchas worth recording for the next
migration workstream: (1) `set_config('app.current_user_id',
…, true)` is transaction-local — a COMMIT clears it exactly
like a rollback does, so every commit on a reused app-role
connection must be followed by re-setting the tenant (the
tests use a `_commit` helper that does both); (2) an RLS
WITH CHECK failure is 42501, a table CHECK failure is 23514
(§5).

## 8. What this workstream did NOT do (other workstreams' jobs)

- Rules engine, persistence gate, analysis service, APIs,
  frontend, dataset, evaluation harness — untouched.
- `clause_service.py`, `evidence.py`, `segmentation.py` —
  untouched.
- The read-path default excluding stale/invalidated findings
  (API workstream), the invalidation function that performs
  the `proposed` → `stale` update in the re-segmentation
  transaction (service workstream), and the run-status
  function that performs queued → running → completed/failed
  (service workstream). The schema makes all three possible
  and tested; none of the three is implemented here.
- No trigger for candidate invalidation (design §8.2):
  invalidation is a service-layer operation in the
  re-segmentation transaction, following the `docs/m2/01` §13
  precedent. If a second finding-writing path is ever added,
  the no-trigger decision must be revisited — same tripwire
  as §13.
