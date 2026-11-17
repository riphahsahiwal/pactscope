"""004: move the RLS membership helper to the controlled ``private`` schema.

Migration 002 created ``auth.is_member(uuid)`` in the ``auth`` schema.
That cannot run on hosted Supabase: writes to the ``auth`` schema have
been blocked since 21 April 2025, and a custom role cannot execute
``auth.uid()`` directly there (no ``USAGE`` on the schema, ungrantable,
42501). This migration moves the helper to a schema the project
controls, so the same Alembic chain works locally and on hosted
Supabase (Option 1, guarded single chain — founder decision, Gate 2
readiness report Revision 2/3, §4.5).

Why the policies still work after the move (corrected mechanism,
Revision 3): RLS policy expressions are evaluated with the privileges
of the user running the query — the querying role, not the table owner
(PostgreSQL documentation, Row Security Policies; migration 003's own
docstring states the same rule). The policies work because they call a
``SECURITY DEFINER`` function owned by ``postgres``: the function body
— including the ``auth.uid()`` call inside it — executes as its owner.
The querying role needs only ``EXECUTE`` on the helper, which this
migration grants to ``pactscope_app`` (that grant is load-bearing for
RLS itself). A policy calling ``auth.uid()`` directly would fail on
hosted with 42501; after this migration no policy does.

SAFE ORDER (founder requirement): policies are migrated BEFORE the
obsolete helper is removed. The upgrade is:
  1. create schema ``private`` and ``private.is_member(uuid)`` plus the
     ``private.current_user_id()`` wrapper (both ``SECURITY DEFINER``,
     owned by the migration role — ``postgres`` in both real
     environments — pinned ``search_path = ''``, schema-qualified);
  2. re-point all TEN policies (across the six tables) to
     ``private.is_member`` (drop + recreate; works from either starting
     state — the 001 ``auth.uid()``-direct form on hosted, where 002 was
     skipped, or the 002 ``auth.is_member`` form locally);
  3. VERIFY via ``pg_policy`` that all ten policies reference
     ``private.is_member`` and none references ``auth.is_member``;
     the migration raises and rolls back if any check fails;
  4. ONLY THEN drop ``auth.is_member(uuid)`` (``IF EXISTS`` — a no-op
     on hosted, where 002 never created it);
  5. grants: ``EXECUTE`` on both functions to ``pactscope_app`` only,
     ``USAGE ON SCHEMA private`` to ``pactscope_app``.

The downgrade reverses that order (recreate ``auth.is_member``,
restore its 003 grants, re-point the ten policies back, verify, then
drop the ``private`` functions and schema) and is LOCAL-ONLY: it
refuses on a Supabase-managed database, because downgrading there
would recreate the dependency on the managed ``auth`` schema. On
hosted, recovery is by re-running ``upgrade head``, never by
downgrading. All downgrades in this chain refuse on managed databases.
"""

revision = "004_move_is_member_to_private"
down_revision = "003_restrict_is_member_execute"
branch_labels = None
depends_on = None


# The ten policies, in the exact form migration 002 created them, with
# the helper re-pointed to private.is_member. Kept as data so the
# upgrade, the downgrade and the verification all use one definition.
POLICIES = [
    (
        "organizations_select",
        "organizations",
        "FOR SELECT USING (private.is_member(organizations.id))",
    ),
    (
        "organization_members_select",
        "organization_members",
        "FOR SELECT USING (private.is_member(organization_members.organization_id))",
    ),
    (
        "contracts_select",
        "contracts",
        "FOR SELECT USING (private.is_member(contracts.organization_id))",
    ),
    (
        "contracts_insert",
        "contracts",
        "FOR INSERT WITH CHECK (private.is_member(contracts.organization_id))",
    ),
    (
        "contracts_update",
        "contracts",
        "FOR UPDATE USING (private.is_member(contracts.organization_id)) "
        "WITH CHECK (private.is_member(contracts.organization_id))",
    ),
    (
        "contracts_delete",
        "contracts",
        "FOR DELETE USING (private.is_member(contracts.organization_id))",
    ),
    (
        "document_versions_select",
        "document_versions",
        "FOR SELECT USING (EXISTS (SELECT 1 FROM public.contracts c "
        "WHERE c.id = document_versions.contract_id "
        "AND private.is_member(c.organization_id)))",
    ),
    (
        "document_pages_select",
        "document_pages",
        "FOR SELECT USING (EXISTS (SELECT 1 FROM public.document_versions v "
        "JOIN public.contracts c ON c.id = v.contract_id "
        "WHERE v.id = document_pages.document_version_id "
        "AND private.is_member(c.organization_id)))",
    ),
    (
        "audit_events_select",
        "audit_events",
        "FOR SELECT USING (private.is_member(audit_events.organization_id))",
    ),
    (
        "audit_events_insert",
        "audit_events",
        "FOR INSERT WITH CHECK (private.is_member(audit_events.organization_id))",
    ),
]

