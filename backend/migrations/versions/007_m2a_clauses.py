"""007: M2-A clauses table (docs/m2/01, DATABASE.md §4).

Creates the ``clauses`` table for the deterministic segmentation
baseline: one row per clause of a document version, with the exact
source span (``start_page``/``end_page``, ``start_char``/``end_char``
into the version-level concatenated text — page rows joined in page
order with a single ``"\\n"`` separator), the preserved numbering /
heading, the keyword-classified type, and the deterministic
confidence score (never a probability, RULES.md §7).

Constraints: unique ``(document_version_id, ordinal)``; CHECKs for
the page/offset ranges (``start_page > 0``,
``end_page >= start_page``, ``start_char >= 0``,
``end_char > start_char``), the 21-value clause-type set, the
confidence set, and ``ordinal >= 0``. Indexes on
``(document_version_id, ordinal)`` and
``(document_version_id, clause_type)``.

RLS: enabled, with exactly three policies — SELECT, INSERT, DELETE
— all using the same membership predicate as the existing policies
(``private.is_member`` via the version → contract join, mirroring
migration 006). Deliberately NOT added:

- ``clauses`` UPDATE — the application never updates a clause row
  (re-segmentation deletes and re-inserts);
- any change to the ``document_versions`` DELETE policy set — the
  application never deletes a version.

Grants: the least-privilege app role gets SELECT/INSERT/DELETE on
``clauses`` (no UPDATE, matching the policy set).

The downgrade is LOCAL-ONLY (the L1 rule): it drops the policies
and the table. On hosted Supabase, recovery is by re-running
``upgrade head``, never by downgrading.
"""

revision = "007_m2a_clauses"
down_revision = "006_m1_write_policies"
branch_labels = None
depends_on = None

