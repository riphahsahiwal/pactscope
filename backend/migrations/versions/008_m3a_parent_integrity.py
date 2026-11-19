"""008: M3-A database-level parent integrity for ``clauses``
(docs/m3/02-database-parent-integrity.md, DATABASE.md §4/§6).

The M2-C report demonstrated that service-layer validation alone does
not bind direct database writers: a direct app-role INSERT with a
cross-version parent SUCCEEDS, a direct INSERT with the row as its
own parent SUCCEEDS, and a superuser UPDATE can create a 2-cycle.
This migration enforces the parent invariant in the database with
the smallest combination that covers all three properties:

(a) Composite FK ``(document_version_id, parent_clause_id)``
    REFERENCES ``clauses (document_version_id, id)`` — enforces (1):
    parent and child in the SAME document version (hence same
    contract, same tenant). It replaces the existence-only self-FK
    from 007 (``parent_clause_id REFERENCES clauses(id)``), which it
    subsumes: a ``(version, parent)`` pair in the unique index
    implies a row with that id exists. The FK is DEFERRABLE
    INITIALLY DEFERRED, so a child inserted before its parent in the
    same transaction passes when the final state is valid (forward
    references), and so re-segmentation (delete + re-insert in one
    transaction) is judged on its final state. The FK check itself
    bypasses RLS, so a cross-tenant parent — invisible to the
    writer's RLS — is still rejected by the FK.
(b) Self-parent CHECK ``parent_clause_id IS NULL OR
    parent_clause_id <> id`` — enforces (2). Immediate: a self-parent
    is invalid in any insert order, so it needs no deferral.
(c) Deferred constraint trigger ``trg_clauses_parent_acyclic`` with
    a recursive ancestor walk — enforces (3): no parent cycle of any
    length can be persisted. The trigger function is PLAIN
    (invoker rights, NOT SECURITY DEFINER): its internal reads run
    as the writing role, so RLS applies and it can never see another
    tenant's rows. A parent it cannot see is left to the composite
    FK, which judges existence and version at commit. The walk also
    re-checks version membership for every visible ancestor
    (defence in depth behind the FK) and terminates: each step adds
    one distinct row id to a visited set, and a repeat raises. The
    trigger is DEFERRABLE INITIALLY DEFERRED for the same
    forward-reference reason as the FK. Violations raise with
    ERRCODE 23514, so clients see a CheckViolation (an integrity
    error), not a generic plpgsql RAISE.

Fail-loud on existing data: upgrade() runs the audit queries from
``docs/m2/01`` §13 (cross-version parents, self-parents, dangling
parents, cycles) BEFORE any DDL and raises on any violation — it
never repairs or deletes a row. The DDL itself is a second backstop:
the CHECK and the composite FK validate existing rows on creation
and would fail loudly too (the trigger cannot validate pre-existing
rows, which is why the explicit cycle pre-check is load-bearing).

RLS: no policy is added, removed, or changed — the seventeen-policy
set is verified byte-identical before and after (same pattern as
007). The app role's grants are unchanged (SELECT/INSERT/DELETE, no
UPDATE): the trigger needs no EXECUTE grant (triggers fire as part
of the triggering statement).

Re-segmentation: the service deletes a version's clauses and
re-inserts parent-first in one transaction; both the FK and the
trigger check at commit, so the delete + re-insert is judged on its
final state. Verified by the migration tests (delete + re-insert of
a nested set in one transaction commits; child-first batch commits).

Superuser residual: no DB constraint binds a superuser — a
superuser can disable or drop the trigger (and the FK). What the
migration does bind is every non-superuser writer, including the
app role via direct SQL, and it makes a superuser's accidental
bad write fail (UPDATE creating a cycle, self-parent INSERT,
cross-version UPDATE are all rejected while the trigger/FK stand).
The downgrade is LOCAL-ONLY (the L1 rule): it drops the trigger,
function, FK, CHECK, and unique index, and re-adds 007's
existence-only FK, restoring the 007 state exactly. On hosted
Supabase, recovery is by re-running ``upgrade head``, never by
downgrading.
"""

revision = "008_m3a_parent_integrity"
down_revision = "007_m2a_clauses"
branch_labels = None
depends_on = None

