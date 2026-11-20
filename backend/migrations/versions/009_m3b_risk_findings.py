"""009: M3-B risk tables (docs/m3/07-m3b-risk-design.md §8,
docs/m3/10-m3b-schema.md, DATABASE.md §4/§6).

Creates the five M3-B tables — ``analysis_runs``, ``risk_findings``,
``evidence_spans``, ``finding_evidence``, ``risk_rule_outcomes`` —
with their CHECKs, indexes, RLS policies, and grants to
``pactscope_app``. No other table is created or altered.

Design decisions fixed by the founder authorisation (see
docs/m3/10 for the full record, including every deviation from the
DATABASE.md §4 proposals and the design §8 proposals):

- Delete behaviour: version/contract/run FKs are ON DELETE CASCADE
  (retention semantics for synthetic data: deleting a version
  deletes its findings with it); clause FKs
  (``risk_findings.primary_clause_id``, ``evidence_spans.clause_id``,
  ``risk_rule_outcomes.clause_id``) are ON DELETE SET NULL, so
  re-segmentation — which deletes clause rows — succeeds with
  findings present and nulls the clause links while the finding
  and its evidence spans are retained as stale history.
- ``risk_findings.confidence`` is a TEXT label (``high``/``medium``/
  ``low``), DEFINED as the primary source clause's
  ``classification_confidence`` at run time — it is not a
  probability. DATABASE.md §4 sketched a REAL; the label follows
  the ``clauses`` precedent (migration 007).
- ``candidate_status`` CHECK carries the lifecycle states
  (``proposed``/``verified``/``rejected``/``uncertain``/``stale``/
  ``invalidated``); ``verified``/``rejected``/``uncertain`` are
  UNREACHABLE in M3-B (no decisions API — ``review_decisions`` is
  NOT created here) and exist for forward compatibility with M5.
  A table CHECK ties ``invalidation_reason`` to ``stale`` exactly:
  ``(candidate_status = 'stale') = (invalidation_reason IS NOT NULL)``.
- No DB unique constraint on candidates: duplicate handling is a
  service-layer rule (at most one candidate per (run, rule_id,
  sorted evidence clause-id set)) that a DB constraint cannot
  express. The one uniqueness that IS enforced is the run
  idempotency lookup: a partial unique index on
  ``(document_version_id, input_fingerprint) WHERE status =
  'completed'`` — a failed run may be retried, so the uniqueness
  must not block a retry after failure.
- ``analysis_runs.model_manifest`` content is enforced by the
  service layer, not by a DB CHECK; the migration only requires
  the column non-NULL. The DATABASE.md §4 proposal's
  ``pipeline_version`` / ``configuration`` / ``started_at`` /
  ``created_by`` columns are NOT implemented: pipeline identity
  lives in ``model_manifest`` (rule/classifier/verifier versions)
  and the actor is recorded in audit events, not on the run row.
- ``evidence_spans`` carries ``end_page`` NOT NULL (both pages are
  1 for DOCX), diverging from design §4.1's "NULL for DOCX": a
  span always names its page range, and a DOCX version has exactly
  one page. ``source_kind`` defaults to ``'clause_span'`` with a
  CHECK over (``clause_span``, ``extracted_text``,
  ``reviewer_annotation``) — the first is the M3-B value, the other
  two are DATABASE.md §4's vocabulary, retained as allowed values.
- ``risk_rule_outcomes`` adds two "set only when" CHECKs beyond
  design §8.1.5's abstention one: ``finding_id`` is set iff
  ``outcome = 'candidate'`` and ``verification_failure_code`` is
  set iff ``outcome = 'rejected_verification'`` (the design states
  both as requirements; the DB enforces them).

RLS: enabled on all five tables; every policy uses
``private.is_member`` via the contract join (directly, or via the
version → contract join, or via the finding → contract join for
``finding_evidence``); never ``auth.uid()`` directly. SELECT /
INSERT / DELETE on all five; grants to ``pactscope_app`` only.

The two narrow UPDATE policies (the only UPDATE policies on any
of the five tables):

- ``risk_findings_update`` — USING ``candidate_status =
  'proposed'`` AND the contract-membership predicate, WITH CHECK
  ``candidate_status IN ('stale', 'invalidated') AND
  (candidate_status = 'stale') = (invalidation_reason IS NOT
  NULL)``. The USING clause MUST carry the membership predicate:
  a status-only USING would let any member update any tenant's
  proposed finding. The WITH CHECK restates the table CHECK
  instead of the founder brief's literal "``invalidation_reason
  IS NOT NULL``": the literal text would make the ``invalidated``
  transition unsatisfiable (the table CHECK requires a NULL
  reason for ``invalidated``), so the ``invalidated`` state would
  be unreachable by any writer. The intent — only
  ``stale``/``invalidated`` reachable, only from ``proposed`` —
  is preserved; see docs/m3/10 §5.
- ``analysis_runs_update`` — USING ``status IN ('queued',
  'running')`` AND the contract-membership predicate, WITH CHECK
  ``status IN ('running', 'completed', 'failed', 'cancelled')``:
  the analysis service must move a run queued → running →
  completed/failed/cancelled, and without this policy it could
  not update status at all. Alternatives considered and
  rejected: DELETE + re-insert (runs are immutable records —
  re-insert would lose the run id and its findings' FKs); a
  SECURITY DEFINER function (adds a privileged path the design
  does not need).

Residual, stated honestly (docs/m3/10 §5, docs/SECURITY.md):
RLS cannot compare OLD vs NEW column values, so neither narrow
policy can prevent an UPDATE that also changes other columns in
the same statement — the service layer is the only writer and
its invalidation/status functions update ONLY the columns they
own (tested). A compromised app-role session could change more,
which is the same trust-boundary residual as everywhere else
(``pactscope_app`` is the trust boundary).

The downgrade is LOCAL-ONLY (the L1 rule): it drops the policies
and the five tables in reverse dependency order and revokes the
grants, deliberately NOT preserving data. On hosted Supabase,
recovery is by re-running ``upgrade head``, never by downgrading.
"""

