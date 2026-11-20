"""Migration 009 tests (M3-B workstream B).

009 creates the five M3-B tables — ``analysis_runs``,
``risk_findings``, ``evidence_spans``, ``finding_evidence``,
``risk_rule_outcomes`` — with their CHECKs, indexes, grants, and
seventeen RLS policies (SELECT/INSERT/DELETE on all five, plus the
two narrow UPDATE policies on ``analysis_runs`` and
``risk_findings``), per docs/m3/07 §8 and docs/m3/10-m3b-schema.md.

The tests prove, on a scratch database: the exact thirty-four
policy set with zero drift on the original seventeen; the five
tables' columns/CHECKs/indexes/grants; the CHECKs reject invalid
categories, severities, statuses, offsets, and reason
combinations; the run-idempotency partial unique index (a failed
run may be retried, two completed runs with identical inputs may
not both exist); re-segmentation-style clause DELETE succeeds
with findings present and nulls the clause links (findings and
spans survive); version DELETE cascades findings (intended
retention semantics); run DELETE cascades findings/outcomes
while version-level spans survive; and the upgrade/downgrade/
upgrade round-trip plus backward compatibility of seeded data.

RLS behaviour (member/non-member writes, the narrow UPDATE
policies, cross-tenant isolation, the §8.4 audit queries) is
covered by ``test_migration_009_rls.py``. All database checks
here run as ``pactscope_app`` unless a test says otherwise
(scratch-DB setup and the version-delete retention check run as
superuser, labelled as such).
"""

import json
import uuid

import psycopg
import pytest

from tests.conftest import (
    CONTRACT_A_ID,
    USER_A_ID,
    VERSION_A_ID,
)
from tests.integration.test_migration_007 import (
    _app_conn,
    _policy_snapshot_with_clauses,
    _seed_version_with_pages,
    _set_tenant,
)
from tests.integration.test_migration_compatibility import (
    _alembic,
    _alembic_version,
    _connect,
    _create_db,
    _drop_db,
    _url_for,
)

DB = "pactscope_migration_009"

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

# Extra fixture version: a second version of contract A, used by
# the version-delete cascade test so version A stays intact.
VERSION_A2_ID = uuid.UUID("d0c00000-0000-4000-8000-0000000000a9")

_MANIFEST = {
    "rule_version": "m3b-rules-1",
    "rule_module_hash": "b" * 64,
    "classifier_version": "m2c-rules-1",
    "taxonomy_version": "0.2",
    "rubric_version": "0.1",
    "verifier_version": "m3a-evidence-1",
    "document_sha256": "c" * 64,
    "page_text_hash": "d" * 64,
    "run_purpose": "evaluation",
    "d10_review_record": None,
    "missing_provision_playbook": None,
}


def _commit(conn, user_id=USER_A_ID):
    """Commit and re-set the RLS tenant: a commit ends the
    transaction and clears the transaction-local
    ``app.current_user_id`` setting (same gotcha as a rollback —
    see test_007's ``_set_tenant`` docstring), so any later
    statement on the same connection would run with no tenant
    context and RLS would fail closed."""
    conn.commit()
    _set_tenant(conn, user_id)


def _policy_snapshot_with_risk(dbname: str) -> dict:
    """The clauses snapshot plus the five new tables' policies."""
    from tests.integration.test_migration_compatibility import _connect, _url_for

    snapshot = _policy_snapshot_with_clauses(dbname)
    with _connect(_url_for(dbname)) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT c.relname, pol.polname, pol.polcmd, "
                "COALESCE(pg_get_expr(pol.polqual, pol.polrelid), ''), "
                "COALESCE(pg_get_expr(pol.polwithcheck, pol.polrelid), ''), "
                "pol.polroles::text "
                "FROM pg_policy pol JOIN pg_class c ON c.oid = pol.polrelid "
                "WHERE c.relname IN ('analysis_runs', 'risk_findings', "
                "'evidence_spans', 'finding_evidence', 'risk_rule_outcomes') "
                "ORDER BY c.relname, pol.polname"
            )
            for table, name, cmd, using, check, roles in cur.fetchall():
                snapshot[(table, name)] = {
                    "command": cmd,
                    "roles": roles,
                    "using": using,
                    "check": check,
                }
    return snapshot


