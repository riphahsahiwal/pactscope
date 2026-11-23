"""010: M3-C-R1 X-03 Option A — persist the classifier rival
(docs/m3/31-x03-design-proposal.md, docs/m3/34-m3c-r1-x03-persistence.md).

Adds a single NULLABLE ``secondary_candidate`` column to
``clauses`` (migration 009 head ``009_m3b_risk_findings``), populated
at persist time from ``SegmentedClause.secondary_candidate`` — the
runner-up taxonomy label on a tie, a close contest, or a
subject-test override — and NOTHING else. No backfill: every
pre-R1 row keeps NULL, which means "no rival recorded", not "no
rival existed" and not "classification proven unambiguous".

Binding (the load-bearing decision): the rival is valid ONLY under
the row's own ``classifier_version``. No second version column is
added — the clause row already carries the authoritative
``classifier_version``, and a rival recorded under ``m2c-rules-2``
may not be the rival under ``m2c-rules-3``. Every reader must read
the two together; re-segmentation overwrites the rival (never
merges) because re-segmentation deletes the old rows and inserts
new ones in one transaction.

Validation is two layers, mirroring ``clause_type``:

- Service layer (``clause_service.validate_secondary_candidates``,
  called by ``segment_version`` before the persist transaction):
  a rival outside the provisional taxonomy (``CLAUSE_TYPES``)
  fails the whole operation with a 500 and nothing persists. The
  classifier can only produce taxonomy labels (verified statically:
  tie/close-contest rivals come from ``_score_types`` rows keyed
  by the keyword-rule labels, override rivals are the keyword
  winner — both subsets of ``CLAUSE_TYPES``), so a violation here
  is a classifier bug, not client input.
- Database layer: ``ck_clauses_secondary_candidate``, a CHECK over
  exactly the ``clause_type`` label list, so a direct-SQL writer
  cannot store a rival the taxonomy does not know either.

The field is NEVER client-supplied: no create/update clause
endpoint exists, no API input accepts it, and the persist path
sets it only from classifier output (``None`` stays NULL — never
fabricated). It is a model artefact, not evidence, and must never
be shown as a finding on its own.

RLS: no policy added, removed, or changed — the new column rides
the existing ``clauses_select`` / ``clauses_insert`` /
``clauses_delete`` policies (grants are table-level, so the column
needs no new grant). The migration verifies the thirty-four-policy
set byte-identical before and after, and refuses to run unless the
pre-upgrade set is exactly the 009 set.

The downgrade is LOCAL-ONLY (the L1 rule): it drops the CHECK and
the column, deliberately NOT preserving rival data. On hosted
Supabase, recovery is by re-running ``upgrade head``, never by
downgrading.
"""

revision = "010_m3c_r1_x03_persistence"
down_revision = "009_m3b_risk_findings"
branch_labels = None
depends_on = None

# The thirty-four-policy set migration 009 established (docs/m3/10
# §5). The migration refuses to run unless the pre-upgrade set is
# exactly this, and verifies it byte-identical afterwards.
EXPECTED_34 = {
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
    "clauses_select",
    "clauses_insert",
    "clauses_delete",
    "audit_events_select",
    "audit_events_insert",
    "analysis_runs_select",
    "analysis_runs_insert",
    "analysis_runs_update",
    "analysis_runs_delete",
    "risk_findings_select",
    "risk_findings_insert",
    "risk_findings_update",
    "risk_findings_delete",
    "evidence_spans_select",
    "evidence_spans_insert",
    "evidence_spans_delete",
    "finding_evidence_select",
    "finding_evidence_insert",
    "finding_evidence_delete",
    "risk_rule_outcomes_select",
    "risk_rule_outcomes_insert",
    "risk_rule_outcomes_delete",
}

# The provisional taxonomy label set (``segmentation.CLAUSE_TYPES``,
# docs/m1/06 §2.2) — the exact list ``ck_clauses_clause_type``
# enforces on ``clause_type`` (migration 007). The rival CHECK
# mirrors it verbatim: a rival is a taxonomy label or NULL, nothing
# else. Four labels (``term``, ``delivery``, ``liability_cap``,
# ``other``) have no keyword rules, so the classifier never emits
# them as a rival today — they stay in the list because the CHECK
# mirrors the taxonomy, not the classifier's current reach; if the
# taxonomy changes, this CHECK and the ``clause_type`` CHECK change
# together.
CLAUSE_TYPE_LABELS = (
    "definitions",
    "confidentiality",
    "term",
    "termination",
    "renewal",
    "payment",
    "delivery",
    "warranties",
    "liability_cap",
    "indemnity",
    "ip",
    "governing_law",
    "dispute_resolution",
    "assignment",
    "force_majeure",
    "data_protection",
    "non_solicitation",
    "notices",
    "entire_agreement",
    "survival",
    "other",
)

APP_TABLES = (
    "organizations",
    "organization_members",
    "contracts",
    "document_versions",
    "document_pages",
    "clauses",
    "audit_events",
    "analysis_runs",
    "risk_findings",
    "evidence_spans",
    "finding_evidence",
    "risk_rule_outcomes",
)