revision = "009_m3b_risk_findings"
down_revision = "008_m3a_parent_integrity"
branch_labels = None
depends_on = None

EXPECTED_17 = {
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
}

EXPECTED_NEW_POLICIES = {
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

NEW_TABLES = (
    "analysis_runs",
    "risk_findings",
    "evidence_spans",
    "finding_evidence",
    "risk_rule_outcomes",
)

OLD_TABLES = (
    "organizations",
    "organization_members",
    "contracts",
    "document_versions",
    "document_pages",
    "clauses",
    "audit_events",
)

RISK_CATEGORIES = (
    "liability_cap",
    "indemnity_scope",
    "termination_rights",
    "auto_renewal",
    "payment_terms",
    "confidentiality_survival",
    "ip_ownership",
    "governing_law",
    "limitation_period",
    "change_of_control",
    "missing_provision",
)

# Membership predicates, one per join path. Each mirrors the
# migration 007 clause predicate (private.is_member via the
# version → contract join, never auth.uid() directly).
_VIA_CONTRACT = (
    "EXISTS ("
    "    SELECT 1 FROM contracts c "
    "    WHERE c.id = {table}.contract_id "
    "      AND private.is_member(c.organization_id)"
    ")"
)
_VIA_VERSION = (
    "EXISTS ("
    "    SELECT 1 FROM document_versions v "
    "    JOIN contracts c ON c.id = v.contract_id "
    "    WHERE v.id = {table}.document_version_id "
    "      AND private.is_member(c.organization_id)"
    ")"
)
_VIA_FINDING = (
    "EXISTS ("
    "    SELECT 1 FROM risk_findings f "
    "    JOIN contracts c ON c.id = f.contract_id "
    "    WHERE f.id = finding_evidence.finding_id "
    "      AND private.is_member(c.organization_id)"
    ")"
)

# The narrow UPDATE policies (see the module docstring). The USING
# clause MUST combine the status guard with the membership
# predicate: a status-only USING would let any member update any
# tenant's row whose status happened to match. The WITH CHECK
# constrains only the new status values (plus the stale/reason
# tie for findings).
_RISK_FINDINGS_UPDATE_USING = "candidate_status = 'proposed' AND " + _VIA_CONTRACT.format(
    table="risk_findings"
)
_RISK_FINDINGS_UPDATE_CHECK = (
    "candidate_status IN ('stale', 'invalidated') "
    "AND (candidate_status = 'stale') = (invalidation_reason IS NOT NULL)"
)
_ANALYSIS_RUNS_UPDATE_USING = "status IN ('queued', 'running') AND " + _VIA_CONTRACT.format(
    table="analysis_runs"
)
_ANALYSIS_RUNS_UPDATE_CHECK = "status IN ('running', 'completed', 'failed', 'cancelled')"


def _policy_snapshot(bind) -> dict:
    """{(table, name): (using, with_check)} for every RLS policy on
    the application tables, the five new tables included."""
    from sqlalchemy import text

    tables = "', '".join(OLD_TABLES + NEW_TABLES)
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
    """Fail closed unless the thirty-four-policy set holds: the
    original seventeen byte-identical, the seventeen new policies
    present, every policy calling ``private.is_member`` and none
    calling ``auth.uid()`` directly."""
    after = _policy_snapshot(bind)
    if len(after) != 34:
        raise RuntimeError(f"009 verification failed: expected 34 RLS policies, found {len(after)}")
    for key in before:
        if after.get(key) != before[key]:
            raise RuntimeError(f"009 verification failed: policy {key} drifted")
    names = {name for (_table, name) in after}
    if names != EXPECTED_17 | EXPECTED_NEW_POLICIES:
        raise RuntimeError(
            "009 verification failed: policy set mismatch — "
            f"missing {sorted((EXPECTED_17 | EXPECTED_NEW_POLICIES) - names)}, "
            f"unexpected {sorted(names - (EXPECTED_17 | EXPECTED_NEW_POLICIES))}"
        )
    for (table, name), (using, check) in after.items():
        expr = using + " " + check
        if "private.is_member" not in expr:
            raise RuntimeError(
                f"009 verification failed: policy {table}.{name} does not call private.is_member"
            )
        if "auth.uid()" in expr:
            raise RuntimeError(
                f"009 verification failed: policy {table}.{name} calls auth.uid() directly"
            )


def _verify_catalog(bind) -> None:
    """Fail closed unless the five tables exist with RLS enabled,
    the clause FKs are ON DELETE SET NULL, the version/contract/run
    FKs are ON DELETE CASCADE, and the run-idempotency partial
    unique index exists with its completed-only predicate."""
    from sqlalchemy import text

    def _one(sql: str) -> object:
        return bind.execute(text(sql)).scalar_one()

    for table in NEW_TABLES:
        if not _one(
            "SELECT count(*) = 1 FROM pg_class "
            f"WHERE relname = '{table}' AND relkind = 'r' AND relrowsecurity"
        ):
            raise RuntimeError(f"009 verification failed: table {table} missing or RLS not enabled")
    # confdeltype: 'c' = CASCADE, 'n' = SET NULL (pg_constraint).
    set_null = bind.execute(
        text(
            "SELECT conrelid::regclass::text, conname FROM pg_constraint "
            "WHERE contype = 'f' AND confdeltype = 'n' "
            "AND conrelid::regclass::text IN "
            "('risk_findings', 'evidence_spans', 'risk_rule_outcomes')"
        )
    ).fetchall()
    expected_set_null = {
        ("risk_findings", "risk_findings_primary_clause_id_fkey"),
        ("evidence_spans", "evidence_spans_clause_id_fkey"),
        ("risk_rule_outcomes", "risk_rule_outcomes_clause_id_fkey"),
    }
    if {(t, n) for t, n in set_null} != expected_set_null:
        raise RuntimeError(
            "009 verification failed: clause FKs are not all ON DELETE SET NULL — "
            f"found {sorted((t, n) for t, n in set_null)}"
        )
    cascade_count = _one(
        "SELECT count(*) FROM pg_constraint WHERE contype = 'f' "
        "AND confdeltype = 'c' AND conrelid::regclass::text IN "
        "('analysis_runs', 'risk_findings', 'evidence_spans', "
        "'finding_evidence', 'risk_rule_outcomes')"
    )
    # analysis_runs 2, risk_findings 3, evidence_spans 1,
    # finding_evidence 2, risk_rule_outcomes 3 (incl. finding_id).
    if cascade_count != 11:
        raise RuntimeError(
            "009 verification failed: expected 11 ON DELETE CASCADE FKs "
            f"on the new tables, found {cascade_count}"
        )
    idx = bind.execute(
        text(
            "SELECT pg_get_expr(i.indpred, i.indrelid) FROM pg_index i "
            "JOIN pg_class c ON c.oid = i.indexrelid "
            "WHERE i.indrelid = 'analysis_runs'::regclass "
            "AND c.relname = 'uq_analysis_runs_version_fingerprint'"
        )
    ).fetchone()
    if idx is None or "status = 'completed'" not in idx[0]:
        raise RuntimeError(
            "009 verification failed: run-idempotency partial unique index "
            "missing or without the completed-only predicate"
        )


def upgrade() -> None:
    """Apply migration 009: create the five M3-B tables, their
    indexes, grants, and seventeen RLS policies, then verify the
    full thirty-four-policy set with zero drift on the original
    seventeen and the new catalog objects."""
    from alembic import context, op

    if context.is_offline_mode():
        raise RuntimeError(
            "009 requires a live database connection (online mode): the "
            "upgrade verifies the RLS policies against the live catalog; "
            "refusing to run offline."
        )
    bind = op.get_bind()
    before = _policy_snapshot(bind)
    if {name for (_table, name) in before} != EXPECTED_17:
        raise RuntimeError(
            "009 verification failed: expected the seventeen-policy set "
            f"before upgrade, found {sorted({name for (_t, name) in before})}"
        )

    categories = ", ".join(f"'{c}'" for c in RISK_CATEGORIES)

    op.execute(
        "CREATE TABLE analysis_runs ("
        "    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),"
        "    document_version_id UUID NOT NULL REFERENCES document_versions(id)"
        "        ON DELETE CASCADE,"
        "    contract_id UUID NOT NULL REFERENCES contracts(id) ON DELETE CASCADE,"
        "    status TEXT NOT NULL DEFAULT 'queued',"
        "    error_code TEXT,"
        "    model_manifest JSONB NOT NULL,"
        "    input_fingerprint TEXT NOT NULL,"
        "    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),"
        "    completed_at TIMESTAMPTZ,"
        "    CONSTRAINT ck_analysis_runs_status CHECK (status IN ("
        "        'queued', 'running', 'completed', 'failed', 'cancelled'))"
        ");"
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_analysis_runs_version_fingerprint "
        "ON analysis_runs (document_version_id, input_fingerprint) "
        "WHERE status = 'completed';"
    )
    op.execute(
        "CREATE INDEX ix_analysis_runs_version_created "
        "ON analysis_runs (document_version_id, created_at);"
    )

    op.execute(
        "CREATE TABLE risk_findings ("
        "    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),"
        "    analysis_run_id UUID NOT NULL REFERENCES analysis_runs(id)"
        "        ON DELETE CASCADE,"
        "    contract_id UUID NOT NULL REFERENCES contracts(id) ON DELETE CASCADE,"
        "    document_version_id UUID NOT NULL REFERENCES document_versions(id)"
        "        ON DELETE CASCADE,"
        "    primary_clause_id UUID REFERENCES clauses(id) ON DELETE SET NULL,"
        f"    risk_category TEXT NOT NULL,"
        "    severity TEXT NOT NULL,"
        "    severity_rationale TEXT NOT NULL,"
        "    title TEXT NOT NULL,"
        "    explanation TEXT NOT NULL,"
        "    suggested_review_question TEXT,"
        "    confidence TEXT NOT NULL,"
        "    source_method TEXT NOT NULL DEFAULT 'rule',"
        "    rule_id TEXT NOT NULL,"
        "    rule_version TEXT NOT NULL,"
        "    taxonomy_version TEXT NOT NULL,"
        "    rubric_version TEXT NOT NULL,"
        "    classifier_version TEXT NOT NULL,"
        "    review_status TEXT NOT NULL DEFAULT 'unreviewed',"
        "    candidate_status TEXT NOT NULL DEFAULT 'proposed',"
        "    invalidation_reason TEXT,"
        "    evidence_verification_status TEXT NOT NULL DEFAULT 'verified',"
        "    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),"
        f"    CONSTRAINT ck_risk_findings_category CHECK (risk_category IN ({categories})),"
        "    CONSTRAINT ck_risk_findings_severity CHECK (severity IN ("
        "        'informational', 'low', 'medium', 'high', 'critical', 'unrated')),"
        "    CONSTRAINT ck_risk_findings_confidence CHECK ("
        "        confidence IN ('high', 'medium', 'low')),"
        "    CONSTRAINT ck_risk_findings_review_status CHECK (review_status IN ("
        "        'unreviewed', 'accepted', 'rejected', 'edited', 'uncertain')),"
        "    CONSTRAINT ck_risk_findings_candidate_status CHECK (candidate_status IN ("
        "        'proposed', 'verified', 'rejected', 'uncertain', 'stale',"
        "        'invalidated')),"
        "    CONSTRAINT ck_risk_findings_invalidation_reason CHECK ("
        "        invalidation_reason IN ('RESEGMENTED', 'BOUNDARY_CHANGED',"
        "        'CLASSIFIER_VERSION_CHANGED', 'CLAUSE_REMOVED', 'CLAUSE_RETYPE')),"
        "    CONSTRAINT ck_risk_findings_stale_reason CHECK ("
        "        (candidate_status = 'stale') = (invalidation_reason IS NOT NULL)),"
        "    CONSTRAINT ck_risk_findings_verification_status CHECK ("
        "        evidence_verification_status IN ('verified', 'failed',"
        "        'needs_review'))"
        ");"
    )
    op.execute(
        "CREATE INDEX ix_risk_findings_run_severity "
        "ON risk_findings (analysis_run_id, severity, review_status);"
    )
    op.execute(
        "CREATE INDEX ix_risk_findings_contract_status "
        "ON risk_findings (contract_id, candidate_status);"
    )
    op.execute("CREATE INDEX ix_risk_findings_rule ON risk_findings (rule_id, rule_version);")

    op.execute(
        "CREATE TABLE evidence_spans ("
        "    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),"
        "    document_version_id UUID NOT NULL REFERENCES document_versions(id)"
        "        ON DELETE CASCADE,"
        "    clause_id UUID REFERENCES clauses(id) ON DELETE SET NULL,"
        "    page_number INTEGER NOT NULL,"
        "    end_page INTEGER NOT NULL,"
        "    start_char INTEGER NOT NULL,"
        "    end_char INTEGER NOT NULL,"
        "    quoted_text TEXT NOT NULL,"
        "    source_kind TEXT NOT NULL DEFAULT 'clause_span',"
        "    verification_status TEXT NOT NULL,"
        "    verifier_version TEXT NOT NULL,"
        "    verified_at TIMESTAMPTZ NOT NULL,"
        "    reconstruction_hash CHAR(64),"
        "    rule_id TEXT,"
        "    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),"
        "    CONSTRAINT ck_evidence_spans_page_number CHECK (page_number > 0),"
        "    CONSTRAINT ck_evidence_spans_end_page CHECK (end_page >= page_number),"
        "    CONSTRAINT ck_evidence_spans_start_char CHECK (start_char >= 0),"
        "    CONSTRAINT ck_evidence_spans_end_char CHECK (end_char > start_char),"
        "    CONSTRAINT ck_evidence_spans_source_kind CHECK (source_kind IN ("
        "        'clause_span', 'extracted_text', 'reviewer_annotation')),"
        "    CONSTRAINT ck_evidence_spans_verification_status CHECK ("
        "        verification_status IN ('verified', 'failed', 'needs_review'))"
        ");"
    )
    op.execute(
        "CREATE INDEX ix_evidence_spans_version_clause "
        "ON evidence_spans (document_version_id, clause_id);"
    )

    op.execute(
        "CREATE TABLE finding_evidence ("
        "    finding_id UUID NOT NULL REFERENCES risk_findings(id)"
        "        ON DELETE CASCADE,"
        "    evidence_span_id UUID NOT NULL REFERENCES evidence_spans(id)"
        "        ON DELETE CASCADE,"
        "    evidence_role TEXT,"
        "    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),"
        "    CONSTRAINT pk_finding_evidence "
        "        PRIMARY KEY (finding_id, evidence_span_id),"
        "    CONSTRAINT ck_finding_evidence_role CHECK (evidence_role IN ("
        "        'supporting_span', 'absence', 'combination_span'))"
        ");"
    )
    op.execute("CREATE INDEX ix_finding_evidence_span ON finding_evidence (evidence_span_id);")

    op.execute(
        "CREATE TABLE risk_rule_outcomes ("
        "    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),"
        "    analysis_run_id UUID NOT NULL REFERENCES analysis_runs(id)"
        "        ON DELETE CASCADE,"
        "    document_version_id UUID NOT NULL REFERENCES document_versions(id)"
        "        ON DELETE CASCADE,"
        "    rule_id TEXT NOT NULL,"
        "    rule_version TEXT NOT NULL,"
        "    clause_id UUID REFERENCES clauses(id) ON DELETE SET NULL,"
        "    outcome TEXT NOT NULL,"
        "    finding_id UUID REFERENCES risk_findings(id) ON DELETE CASCADE,"
        "    candidate_category TEXT NOT NULL,"
        "    abstention_reason TEXT,"
        "    verification_failure_code TEXT,"
        "    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),"
        "    CONSTRAINT ck_risk_rule_outcomes_outcome CHECK (outcome IN ("
        "        'candidate', 'abstained', 'rejected_verification')),"
        "    CONSTRAINT ck_risk_rule_outcomes_abstention CHECK ("
        "        (outcome = 'abstained') = (abstention_reason IS NOT NULL)),"
        "    CONSTRAINT ck_risk_rule_outcomes_finding CHECK ("
        "        (outcome = 'candidate') = (finding_id IS NOT NULL)),"
        "    CONSTRAINT ck_risk_rule_outcomes_failure_code CHECK ("
        "        (outcome = 'rejected_verification')"
        "        = (verification_failure_code IS NOT NULL))"
        ");"
    )
    op.execute(
        "CREATE INDEX ix_risk_rule_outcomes_run_rule "
        "ON risk_rule_outcomes (analysis_run_id, rule_id);"
    )
    op.execute(
        "CREATE INDEX ix_risk_rule_outcomes_run_outcome "
        "ON risk_rule_outcomes (analysis_run_id, outcome);"
    )
    op.execute(
        "CREATE INDEX ix_risk_rule_outcomes_version_rule "
        "ON risk_rule_outcomes (document_version_id, rule_id);"
    )

    for table in NEW_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON analysis_runs TO pactscope_app;")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON risk_findings TO pactscope_app;")
    op.execute("GRANT SELECT, INSERT, DELETE ON evidence_spans TO pactscope_app;")
    op.execute("GRANT SELECT, INSERT, DELETE ON finding_evidence TO pactscope_app;")
    op.execute("GRANT SELECT, INSERT, DELETE ON risk_rule_outcomes TO pactscope_app;")

    via_contract_runs = _VIA_CONTRACT.format(table="analysis_runs")
    via_contract_findings = _VIA_CONTRACT.format(table="risk_findings")
    via_version_spans = _VIA_VERSION.format(table="evidence_spans")
    via_version_outcomes = _VIA_VERSION.format(table="risk_rule_outcomes")

    op.execute(
        "CREATE POLICY analysis_runs_select ON analysis_runs FOR SELECT "
        f"USING ({via_contract_runs});"
    )
    op.execute(
        "CREATE POLICY analysis_runs_insert ON analysis_runs FOR INSERT "
        f"WITH CHECK ({via_contract_runs});"
    )
    op.execute(
        "CREATE POLICY analysis_runs_update ON analysis_runs FOR UPDATE "
        f"USING ({_ANALYSIS_RUNS_UPDATE_USING}) "
        f"WITH CHECK ({_ANALYSIS_RUNS_UPDATE_CHECK});"
    )
    op.execute(
        "CREATE POLICY analysis_runs_delete ON analysis_runs FOR DELETE "
        f"USING ({via_contract_runs});"
    )

    op.execute(
        "CREATE POLICY risk_findings_select ON risk_findings FOR SELECT "
        f"USING ({via_contract_findings});"
    )
    op.execute(
        "CREATE POLICY risk_findings_insert ON risk_findings FOR INSERT "
        f"WITH CHECK ({via_contract_findings});"
    )
    op.execute(
        "CREATE POLICY risk_findings_update ON risk_findings FOR UPDATE "
        f"USING ({_RISK_FINDINGS_UPDATE_USING}) "
        f"WITH CHECK ({_RISK_FINDINGS_UPDATE_CHECK});"
    )
    op.execute(
        "CREATE POLICY risk_findings_delete ON risk_findings FOR DELETE "
        f"USING ({via_contract_findings});"
    )

    op.execute(
        "CREATE POLICY evidence_spans_select ON evidence_spans FOR SELECT "
        f"USING ({via_version_spans});"
    )
    op.execute(
        "CREATE POLICY evidence_spans_insert ON evidence_spans FOR INSERT "
        f"WITH CHECK ({via_version_spans});"
    )
    op.execute(
        "CREATE POLICY evidence_spans_delete ON evidence_spans FOR DELETE "
        f"USING ({via_version_spans});"
    )

    op.execute(
        "CREATE POLICY finding_evidence_select ON finding_evidence FOR SELECT "
        f"USING ({_VIA_FINDING});"
    )
    op.execute(
        "CREATE POLICY finding_evidence_insert ON finding_evidence FOR INSERT "
        f"WITH CHECK ({_VIA_FINDING});"
    )
    op.execute(
        "CREATE POLICY finding_evidence_delete ON finding_evidence FOR DELETE "
        f"USING ({_VIA_FINDING});"
    )

    op.execute(
        "CREATE POLICY risk_rule_outcomes_select ON risk_rule_outcomes FOR SELECT "
        f"USING ({via_version_outcomes});"
    )
    op.execute(
        "CREATE POLICY risk_rule_outcomes_insert ON risk_rule_outcomes FOR INSERT "
        f"WITH CHECK ({via_version_outcomes});"
    )
    op.execute(
        "CREATE POLICY risk_rule_outcomes_delete ON risk_rule_outcomes FOR DELETE "
        f"USING ({via_version_outcomes});"
    )

    _verify_policies(bind, before)
    _verify_catalog(bind)


