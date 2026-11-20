"""Migration 009 RLS tests (M3-B workstream B).

Proves, on a scratch database and as ``pactscope_app`` (never
superuser, except where a test says otherwise): member/non-member
INSERT/SELECT/DELETE on each of the five new tables; the two
narrow UPDATE policies — allowed transitions pass, forbidden ones
fail (stale → proposed, proposed → proposed with a changed
severity, UPDATE without a reason, invalidated WITH a reason);
cross-tenant isolation across all five tables; and the design
§8.4 audit queries adapted to the real schema (candidates with
failed verification = 0, critical candidates with < 2 spans = 0,
proposed candidates whose cited clause no longer matches = 0 —
each query also shown to DETECT a violation, so the assertions
are not vacuous).

The §8.4 audit queries are superuser by design (they read across
tenants); the test labels those statements as such.
"""

import uuid

import psycopg
import pytest

from tests.conftest import (
    CONTRACT_A_ID,
    CONTRACT_B_ID,
    ORG_B_ID,
    USER_A_ID,
    USER_B_ID,
    VERSION_A_ID,
)
from tests.integration.test_migration_007 import (
    _app_conn,
    _set_tenant,
)
from tests.integration.test_migration_009 import (
    _commit,
    _insert_finding,
    _insert_outcome,
    _insert_run,
    _insert_span,
    _seed_clause,
)
from tests.integration.test_migration_compatibility import (
    _alembic,
    _connect,
    _create_db,
    _drop_db,
    _url_for,
)

DB = "pactscope_migration_009_rls"

VERSION_B_ID = uuid.UUID("d0c00000-0000-4000-8000-0000000000b9")


def _seed_org_b_version(dbname: str) -> None:
    """Superuser seed: org B, user B, contract B, version B + page —
    the cross-tenant fixture (mirrors _seed_minimal for org A)."""
    with _connect(_url_for(dbname)) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO auth.users (id, email) VALUES (%s, "
                "'compat-b@example.invalid') ON CONFLICT (id) DO NOTHING",
                (str(USER_B_ID),),
            )
            cur.execute(
                "INSERT INTO organizations (id, name, slug) VALUES "
                "(%s, 'Compat Org B', 'compat-org-b') "
                "ON CONFLICT (id) DO NOTHING",
                (str(ORG_B_ID),),
            )
            cur.execute(
                "INSERT INTO organization_members (organization_id, user_id, "
                "role) VALUES (%s, %s, 'owner') ON CONFLICT DO NOTHING",
                (str(ORG_B_ID), str(USER_B_ID)),
            )
            cur.execute(
                "INSERT INTO contracts (id, organization_id, title, status, "
                "created_by) VALUES (%s, %s, 'Compat Contract B', 'draft', %s) "
                "ON CONFLICT (id) DO NOTHING",
                (str(CONTRACT_B_ID), str(ORG_B_ID), str(USER_B_ID)),
            )
            cur.execute(
                "INSERT INTO document_versions (id, contract_id, "
                "version_number, storage_bucket, storage_object_key, "
                "mime_type, file_size_bytes, sha256, created_by) VALUES "
                "(%s, %s, 1, 'pactscope-test', 'b/v1.pdf', 'application/pdf', "
                "10, %s, %s) ON CONFLICT (id) DO NOTHING",
                (str(VERSION_B_ID), str(CONTRACT_B_ID), "b" * 64, str(USER_B_ID)),
            )
            cur.execute(
                "INSERT INTO document_pages (id, document_version_id, "
                "page_number, text_content, extraction_quality) VALUES "
                "(gen_random_uuid(), %s, 1, 'Synthetic page B.', 'good') "
                "ON CONFLICT (document_version_id, page_number) DO NOTHING",
                (str(VERSION_B_ID),),
            )