EXPECTED_14 = {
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

EXPECTED_CLAUSE_POLICIES = {
    "clauses_select",
    "clauses_insert",
    "clauses_delete",
}

# The version → contract membership predicate, shared by all three
# clause policies (mirrors the document_pages policies in 006).
_MEMBERSHIP = (
    "EXISTS ("
    "    SELECT 1 FROM document_versions v "
    "    JOIN contracts c ON c.id = v.contract_id "
    "    WHERE v.id = clauses.document_version_id "
    "      AND private.is_member(c.organization_id)"
    ")"
)


def _policy_snapshot(bind) -> dict:
    """{(table, name): (using, with_check)} for every RLS policy on
    the application tables, clauses included."""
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
    """Fail closed unless the seventeen-policy set holds: the original
    fourteen byte-identical, the three new clause policies present,
    every policy calling ``private.is_member`` and none calling
    ``auth.is_member``."""
    after = _policy_snapshot(bind)
    if len(after) != 17:
        raise RuntimeError(f"007 verification failed: expected 17 RLS policies, found {len(after)}")
    for key in before:
        if after.get(key) != before[key]:
            raise RuntimeError(f"007 verification failed: policy {key} drifted")
    names = {name for (_table, name) in after}
    if names != EXPECTED_14 | EXPECTED_CLAUSE_POLICIES:
        raise RuntimeError(
            "007 verification failed: policy set mismatch — "
            f"missing {sorted((EXPECTED_14 | EXPECTED_CLAUSE_POLICIES) - names)}, "
            f"unexpected {sorted(names - (EXPECTED_14 | EXPECTED_CLAUSE_POLICIES))}"
        )
    for (table, name), (using, check) in after.items():
        expr = using + " " + check
        if "private.is_member" not in expr:
            raise RuntimeError(
                f"007 verification failed: policy {table}.{name} does not call private.is_member"
            )
        if "auth.is_member" in expr:
            raise RuntimeError(
                f"007 verification failed: policy {table}.{name} still calls auth.is_member"
            )


def upgrade() -> None:
    """Apply migration 007: create the clauses table, grants,
    indexes and the three RLS policies, then verify the full
    seventeen-policy set with zero drift on the original fourteen."""
    from alembic import context, op

    if context.is_offline_mode():
        raise RuntimeError(
            "007 requires a live database connection (online mode): the "
            "upgrade verifies the RLS policies against the live catalog; "
            "refusing to run offline."
        )
    bind = op.get_bind()
    before = _policy_snapshot(bind)
    if {name for (_table, name) in before} != EXPECTED_14:
        raise RuntimeError(
            "007 verification failed: expected the fourteen-policy set "
            f"before upgrade, found {sorted({name for (_t, name) in before})}"
        )

    op.execute(
        "CREATE TABLE clauses ("
        "    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),"
        "    document_version_id UUID NOT NULL REFERENCES document_versions(id),"
        "    parent_clause_id UUID REFERENCES clauses(id),"
        "    clause_number TEXT,"
        "    heading TEXT,"
        "    clause_type TEXT,"
        "    text_content TEXT NOT NULL,"
        "    start_page INTEGER,"
        "    end_page INTEGER,"
        "    start_char INTEGER,"
        "    end_char INTEGER,"
        "    ordinal INTEGER NOT NULL,"
        "    classification_confidence TEXT,"
        "    classifier_version TEXT,"
        "    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),"
        "    CONSTRAINT uq_clauses_version_ordinal UNIQUE (document_version_id, ordinal),"
        "    CONSTRAINT ck_clauses_ordinal CHECK (ordinal >= 0),"
        "    CONSTRAINT ck_clauses_start_page CHECK (start_page > 0),"
        "    CONSTRAINT ck_clauses_end_page CHECK (end_page >= start_page),"
        "    CONSTRAINT ck_clauses_start_char CHECK (start_char >= 0),"
        "    CONSTRAINT ck_clauses_end_char CHECK (end_char > start_char),"
        "    CONSTRAINT ck_clauses_clause_type CHECK (clause_type IN ("
        "        'definitions', 'confidentiality', 'term', 'termination', "
        "        'renewal', 'payment', 'delivery', 'warranties', 'liability_cap', "
        "        'indemnity', 'ip', 'governing_law', 'dispute_resolution', 'assignment', "
        "        'force_majeure', 'data_protection', 'non_solicitation', 'notices', "
        "        'entire_agreement', 'survival', 'other')),"
        "    CONSTRAINT ck_clauses_confidence CHECK ("
        "        classification_confidence IN ('high', 'medium', 'low'))"
        ");"
    )
    op.execute("CREATE INDEX ix_clauses_version_ordinal ON clauses (document_version_id, ordinal);")
    op.execute(
        "CREATE INDEX ix_clauses_version_type ON clauses (document_version_id, clause_type);"
    )
    op.execute("ALTER TABLE clauses ENABLE ROW LEVEL SECURITY;")
    op.execute("GRANT SELECT, INSERT, DELETE ON clauses TO pactscope_app;")
    op.execute("CREATE POLICY clauses_select ON clauses FOR SELECT USING (" + _MEMBERSHIP + ");")
    op.execute(
        "CREATE POLICY clauses_insert ON clauses FOR INSERT WITH CHECK (" + _MEMBERSHIP + ");"
    )
    op.execute("CREATE POLICY clauses_delete ON clauses FOR DELETE USING (" + _MEMBERSHIP + ");")
    _verify_policies(bind, before)


def downgrade() -> None:
    """Reverse migration 007. LOCAL-ONLY: drops the three clause
    policies and the clauses table, restoring the fourteen-policy
    set. On hosted Supabase, recover by re-running ``upgrade head``
    instead."""
    from alembic import context, op

    if context.is_offline_mode():
        raise RuntimeError(
            "007 downgrade requires a live database connection (online "
            "mode); refusing to run offline."
        )
    op.execute("DROP POLICY IF EXISTS clauses_delete ON clauses;")
    op.execute("DROP POLICY IF EXISTS clauses_insert ON clauses;")
    op.execute("DROP POLICY IF EXISTS clauses_select ON clauses;")
    op.execute("DROP TABLE IF EXISTS clauses;")