def downgrade() -> None:
    """Reverse migration 009. LOCAL-ONLY: drops the seventeen new
    policies and the five tables in reverse dependency order
    (dropping the tables removes their grants with them),
    restoring the seventeen-policy set. Data is
    deliberately NOT preserved. On hosted Supabase, recover by
    re-running ``upgrade head`` instead."""
    from alembic import context, op

    if context.is_offline_mode():
        raise RuntimeError(
            "009 downgrade requires a live database connection (online "
            "mode); refusing to run offline."
        )
    for table, policies in (
        ("risk_rule_outcomes", ("delete", "insert", "select")),
        ("finding_evidence", ("delete", "insert", "select")),
        ("evidence_spans", ("delete", "insert", "select")),
        ("risk_findings", ("delete", "update", "insert", "select")),
        ("analysis_runs", ("delete", "update", "insert", "select")),
    ):
        for policy in policies:
            op.execute(f"DROP POLICY IF EXISTS {table}_{policy} ON {table};")
    op.execute("DROP TABLE IF EXISTS risk_rule_outcomes;")
    op.execute("DROP TABLE IF EXISTS finding_evidence;")
    op.execute("DROP TABLE IF EXISTS evidence_spans;")
    op.execute("DROP TABLE IF EXISTS risk_findings;")
    op.execute("DROP TABLE IF EXISTS analysis_runs;")
    # No REVOKE needed: dropping a table removes its grants with it.
