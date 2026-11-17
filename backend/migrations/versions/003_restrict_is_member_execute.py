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
"""

revision = "003_restrict_is_member_execute"
down_revision = "002_rls_recursion_fix"
branch_labels = None
depends_on = None


DDL = """
REVOKE ALL ON FUNCTION auth.is_member(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth.is_member(uuid) TO pactscope_app;
"""


def upgrade() -> None:
    """Apply migration 003."""
    from alembic import op

    op.execute(DDL)


def downgrade() -> None:
    """Reverse migration 003: restore the default PUBLIC execute grant."""
    from alembic import op

    op.execute(
        """
        REVOKE ALL ON FUNCTION auth.is_member(uuid) FROM pactscope_app;
        GRANT EXECUTE ON FUNCTION auth.is_member(uuid) TO PUBLIC;
        """
    )