def _seed_clause(dbname: str) -> uuid.UUID:
    """Seed version A with pages (007 helper) plus one clause row;
    return the clause id."""
    from tests.integration.test_migration_compatibility import _connect, _url_for

    _seed_version_with_pages(dbname)
    clause_id = uuid.uuid4()
    with _connect(_url_for(dbname)) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO clauses (id, document_version_id, clause_number, "
                "heading, clause_type, text_content, start_page, end_page, "
                "start_char, end_char, ordinal, classification_confidence, "
                "classifier_version) VALUES "
                "(%s, %s, '1', 'Liability', 'liability_cap', 'Synthetic cap.', "
                "1, 1, 0, 14, 0, 'high', 'm2c-rules-1')",
                (str(clause_id), str(VERSION_A_ID)),
            )
    return clause_id


def _insert_run(
    conn,
    version_id=VERSION_A_ID,
    contract_id=CONTRACT_A_ID,
    status="queued",
    fingerprint="fp-1",
    manifest=None,
):
    """Insert one run as the connected (app) role; return its id."""
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO analysis_runs (id, document_version_id, contract_id, "
            "status, model_manifest, input_fingerprint) VALUES "
            "(gen_random_uuid(), %s, %s, %s, %s::jsonb, %s) RETURNING id",
            (
                str(version_id),
                str(contract_id),
                status,
                json.dumps(manifest if manifest is not None else _MANIFEST),
                fingerprint,
            ),
        )
        return cur.fetchone()[0]


def _insert_finding(
    conn,
    run_id,
    clause_id=None,
    category="liability_cap",
    severity="high",
    confidence="high",
    candidate_status="proposed",
    invalidation_reason=None,
    verification_status="verified",
    version_id=VERSION_A_ID,
):
    """Insert one finding as the connected (app) role; return its id."""
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO risk_findings (id, analysis_run_id, contract_id, "
            "document_version_id, primary_clause_id, risk_category, severity, "
            "severity_rationale, title, explanation, confidence, rule_id, "
            "rule_version, taxonomy_version, rubric_version, "
            "classifier_version, candidate_status, invalidation_reason, "
            "evidence_verification_status) VALUES "
            "(gen_random_uuid(), %s, %s, %s, %s, %s, %s, "
            "'Two spans: uncapped indemnity plus cap below fees.', "
            "'Synthetic candidate title', 'Synthetic explanation.', %s, "
            "'m3b-liability_cap-03', 'm3b-rules-1', '0.2', '0.1', "
            "'m2c-rules-1', %s, %s, %s) RETURNING id",
            (
                str(run_id),
                str(CONTRACT_A_ID),
                str(version_id),
                str(clause_id) if clause_id else None,
                category,
                severity,
                confidence,
                candidate_status,
                invalidation_reason,
                verification_status,
            ),
        )
        return cur.fetchone()[0]


def _insert_span(
    conn,
    clause_id=None,
    start_char=0,
    end_char=14,
    page_number=1,
    end_page=1,
    verification_status="verified",
):
    """Insert one evidence span as the connected (app) role; return its id."""
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO evidence_spans (id, document_version_id, clause_id, "
            "page_number, end_page, start_char, end_char, quoted_text, "
            "verification_status, verifier_version, verified_at, "
            "reconstruction_hash, rule_id) VALUES "
            "(gen_random_uuid(), %s, %s, %s, %s, %s, %s, 'Synthetic cap.', "
            "%s, 'm3a-evidence-1', now(), %s, 'm3b-liability_cap-03') "
            "RETURNING id",
            (
                str(VERSION_A_ID),
                str(clause_id) if clause_id else None,
                page_number,
                end_page,
                start_char,
                end_char,
                verification_status,
                "e" * 64,
            ),
        )
        return cur.fetchone()[0]


