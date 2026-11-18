"""006: M1 write policies for document versions and pages.

The M0 policy set (001, re-pointed by 004) covered only SELECT on
``document_versions`` / ``document_pages`` — M0 never wrote those
tables through the application (the seed uses raw SQL as superuser
and the M0 API only reads). M1 writes them on every upload and
extraction:

- ``upload_document`` INSERTs a ``document_versions`` row;
- ``run_extraction`` UPDATEs the version (``processing`` →
  ``ready``/``partial``/``failed``) and INSERTs ``document_pages``;
- ``retry_extraction`` UPDATEs the version back to ``queued`` and
  the extraction re-run DELETEs the old pages first (retry
  idempotency);
- ``reset_stale_processing`` UPDATEs stuck ``processing`` versions.

With RLS enabled and no matching policy, PostgreSQL denies the
write: the UPDATE matches zero rows and SQLAlchemy reports
StaleDataError (found by the M1 state tests, 2026-11-18 — the
first ORM writes in the codebase). Table-level grants already
cover INSERT/UPDATE/DELETE on both tables (001); only the RLS
policies were missing.

This migration adds exactly the four policies the M1 write paths
need, all using the same membership predicate as the existing
SELECT policies (``private.is_member(organization_id)`` via the
version's contract). Deliberately NOT added:

- ``document_versions`` DELETE — the application never deletes a
  version (retention is a superuser script);
- ``document_pages`` UPDATE — the application never updates a page
  row (a retry deletes and re-inserts);
- any policy on ``organizations`` / ``organization_members`` — no
  M1 application path writes them.

The downgrade is LOCAL-ONLY (the L1 rule): it drops the four
policies. On hosted Supabase, recovery is by re-running
``upgrade head``, never by downgrading.
"""

revision = "006_m1_write_policies"
down_revision = "005_m1_extraction_metadata"
branch_labels = None
depends_on = None

EXPECTED_POLICIES = {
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
    "audit_events_select",
    "audit_events_insert",
}


def _verify_policies(bind) -> None:
    """Fail closed unless all fourteen RLS policies exist, each
    references ``private.is_member``, and none references
    ``auth.is_member``."""
    from sqlalchemy import text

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
    names = {row[0] for row in rows}
    if names != EXPECTED_POLICIES:
        raise RuntimeError(
            "006 verification failed: policy set mismatch — "
            f"missing {sorted(EXPECTED_POLICIES - names)}, "
            f"unexpected {sorted(names - EXPECTED_POLICIES)}"
        )
    for name, using, with_check in rows:
        expr = using + " " + with_check
        if "private.is_member" not in expr:
            raise RuntimeError(
                f"006 verification failed: policy {name} does not call private.is_member"
            )
        if "auth.is_member" in expr:
            raise RuntimeError(
                f"006 verification failed: policy {name} still calls auth.is_member"
            )


def upgrade() -> None:
    """Apply migration 006: add the four M1 write policies, then
    verify the full fourteen-policy set."""
    from alembic import context, op

    if context.is_offline_mode():
        raise RuntimeError(
            "006 requires a live database connection (online mode): the "
            "upgrade verifies the RLS policies against the live catalog; "
            "refusing to run offline."
        )
    op.execute(
        "CREATE POLICY document_versions_insert ON document_versions FOR INSERT "
        "WITH CHECK ("
        "    EXISTS ("
        "        SELECT 1 FROM contracts c "
        "        WHERE c.id = document_versions.contract_id "
        "          AND private.is_member(c.organization_id)"
        "    )"
        ");"
    )
    op.execute(
        "CREATE POLICY document_versions_update ON document_versions FOR UPDATE "
        "USING ("
        "    EXISTS ("
        "        SELECT 1 FROM contracts c "
        "        WHERE c.id = document_versions.contract_id "
        "          AND private.is_member(c.organization_id)"
        "    )"
        ") WITH CHECK ("
        "    EXISTS ("
        "        SELECT 1 FROM contracts c "
        "        WHERE c.id = document_versions.contract_id "
        "          AND private.is_member(c.organization_id)"
        "    )"
        ");"
    )
    op.execute(
        "CREATE POLICY document_pages_insert ON document_pages FOR INSERT "
        "WITH CHECK ("
        "    EXISTS ("
        "        SELECT 1 FROM document_versions v "
        "        JOIN contracts c ON c.id = v.contract_id "
        "        WHERE v.id = document_pages.document_version_id "
        "          AND private.is_member(c.organization_id)"
        "    )"
        ");"
    )
    op.execute(
        "CREATE POLICY document_pages_delete ON document_pages FOR DELETE "
        "USING ("
        "    EXISTS ("
        "        SELECT 1 FROM document_versions v "
        "        JOIN contracts c ON c.id = v.contract_id "
        "        WHERE v.id = document_pages.document_version_id "
        "          AND private.is_member(c.organization_id)"
        "    )"
        ");"
    )
    _verify_policies(op.get_bind())


def downgrade() -> None:
    """Reverse migration 006. LOCAL-ONLY: drops the four M1 write
    policies, restoring the M0 ten-policy set. On hosted Supabase,
    recover by re-running ``upgrade head`` instead."""
    from alembic import context, op

    if context.is_offline_mode():
        raise RuntimeError(
            "006 downgrade requires a live database connection (online "
            "mode); refusing to run offline."
        )
    op.execute("DROP POLICY IF EXISTS document_pages_delete ON document_pages;")
    op.execute("DROP POLICY IF EXISTS document_pages_insert ON document_pages;")
    op.execute("DROP POLICY IF EXISTS document_versions_update ON document_versions;")
    op.execute("DROP POLICY IF EXISTS document_versions_insert ON document_versions;")
