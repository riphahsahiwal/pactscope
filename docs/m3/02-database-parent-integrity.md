# M3-A · 02 — Database-Level Parent Integrity (Migration 008)

- **Status:** implemented and verified on scratch, dev, and test databases; not committed (coordinator integrates)
- **Migration:** `backend/migrations/versions/008_m3a_parent_integrity.py` (Alembic only; migrations 001–007 untouched)
- **Owner workstream:** B (database-level parent integrity)
- **References:** `docs/DATABASE.md` §4/§6 (clauses table, RLS), `docs/m2/01-segmentation-design.md` §13 (parent invariant), `docs/SECURITY.md` §4 (trust boundary), `docs/RULES.md`

## 0. Summary in plain English

Until now, the rule "a clause's parent must be a clause in the same
document version" was enforced only by the application service
(`clause_service.validate_parent_links`). Anyone writing directly to
the database could break it: the M2-C report demonstrated that a
direct app-role SQL INSERT with a cross-version parent succeeds, a
direct INSERT with the row as its own parent succeeds, and a
superuser UPDATE can create a 2-cycle.

Migration 008 closes that gap in the database itself, with three
small mechanisms that each cover one part of the rule. After 008,
every one of those direct-SQL writes is rejected by the database —
and valid nested clauses (including 4-level chains and
re-segmentation) keep working exactly as before. The service code
did not need to change at all, and no RLS policy changed.

## 1. Decision

**Migration 008 is implemented** — the combination (a) + (b) + (c)
below. It is the smallest combination that enforces all three
properties; each mechanism is load-bearing for exactly one property,
and the evaluation in §2 records why no subset suffices.

| # | Property | Enforced by |
|---|---|---|
| 1 | Parent and child belong to the SAME document version | (a) composite FK `(document_version_id, parent_clause_id)` REFERENCES `clauses (document_version_id, id)`, DEFERRABLE INITIALLY DEFERRED |
| 2 | A clause cannot reference itself as its parent | (b) CHECK `parent_clause_id IS NULL OR parent_clause_id <> id` (immediate) |
| 3 | Cyclic parent relationships cannot be persisted | (c) deferred constraint trigger `trg_clauses_parent_acyclic` with a recursive ancestor walk |
| 4 | RLS tenant boundaries unchanged | No policy added, removed, or changed — the seventeen-policy set is verified byte-identical before and after (see §6) |
| 5 | Valid nested clauses keep working | 4-level chains, mixed valid parents, and delete + re-insert re-segmentation all commit (see §5) |
| 6 | Invalid existing data fails loudly | Pre-checks raise before any DDL; the migration never repairs or deletes a row (see §7) |

What 008 replaces: 007's existence-only self-FK
(`parent_clause_id REFERENCES clauses(id)`), which the composite FK
subsumes — a `(version, parent)` pair in the unique index implies a
row with that id exists. The composite FK needs a unique key on
`(document_version_id, id)` as its target; that index is logically
redundant (id is already the primary key) and exists only for the FK.

## 2. Options evaluated

| Option | Enforces | Verdict |
|---|---|---|
| (a) Composite FK `(document_version_id, parent_clause_id)` → unique `(document_version_id, id)` | (1) only — and, as a side effect, parent existence (it subsumes 007's FK). It cannot see self-parents or cycles: a self-parent satisfies the FK (the row's own `(version, id)` exists), and a cycle's rows each satisfy it. | **Adopted**, as the enforcer of (1). DEFERRABLE INITIALLY DEFERRED so forward references pass when the final state is valid (see §5). |
| (b) Self-parent CHECK `parent_clause_id IS NULL OR parent_clause_id <> id` | (2) only. A CHECK sees one row at a time; it cannot see a 2-cycle or longer, where no single row references itself. | **Adopted**, as the enforcer of (2). Immediate — a self-parent is invalid in any insert order, so it needs no deferral. |
| (c) Trigger with a recursive ancestor walk (or materialised path) | (3), and as a backstop (1) and (2) for rows it can see. The only option of the three that can detect a multi-row cycle, because only a walk follows the chain. | **Adopted**, as the enforcer of (3). A deferred constraint trigger, so it judges the final state at commit (see §5). A materialised path column was rejected: it would add a stored column every writer must maintain, for no benefit over the walk on this table size. |

