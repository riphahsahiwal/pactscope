# M3-C-R1 — X-03 Option A: Persist the Classifier Rival

**Status:** IMPLEMENTED (migration 010, `010_m3c_r1_x03_persistence`),
applied to the local dev and test databases 2026-11-21. Nothing is
committed yet — the coordinator commits. No rule, engine, frontend,
or dataset code exists because of this document; this workstream owns
the persistence only. The uncertainty BEHAVIOUR the persisted rival
enables (abstain / flag) is workstream E's job — see §7.

**Plain-English summary.** When the classifier's winning label is
contested — a tie, a close contest, or a subject test overriding the
keyword winner — the runner-up label is the rival. Until now it
existed only in memory (`SegmentedClause.secondary_candidate`) and
vanished when the clause row was written, so the risk engine's X-03
check could never fire on a persisted row. Migration 010 adds one
nullable `secondary_candidate` column to `clauses`, populated at
persist time from the classifier's own output and bound to the row's
`classifier_version`. The M3-C failure that motivated this is the
indemnity→confidentiality contest: 12 false positives pushing
`confidentiality_survival` FDP to 0.400. The engine can now see the
contest — what it DOES with it is workstream E's decision.

**Sources.** Design: `docs/m3/31-x03-design-proposal.md` (Option A,
approved by the founder). M3-C verdict: `~/workspace/your_files/
pactscope-m3c-completion-report-2026-11-21.md` §10 (X-03 proposals)
and §8 (provenance/STALE evidence to preserve). Patterns:
`docs/m3/10-m3b-schema.md` (migration 009 six-check treatment) and
`docs/m3/02-database-parent-integrity.md` (migration 008 scratch
verification, RLS comparison, upgrade/downgrade/upgrade).

## 1. The column and its binding

| Item | Decision |
|---|---|
| Column | `clauses.secondary_candidate`, TEXT, NULLABLE, no default beyond NULL. Added by `ALTER TABLE ... ADD COLUMN` (migration 010); pre-R1 rows keep NULL. No backfill — old rows were never recorded with a rival, and pretending otherwise would fabricate history. |
| Version binding | NO second version column. The row already carries the authoritative `classifier_version`; the rival is valid ONLY under that version's rules. A rival recorded under `m2c-rules-2` may not be the rival under `m2c-rules-3`. Every reader must read the two together. |
| NULL semantics | NULL means "no rival recorded" (pre-R1 rows) or "the classifier produced no rival" (a clean win). It does NOT mean "classification proven unambiguous". No second flag was added — the proposal requires none, and a "proven unambiguous" flag would need classifier support that does not exist. |
| What it is not | A model artefact, not evidence. It must never be shown as a finding on its own, and it changes no `clause_type`, span, offset, or evidence. |

## 2. Validation — two layers, mirroring `clause_type`

The rival's value domain is the provisional taxonomy
(`segmentation.CLAUSE_TYPES`, 21 labels, docs/m1/06 §2.2) — the
exact list `ck_clauses_clause_type` enforces on `clause_type`
(migration 007).

- **Service layer** — `clause_service.validate_secondary_candidates`,
  called by `segment_version` after `validate_spans` and before the
  persist transaction: a rival outside `CLAUSE_TYPES` fails the
  whole operation with a 500 and nothing persists (including the
  valid clauses), exactly like a failed span invariant. This is a
  classifier bug, never client input — the classifier can only
  produce taxonomy labels, verified statically, not assumed:
  tie/close-contest rivals are `runner["type"]` from `_score_types`
  rows keyed by the keyword-rule labels (17 keys, all in
  `CLAUSE_TYPES`); override rivals are the keyword winner (also a
  rule key); subject-override labels are all in `CLAUSE_TYPES`.
  A rival equal to the primary label is NOT rejected: the
  classifier never produces one, and forbidding it would invent
  semantics the taxonomy does not state.
- **Database layer** — `ck_clauses_secondary_candidate`, a CHECK
  over exactly the `clause_type` label list, so a direct-SQL writer
  cannot store a rival the taxonomy does not know either. Four
  labels (`term`, `delivery`, `liability_cap`, `other`) have no
  keyword rules, so the classifier never emits them as a rival
  today — they stay in the CHECK because it mirrors the taxonomy,
  not the classifier's current reach; if the taxonomy changes, this
  CHECK and the `clause_type` CHECK change together.

## 3. Persist path — the only writer

