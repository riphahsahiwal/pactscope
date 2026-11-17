"""002: fix RLS infinite recursion on organization_members.

Migration 001's ``organization_members`` SELECT policy queried
``organization_members`` itself, which PostgreSQL rejects with
"infinite recursion detected in policy". The same self-reference
existed in the other policies' membership subqueries.

Fix (the standard pattern): a SECURITY DEFINER helper,
``auth.is_member(org_id)``, which reads ``organization_members``
bypassing RLS, and all policies call it instead of querying the table
directly. The function is schema-qualified throughout and pins an
empty ``search_path`` so it cannot be hijacked.

Migration 001 is NOT edited; this is a forward fix.

GUARD (2026-11-17, Phase L1, founder-approved): on a Supabase-managed
database the WHOLE upgrade is skipped — not just the function
creation. ``CREATE POLICY`` validates its expression, so re-pointing
the ten policies to ``auth.is_member`` (a function that does not exist
on hosted) would itself error and abort the chain. Migration 004
re-points the policies to ``private.is_member`` instead. The guard
uses the same fail-closed detection as migration 001 (an unexpected
auth-schema state raises instead of proceeding).

DOWNGRADE (amended 2026-11-17, Phase L1): LOCAL-ONLY — refuses on a
Supabase-managed database.
"""

revision = "002_rls_recursion_fix"
down_revision = "001_foundation"
branch_labels = None
depends_on = None