No subset suffices: (a) alone leaves self-parents and cycles; (b)
alone leaves cross-version parents and cycles; (c) alone cannot
reject a cross-tenant parent (the walk cannot see the other tenant's
row — see §3), so it needs (a) for property (1). The three together
are sufficient: every parent link is checked for version match by
the FK, for self-reference by the CHECK, and for cyclicity by the
walk — and the walk's version re-check is defence in depth behind
the FK (in the prototype runs the FK fires first for same-tenant
cross-version parents, so the trigger's version branch is a
backstop, not the primary rejector).

## 3. Trigger execution context — decided: plain function, invoker rights

The trigger function `public.check_clause_parent_acyclic()` is a
**plain (invoker-rights) function, NOT SECURITY DEFINER**, owned by
the migration role, with `SET search_path = ''` and every table
reference schema-qualified (`public.clauses`) — the same pinning
pattern as `private.is_member`.

Consequences, all verified by test:

- Its internal reads run as the writing role, so **RLS applies
  inside the walk**: it can only ever see rows the writer's tenant
  may see. It can never learn that another tenant's clause exists,
  and it can never leak one through an error message (its errors
  name only the row being written).
- A **cross-tenant parent is still rejected** — not by the walk (the
  parent row is invisible, so the walk ends and returns), but by the
  composite FK, whose check bypasses RLS: the `(version, parent)`
  pair does not exist in the unique index, so the insert fails with
  a foreign-key violation at commit. The battery test
  `test_008_invalid_fixture_battery_rejects_at_db_level` asserts
  exactly this case as the app role.
- A **SECURITY DEFINER function was rejected**: it would bypass RLS
  for its internal reads, giving the trigger visibility into other
  tenants' rows — a wider trust footprint for no enforcement gain,
  since the FK already handles the cross-tenant case. It would also
  need the `search_path` / ownership discipline of `is_member`
  without `is_member`'s justification (there the DEFINER is
  load-bearing for RLS itself; here it is not).
- The tenant context is present when the deferred trigger fires: the
  walk runs at commit, inside the same transaction, while the
  transaction-local `app.current_user_id` setting is still set. This
  was not assumed — the app-role 2-cycle and 3-cycle battery tests
  prove it empirically: the walk sees the same-transaction rows and
  raises. If the context were gone, RLS would hide every row and
  those cycles would commit; they do not.

## 4. The ancestor walk

For each inserted or updated row with a non-NULL parent, the trigger
walks up the parent chain starting at the parent:

- Reaching NULL (a root) → the row is fine.
- Reaching an id already in the visited set → cycle → raise.
- Reaching a parent row whose `document_version_id` differs from the
  new row's → cross-version → raise (backstop behind the FK).
- Reaching a parent row that is not visible / not found → return
  (the FK judges existence and version at commit).

Termination is structural, not a depth cap: each step adds one
distinct row id to the visited set, and the loop exits on NULL, on
NOT FOUND, or on a repeat — so it always terminates on a finite
table. Violations raise with `ERRCODE = '23514'`, so clients see a
`CheckViolation` (an integrity error), not a generic plpgsql
`RAISE`. The trigger fires on INSERT OR UPDATE, so a superuser
UPDATE that closes a cycle or moves a parent link across versions
is rejected too (verified in the prototype and the battery).

## 5. Re-segmentation compatibility — decided: DEFERRABLE, not parent-first-only

The service deletes a version's clauses and re-inserts parent-first
in one transaction (`clause_service.segment_version`). Two designs
were on the table: rely on that parent-first order with immediate
constraints, or make the constraints DEFERRABLE so any order within
a transaction passes when the final state is valid. **DEFERRABLE was
chosen** (both the composite FK and the trigger are DEFERRABLE
INITIALLY DEFERRED), because the "parent-first" guarantee holds
only for the service path — direct-SQL batches and future writers
cannot be assumed to order their inserts, and the task requires a
child inserted before its parent in the same transaction not to fail
when the final state is valid.

Evidence (all as the app role, on scratch databases):

- A 4-level chain commits parent-first AND child-first in one
  transaction (forward references).
- Mixed valid parents in one batch commit.
- Delete-all + re-insert of a nested set in one transaction commits
  with the new chain intact (the re-segmentation shape).
- The production service path is unchanged and green: the 17
  parent-invariant tests and the 6 clause tests pass with no service
  change, including re-segmentation with a new shape and
  re-segmentation preserving the prior segmentation on rejection.
- One behavioural consequence of deferral, recorded honestly: a
  foreign-key violation now surfaces at COMMIT, not at flush. The
  service still raises its generic 422 first (`validate_parent_links`
  runs before commit), so the API behaviour is unchanged; only a
  writer that bypasses the service sees the later error. The
  `test_nonexistent_parent_rejected_at_both_layers` test was updated
  for this timing (see §9).

