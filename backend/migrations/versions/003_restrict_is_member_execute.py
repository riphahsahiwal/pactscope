"""003: restrict EXECUTE on the SECURITY DEFINER membership helper.

``auth.is_member(uuid)`` (migration 002) is SECURITY DEFINER, owned by
the superuser, and its default access was EXECUTE to PUBLIC: any
database role could call it. The practical exposure was small — the
function only answers whether *the caller's own* user id is a member
of a given organisation, and organisation ids are unguessable UUIDs —
but least privilege requires the only caller, the application role,
to be the only role that can execute it.

This migration revokes PUBLIC and grants EXECUTE to ``pactscope_app``
only. RLS policies run as the querying role, which is always the app
role in the application and in tests, so policy evaluation is
unaffected. The superuser bypasses RLS and never needs EXECUTE here.

``auth.uid()`` is deliberately NOT restricted: it is invoker-rights,
returns only the caller's own transaction setting, and is invoked
implicitly by policies for whichever role queries a protected table.

GUARD (2026-11-17, Phase L1, founder-approved): on a Supabase-managed
database the upgrade is skipped — ``auth.is_member`` does not exist
there (migration 002 was skipped), so the REVOKE/GRANT statements
would fail. Migration 004 carries the equivalent grants for
``private.is_member``. The guard uses the same fail-closed detection
as migration 001.

DOWNGRADE (amended 2026-11-17, Phase L1): LOCAL-ONLY — refuses on a
Supabase-managed database.
"""

revision = "003_restrict_is_member_execute"
down_revision = "002_rls_recursion_fix"
branch_labels = None
depends_on = None


DDL = """
REVOKE ALL ON FUNCTION auth.is_member(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth.is_member(uuid) TO pactscope_app;
"""


def _detect_auth_state(bind) -> str:
    """Detect the state of the ``auth`` schema for this database.

    Returns "local" or "managed". Raises RuntimeError for any
    unexpected state (fail closed). Duplicated intentionally from
    migration 001 so each migration stays self-contained; see 001 for
    the full state table.
    """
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
                "003 refused: schema auth exists but auth.uid() does not — "
                "unexpected state; refusing to guess."
            )
        return "local"
    owner, definition = row
    is_local_stub = "app.current_user_id" in (definition or "")
    if owner == "supabase_auth_admin":
        if is_local_stub:
            raise RuntimeError(
                "003 refused: auth.uid() is owned by supabase_auth_admin but "
                "its definition is the local stub — unexpected state."
            )
        return "managed"
    if is_local_stub:
        # The local stub created by migration 001, owned by the migration
        # role (postgres in real environments). By the time 003 runs in
        # the same chain, the stub already exists -- that is the LOCAL
        # state, not an unexpected one.
        return "local"
    raise RuntimeError(
        f"003 refused: auth.uid() is owned by '{owner}' and its definition "
        "is not the local stub — unexpected state; refusing to proceed."
    )


def upgrade() -> None:
    """Apply migration 003 (skipped on a Supabase-managed database,
    where auth.is_member does not exist; migration 004 carries the
    equivalent grants for private.is_member)."""
    from alembic import context, op

    if context.is_offline_mode():
        raise RuntimeError(
            "003 requires a live database connection (online mode) to "
            "detect the auth-schema state; refusing to run offline."
        )
    bind = op.get_bind()
    if _detect_auth_state(bind) == "managed":
        print(
            "[pactscope] migration 003: Supabase-managed database detected; "
            "skipping (auth.is_member does not exist there)."
        )
        return

    op.execute(DDL)


def downgrade() -> None:
    """Reverse migration 003: restore the default PUBLIC execute grant.

    LOCAL-ONLY (2026-11-17, Phase L1): refuses on a Supabase-managed
    database.
    """
    from alembic import context, op

    if context.is_offline_mode():
        raise RuntimeError(
            "003 downgrade requires a live database connection (online "
            "mode); refusing to run offline."
        )
    bind = op.get_bind()
    if _detect_auth_state(bind) == "managed":
        raise RuntimeError(
            "003 downgrade refused: this is a Supabase-managed database. "
            "Recover by re-running `alembic upgrade head` instead."
        )

    op.execute(
        """
        REVOKE ALL ON FUNCTION auth.is_member(uuid) FROM pactscope_app;
        GRANT EXECUTE ON FUNCTION auth.is_member(uuid) TO PUBLIC;
        """
    )
