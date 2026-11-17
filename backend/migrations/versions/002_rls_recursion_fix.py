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


def upgrade() -> None:
    """Apply migration 002."""
    from alembic import op

    op.execute(DDL)


def downgrade() -> None:
    """Reverse migration 002: drop the helper and restore the 001 policies
    (including their recursion flaw — downgrade is for local recovery only;
    do not run it against data that needs working RLS)."""
    from alembic import op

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