EXPECTED_17 = {
    "organizations_select",
    "organization_members_select",
    "contracts_select",
    "contracts_insert",
    "contracts_update",
    "contracts_delete",
    "document_versions_select",
    "document_versions_insert",
    "document_versions_update",
    "document_pages_select",
    "document_pages_insert",
    "document_pages_delete",
    "clauses_select",
    "clauses_insert",
    "clauses_delete",
    "audit_events_select",
    "audit_events_insert",
}

OLD_PARENT_FK = "clauses_parent_clause_id_fkey"
UNIQUE_VERSION_ID = "uq_clauses_version_id"
COMPOSITE_FK = "fk_clauses_parent_same_version"
SELF_PARENT_CHECK = "ck_clauses_parent_not_self"
TRIGGER_FUNCTION = "check_clause_parent_acyclic"
TRIGGER_NAME = "trg_clauses_parent_acyclic"

# The cycle audit query from docs/m2/01 §13, as a count: any row
# whose parent pointer leads back into its own ancestor path is a
# cycle (a self-parent counts too — it is also caught by the
# self-parent count, so the cycle count may exceed the cycle-only
# number; either count > 0 fails the migration).
_CYCLE_COUNT_SQL = (
    "WITH RECURSIVE walk(id, parent_clause_id, depth, path) AS ("
    "  SELECT id, parent_clause_id, 1, ARRAY[id] FROM clauses"
    "  WHERE parent_clause_id IS NOT NULL"
    "  UNION ALL"
    "  SELECT c.id, c.parent_clause_id, w.depth + 1, w.path || c.id"
    "  FROM clauses c JOIN walk w ON w.parent_clause_id = c.id"
    "  WHERE NOT (c.id = ANY (w.path))"
    ") SELECT count(*) FROM walk WHERE parent_clause_id = ANY (path)"
)

_TRIGGER_FUNCTION_SQL = (
    "CREATE OR REPLACE FUNCTION public.check_clause_parent_acyclic()"
    " RETURNS trigger LANGUAGE plpgsql SET search_path = '' AS $func$"
    " DECLARE"
    "  v_next_parent uuid;"
    "  v_next_version uuid;"
    "  v_current uuid;"
    "  v_seen uuid[] := ARRAY[]::uuid[];"
    " BEGIN"
    "  IF NEW.parent_clause_id IS NULL THEN RETURN NEW; END IF;"
    "  v_seen := ARRAY[NEW.id];"
    "  v_current := NEW.parent_clause_id;"
    "  LOOP"
    "    IF v_current IS NULL THEN RETURN NEW; END IF;"
    "    IF v_current = ANY (v_seen) THEN"
    "      RAISE EXCEPTION 'clause % has a cyclic parent chain', NEW.id"
    "        USING ERRCODE = '23514';"
    "    END IF;"
    "    v_seen := v_seen || v_current;"
    "    SELECT c.parent_clause_id, c.document_version_id"
    "      INTO v_next_parent, v_next_version"
    "      FROM public.clauses c WHERE c.id = v_current;"
    "    IF NOT FOUND THEN"
    "      RETURN NEW;"
    "    END IF;"
    "    IF v_next_version <> NEW.document_version_id THEN"
    "      RAISE EXCEPTION"
    "        'clause % has a parent in a different document version', NEW.id"
    "        USING ERRCODE = '23514';"
    "    END IF;"
    "    v_current := v_next_parent;"
    "  END LOOP;"
    " END;"
    " $func$;"
)


def _policy_snapshot(bind) -> dict:
    """{(table, name): (using, with_check)} for every RLS policy on
    the application tables, clauses included (mirrors 007)."""
    from sqlalchemy import text

    rows = bind.execute(
        text(
            "SELECT c.relname, pol.polname, "
            "COALESCE(pg_get_expr(pol.polqual, pol.polrelid), ''), "
            "COALESCE(pg_get_expr(pol.polwithcheck, pol.polrelid), '') "
            "FROM pg_policy pol "
            "JOIN pg_class c ON c.oid = pol.polrelid "
            "WHERE c.relname IN ('organizations', 'organization_members', "
            "'contracts', 'document_versions', 'document_pages', "
            "'clauses', 'audit_events')"
        )
    ).fetchall()
    return {(table, name): (using, check) for table, name, using, check in rows}