## 6. RLS — unchanged, verified

008 adds no policy, removes none, and changes none. The migration
verifies the seventeen-policy set byte-identical before and after
(the 007 pattern), and the tests assert the same on scratch
databases. The app role's grants are unchanged (SELECT/INSERT/DELETE
on `clauses`, no UPDATE). The trigger needs no EXECUTE grant —
triggers fire as part of the triggering statement. Non-member writes
are still refused by RLS (`InsufficientPrivilege`), asserted in the
battery.

## 7. Fail-loud on existing data

`upgrade()` runs four audit queries (the `docs/m2/01` §13 queries)
BEFORE any DDL — cross-version parents, self-parents, dangling
parents, cycles — and raises `RuntimeError("008 REFUSED: ...")` with
the counts if any is non-zero. It never repairs or deletes a row;
the operator must resolve the rows first. The DDL is a second
backstop: the CHECK and the composite FK validate existing rows on
creation and would fail loudly too. The trigger cannot validate
pre-existing rows (triggers only fire on new writes), which is why
the explicit cycle pre-check is load-bearing — stated here so a
later reader does not assume the trigger covers old data.

Verified: on a 007 scratch database seeded with a cross-version
child, a self-parent, and a 2-cycle, the upgrade raises, stays at
007, and the row count is unchanged
(`test_008_refuses_invalid_existing_data_without_repair`).

## 8. Downgrade

Reversible, LOCAL-ONLY (the L1 rule): `downgrade()` drops the
trigger, the function, the composite FK, the self-parent CHECK, and
the unique index, and re-adds 007's existence-only FK
(`parent_clause_id REFERENCES clauses(id)`), restoring the 007 state
exactly. Verified by the upgrade/downgrade/upgrade round-trip test.
One honest caveat: re-adding the old FK validates existing rows —
if a superuser stored an invalid parent while 008 stood (trigger
disabled), the downgrade fails loudly rather than silently
accepting the row. On hosted Supabase, recovery is by re-running
`upgrade head`, never by downgrading.

## 9. What changed — and what deliberately did not

Changed (exclusive to this workstream):

- `backend/migrations/versions/008_m3a_parent_integrity.py` (new)
- `backend/tests/integration/test_migration_008.py` (new; 6 tests)
- `backend/tests/integration/test_parent_clause_invariant.py` —
  the two M2-C residual pins INVERTED (direct SQL now fails), the
  nonexistent-parent test updated for deferred-FK timing, and the
  module docstring rewritten. No other test in the file changed.
- `backend/tests/integration/test_migration_006.py` and
  `test_migration_007.py` — mechanical head pins only: `upgrade
  "head"` → `upgrade "006_m1_write_policies"` /
  `"007_m2a_clauses"`, so each file tests its own migration rather
  than whatever head happens to be. Plus a hermeticity fix found
  while landing 008 (see below).
- `backend/tests/integration/test_migration_compatibility.py` —
  mechanical head pins only: expected head version `007` → `008`
  in the five chain assertions (C1, C2, C3, hosted-downgrade
  refusal). This also proves 008 applies on the Supabase-shaped
  database as the non-superuser migrator role (C2).

Did NOT change:

- `backend/app/services/clause_service.py` — no service change was
  needed; `validate_parent_links` stays as the pre-commit check
  with the generic 422. (This workstream is the only one allowed to
  edit it; nothing required an edit.)
- `backend/app/models/tables.py` — the ORM still declares the
  single-column FK; the migration is the source of truth for the
  schema, and the model's FK only guides flush ordering, which the
  service already does parent-first.
- No RLS policy, grant, dependency, rule, or classifier change. No
  TF-IDF touch. Synthetic data only; $0.

Incidental finding fixed in passing (pre-existing, found by the
008 landing, not caused by it): the `_app_conn` helpers in
`test_migration_006.py` / `test_migration_007.py` connected to
`pactscope_test` (via `TEST_APP_URL` as-is) instead of the scratch
database, so their app-role batteries depended on leftover seed
data from other test files. It failed loudly once 008 landed
(`UniqueViolation` on a leftover version row in the 006
member-writes test). Both helpers now take the database name and
connect to the scratch DB (the pattern `test_migration_compatibility`
already uses); the 006/007 suites are hermetic again (3/3 and 5/5
standalone).

## 10. Verification evidence

