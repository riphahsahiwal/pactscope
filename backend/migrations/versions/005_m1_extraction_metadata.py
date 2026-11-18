"""005: M1 extraction metadata (docs/m1/04 §2).

Adds ``document_versions.extraction_metadata`` (JSONB, NOT NULL
DEFAULT '{}') — the reproducibility record for every extraction
(pipeline version, parser name + version, duration, warning counts,
and the short error code on failure) — and pins the status value
sets with CHECK constraints on ``document_versions.extraction_status``
(``queued``/``processing``/``ready``/``partial``/``failed``) and
``document_pages.extraction_quality``
(``good``/``partial``/``empty``/``needs_ocr``/``failed``).

THE SEED-DATA WRINKLE (doc 04 §2.3): the L3 corpus seeds
``document_versions.extraction_status`` with ``complete`` (4 versions)
and ``pending`` (1 version), which are outside the M1 value set. The
upgrade remaps them in the same transaction — ``complete → ready``,
``pending → queued`` — and sets NULL page qualities to ``good``
where the page has text and ``empty`` where it does not. The corpus
fixtures themselves do not change; only the status labels on their
rows do. The seed code itself is updated in the same change to insert
the new values, so a fresh seed after this migration never writes an
old label (the CHECK would reject it).

The constraints are added NOT VALID and validated afterwards, so
existing rows are checked without locking the table for writes
longer than necessary. The upgrade verifies the ten RLS policies
still reference ``private.is_member`` (zero drift — doc 04 §2.4:
no policy change is proposed, and the verification proves it).

The downgrade is LOCAL-ONLY (the L1 rule): it drops the constraints
and the column. It does NOT reverse the seed remap — the remap is
one-way, because by downgrade time M1 versions may legitimately
carry ``ready``/``queued`` and reversing them would corrupt M1 data.
After a downgrade, re-seeding inserts the new labels (the seed code
was updated with this migration); the old labels are gone for good.
On hosted Supabase, recovery is by re-running ``upgrade head``,
never by downgrading.
"""

revision = "005_m1_extraction_metadata"
down_revision = "004_move_is_member_to_private"
branch_labels = None
depends_on = None

STATUS_VALUES = ("queued", "processing", "ready", "partial", "failed")
QUALITY_VALUES = ("good", "partial", "empty", "needs_ocr", "failed")


def _verify_policies(bind) -> None:
    """Fail closed unless all ten RLS policies still reference
    ``private.is_member`` and none references ``auth.is_member``."""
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
    if len(rows) != 10:
        raise RuntimeError(f"005 verification failed: expected 10 RLS policies, found {len(rows)}")
    for name, using, with_check in rows:
        expr = using + " " + with_check
        if "private.is_member" not in expr:
            raise RuntimeError(
                f"005 verification failed: policy {name} does not call private.is_member"
            )
        if "auth.is_member" in expr:
            raise RuntimeError(
                f"005 verification failed: policy {name} still calls auth.is_member"
            )


def upgrade() -> None:
    """Apply migration 005: remap seed labels, add the JSONB column,
    add the CHECK constraints (NOT VALID, then VALIDATE), verify the
    ten RLS policies are unchanged."""
    from alembic import context, op

    if context.is_offline_mode():
        raise RuntimeError(
            "005 requires a live database connection (online mode): the "
            "upgrade verifies the RLS policies against the live catalog; "
            "refusing to run offline."
        )
    # 1. Remap the pre-M1 seed labels BEFORE the CHECK constraints
    #    are validated (a bare constraint would fail on them).
    op.execute(
        "UPDATE document_versions SET extraction_status = 'ready' "
        "WHERE extraction_status = 'complete';"
    )
    op.execute(
        "UPDATE document_versions SET extraction_status = 'queued' "
        "WHERE extraction_status = 'pending';"
    )
    op.execute(
        "UPDATE document_pages SET extraction_quality = 'good' "
        "WHERE extraction_quality IS NULL AND text_content IS NOT NULL "
        "AND text_content <> '';"
    )
    op.execute(
        "UPDATE document_pages SET extraction_quality = 'empty' "
        "WHERE extraction_quality IS NULL AND (text_content IS NULL OR text_content = '');"
    )
    # 2. The reproducibility record (metadata-only on PostgreSQL 16:
    #    NOT NULL with a constant default needs no table rewrite).
    op.execute(
        "ALTER TABLE document_versions "
        "ADD COLUMN extraction_metadata JSONB NOT NULL DEFAULT '{}';"
    )
    # 3. Pin the value sets. NOT VALID first, then VALIDATE, so the
    #    check runs without holding the table locked for writes.
    op.execute(
        "ALTER TABLE document_versions "
        "ADD CONSTRAINT ck_document_versions_extraction_status "
        "CHECK (extraction_status IN ('queued', 'processing', 'ready', 'partial', 'failed')) "
        "NOT VALID;"
    )
    op.execute(
        "ALTER TABLE document_versions "
        "VALIDATE CONSTRAINT ck_document_versions_extraction_status;"
    )
    op.execute(
        "ALTER TABLE document_pages "
        "ADD CONSTRAINT ck_document_pages_extraction_quality "
        "CHECK (extraction_quality IN ('good', 'partial', 'empty', 'needs_ocr', 'failed')) "
        "NOT VALID;"
    )
    op.execute(
        "ALTER TABLE document_pages "
        "VALIDATE CONSTRAINT ck_document_pages_extraction_quality;"
    )
    # 4. Zero drift: the ten RLS policies must be exactly as 004 left them.
    _verify_policies(op.get_bind())


def downgrade() -> None:
    """Reverse migration 005. LOCAL-ONLY: the seed remap is one-way
    (see the module docstring) — only the constraints and the column
    are removed. On hosted Supabase, recover by re-running
    ``upgrade head`` instead."""
    from alembic import context, op

    if context.is_offline_mode():
        raise RuntimeError(
            "005 downgrade requires a live database connection (online "
            "mode); refusing to run offline."
        )
    op.execute(
        "ALTER TABLE document_pages "
        "DROP CONSTRAINT IF EXISTS ck_document_pages_extraction_quality;"
    )
    op.execute(
        "ALTER TABLE document_versions "
        "DROP CONSTRAINT IF EXISTS ck_document_versions_extraction_status;"
    )
    op.execute("ALTER TABLE document_versions DROP COLUMN IF EXISTS extraction_metadata;")