def _verify_policies(bind, before: dict) -> None:
    """Fail closed unless the seventeen-policy set holds byte-identical
    to before: 008 adds no policy and must drift none."""
    after = _policy_snapshot(bind)
    if len(after) != 17:
        raise RuntimeError(f"008 verification failed: expected 17 RLS policies, found {len(after)}")
    for key in before:
        if after.get(key) != before[key]:
            raise RuntimeError(f"008 verification failed: policy {key} drifted")
    names = {name for (_table, name) in after}
    if names != EXPECTED_17:
        raise RuntimeError(
            "008 verification failed: policy set mismatch — "
            f"missing {sorted(EXPECTED_17 - names)}, "
            f"unexpected {sorted(names - EXPECTED_17)}"
        )


def _check_existing_data(bind) -> None:
    """Fail loudly on any existing parent-invariant violation. Never
    repairs or deletes a row: the migration stops here and the
    operator must resolve the rows first (audit queries in
    docs/m2/01 §13)."""
    from sqlalchemy import text

    checks = [
        (
            "cross-version parents",
            "SELECT count(*) FROM clauses c JOIN clauses p "
            "ON p.id = c.parent_clause_id "
            "WHERE p.document_version_id <> c.document_version_id",
        ),
        (
            "self-parents",
            "SELECT count(*) FROM clauses WHERE parent_clause_id = id",
        ),
        (
            "dangling parents",
            "SELECT count(*) FROM clauses c WHERE c.parent_clause_id IS NOT NULL "
            "AND NOT EXISTS (SELECT 1 FROM clauses p WHERE p.id = c.parent_clause_id)",
        ),
        ("cycles", _CYCLE_COUNT_SQL),
    ]
    problems = []
    for label, sql in checks:
        count = bind.execute(text(sql)).scalar_one()
        if count:
            problems.append(f"{count} {label}")
    if problems:
        raise RuntimeError(
            "008 REFUSED: existing clauses violate the parent invariant ("
            + "; ".join(problems)
            + "). Resolve the rows first — this migration never repairs "
            "or deletes data. Audit queries: docs/m2/01 §13."
        )


def _verify_catalog(bind) -> None:
    """Fail closed unless the new objects exist with the intended
    shape and the old existence-only FK is gone."""
    from sqlalchemy import text

    def _one(sql: str) -> object:
        return bind.execute(text(sql)).scalar_one()

    if not _one(
        "SELECT count(*) = 1 FROM pg_constraint WHERE conrelid = 'clauses'::regclass "
        f"AND conname = '{UNIQUE_VERSION_ID}' AND contype = 'u'"
    ):
        raise RuntimeError("008 verification failed: unique (document_version_id, id) missing")
    fk = bind.execute(
        text(
            "SELECT condeferrable, condeferred FROM pg_constraint "
            "WHERE conrelid = 'clauses'::regclass "
            f"AND conname = '{COMPOSITE_FK}' AND contype = 'f'"
        )
    ).fetchone()
    if fk is None or not (fk[0] and fk[1]):
        raise RuntimeError(
            "008 verification failed: composite parent FK missing or not "
            "DEFERRABLE INITIALLY DEFERRED"
        )
    if not _one(
        "SELECT count(*) = 1 FROM pg_constraint WHERE conrelid = 'clauses'::regclass "
        f"AND conname = '{SELF_PARENT_CHECK}' AND contype = 'c'"
    ):
        raise RuntimeError("008 verification failed: self-parent CHECK missing")
    fn = bind.execute(
        text(
            "SELECT prosecdef, pg_get_functiondef(oid) FROM pg_proc "
            "WHERE pronamespace = 'public'::regnamespace "
            f"AND proname = '{TRIGGER_FUNCTION}'"
        )
    ).fetchone()
    if fn is None or fn[0] is True or "search_path" not in fn[1]:
        raise RuntimeError(
            "008 verification failed: trigger function missing, SECURITY "
            "DEFINER, or without a pinned search_path"
        )
    trg = bind.execute(
        text(
            "SELECT tgdeferrable, tginitdeferred FROM pg_trigger "
            "WHERE tgrelid = 'clauses'::regclass "
            f"AND tgname = '{TRIGGER_NAME}' AND NOT tgisinternal"
        )
    ).fetchone()
    if trg is None or not (trg[0] and trg[1]):
        raise RuntimeError(
            "008 verification failed: acyclic trigger missing or not DEFERRABLE INITIALLY DEFERRED"
        )
    if _one(
        "SELECT count(*) FROM pg_constraint WHERE conrelid = 'clauses'::regclass "
        f"AND conname = '{OLD_PARENT_FK}'"
    ):
        raise RuntimeError("008 verification failed: old existence-only parent FK still present")