Scratch-first prototype (before the migration file existed;
`~/workspace/m3a-scratch/proto_battery.py`, `proto_precheck.py` —
scratch scripts, not repo files): **16/16 checks passed** —
cross-version (same contract / other contract), cross-tenant,
nonexistent parent, self-parent, 2-cycle, 3-cycle all rejected as
the app role; 4-level chains parent-first and child-first,
mixed valid parents, and delete + re-insert re-segmentation all
committed; superuser self-parent, 2-cycle via UPDATE, and
cross-version UPDATE all rejected; non-member INSERT still refused
by RLS; policy count still 17. Pre-check prototype: **7/7** — all
four violation classes detected on a dirty 007 database, CHECK and
FK creation each failed loudly, no row repaired or deleted.

Targeted pytest runs (each file alone; JUnit XML counts):

| File | Result |
|---|---|
| `tests/integration/test_migration_008.py` | 6 passed, 0 failed, 0 skipped |
| `tests/integration/test_migration_006.py` | 3 passed, 0 failed, 0 skipped |
| `tests/integration/test_migration_007.py` | 5 passed, 0 failed, 0 skipped |
| `tests/integration/test_migration_compatibility.py` | 8 passed, 0 failed, 0 skipped |
| `tests/integration/test_parent_clause_invariant.py` | 17 passed, 0 failed, 0 skipped |
| `tests/integration/test_clauses.py` | 6 passed, 0 failed, 0 skipped |
| `tests/api/test_clause_endpoints.py` | 5 passed, 0 failed, 0 skipped (1 pre-existing Starlette `httpx` deprecation warning, unrelated) |

`ruff check` and `ruff format --check` clean on every file touched
(migration, all six test files). Full backend suite NOT run — that
is the coordinator's gate.

Application to the real databases (after scratch verification
passed): `scripts/db-migrate.sh` upgraded dev 007 → 008;
`scripts/db-migrate.sh test` confirmed test already at 008 (the
pytest session fixture had applied it). Verified directly on both
databases: version `008_m3a_parent_integrity`, 17 policies, unique +
composite FK + CHECK present, old FK gone, trigger deferrable and
initially deferred, function NOT security definer. Invariant (17/17)
and migration-008 (6/6) suites re-run after application, green.

## 11. Residual limitations (stated plainly)

- **No DB constraint binds a superuser.** A superuser can disable
  or drop the trigger (and the FK). What 008 binds is every
  non-superuser writer, including the app role via direct SQL — and
  it makes a superuser's *accidental* bad write fail while the
  trigger stands. This is unchanged from the M2-C statement, except
  the "accidental" half is now enforced.
- **The trigger's version check is a backstop, not the primary
  rejector.** For a same-tenant cross-version parent the FK fires
  first at commit; for a cross-tenant parent the walk cannot see
  the row and the FK rejects. If the FK were ever removed, the
  trigger alone would still reject same-tenant cross-version
  parents it can see — but it could never reject a cross-tenant
  one. Do not remove the FK.
- **Deferred errors surface at commit.** A writer that bypasses the
  service and the service's validation sees a foreign-key
  violation at commit rather than at flush. Through the service,
  `validate_parent_links` still raises the generic 422 first; if
  validation ever missed a bad parent, the commit failure would
  surface as a 500 via the service's generic handler, not a 422.
  That path is defence-in-depth failing closed, not a user-facing
  contract — recorded here so it is not mistaken for one.
- **No runtime detector exists.** As in M2-C, detection of a
  violation in a database where the trigger was disabled is by the
  audit queries in `docs/m2/01` §13. The migration's pre-checks run
  once, at upgrade time; they do not monitor afterwards.
- **`validate_parent_links` still checks membership only.** It does
  not detect self-parents or cycles, and now does not need to — the
  database rejects those shapes. If the database enforcement were
  ever removed, the service gap would return; the inverted tests in
  `test_parent_clause_invariant.py` would fail loudly in that case.
- **Second write path tripwire (unchanged from M2-C).** If a second
  clause-writing path is ever added, it must call
  `validate_parent_links` (or rely on the database, which now
  enforces the invariant for any writer). The database layer makes
  this tripwire less sharp than it was — but the service-level 422
  and its no-leak property still depend on the validation call.

## 12. Shared-doc updates needed (coordinator-owned)

The DATABASE.md §4/§6 parent-invariant notes, the SECURITY.md §4
M2-C note, and the `docs/m2/01` §13 residual text still describe
the M2-C "NO migration 008" decision and the demonstrated residual.
They must be rewritten to record that 008 landed and the residual
is closed (except the superuser caveat above). The exact
replacement text is in the M3-A workstream B final report — this
workstream does not edit shared docs.