# Same ten policies in the 002 form (auth.is_member), for the downgrade.
POLICIES_AUTH_FORM = [
    (name, table, clause.replace("private.is_member", "auth.is_member"))
    for name, table, clause in POLICIES
]

CREATE_PRIVATE_FUNCTIONS_DDL = """
CREATE SCHEMA IF NOT EXISTS private;

CREATE OR REPLACE FUNCTION private.is_member(org_id uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.organization_members m
        WHERE m.organization_id = org_id
          AND m.user_id = auth.uid()
    )
$$;

-- Identity read-back for the application role. SECURITY DEFINER owned
-- by the migration role (postgres in both real environments), so its
-- internal auth.uid() call executes as the owner, who holds USAGE on
-- the auth schema. The app role must never call auth.uid() directly.
CREATE OR REPLACE FUNCTION private.current_user_id() RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
    SELECT auth.uid()
$$;
"""

CREATE_AUTH_IS_MEMBER_DDL = """
CREATE OR REPLACE FUNCTION auth.is_member(org_id uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.organization_members m
        WHERE m.organization_id = org_id
          AND m.user_id = auth.uid()
    )
$$;
"""


def _policies_sql(policies) -> str:
    """DROP + CREATE for a list of (name, table, clause) policies."""
    parts = []
    for name, table, clause in policies:
        parts.append(f"DROP POLICY IF EXISTS {name} ON {table};")
        parts.append(f"CREATE POLICY {name} ON {table} {clause};")
    return "\n".join(parts)


def _verify_policies_call(bind, helper: str) -> None:
    """Fail closed unless all ten policies call ``helper`` and none calls
    the other helper. ``helper`` is 'private.is_member' or
    'auth.is_member'; the other name is derived from it."""
    from sqlalchemy import text

    other = "auth.is_member" if helper == "private.is_member" else "private.is_member"
    rows = bind.execute(
        text(
            "SELECT pol.polname, "
            "COALESCE(pg_get_expr(pol.polqual, pol.polrelid), ''), "
            "COALESCE(pg_get_expr(pol.polwithcheck, pol.polrelid), '') "
            "FROM pg_policy pol "
            "JOIN pg_class c ON c.oid = pol.polrelid "
            "WHERE c.relname IN ('organizations', 'organization_members', "
            "'contracts', 'document_versions', 'document_pages', "
            "'audit_events')"
        )
    ).fetchall()
    if len(rows) != 10:
        raise RuntimeError(f"004 verification failed: expected 10 RLS policies, found {len(rows)}")
    for name, using, with_check in rows:
        expr = using + " " + with_check
        if helper not in expr:
            raise RuntimeError(f"004 verification failed: policy {name} does not call {helper}")
        if other in expr:
            raise RuntimeError(f"004 verification failed: policy {name} still calls {other}")


def _verify_private_functions(bind) -> None:
    """Fail closed unless both private functions exist, are SECURITY
    DEFINER, and are owned by the role running the migration."""
    from sqlalchemy import text

    rows = bind.execute(
        text(
            "SELECT p.proname, p.prosecdef, pg_get_userbyid(p.proowner) = current_user "
            "FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
            "WHERE n.nspname = 'private' AND p.proname IN ('is_member', 'current_user_id')"
        )
    ).fetchall()
    found = {name: (secdef, owned) for name, secdef, owned in rows}
    for name in ("is_member", "current_user_id"):
        if name not in found:
            raise RuntimeError(f"004 verification failed: private.{name} does not exist")
        secdef, owned = found[name]
        if not secdef:
            raise RuntimeError(f"004 verification failed: private.{name} is not SECURITY DEFINER")
        if not owned:
            raise RuntimeError(
                f"004 verification failed: private.{name} is not owned by the "
                "migration role (must be postgres in real environments)"
            )