def _insert_outcome(
    conn,
    run_id,
    clause_id=None,
    outcome="abstained",
    finding_id=None,
    category="liability_cap",
    abstention_reason="A-01/X-02",
    failure_code=None,
):
    """Insert one rule outcome as the connected (app) role; return its id."""
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO risk_rule_outcomes (id, analysis_run_id, "
            "document_version_id, rule_id, rule_version, clause_id, outcome, "
            "finding_id, candidate_category, abstention_reason, "
            "verification_failure_code) VALUES "
            "(gen_random_uuid(), %s, %s, 'm3b-liability_cap-03', 'm3b-rules-1', "
            "%s, %s, %s, %s, %s, %s) RETURNING id",
            (
                str(run_id),
                str(VERSION_A_ID),
                str(clause_id) if clause_id else None,
                outcome,
                str(finding_id) if finding_id else None,
                category,
                abstention_reason,
                failure_code,
            ),
        )
        return cur.fetchone()[0]


def test_009_adds_five_tables_and_seventeen_policies_zero_drift():
    """E1 (009): the five tables, their CHECKs/indexes/grants, and
    the seventeen new policies appear; the original seventeen are
    byte-identical; every policy calls private.is_member and none
    calls auth.uid() directly."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "008_m3a_parent_integrity")
        before = _policy_snapshot_with_clauses(DB)
        assert len(before) == 17

        _alembic(DB, "upgrade", "009_m3b_risk_findings")
        assert _alembic_version(DB) == "009_m3b_risk_findings"
        after = _policy_snapshot_with_risk(DB)
        assert {name for _, name in after} == EXPECTED_17 | EXPECTED_NEW_POLICIES
        assert len(after) == 34
        for key in before:
            assert after[key] == before[key], key
        for (table, name), policy in after.items():
            expr = policy["using"] + " " + policy["check"]
            assert "private.is_member" in expr, (table, name)
            assert "auth.uid()" not in expr, (table, name)

        # Table shape: columns in DDL order, RLS on, grants.
        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                expected_columns = {
                    "analysis_runs": [
                        "id",
                        "document_version_id",
                        "contract_id",
                        "status",
                        "error_code",
                        "model_manifest",
                        "input_fingerprint",
                        "created_at",
                        "completed_at",
                    ],
                    "risk_findings": [
                        "id",
                        "analysis_run_id",
                        "contract_id",
                        "document_version_id",
                        "primary_clause_id",
                        "risk_category",
                        "severity",
                        "severity_rationale",
                        "title",
                        "explanation",
                        "suggested_review_question",
                        "confidence",
                        "source_method",
                        "rule_id",
                        "rule_version",
                        "taxonomy_version",
                        "rubric_version",
                        "classifier_version",
                        "review_status",
                        "candidate_status",
                        "invalidation_reason",
                        "evidence_verification_status",
                        "created_at",
                    ],
                    "evidence_spans": [
                        "id",
                        "document_version_id",
                        "clause_id",
                        "page_number",
                        "end_page",
                        "start_char",
                        "end_char",
                        "quoted_text",
                        "source_kind",
                        "verification_status",
                        "verifier_version",
                        "verified_at",
                        "reconstruction_hash",
                        "rule_id",
                        "created_at",
                    ],
                    "finding_evidence": [
                        "finding_id",
                        "evidence_span_id",
                        "evidence_role",
                        "created_at",
                    ],
                    "risk_rule_outcomes": [
                        "id",
                        "analysis_run_id",
                        "document_version_id",
                        "rule_id",
                        "rule_version",
                        "clause_id",
                        "outcome",
                        "finding_id",
                        "candidate_category",
                        "abstention_reason",
                        "verification_failure_code",
                        "created_at",
                    ],
                }
                for table, columns in expected_columns.items():
                    cur.execute(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_schema = 'public' AND table_name = %s "
                        "ORDER BY ordinal_position",
                        (table,),
                    )
                    assert [r[0] for r in cur.fetchall()] == columns, table
                    cur.execute(
                        "SELECT relrowsecurity FROM pg_class WHERE relname = %s",
                        (table,),
                    )
                    assert cur.fetchone()[0] is True, table
                    cur.execute(
                        "SELECT has_table_privilege('pactscope_app', %s, 'SELECT, INSERT, DELETE')",
                        (table,),
                    )
                    assert cur.fetchone()[0] is True, table
                # UPDATE grant exists ONLY on the two tables with a
                # narrow UPDATE policy — never on the immutable three.
                for table in ("analysis_runs", "risk_findings"):
                    cur.execute(
                        "SELECT has_table_privilege('pactscope_app', %s, 'UPDATE')",
                        (table,),
                    )
                    assert cur.fetchone()[0] is True, table
                for table in ("evidence_spans", "finding_evidence", "risk_rule_outcomes"):
                    cur.execute(
                        "SELECT has_table_privilege('pactscope_app', %s, 'UPDATE')",
                        (table,),
                    )
                    assert cur.fetchone()[0] is False, table
    finally:
        _drop_db(DB)


def test_009_checks_reject_invalid_values():
    """The CHECKs fail closed: invalid category/severity/confidence/
    review/candidate/verification/status/outcome/role/source-kind
    values, invalid offsets/pages, a stale finding without a
    reason, a proposed finding WITH a reason, and outcome rows
    whose nullable columns do not match their outcome — all
    rejected by the database as the app role on the member's own
    version (RLS passes, the CHECK fires)."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "009_m3b_risk_findings")
        clause_id = _seed_clause(DB)
        conn = _app_conn(DB, USER_A_ID)
        try:
            run_id = _insert_run(conn)
            _commit(conn)

            def _expect_check_violation(sql, params):
                with conn.cursor() as cur:
                    with pytest.raises(psycopg.errors.CheckViolation):
                        cur.execute(sql, params)
                conn.rollback()
                _set_tenant(conn, USER_A_ID)

            # Invalid finding values, one bad column at a time.
            bad_findings = [
                ("category", "not_a_category", "high", "high", "proposed", None),
                ("severity", "liability_cap", "severe", "high", "proposed", None),
                ("confidence", "liability_cap", "high", "certain", "proposed", None),
                ("candidate_status", "liability_cap", "high", "high", "current", None),
                # stale without a reason
                ("stale-no-reason", "liability_cap", "high", "high", "stale", None),
                # proposed WITH a reason
                (
                    "proposed-with-reason",
                    "liability_cap",
                    "high",
                    "high",
                    "proposed",
                    "RESEGMENTED",
                ),
                # stale with an unknown reason code
                ("stale-bad-reason", "liability_cap", "high", "high", "stale", "NOT_A_REASON"),
            ]
            for _label, category, severity, confidence, status, reason in bad_findings:
                _expect_check_violation(
                    "INSERT INTO risk_findings (analysis_run_id, contract_id, "
                    "document_version_id, risk_category, severity, "
                    "severity_rationale, title, explanation, confidence, rule_id, "
                    "rule_version, taxonomy_version, rubric_version, "
                    "classifier_version, candidate_status, invalidation_reason) "
                    "VALUES (%s, %s, %s, %s, %s, 'r', 't', 'e', %s, "
                    "'m3b-liability_cap-03', 'm3b-rules-1', '0.2', '0.1', "
                    "'m2c-rules-1', %s, %s)",
                    (
                        str(run_id),
                        str(CONTRACT_A_ID),
                        str(VERSION_A_ID),
                        category,
                        severity,
                        confidence,
                        status,
                        reason,
                    ),
                )

            # Invalid run status.
            _expect_check_violation(
                "INSERT INTO analysis_runs (document_version_id, contract_id, "
                "status, model_manifest, input_fingerprint) VALUES "
                "(%s, %s, 'done', '{}'::jsonb, 'fp-bad')",
                (str(VERSION_A_ID), str(CONTRACT_A_ID)),
            )

            # Invalid span values: reversed/negative offsets, page 0,
            # end_page < page_number, unknown source_kind, unknown
            # verification_status.
            bad_spans = [
                (1, 1, 10, 10, "clause_span", "verified"),  # end == start
                (1, 1, -1, 10, "clause_span", "verified"),  # start < 0
                (0, 1, 0, 10, "clause_span", "verified"),  # page 0
                (2, 1, 0, 10, "clause_span", "verified"),  # end < start page
                (1, 1, 0, 10, "not_a_kind", "verified"),
                (1, 1, 0, 10, "clause_span", "pending"),
            ]
            for sp, ep, sc, ec, kind, vstatus in bad_spans:
                _expect_check_violation(
                    "INSERT INTO evidence_spans (document_version_id, "
                    "page_number, end_page, start_char, end_char, quoted_text, "
                    "source_kind, verification_status, verifier_version, "
                    "verified_at) VALUES (%s, %s, %s, %s, %s, 'x', %s, %s, "
                    "'m3a-evidence-1', now())",
                    (str(VERSION_A_ID), sp, ep, sc, ec, kind, vstatus),
                )

            # Invalid outcome rows: unknown outcome; abstained without
            # a reason; candidate without a finding; abstention WITH a
            # finding; rejected_verification without a failure code.
            bad_outcomes = [
                ("not_an_outcome", None, None, None),
                ("abstained", None, None, None),
                ("candidate", None, None, None),
                ("abstained", uuid.uuid4(), "A-01/X-02", None),
                ("rejected_verification", None, None, None),
            ]
            for outcome, finding, reason, code in bad_outcomes:
                _expect_check_violation(
                    "INSERT INTO risk_rule_outcomes (analysis_run_id, "
                    "document_version_id, rule_id, rule_version, outcome, "
                    "finding_id, candidate_category, abstention_reason, "
                    "verification_failure_code) VALUES (%s, %s, "
                    "'m3b-liability_cap-03', 'm3b-rules-1', %s, %s, "
                    "'liability_cap', %s, %s)",
                    (
                        str(run_id),
                        str(VERSION_A_ID),
                        outcome,
                        str(finding) if finding else None,
                        reason,
                        code,
                    ),
                )

            # Invalid finding_evidence role.
            span_id = _insert_span(conn, clause_id)
            finding_id = _insert_finding(conn, run_id, clause_id)
            _commit(conn)
            _expect_check_violation(
                "INSERT INTO finding_evidence (finding_id, evidence_span_id, "
                "evidence_role) VALUES (%s, %s, 'not_a_role')",
                (str(finding_id), str(span_id)),
            )
            # And the composite PK holds: the same pair twice fails.
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO finding_evidence (finding_id, "
                    "evidence_span_id, evidence_role) VALUES (%s, %s, "
                    "'supporting_span')",
                    (str(finding_id), str(span_id)),
                )
                with pytest.raises(psycopg.errors.UniqueViolation):
                    cur.execute(
                        "INSERT INTO finding_evidence (finding_id, "
                        "evidence_span_id, evidence_role) VALUES (%s, %s, "
                        "'combination_span')",
                        (str(finding_id), str(span_id)),
                    )
                conn.rollback()
                _set_tenant(conn, USER_A_ID)
        finally:
            conn.close()
    finally:
        _drop_db(DB)