def upgrade() -> None:
    """Apply migration 008: fail loudly on invalid existing data,
    then replace the existence-only parent FK with the same-version
    composite FK (deferred), add the self-parent CHECK, and add the
    deferred acyclic trigger. Verifies the seventeen-policy set is
    byte-identical and the new catalog objects exist."""
    from alembic import context, op
    from sqlalchemy import text

    if context.is_offline_mode():
        raise RuntimeError(
            "008 requires a live database connection (online mode): the "
            "upgrade pre-checks existing data and verifies the RLS "
            "policies against the live catalog; refusing to run offline."
        )
    bind = op.get_bind()
    before = _policy_snapshot(bind)
    if {name for (_table, name) in before} != EXPECTED_17:
        raise RuntimeError(
            "008 verification failed: expected the seventeen-policy set "
            f"before upgrade, found {sorted({name for (_t, name) in before})}"
        )
    old_fk = bind.execute(
        text(
            "SELECT count(*) FROM pg_constraint WHERE conrelid = 'clauses'::regclass "
            f"AND conname = '{OLD_PARENT_FK}' AND contype = 'f'"
        )
    ).scalar_one()
    if old_fk != 1:
        raise RuntimeError(
            "008 REFUSED: expected exactly one old parent FK "
            f"'{OLD_PARENT_FK}' on clauses, found {old_fk} — inspect "
            "pg_constraint before proceeding"
        )
    _check_existing_data(bind)

    op.execute(
        "ALTER TABLE public.clauses ADD CONSTRAINT "
        f"{UNIQUE_VERSION_ID} UNIQUE (document_version_id, id);"
    )
    op.execute(f"ALTER TABLE public.clauses DROP CONSTRAINT {OLD_PARENT_FK};")
    op.execute(
        "ALTER TABLE public.clauses ADD CONSTRAINT "
        f"{COMPOSITE_FK} FOREIGN KEY (document_version_id, parent_clause_id) "
        "REFERENCES public.clauses (document_version_id, id) "
        "DEFERRABLE INITIALLY DEFERRED;"
    )
    op.execute(
        "ALTER TABLE public.clauses ADD CONSTRAINT "
        f"{SELF_PARENT_CHECK} CHECK (parent_clause_id IS NULL OR parent_clause_id <> id);"
    )
    op.execute(_TRIGGER_FUNCTION_SQL)
    op.execute(
        "CREATE CONSTRAINT TRIGGER "
        f"{TRIGGER_NAME} AFTER INSERT OR UPDATE ON public.clauses "
        "DEFERRABLE INITIALLY DEFERRED FOR EACH ROW "
        f"EXECUTE FUNCTION public.{TRIGGER_FUNCTION}();"
    )
    _verify_policies(bind, before)
    _verify_catalog(bind)


def downgrade() -> None:
    """Reverse migration 008. LOCAL-ONLY: drops the trigger, function,
    composite FK, self-parent CHECK, and unique index, and re-adds
    007's existence-only parent FK, restoring the 007 state exactly.
    On hosted Supabase, recover by re-running ``upgrade head``
    instead. NOTE: re-adding the old FK validates existing rows — if
    a superuser stored an invalid parent while 008 stood (trigger
    disabled), the downgrade fails loudly rather than silently
    accepting the row."""
    from alembic import context, op

    if context.is_offline_mode():
        raise RuntimeError(
            "008 downgrade requires a live database connection (online "
            "mode); refusing to run offline."
        )
    op.execute(f"DROP TRIGGER IF EXISTS {TRIGGER_NAME} ON public.clauses;")
    op.execute(f"DROP FUNCTION IF EXISTS public.{TRIGGER_FUNCTION}();")
    op.execute(f"ALTER TABLE public.clauses DROP CONSTRAINT IF EXISTS {COMPOSITE_FK};")
    op.execute(f"ALTER TABLE public.clauses DROP CONSTRAINT IF EXISTS {SELF_PARENT_CHECK};")
    op.execute(f"ALTER TABLE public.clauses DROP CONSTRAINT IF EXISTS {UNIQUE_VERSION_ID};")
    op.execute(
        "ALTER TABLE public.clauses ADD CONSTRAINT "
        f"{OLD_PARENT_FK} FOREIGN KEY (parent_clause_id) REFERENCES public.clauses(id);"
    )