def _policy_snapshot(bind) -> dict:
    """{(table, name): (using, with_check)} for every RLS policy on
    the application tables."""
    from sqlalchemy import text

    tables = "', '".join(APP_TABLES)
    rows = bind.execute(
        text(
            "SELECT c.relname, pol.polname, "
            "COALESCE(pg_get_expr(pol.polqual, pol.polrelid), ''), "
            "COALESCE(pg_get_expr(pol.polwithcheck, pol.polrelid), '') "
            "FROM pg_policy pol "
            "JOIN pg_class c ON c.oid = pol.polrelid "
            f"WHERE c.relname IN ('{tables}')"
        )
    ).fetchall()
    return {(table, name): (using, check) for table, name, using, check in rows}


def _verify_policies(bind, before: dict) -> None:
    """Fail closed unless the thirty-four-policy set holds
    byte-identical to before the upgrade: no policy added, removed,
    or changed; every policy calling ``private.is_member`` and none
    calling ``auth.uid()`` directly."""
    after = _policy_snapshot(bind)
    if len(after) != 34:
        raise RuntimeError(f"010 verification failed: expected 34 RLS policies, found {len(after)}")
    for key in before:
        if after.get(key) != before[key]:
            raise RuntimeError(f"010 verification failed: policy {key} drifted")
    names = {name for (_table, name) in after}
    if names != EXPECTED_34:
        raise RuntimeError(
            "010 verification failed: policy set mismatch — "
            f"missing {sorted(EXPECTED_34 - names)}, "
            f"unexpected {sorted(names - EXPECTED_34)}"
        )
    for (table, name), (using, check) in after.items():
        expr = using + " " + check
        if "private.is_member" not in expr:
            raise RuntimeError(
                f"010 verification failed: policy {table}.{name} does not call private.is_member"
            )
        if "auth.uid()" in expr:
            raise RuntimeError(
                f"010 verification failed: policy {table}.{name} calls auth.uid() directly"
            )


def _verify_column(bind) -> None:
    """Fail closed unless ``clauses.secondary_candidate`` exists as
    a NULLABLE TEXT column with the taxonomy CHECK."""
    from sqlalchemy import text

    row = bind.execute(
        text(
            "SELECT data_type, is_nullable FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = 'clauses' "
            "AND column_name = 'secondary_candidate'"
        )
    ).fetchone()
    if row is None:
        raise RuntimeError("010 verification failed: clauses.secondary_candidate missing")
    data_type, is_nullable = row
    if data_type != "text" or is_nullable != "YES":
        raise RuntimeError(
            "010 verification failed: clauses.secondary_candidate must be "
            f"NULLABLE TEXT, found {data_type} nullable={is_nullable}"
        )
    definition = bind.execute(
        text(
            "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE conname = 'ck_clauses_secondary_candidate' "
            "AND conrelid = 'clauses'::regclass"
        )
    ).fetchone()
    if definition is None:
        raise RuntimeError("010 verification failed: ck_clauses_secondary_candidate missing")
    for label in CLAUSE_TYPE_LABELS:
        if f"'{label}'" not in definition[0]:
            raise RuntimeError(
                "010 verification failed: ck_clauses_secondary_candidate "
                f"does not list taxonomy label {label!r}"
            )


def upgrade() -> None:
    """Apply migration 010: add the nullable ``secondary_candidate``
    column and its taxonomy CHECK to ``clauses``, then verify the
    thirty-four-policy set with zero drift and the new column."""
    from alembic import context, op

    if context.is_offline_mode():
        raise RuntimeError(
            "010 requires a live database connection (online mode): the "
            "upgrade verifies the RLS policies against the live catalog; "
            "refusing to run offline."
        )
    bind = op.get_bind()
    before = _policy_snapshot(bind)
    if {name for (_table, name) in before} != EXPECTED_34:
        raise RuntimeError(
            "010 verification failed: expected the thirty-four-policy set "
            f"before upgrade, found {sorted({name for (_t, name) in before})}"
        )
    from sqlalchemy import text

    exists = bind.execute(
        text(
            "SELECT count(*) FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = 'clauses' "
            "AND column_name = 'secondary_candidate'"
        )
    ).scalar_one()
    if exists:
        raise RuntimeError(
            "010 verification failed: clauses.secondary_candidate already "
            "exists — refusing a partial re-application; resolve manually."
        )

    labels = ", ".join(f"'{label}'" for label in CLAUSE_TYPE_LABELS)
    op.execute("ALTER TABLE clauses ADD COLUMN secondary_candidate TEXT;")
    op.execute(
        "ALTER TABLE clauses ADD CONSTRAINT ck_clauses_secondary_candidate "
        f"CHECK (secondary_candidate IN ({labels}));"
    )

    _verify_policies(bind, before)
    _verify_column(bind)


def downgrade() -> None:
    """Reverse migration 010. LOCAL-ONLY: drops the CHECK and the
    column, deliberately NOT preserving rival data. On hosted
    Supabase, recover by re-running ``upgrade head`` instead."""
    from alembic import context, op

    if context.is_offline_mode():
        raise RuntimeError(
            "010 downgrade requires a live database connection (online "
            "mode); refusing to run offline."
        )
    op.execute("ALTER TABLE clauses DROP CONSTRAINT IF EXISTS ck_clauses_secondary_candidate;")
    op.execute("ALTER TABLE clauses DROP COLUMN IF EXISTS secondary_candidate;")