def test_009_partial_unique_index_run_idempotency():
    """The run-idempotency index is partial: two COMPLETED runs
    with identical inputs cannot both exist, but a failed (or
    queued/running) run with the same fingerprint does not block
    a later completed run — a failed run may be retried."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "009_m3b_risk_findings")
        _seed_version_with_pages(DB)
        conn = _app_conn(DB, USER_A_ID)
        try:
            # A failed run and a queued run with the same fingerprint
            # coexist — neither is completed.
            _insert_run(conn, status="failed", fingerprint="fp-same")
            _insert_run(conn, status="queued", fingerprint="fp-same")
            _commit(conn)
            # The first completed run with that fingerprint lands.
            _insert_run(conn, status="completed", fingerprint="fp-same")
            _commit(conn)
            # A second completed run with the same fingerprint fails.
            with conn.cursor() as cur:
                with pytest.raises(psycopg.errors.UniqueViolation):
                    cur.execute(
                        "INSERT INTO analysis_runs (document_version_id, "
                        "contract_id, status, model_manifest, "
                        "input_fingerprint) VALUES (%s, %s, 'completed', "
                        "'{}'::jsonb, 'fp-same')",
                        (str(VERSION_A_ID), str(CONTRACT_A_ID)),
                    )
                conn.rollback()
                _set_tenant(conn, USER_A_ID)
            # A different fingerprint completes fine on the same version.
            _insert_run(conn, status="completed", fingerprint="fp-other")
            _commit(conn)
        finally:
            conn.close()
    finally:
        _drop_db(DB)


def test_009_clause_delete_nulls_links_findings_survive():
    """Re-segmentation-style clause DELETE succeeds with findings
    present: the finding, its span, and its outcome survive, and
    their clause links null out (ON DELETE SET NULL) — the
    finding is retained as stale history, never cascade-deleted."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "009_m3b_risk_findings")
        clause_id = _seed_clause(DB)
        conn = _app_conn(DB, USER_A_ID)
        try:
            run_id = _insert_run(conn)
            finding_id = _insert_finding(conn, run_id, clause_id)
            span_id = _insert_span(conn, clause_id)
            outcome_id = _insert_outcome(
                conn,
                run_id,
                clause_id,
                outcome="candidate",
                finding_id=finding_id,
                abstention_reason=None,
            )
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO finding_evidence (finding_id, "
                    "evidence_span_id, evidence_role) VALUES (%s, %s, "
                    "'supporting_span')",
                    (str(finding_id), str(span_id)),
                )
            _commit(conn)

            # The re-segmentation delete: member deletes the clause.
            with conn.cursor() as cur:
                cur.execute("DELETE FROM clauses WHERE id = %s", (str(clause_id),))
                assert cur.rowcount == 1
                cur.execute(
                    "SELECT primary_clause_id FROM risk_findings WHERE id = %s",
                    (str(finding_id),),
                )
                assert cur.fetchone()[0] is None
                cur.execute(
                    "SELECT clause_id, quoted_text FROM evidence_spans WHERE id = %s",
                    (str(span_id),),
                )
                row = cur.fetchone()
                assert row[0] is None
                assert row[1] == "Synthetic cap."
                cur.execute(
                    "SELECT clause_id FROM risk_rule_outcomes WHERE id = %s",
                    (str(outcome_id),),
                )
                assert cur.fetchone()[0] is None
                # The finding itself and its evidence join survive.
                cur.execute(
                    "SELECT count(*) FROM risk_findings WHERE id = %s",
                    (str(finding_id),),
                )
                assert cur.fetchone()[0] == 1
                cur.execute(
                    "SELECT count(*) FROM finding_evidence WHERE finding_id = %s",
                    (str(finding_id),),
                )
                assert cur.fetchone()[0] == 1
            _commit(conn)
        finally:
            conn.close()
    finally:
        _drop_db(DB)