DDL = """
CREATE OR REPLACE FUNCTION auth.is_member(org_id uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.organization_members m
        WHERE m.organization_id = org_id
          AND m.user_id = auth.uid()
    )
$$;

DROP POLICY IF EXISTS organizations_select ON organizations;
DROP POLICY IF EXISTS organization_members_select ON organization_members;
DROP POLICY IF EXISTS contracts_select ON contracts;
DROP POLICY IF EXISTS contracts_insert ON contracts;
DROP POLICY IF EXISTS contracts_update ON contracts;
DROP POLICY IF EXISTS contracts_delete ON contracts;
DROP POLICY IF EXISTS document_versions_select ON document_versions;
DROP POLICY IF EXISTS document_pages_select ON document_pages;
DROP POLICY IF EXISTS audit_events_select ON audit_events;
DROP POLICY IF EXISTS audit_events_insert ON audit_events;

CREATE POLICY organizations_select ON organizations FOR SELECT
    USING (auth.is_member(organizations.id));
CREATE POLICY organization_members_select ON organization_members FOR SELECT
    USING (auth.is_member(organization_members.organization_id));
CREATE POLICY contracts_select ON contracts FOR SELECT
    USING (auth.is_member(contracts.organization_id));
CREATE POLICY contracts_insert ON contracts FOR INSERT
    WITH CHECK (auth.is_member(contracts.organization_id));
CREATE POLICY contracts_update ON contracts FOR UPDATE
    USING (auth.is_member(contracts.organization_id))
    WITH CHECK (auth.is_member(contracts.organization_id));
CREATE POLICY contracts_delete ON contracts FOR DELETE
    USING (auth.is_member(contracts.organization_id));
CREATE POLICY document_versions_select ON document_versions FOR SELECT USING (
    EXISTS (
        SELECT 1 FROM public.contracts c
        WHERE c.id = document_versions.contract_id
          AND auth.is_member(c.organization_id)
    )
);
CREATE POLICY document_pages_select ON document_pages FOR SELECT USING (
    EXISTS (
        SELECT 1 FROM public.document_versions v
        JOIN public.contracts c ON c.id = v.contract_id
        WHERE v.id = document_pages.document_version_id
          AND auth.is_member(c.organization_id)
    )
);
CREATE POLICY audit_events_select ON audit_events FOR SELECT
    USING (auth.is_member(audit_events.organization_id));
CREATE POLICY audit_events_insert ON audit_events FOR INSERT
    WITH CHECK (auth.is_member(audit_events.organization_id));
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
                "002 refused: schema auth exists but auth.uid() does not — "
                "unexpected state; refusing to guess."
            )
        return "local"
    owner, definition = row
    is_local_stub = "app.current_user_id" in (definition or "")
    if owner == "supabase_auth_admin":
        if is_local_stub:
            raise RuntimeError(
                "002 refused: auth.uid() is owned by supabase_auth_admin but "
                "its definition is the local stub — unexpected state."
            )
        return "managed"
    if is_local_stub:
        # The local stub created by migration 001, owned by the migration
        # role (postgres in real environments). By the time 002 runs in
        # the same chain, the stub already exists -- that is the LOCAL
        # state, not an unexpected one.
        return "local"
    raise RuntimeError(
        f"002 refused: auth.uid() is owned by '{owner}' and its definition "
        "is not the local stub — unexpected state; refusing to proceed."
    )


def upgrade() -> None:
    """Apply migration 002 (skipped in full on a Supabase-managed
    database; see the module docstring)."""
    from alembic import context, op

    if context.is_offline_mode():
        raise RuntimeError(
            "002 requires a live database connection (online mode) to "
            "detect the auth-schema state; refusing to run offline."
        )
    bind = op.get_bind()
    if _detect_auth_state(bind) == "managed":
        print(
            "[pactscope] migration 002: Supabase-managed database detected; "
            "skipping the whole upgrade (auth.is_member cannot be created "
            "in the auth schema, and the policies cannot be re-pointed to "
            "it). Migration 004 re-points them to private.is_member."
        )
        return

    op.execute(DDL)


def downgrade() -> None:
    """Reverse migration 002: drop the helper and restore the 001 policies
    (including their recursion flaw — downgrade is for local recovery only;
    do not run it against data that needs working RLS).

    LOCAL-ONLY (2026-11-17, Phase L1): refuses on a Supabase-managed
    database.
    """
    from alembic import context, op

    if context.is_offline_mode():
        raise RuntimeError(
            "002 downgrade requires a live database connection (online "
            "mode); refusing to run offline."
        )
    bind = op.get_bind()
    if _detect_auth_state(bind) == "managed":
        raise RuntimeError(
            "002 downgrade refused: this is a Supabase-managed database. "
            "Recover by re-running `alembic upgrade head` instead."
        )

    op.execute(
        """
        DROP POLICY IF EXISTS organizations_select ON organizations;
        DROP POLICY IF EXISTS organization_members_select ON organization_members;
        DROP POLICY IF EXISTS contracts_select ON contracts;
        DROP POLICY IF EXISTS contracts_insert ON contracts;
        DROP POLICY IF EXISTS contracts_update ON contracts;
        DROP POLICY IF EXISTS contracts_delete ON contracts;
        DROP POLICY IF EXISTS document_versions_select ON document_versions;
        DROP POLICY IF EXISTS document_pages_select ON document_pages;
        DROP POLICY IF EXISTS audit_events_select ON audit_events;
        DROP POLICY IF EXISTS audit_events_insert ON audit_events;
        DROP FUNCTION IF EXISTS auth.is_member(uuid);
        CREATE POLICY organizations_select ON organizations FOR SELECT USING (
            EXISTS (
                SELECT 1 FROM organization_members m
                WHERE m.organization_id = organizations.id
                  AND m.user_id = auth.uid()
            )
        );
        CREATE POLICY organization_members_select ON organization_members FOR SELECT USING (
            EXISTS (
                SELECT 1 FROM organization_members m
                WHERE m.organization_id = organization_members.organization_id
                  AND m.user_id = auth.uid()
            )
        );
        CREATE POLICY contracts_select ON contracts FOR SELECT USING (
            EXISTS (
                SELECT 1 FROM organization_members m
                WHERE m.organization_id = contracts.organization_id
                  AND m.user_id = auth.uid()
            )
        );
        CREATE POLICY contracts_insert ON contracts FOR INSERT WITH CHECK (
            EXISTS (
                SELECT 1 FROM organization_members m
                WHERE m.organization_id = contracts.organization_id
                  AND m.user_id = auth.uid()
            )
        );
        CREATE POLICY contracts_update ON contracts FOR UPDATE
            USING (
                EXISTS (
                    SELECT 1 FROM organization_members m
                    WHERE m.organization_id = contracts.organization_id
                      AND m.user_id = auth.uid()
                )
            )
            WITH CHECK (
                EXISTS (
                    SELECT 1 FROM organization_members m
                    WHERE m.organization_id = contracts.organization_id
                      AND m.user_id = auth.uid()
                )
            );
        CREATE POLICY contracts_delete ON contracts FOR DELETE USING (
            EXISTS (
                SELECT 1 FROM organization_members m
                WHERE m.organization_id = contracts.organization_id
                  AND m.user_id = auth.uid()
            )
        );
        CREATE POLICY document_versions_select ON document_versions FOR SELECT USING (
            EXISTS (
                SELECT 1 FROM contracts c
                JOIN organization_members m ON m.organization_id = c.organization_id
                WHERE c.id = document_versions.contract_id
                  AND m.user_id = auth.uid()
            )
        );
        CREATE POLICY document_pages_select ON document_pages FOR SELECT USING (
            EXISTS (
                SELECT 1 FROM document_versions v
                JOIN contracts c ON c.id = v.contract_id
                JOIN organization_members m ON m.organization_id = c.organization_id
                WHERE v.id = document_pages.document_version_id
                  AND m.user_id = auth.uid()
            )
        );
        CREATE POLICY audit_events_select ON audit_events FOR SELECT USING (
            EXISTS (
                SELECT 1 FROM organization_members m
                WHERE m.organization_id = audit_events.organization_id
                  AND m.user_id = auth.uid()
            )
        );
        CREATE POLICY audit_events_insert ON audit_events FOR INSERT WITH CHECK (
            EXISTS (
                SELECT 1 FROM organization_members m
                WHERE m.organization_id = audit_events.organization_id
                  AND m.user_id = auth.uid()
            )
        );
        """
    )