`clause_service.segment_version` is the only clause-writing path
(the only `Clause(...)` construction in `app/`). The insert loop
sets `secondary_candidate=clause.secondary_candidate` from the
segmented output — `None` stays NULL, never fabricated. The
repository (`repositories/clauses.py`) needed NO change: it selects
whole `Clause` rows, so the ORM-mapped attribute flows through the
existing reads automatically. The model (`models/tables.py`,
`Clause`) carries the column and the CHECK, mirroring
`clause_type`; the migration remains the source of truth for the
schema.

Re-segmentation OVERWRITES, never merges: it deletes the old rows
and inserts new ones in one transaction, so a rival that changes
carries the new label and a rival that disappears becomes NULL —
the stale label cannot survive. The existing version-row lock
(`SELECT ... FOR UPDATE`) and the in-transaction STALE invalidation
of proposed findings are unchanged.

## 4. API — read-only exposure, no input

`ClauseOut` (schemas/clauses.py) exposes `secondary_candidate`
(`str | None`, default NULL) alongside `classification_confidence`
and `classifier_version`, and the clause detail/list routes return
it via `_clause_out` (`api/v1/clauses.py` — a one-line addition to
the field-by-field constructor, the ONLY change outside this
workstream's exclusive files; without it the schema field would
have serialized as NULL always). The clause-search response shape
is a separate schema that deliberately does not reuse `ClauseOut`
and is unchanged.

No API input accepts the field: there is no create/update clause
endpoint at all (POST `/segment` takes only the version id; the
GETs take only filters). A client-supplied value in a request body
or query string is ignored — proven by test
(`test_api_cannot_set_secondary_candidate`): the classifier's
value stands.

API.md §12a updated to list the field with its NULL semantics and
version binding.

## 5. RLS — unchanged, verified