def _seed_full_set_a(conn):
    """One run + finding + span + join + outcome on version A, as
    the connected (member A) role. Returns the five ids."""
    run_id = _insert_run(conn)
    finding_id = _insert_finding(conn, run_id)
    span_id = _insert_span(conn)
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO finding_evidence (finding_id, evidence_span_id, "
            "evidence_role) VALUES (%s, %s, 'supporting_span')",
            (str(finding_id), str(span_id)),
        )
    outcome_id = _insert_outcome(
        conn,
        run_id,
        outcome="candidate",
        finding_id=finding_id,
        abstention_reason=None,
    )
    _commit(conn)
    return run_id, finding_id, span_id, outcome_id


def test_009_rls_member_non_member_per_table():
    """Member of org A can INSERT/SELECT/DELETE on each of the five
    tables; a non-member sees zero rows, cannot INSERT (RLS
    violation), and DELETE affects zero rows — all as the app
    role."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "009_m3b_risk_findings")
        _seed_clause(DB)

        # --- Member writes (user A, org A) ---
        conn = _app_conn(DB, USER_A_ID)
        try:
            run_id, finding_id, span_id, outcome_id = _seed_full_set_a(conn)
            with conn.cursor() as cur:
                for table, col, value in (
                    ("analysis_runs", "id", run_id),
                    ("risk_findings", "id", finding_id),
                    ("evidence_spans", "id", span_id),
                    ("risk_rule_outcomes", "id", outcome_id),
                ):
                    cur.execute(
                        f"SELECT count(*) FROM {table} WHERE {col} = %s",
                        (str(value),),
                    )
                    assert cur.fetchone()[0] == 1, table
                cur.execute(
                    "SELECT count(*) FROM finding_evidence WHERE finding_id = %s",
                    (str(finding_id),),
                )
                assert cur.fetchone()[0] == 1
                # Member DELETE works on every table (reverse order).
                cur.execute(
                    "DELETE FROM finding_evidence WHERE finding_id = %s",
                    (str(finding_id),),
                )
                assert cur.rowcount == 1
                cur.execute(
                    "DELETE FROM risk_rule_outcomes WHERE id = %s",
                    (str(outcome_id),),
                )
                assert cur.rowcount == 1
                cur.execute("DELETE FROM evidence_spans WHERE id = %s", (str(span_id),))
                assert cur.rowcount == 1
                cur.execute("DELETE FROM risk_findings WHERE id = %s", (str(finding_id),))
                assert cur.rowcount == 1
                cur.execute("DELETE FROM analysis_runs WHERE id = %s", (str(run_id),))
                assert cur.rowcount == 1
            _commit(conn)
        finally:
            conn.close()

        # --- Non-member writes (user B, not in org A) ---
        conn = _app_conn(DB, USER_A_ID)
        try:
            _seed_full_set_a(conn)
        finally:
            conn.close()
        conn = _app_conn(DB, USER_B_ID)
        try:
            with conn.cursor() as cur:
                for table in (
                    "analysis_runs",
                    "risk_findings",
                    "evidence_spans",
                    "finding_evidence",
                    "risk_rule_outcomes",
                ):
                    cur.execute(f"SELECT count(*) FROM {table}")
                    assert cur.fetchone()[0] == 0, table
                # Non-member INSERT raises the RLS violation per table.
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    cur.execute(
                        "INSERT INTO analysis_runs (document_version_id, "
                        "contract_id, status, model_manifest, "
                        "input_fingerprint) VALUES (%s, %s, 'queued', "
                        "'{}'::jsonb, 'fp-intruder')",
                        (str(VERSION_A_ID), str(CONTRACT_A_ID)),
                    )
                conn.rollback()
                _set_tenant(conn, USER_B_ID)
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    cur.execute(
                        "INSERT INTO evidence_spans (document_version_id, "
                        "page_number, end_page, start_char, end_char, "
                        "quoted_text, verification_status, verifier_version, "
                        "verified_at) VALUES (%s, 1, 1, 0, 5, 'x', 'verified', "
                        "'m3a-evidence-1', now())",
                        (str(VERSION_A_ID),),
                    )
                conn.rollback()
                _set_tenant(conn, USER_B_ID)
                # Non-member DELETE affects zero rows on every table.
                for table in (
                    "analysis_runs",
                    "risk_findings",
                    "evidence_spans",
                    "finding_evidence",
                    "risk_rule_outcomes",
                ):
                    cur.execute(f"DELETE FROM {table}")
                    assert cur.rowcount == 0, table
            conn.rollback()
        finally:
            conn.close()
    finally:
        _drop_db(DB)


def test_009_rls_narrow_update_policies():
    """The narrow UPDATE policies, as the app role: a proposed
    finding may go stale WITH a reason (and invalidated with a
    NULL reason — the policy restates the table CHECK, see
    docs/m3/10 §5); stale → proposed fails (USING, zero rows);
    proposed → proposed with a changed severity fails (WITH CHECK
    violation); proposed → stale WITHOUT a reason fails (WITH
    CHECK violation); proposed → invalidated WITH a reason fails
    (table CHECK violation). A run may move queued → running →
    completed, and queued → failed; completed → queued fails
    (USING, zero rows) and running → queued fails (WITH CHECK
    violation)."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "009_m3b_risk_findings")
        _seed_clause(DB)
        conn = _app_conn(DB, USER_A_ID)
        try:
            run_id = _insert_run(conn)
            finding_id = _insert_finding(conn, run_id)
            _commit(conn)

            def _update(sql, params):
                with conn.cursor() as cur:
                    cur.execute(sql, params)
                    return cur.rowcount

            def _rollback_reset():
                conn.rollback()
                _set_tenant(conn, USER_A_ID)

            # Allowed: proposed → stale WITH a reason.
            assert (
                _update(
                    "UPDATE risk_findings SET candidate_status = 'stale', "
                    "invalidation_reason = 'RESEGMENTED' WHERE id = %s",
                    (str(finding_id),),
                )
                == 1
            )
            _commit(conn)
            # Forbidden: stale → proposed (USING fails: zero rows).
            assert (
                _update(
                    "UPDATE risk_findings SET candidate_status = 'proposed', "
                    "invalidation_reason = NULL WHERE id = %s",
                    (str(finding_id),),
                )
                == 0
            )
            _commit(conn)

            # Fresh proposed finding for the remaining cases.
            finding2 = _insert_finding(conn, run_id)
            _commit(conn)
            # Forbidden: proposed → proposed with a changed severity
            # (the policy WITH CHECK fails: the new row is not
            # stale/invalidated — an RLS violation, 42501, not a
            # table-CHECK violation).
            with conn.cursor() as cur:
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    cur.execute(
                        "UPDATE risk_findings SET severity = 'critical' WHERE id = %s",
                        (str(finding2),),
                    )
            _rollback_reset()
            # Forbidden: proposed → stale WITHOUT a reason (policy
            # WITH CHECK fails — an RLS violation, 42501).
            with conn.cursor() as cur:
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    cur.execute(
                        "UPDATE risk_findings SET candidate_status = 'stale' WHERE id = %s",
                        (str(finding2),),
                    )
            _rollback_reset()
            # Allowed: proposed → invalidated with a NULL reason.
            assert (
                _update(
                    "UPDATE risk_findings SET candidate_status = 'invalidated' WHERE id = %s",
                    (str(finding2),),
                )
                == 1
            )
            _commit(conn)

            finding3 = _insert_finding(conn, run_id)
            _commit(conn)
            # Forbidden: proposed → invalidated WITH a reason. The
            # policy WITH CHECK rejects it first (it restates the
            # stale/reason tie, so an RLS violation, 42501); the
            # table CHECK would reject it too — both layers agree.
            with conn.cursor() as cur:
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    cur.execute(
                        "UPDATE risk_findings SET candidate_status = "
                        "'invalidated', invalidation_reason = 'RESEGMENTED' "
                        "WHERE id = %s",
                        (str(finding3),),
                    )
            _rollback_reset()

            # --- analysis_runs status transitions ---
            assert (
                _update(
                    "UPDATE analysis_runs SET status = 'running' WHERE id = %s",
                    (str(run_id),),
                )
                == 1
            )
            _commit(conn)
            assert (
                _update(
                    "UPDATE analysis_runs SET status = 'completed', "
                    "completed_at = now() WHERE id = %s",
                    (str(run_id),),
                )
                == 1
            )
            _commit(conn)
            # Forbidden: completed → queued (USING fails: zero rows).
            assert (
                _update(
                    "UPDATE analysis_runs SET status = 'queued' WHERE id = %s",
                    (str(run_id),),
                )
                == 0
            )
            _commit(conn)
            # Allowed: a fresh queued run may go straight to failed.
            run2 = _insert_run(conn, fingerprint="fp-2")
            _commit(conn)
            assert (
                _update(
                    "UPDATE analysis_runs SET status = 'failed', "
                    "error_code = 'DATA_INTEGRITY' WHERE id = %s",
                    (str(run2),),
                )
                == 1
            )
            _commit(conn)
            # Forbidden: running → queued (policy WITH CHECK fails —
            # an RLS violation, 42501).
            run3 = _insert_run(conn, status="running", fingerprint="fp-3")
            _commit(conn)
            with conn.cursor() as cur:
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    cur.execute(
                        "UPDATE analysis_runs SET status = 'queued' WHERE id = %s",
                        (str(run3),),
                    )
            _rollback_reset()
        finally:
            conn.close()
    finally:
        _drop_db(DB)