def _is_supabase_managed(bind) -> bool:
    """True when this database is Supabase-managed; False for a local
    database. Raises RuntimeError for any unexpected auth-schema state
    (fail closed). See migration 001 for the full state table."""
    from sqlalchemy import text

    row = bind.execute(
        text(
            "SELECT r.rolname AS owner, pg_get_functiondef(p.oid) AS definition "
            "FROM pg_proc p "
            "JOIN pg_namespace n ON n.oid = p.pronamespace "
            "JOIN pg_roles r ON r.oid = p.proowner "
            "WHERE n.nspname = 'auth' AND p.proname = 'uid'"
        )
    ).fetchone()
    if row is None:
        schema = bind.execute(text("SELECT 1 FROM pg_namespace WHERE nspname = 'auth'")).fetchone()
        if schema is not None:
            raise RuntimeError(
                "004 downgrade refused: schema auth exists but auth.uid() does "
                "not — unexpected state; refusing to guess."
            )
        return False
    owner, definition = row
    is_local_stub = "app.current_user_id" in (definition or "")
    if owner == "supabase_auth_admin":
        if is_local_stub:
            raise RuntimeError(
                "004 downgrade refused: auth.uid() is owned by "
                "supabase_auth_admin but its definition is the local stub "
                "(reads app.current_user_id) — unexpected state."
            )
        return True
    if is_local_stub:
        # The local stub created by migration 001, owned by the migration
        # role (postgres in real environments). A local database is NOT
        # managed, so the downgrade may proceed.
        return False
    raise RuntimeError(
        f"004 downgrade refused: auth.uid() is owned by '{owner}' and its "
        "definition is not the local stub — unexpected state; refusing "
        "to downgrade rather than recreate a dependency on it."
    )


def upgrade() -> None:
    """Apply migration 004 in the safe order: create, re-point, verify,
    then drop."""
    from alembic import context, op

    if context.is_offline_mode():
        raise RuntimeError(
            "004 requires a live database connection (online mode): the "
            "upgrade verifies the policies against the live catalog; "
            "refusing to run offline."
        )
    op.execute(CREATE_PRIVATE_FUNCTIONS_DDL)
    op.execute(_policies_sql(POLICIES))
    bind = op.get_bind()
    _verify_private_functions(bind)
    _verify_policies_call(bind, "private.is_member")
    # Only now, with every policy verified on the new helper, may the
    # old helper go. IF EXISTS: a no-op on hosted, where 002 was skipped.
    op.execute("DROP FUNCTION IF EXISTS auth.is_member(uuid);")
    op.execute(
        """
        REVOKE ALL ON FUNCTION private.is_member(uuid) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION private.is_member(uuid) TO pactscope_app;
        REVOKE ALL ON FUNCTION private.current_user_id() FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION private.current_user_id() TO pactscope_app;
        GRANT USAGE ON SCHEMA private TO pactscope_app;
        """
    )


def downgrade() -> None:
    """Reverse migration 004. LOCAL-ONLY: refuses on a Supabase-managed
    database, because it would recreate the dependency on the managed
    auth schema. On hosted, recover by re-running `upgrade head`."""
    from alembic import context, op

    if context.is_offline_mode():
        raise RuntimeError(
            "004 downgrade requires a live database connection (online "
            "mode); refusing to run offline."
        )
    bind = op.get_bind()
    if _is_supabase_managed(bind):
        raise RuntimeError(
            "004 downgrade refused: this is a Supabase-managed database. "
            "Downgrading would recreate the dependency on the managed auth "
            "schema. Recover by re-running `alembic upgrade head` instead."
        )
    # Reverse order: recreate the old helper and restore its grants
    # FIRST, re-point the policies back, verify, and only then drop the
    # private functions and schema.
    op.execute(CREATE_AUTH_IS_MEMBER_DDL)
    op.execute(
        """
        REVOKE ALL ON FUNCTION auth.is_member(uuid) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION auth.is_member(uuid) TO pactscope_app;
        """
    )
    op.execute(_policies_sql(POLICIES_AUTH_FORM))
    _verify_policies_call(bind, "auth.is_member")
    op.execute(
        """
        DROP FUNCTION IF EXISTS private.current_user_id();
        DROP FUNCTION IF EXISTS private.is_member(uuid);
        REVOKE USAGE ON SCHEMA private FROM pactscope_app;
        DROP SCHEMA IF EXISTS private;
        """
    )