010 adds no policy, removes none, changes none, and needs no new
grant (grants are table-level; the column rides the existing
`clauses_select` / `clauses_insert` / `clauses_delete` policies —
still no UPDATE policy: re-segmentation deletes + re-inserts).
Verified, not assumed: the migration refuses to run unless the
pre-upgrade set is exactly the thirty-four-policy set, and verifies
it byte-identical afterwards (every policy calling
`private.is_member`, none calling `auth.uid()` directly). The test
battery proves as `pactscope_app`: member INSERT with a rival
succeeds and reads back; non-member INSERT with a rival raises the
RLS violation; non-member SELECT returns zero rows; non-member
DELETE affects zero rows; cross-tenant isolation holds (B sees only
B's rivalled clause).

## 6. Migration verification (six-check treatment + the R1 extras)

Scratch databases first (`pactscope_migration_010`), then dev +
test. Test files: `backend/tests/integration/test_migration_010.py`
(7 tests) and `backend/tests/integration/test_x03_persistence.py`
(9 tests) plus `backend/tests/unit/test_x03_persistence.py`
(4 tests). **20/20 pass** — unit 4/4, migration 7/7, persistence
9/9. The JUnit XMLs from these runs sit in the worktree `tmp/`
(local evidence, gitignored, not committed); the per-file counts
are also in the workstream's final report to the coordinator.

| What was verified | Result |
|---|---|
| Schema against the 009 head (`down_revision = 009_m3b_risk_findings`); single head after upgrade | PASS |
| Column + CHECK on scratch: NULLABLE TEXT, last column, CHECK listing all 21 labels; grants unchanged (SELECT/INSERT/DELETE, no UPDATE) | PASS |
| Policy set 34 → 34, zero drift on all 34; every policy calls `private.is_member`, none calls `auth.uid()` | PASS |
| CHECK battery as the app role: all 21 labels + NULL + rival == primary insert fine; `not_a_type`, case variants, padded/empty strings rejected with CheckViolation | PASS |
| Upgrade/downgrade/upgrade round-trip: downgrade drops column + CHECK, restores 34 policies, keeps the clause row; re-upgrade restores the column (rival NOT preserved — LOCAL-ONLY, the L1 rule) | PASS |
| Seeded 009 data byte-identical after upgrade; all pre-existing clauses read NULL | PASS |
| App-role member/non-member reads/writes + cross-tenant isolation with the new column | PASS |
| Migration refuses a wrong pre-upgrade policy set (raises, stays at 009, no column) and refuses an already-existing column | PASS |
| Rival persisted from classifier output (tie text: `confidentiality`/medium/`indemnity`); clean win stays NULL; primary label/spans/exact text untouched | PASS |
| Re-segmentation overwrite: rival changes → new rival; rival disappears → NULL (never stale) | PASS |
| Invalid rival fails closed at the service (500, previous segmentation intact) | PASS |
| Historical NULL-rival row (v2, no rival recorded) reads back NULL | PASS |
| API cannot set the field (body + query values ignored; classifier's value stands) | PASS |
| STALE invalidation unchanged: re-segmentation stales the proposed finding with RESEGMENTED in the same transaction; finding keeps its rule/taxonomy/classifier versions; clause link nulls out | PASS |
| Idempotency: same version + same pages → identical rows incl. rival; version change (`m2c-rules-1`) → new rows with the new version (tie clause becomes `indemnity`/high/NULL) | PASS |
| Audit events stay content-free: `clauses.segmented` + `risk.findings_invalidated` metadata contain no rival label and no contract text | PASS |

Two test-authoring gotchas worth recording for the next
migration workstream: (1) the `_policy_snapshot_with_risk` helper
in `test_migration_009.py` already snapshots all 34 policies —
reused here rather than re-implemented; (2) the
`_policy_snapshot_with_clauses` helper in `test_migration_007.py`
covers 17 policies only and is NOT sufficient for a 010 snapshot.

## 7. What this workstream did NOT do (other workstreams' jobs)

- **Uncertainty behaviour (workstream E).** The persisted rival
  does NOT yet change any risk decision by itself — with one
  mechanical consequence, stated honestly: `risk_rules.py` and
  `analysis.py` already read `clause.secondary_candidate` via
  `getattr` (with a comment saying it is always None for persisted
  rows), so the existing X-03 check now fires on persisted rivalled
  clauses. That is the design's intent (doc 31: "the engine's X-03
  check then reads the persisted rival"), not a behaviour change
  made here — no line of either file was touched. Whether the
  abstain/flag behaviour is exactly right is E's evaluation.
- **Classifier rival generation (workstream C).** `segmentation.py`
  untouched — including the stale comments saying there is "no
  `secondary_candidate` column on `clauses`" (segmentation.py:762,
  segmentation_quality.py:296) and the segmentation-quality
  endpoint, which still builds `ClauseInput` without the persisted
  rival (it recomputes U6 from text). A follow-up could pass the
  persisted rival through that diagnostic; this workstream did not.
- **No severity, taxonomy, or rule change.** No migration other
  than 010; no new dependency; no frontend change.

## 8. Residual limitations (stated plainly)

- **The schema CAN represent the rival semantics — with one
  boundary.** The column + `classifier_version` binding is
  sufficient for everything the proposal asks: the rival, its
  version, NULL for "not recorded / no rival". What the schema
  cannot say is "classification proven unambiguous" — NULL covers
  both "no rival" and "not recorded", deliberately, because the
  classifier cannot prove unambiguity. A reader that needs that
  distinction must not infer it from NULL.
- **No DB constraint binds a superuser.** A superuser can disable
  or drop the CHECK (and the column). What 010 binds is every
  non-superuser writer, including the app role via direct SQL.
  Unchanged from the 008 statement.
- **The rival is only as good as its classifier version.** A rival
  from `m2c-rules-2` under `m2c-rules-3` rules means nothing — the
  binding is a convention (read the two columns together), not a
  database constraint. A future reader that uses the rival without
  the version will silently misread history.
- **The segmentation-quality diagnostic does not yet use the
  persisted rival** (see §7). Until a follow-up wires it through,
  U6 is still recomputed from text on read.
- **Head-move coordination.** `test_migration_compatibility.py`
  asserts the chain head is `009_m3b_risk_findings` in five places
  (C1, C2, hosted-downgrade refusal). This workstream did NOT edit
  existing test files, so those five assertions need the mechanical
  head-move to `010_m3c_r1_x03_persistence` (009 → 010) by the
  coordinator — the same discipline M3-B applied when 009 landed.
  Until then the compatibility suite fails on head, and any other
  workstream's pytest session on a 009-head worktree will hit a
  test DB already at 010 (the session fixture runs `upgrade head`).
- **One-line spill outside the exclusive files.** `_clause_out`
  in `backend/app/api/v1/clauses.py` gained the single
  `secondary_candidate=clause.secondary_candidate` line — required
  for the schema exposure to be real (the constructor is
  field-by-field; without it the API would return NULL always).
  Flagged for the coordinator to confirm; no other file outside
  the exclusive list was touched.