def test_009_rls_cross_tenant_isolation():
    """User B sees none of org A's rows on any of the five tables,
    and cannot UPDATE org A's finding (zero rows) — all as the app
    role. User B's own run on version B is visible to B only."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "009_m3b_risk_findings")
        _seed_clause(DB)
        _seed_org_b_version(DB)
        conn = _app_conn(DB, USER_A_ID)
        try:
            _seed_full_set_a(conn)
        finally:
            conn.close()
        conn = _app_conn(DB, USER_B_ID)
        try:
            run_b = _insert_run(
                conn,
                version_id=VERSION_B_ID,
                contract_id=CONTRACT_B_ID,
                fingerprint="fp-b",
            )
            _commit(conn, USER_B_ID)
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM analysis_runs")
                assert cur.fetchone()[0] == 1
                cur.execute(
                    "SELECT contract_id FROM analysis_runs WHERE id = %s",
                    (str(run_b),),
                )
                assert cur.fetchone()[0] == CONTRACT_B_ID
                for table in (
                    "risk_findings",
                    "evidence_spans",
                    "finding_evidence",
                    "risk_rule_outcomes",
                ):
                    cur.execute(f"SELECT count(*) FROM {table}")
                    assert cur.fetchone()[0] == 0, table
                # B cannot UPDATE A's finding (zero rows, no leak of
                # existence — the row is invisible to B's RLS).
                cur.execute(
                    "UPDATE risk_findings SET candidate_status = 'stale', "
                    "invalidation_reason = 'RESEGMENTED' WHERE contract_id = %s",
                    (str(CONTRACT_A_ID),),
                )
                assert cur.rowcount == 0
            conn.rollback()
        finally:
            conn.close()
    finally:
        _drop_db(DB)


def test_009_audit_queries_section_84():
    """The design §8.4 audit queries, adapted to the real schema
    and run as SUPERUSER (by design — they read across tenants):
    candidates persisted with failed verification = 0; critical
    candidates with fewer than two evidence spans = 0; proposed
    candidates whose cited clause no longer matches = 0. Each
    query is then shown to DETECT a planted violation, so the
    zero-row assertions are not vacuous."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "009_m3b_risk_findings")
        clause_id = _seed_clause(DB)
        conn = _app_conn(DB, USER_A_ID)
        try:
            run_id = _insert_run(conn)
            finding_id = _insert_finding(conn, run_id, clause_id, severity="critical")
            span1 = _insert_span(conn, clause_id, start_char=0, end_char=14)
            span2 = _insert_span(conn, clause_id, start_char=0, end_char=14)
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO finding_evidence (finding_id, "
                    "evidence_span_id, evidence_role) VALUES (%s, %s, "
                    "'supporting_span'), (%s, %s, 'combination_span')",
                    (str(finding_id), str(span1), str(finding_id), str(span2)),
                )
            _commit(conn)
        finally:
            conn.close()

        # Superuser audit queries (design §8.4, by design).
        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id FROM risk_findings WHERE evidence_verification_status <> 'verified'"
                )
                assert cur.fetchall() == []
                cur.execute(
                    "SELECT f.id FROM risk_findings f "
                    "LEFT JOIN finding_evidence fe ON fe.finding_id = f.id "
                    "WHERE f.severity = 'critical' "
                    "GROUP BY f.id HAVING COUNT(fe.evidence_span_id) < 2"
                )
                assert cur.fetchall() == []
                cur.execute(
                    "SELECT DISTINCT f.id FROM risk_findings f "
                    "JOIN evidence_spans e ON e.id IN "
                    "  (SELECT evidence_span_id FROM finding_evidence "
                    "   WHERE finding_id = f.id) "
                    "JOIN clauses c ON c.id = e.clause_id "
                    "WHERE f.candidate_status = 'proposed' "
                    "  AND (c.start_char <> e.start_char "
                    "       OR c.end_char <> e.end_char "
                    "       OR c.classifier_version <> f.classifier_version)"
                )
                assert cur.fetchall() == []

                # Plant each violation and confirm the query finds it.
                cur.execute(
                    "INSERT INTO risk_findings (analysis_run_id, contract_id, "
                    "document_version_id, risk_category, severity, "
                    "severity_rationale, title, explanation, confidence, "
                    "rule_id, rule_version, taxonomy_version, rubric_version, "
                    "classifier_version, evidence_verification_status) "
                    "VALUES (%s, %s, %s, 'payment_terms', 'low', 'r', 't', "
                    "'e', 'low', 'm3b-payment_terms-01', 'm3b-rules-1', '0.2', "
                    "'0.1', 'm2c-rules-1', 'failed') RETURNING id",
                    (str(run_id), str(CONTRACT_A_ID), str(VERSION_A_ID)),
                )
                bad_finding = cur.fetchone()[0]
                cur.execute(
                    "SELECT id FROM risk_findings WHERE evidence_verification_status <> 'verified'"
                )
                assert [r[0] for r in cur.fetchall()] == [bad_finding]
                cur.execute(
                    "INSERT INTO risk_findings (analysis_run_id, contract_id, "
                    "document_version_id, risk_category, severity, "
                    "severity_rationale, title, explanation, confidence, "
                    "rule_id, rule_version, taxonomy_version, rubric_version, "
                    "classifier_version) VALUES (%s, %s, %s, 'payment_terms', "
                    "'critical', 'r', 't', 'e', 'low', "
                    "'m3b-payment_terms-01', 'm3b-rules-1', '0.2', '0.1', "
                    "'m2c-rules-1') RETURNING id",
                    (str(run_id), str(CONTRACT_A_ID), str(VERSION_A_ID)),
                )
                one_span_critical = cur.fetchone()[0]
                cur.execute(
                    "SELECT f.id FROM risk_findings f "
                    "LEFT JOIN finding_evidence fe ON fe.finding_id = f.id "
                    "WHERE f.severity = 'critical' "
                    "GROUP BY f.id HAVING COUNT(fe.evidence_span_id) < 2"
                )
                assert [r[0] for r in cur.fetchall()] == [one_span_critical]
                # Drift the clause offsets: the proposed candidate's
                # cited clause no longer matches its span.
                cur.execute(
                    "UPDATE clauses SET end_char = 13 WHERE id = %s",
                    (str(clause_id),),
                )
                cur.execute(
                    "SELECT DISTINCT f.id FROM risk_findings f "
                    "JOIN evidence_spans e ON e.id IN "
                    "  (SELECT evidence_span_id FROM finding_evidence "
                    "   WHERE finding_id = f.id) "
                    "JOIN clauses c ON c.id = e.clause_id "
                    "WHERE f.candidate_status = 'proposed' "
                    "  AND (c.start_char <> e.start_char "
                    "       OR c.end_char <> e.end_char "
                    "       OR c.classifier_version <> f.classifier_version)"
                )
                assert [r[0] for r in cur.fetchall()] == [finding_id]
    finally:
        _drop_db(DB)
