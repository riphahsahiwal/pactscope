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

AMENDMENT (2026-11-17, Phase L1, founder-approved exception to the
"never edit an applied migration" rule — Gate 2 readiness report
Revision 2/3, §4.5): the auth-stub block is now guarded. On a
Supabase-managed database the stub block is skipped (Supabase owns
``auth.users`` and ``auth.uid()``; creating them would fail, and
``GRANT SELECT ON auth.users`` would expose password hashes), and the
``GRANT USAGE ON SCHEMA auth`` is skipped too (the migration role holds
that privilege without grant option on hosted, so the grant would
fail). The amendment is confined to the stub block and the auth grants;
no other statement in this file changed, and the amendment is a no-op
for every database where 001 is already applied (Alembic never re-runs
it there). The guard detects the environment and FAILS CLOSED: an ``auth.uid()``
whose definition is neither the local stub (reads
``app.current_user_id``) nor Supabase's, an ``auth`` schema with no
``auth.uid()``, or a managed ``auth.uid()`` whose definition is the
local stub all raise instead of proceeding. The local stub is
identified by its definition, not its owner: migration 001 creates it
owned by the migration role, so by the time 002/003 run in the same
chain it already exists owned by ``postgres`` — and that is the local
state, not an unexpected one.
The same detection is duplicated (intentionally, so each migration
stays self-contained) in migrations 002, 003 and 004.

DOWNGRADE (amended 2026-11-17, Phase L1): refuses on a
Supabase-managed database, because it would drop managed Auth objects
(``auth.uid()``, ``auth.users``, schema ``auth``). On hosted, recovery
is by re-running ``upgrade head`` or by deleting the project, never by
downgrading.
"""

revision = "001_foundation"
down_revision = None
branch_labels = None
depends_on = None


def _detect_auth_state(bind) -> str:
    """Detect the state of the ``auth`` schema for this database.

    Returns "local" (no managed Auth present — create the stub) or
    "managed" (Supabase Auth present — skip the stub). Raises
    RuntimeError for any unexpected state (fail closed): the migration
    must never overwrite or replace a function it does not recognise,
    and must never silently proceed against an unknown schema state.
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
                "001 refused: schema auth exists but auth.uid() does not — "
                "unexpected state; refusing to guess whether this database "
                "is local or Supabase-managed."
            )
        return "local"
    owner, definition = row
    is_local_stub = "app.current_user_id" in (definition or "")
    if owner == "supabase_auth_admin":
        if is_local_stub:
            raise RuntimeError(
                "001 refused: auth.uid() is owned by supabase_auth_admin but "
                "its definition is the local stub (reads "
                "app.current_user_id) — unexpected state; refusing to "
                "overwrite or trust it."
            )
        return "managed"
    if is_local_stub:
        # The local stub created by migration 001, owned by the migration
        # role (postgres in real environments). By the time 002/003 run in
        # the same chain, the stub already exists -- that is the LOCAL
        # state, not an unexpected one.
        return "local"
    raise RuntimeError(
        f"001 refused: auth.uid() is owned by '{owner}' and its "
        "definition is not the local stub — unexpected state; refusing "
        "to overwrite it or to assume this database is local."
    )


# Runs ONLY on a local (non-managed) database. On Supabase-managed
# databases this whole block is skipped: Supabase owns auth.users and
# auth.uid(), and GRANT SELECT on auth.users would expose password
# hashes.
LOCAL_AUTH_STUB_DDL = """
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

-- Local-only grants on the stub. GRANT USAGE ON SCHEMA auth would fail
-- on hosted (the migration role holds USAGE without grant option), and
-- GRANT SELECT ON auth.users would expose password hashes there.
GRANT USAGE ON SCHEMA auth TO pactscope_app;
GRANT SELECT ON auth.users TO pactscope_app;
"""

CORE_DDL = """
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
-- NOTE: these 001 policies call auth.uid() DIRECTLY. On a local
-- database that is the stub; on a managed database it is Supabase's
-- auth.uid(). They are replaced by migration 002's is_member form in
-- the same upgrade run, before any application traffic, and by
-- migration 004's private.is_member form at head. A policy calling
-- auth.uid() directly would fail for the app role on hosted (42501),
-- so no future policy may do so — see migration 004.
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
GRANT USAGE ON SCHEMA public TO pactscope_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON
    organizations, organization_members, contracts,
    document_versions, document_pages, audit_events
    TO pactscope_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO pactscope_app;
"""


def upgrade() -> None:
    """Apply migration 001.

    The auth-stub block runs only on a local database; on a
    Supabase-managed database it is skipped (with an assertion that
    Supabase's auth.uid() is present and is not the local stub).
    """
    from alembic import context, op

    if context.is_offline_mode():
        raise RuntimeError(
            "001 requires a live database connection (online mode) to "
            "detect the auth-schema state; refusing to run offline."
        )
    bind = op.get_bind()
    state = _detect_auth_state(bind)
    if state == "local":
        op.execute(LOCAL_AUTH_STUB_DDL)
    else:
        print(
            "[pactscope] migration 001: Supabase-managed database detected; "
            "skipping the local auth stub (auth.users / auth.uid())."
        )
    op.execute(CORE_DDL)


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

    LOCAL-ONLY (2026-11-17, Phase L1): refuses on a Supabase-managed
    database — the downgrade drops auth.uid(), auth.users and schema
    auth, which are managed objects there.
    """
    from alembic import context, op

    if context.is_offline_mode():
        raise RuntimeError(
            "001 downgrade requires a live database connection (online "
            "mode); refusing to run offline."
        )
    bind = op.get_bind()
    if _detect_auth_state(bind) == "managed":
        raise RuntimeError(
            "001 downgrade refused: this is a Supabase-managed database. "
            "The downgrade would drop managed Auth objects (auth.uid(), "
            "auth.users, schema auth). Recover by re-running "
            "`alembic upgrade head` or by deleting the project."
        )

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
