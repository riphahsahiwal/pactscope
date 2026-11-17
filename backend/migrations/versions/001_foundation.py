"""001: foundation tables + RLS (M0).

Tables: organizations, organization_members, contracts,
document_versions, document_pages, audit_events, plus the local
``auth.users`` stub table and the ``auth.uid()`` function used by RLS
policies. (Local-only deviation: in Gate 2, Supabase Auth owns
``auth.users`` and this stub is replaced — see docs/SETUP.md.)

Clause, finding, graph, and embedding tables are NOT created here; they
arrive with the phases that need them, so no vector dimension is locked
in M0.

RLS is enabled on every table. Policies derive membership from
``auth.uid()`` (the ``app.current_user_id`` transaction setting, set by
the backend per request). When the setting is absent, ``auth.uid()`` is
NULL and policies return no rows (fail closed).

Grants: the least-privilege ``pactscope_app`` role gets DML on the
foundation tables and SELECT on ``auth.users``. It is NOT a table owner,
so RLS applies to it. Future migrations that add tables must grant to
``pactscope_app`` the same way.
"""

revision = "001_foundation"
down_revision = None
branch_labels = None
depends_on = None


DDL = """
-- Local auth stub (replaced by Supabase Auth in Gate 2).
CREATE SCHEMA IF NOT EXISTS auth;
CREATE TABLE IF NOT EXISTS auth.users (
    id UUID PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Current-user function for RLS. NULL when the backend has not set the
-- transaction-local app.current_user_id setting (fail closed).
CREATE OR REPLACE FUNCTION auth.uid() RETURNS uuid
LANGUAGE sql STABLE AS $$
    SELECT NULLIF(current_setting('app.current_user_id', true), '')::uuid
$$;

CREATE TABLE organizations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    settings JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE organization_members (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations (id),
    user_id UUID NOT NULL REFERENCES auth.users (id),
    role TEXT NOT NULL CHECK (role IN ('owner', 'admin', 'reviewer', 'viewer')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, user_id)
);

CREATE TABLE contracts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations (id),
    title TEXT NOT NULL,
    contract_type TEXT,
    counterparty_name TEXT,
    governing_law TEXT,
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'uploaded', 'processing', 'ready', 'failed', 'archived')),
    created_by UUID REFERENCES auth.users (id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ
);
CREATE INDEX ix_contracts_org_status
    ON contracts (organization_id, status, updated_at DESC);

CREATE TABLE document_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    contract_id UUID NOT NULL REFERENCES contracts (id),
    version_number INTEGER NOT NULL,
    original_filename TEXT,
    storage_bucket TEXT NOT NULL,
    storage_object_key TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    file_size_bytes BIGINT NOT NULL CHECK (file_size_bytes > 0),
    sha256 CHAR(64) NOT NULL,
    page_count INTEGER,
    extraction_status TEXT,
    created_by UUID REFERENCES auth.users (id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (contract_id, version_number),
    UNIQUE (storage_bucket, storage_object_key)
);
CREATE INDEX ix_document_versions_contract
    ON document_versions (contract_id, version_number DESC);

CREATE TABLE document_pages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_version_id UUID NOT NULL REFERENCES document_versions (id),
    page_number INTEGER NOT NULL CHECK (page_number > 0),
    text_content TEXT,
    extraction_quality TEXT,
    metadata JSONB,
    UNIQUE (document_version_id, page_number)
);
CREATE INDEX ix_document_pages_version
    ON document_pages (document_version_id, page_number);

CREATE TABLE audit_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL,
    actor_user_id UUID REFERENCES auth.users (id),
    event_type TEXT NOT NULL,
    resource_type TEXT,
    resource_id UUID,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_audit_events_org
    ON audit_events (organization_id, created_at DESC);

-- Row-level security: enable on every M0 table.
ALTER TABLE organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE organization_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE contracts ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_pages ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY;

-- Policies. Membership is the only authorisation signal.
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

-- Least-privilege grants for the application role.
GRANT USAGE ON SCHEMA public, auth TO pactscope_app;
GRANT SELECT ON auth.users TO pactscope_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON
    organizations, organization_members, contracts,
    document_versions, document_pages, audit_events
    TO pactscope_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO pactscope_app;
"""


def upgrade() -> None:
    """Apply migration 001."""
    from alembic import op

    op.execute(DDL)


def downgrade() -> None:
    """Reverse migration 001.

    NOTE (2026-11-17, CI failure fix): the policy drops below were added
    after migration 001 had already been applied to the dev/test DBs.
    Only this downgrade path changed — the upgrade path, the revision
    id, and every already-applied database are untouched (no re-run of
    the 001 upgrade is needed). The change was required because the
    original downgrade dropped tables while RLS policies on other
    tables still referenced organization_members, so `alembic downgrade
    base` failed with "cannot drop table organization_members because
    other objects depend on it" (CI run 44014785023). Policies must go
    first; dropping a table only removes its own policies, not policies
    on other tables that reference it.
    """
    from alembic import op

    op.execute(
        """
        REVOKE ALL ON organizations, organization_members, contracts,
            document_versions, document_pages, audit_events
            FROM pactscope_app;
        REVOKE SELECT ON auth.users FROM pactscope_app;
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
        DROP TABLE IF EXISTS audit_events;
        DROP TABLE IF EXISTS document_pages;
        DROP TABLE IF EXISTS document_versions;
        DROP TABLE IF EXISTS contracts;
        DROP TABLE IF EXISTS organization_members;
        DROP TABLE IF EXISTS organizations;
        DROP FUNCTION IF EXISTS auth.uid();
        DROP TABLE IF EXISTS auth.users;
        DROP SCHEMA IF EXISTS auth;
        """
    )