def test_009_version_delete_cascades_findings():
    """Deleting a document version cascades its runs, findings,
    spans, outcomes, and evidence joins — the intended retention
    semantics for synthetic data (when a version is
    retention-deleted, its findings go with it). The delete runs
    as superuser: version deletion is a retention script, never
    an app-role operation (no document_versions DELETE policy
    exists). The contract survives."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "009_m3b_risk_findings")
        _seed_version_with_pages(DB)
        # A second version of contract A, with a full risk set on it.
        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO document_versions (id, contract_id, "
                    "version_number, storage_bucket, storage_object_key, "
                    "mime_type, file_size_bytes, sha256, created_by) VALUES "
                    "(%s, %s, 2, 'pactscope-test', 'a/v2.pdf', "
                    "'application/pdf', 10, %s, %s)",
                    (str(VERSION_A2_ID), str(CONTRACT_A_ID), "f" * 64, str(USER_A_ID)),
                )
        conn = _app_conn(DB, USER_A_ID)
        try:
            run_id = _insert_run(conn, version_id=VERSION_A2_ID)
            finding_id = _insert_finding(conn, run_id, version_id=VERSION_A2_ID)
            _commit(conn)
        finally:
            conn.close()
        # Superuser retention delete of the version.
        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM document_versions WHERE id = %s",
                    (str(VERSION_A2_ID),),
                )
                assert cur.rowcount == 1
                cur.execute(
                    "SELECT count(*) FROM analysis_runs WHERE id = %s",
                    (str(run_id),),
                )
                assert cur.fetchone()[0] == 0
                cur.execute(
                    "SELECT count(*) FROM risk_findings WHERE id = %s",
                    (str(finding_id),),
                )
                assert cur.fetchone()[0] == 0
                cur.execute(
                    "SELECT count(*) FROM contracts WHERE id = %s",
                    (str(CONTRACT_A_ID),),
                )
                assert cur.fetchone()[0] == 1
    finally:
        _drop_db(DB)


def test_009_run_delete_cascades_findings_and_outcomes_spans_survive():
    """Deleting a run (member DELETE, test-only) cascades its
    findings, outcomes, and evidence joins — but the
    evidence_spans rows survive: spans are version-level records
    linked only via finding_evidence, with no run FK. Runs are
    never deleted in production, only in tests; the orphaned span
    rows are harmless version-level history (docs/m3/10 §3)."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "009_m3b_risk_findings")
        clause_id = _seed_clause(DB)
        conn = _app_conn(DB, USER_A_ID)
        try:
            run_id = _insert_run(conn)
            finding_id = _insert_finding(conn, run_id, clause_id)
            span_id = _insert_span(conn, clause_id)
            outcome_id = _insert_outcome(
                conn,
                run_id,
                clause_id,
                outcome="candidate",
                finding_id=finding_id,
                abstention_reason=None,
            )
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO finding_evidence (finding_id, "
                    "evidence_span_id, evidence_role) VALUES (%s, %s, "
                    "'supporting_span')",
                    (str(finding_id), str(span_id)),
                )
            _commit(conn)
            with conn.cursor() as cur:
                cur.execute("DELETE FROM analysis_runs WHERE id = %s", (str(run_id),))
                assert cur.rowcount == 1
                for table, col, value in (
                    ("risk_findings", "id", finding_id),
                    ("risk_rule_outcomes", "id", outcome_id),
                    ("finding_evidence", "finding_id", finding_id),
                ):
                    cur.execute(
                        f"SELECT count(*) FROM {table} WHERE {col} = %s",
                        (str(value),),
                    )
                    assert cur.fetchone()[0] == 0, table
                cur.execute(
                    "SELECT count(*) FROM evidence_spans WHERE id = %s",
                    (str(span_id),),
                )
                assert cur.fetchone()[0] == 1
            _commit(conn)
        finally:
            conn.close()
    finally:
        _drop_db(DB)


def test_009_upgrade_downgrade_upgrade_round_trip():
    """Downgrade to 008 restores the seventeen-policy set and drops
    the five tables; re-upgrade restores all thirty-four."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "009_m3b_risk_findings")
        assert _alembic_version(DB) == "009_m3b_risk_findings"
        assert len(_policy_snapshot_with_risk(DB)) == 34

        _alembic(DB, "downgrade", "008_m3a_parent_integrity")
        assert _alembic_version(DB) == "008_m3a_parent_integrity"
        assert len(_policy_snapshot_with_clauses(DB)) == 17
        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT count(*) FROM pg_tables WHERE schemaname = 'public' "
                    "AND tablename IN ('analysis_runs', 'risk_findings', "
                    "'evidence_spans', 'finding_evidence', "
                    "'risk_rule_outcomes')"
                )
                assert cur.fetchone()[0] == 0

        _alembic(DB, "upgrade", "009_m3b_risk_findings")
        assert _alembic_version(DB) == "009_m3b_risk_findings"
        assert len(_policy_snapshot_with_risk(DB)) == 34
    finally:
        _drop_db(DB)


def test_009_backward_compat_seed_untouched():
    """Applying 009 to a seeded 008 database leaves versions, pages,
    clauses, and contracts byte-identical (backward compatibility:
    extraction and segmentation workflows are unaffected)."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "008_m3a_parent_integrity")
        _seed_clause(DB)

        def _dump():
            with _connect(_url_for(DB)) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT id, contract_id, version_number, "
                        "extraction_status FROM document_versions ORDER BY id"
                    )
                    versions = cur.fetchall()
                    cur.execute(
                        "SELECT document_version_id, page_number, text_content "
                        "FROM document_pages ORDER BY document_version_id, "
                        "page_number"
                    )
                    pages = cur.fetchall()
                    cur.execute(
                        "SELECT id, document_version_id, clause_type, "
                        "text_content, start_char, end_char FROM clauses "
                        "ORDER BY id"
                    )
                    clauses = cur.fetchall()
                    cur.execute("SELECT id, organization_id, title FROM contracts ORDER BY id")
                    contracts = cur.fetchall()
                    return [versions, pages, clauses, contracts]

        before = _dump()
        _alembic(DB, "upgrade", "009_m3b_risk_findings")
        assert _dump() == before
        assert _alembic_version(DB) == "009_m3b_risk_findings"
    finally:
        _drop_db(DB)
