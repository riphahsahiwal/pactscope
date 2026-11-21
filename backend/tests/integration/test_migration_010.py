"""Migration 010 tests (M3-C-R1 workstream D).

010 adds ONE nullable column to ``clauses`` — ``secondary_candidate``
(X-03 Option A, docs/m3/31 + docs/m3/34) — with a CHECK over the
provisional taxonomy label set (mirroring ``ck_clauses_clause_type``).
No backfill: pre-R1 rows keep NULL. No policy added, removed, or
changed: the column rides the existing ``clauses_select`` /
``clauses_insert`` / ``clauses_delete`` policies.

The tests prove, on a scratch database: the column + CHECK land
with zero drift on the thirty-four-policy set; the CHECK rejects
rival labels outside the taxonomy (and accepts every taxonomy
label and NULL); the upgrade/downgrade/upgrade round-trip restores
009 exactly and re-applies 010; seeded 009 data is byte-identical
after the upgrade with all rivals NULL; member/non-member and
cross-tenant behaviour for the new column holds as the app role;
and the migration refuses to run fail-closed when the pre-upgrade
policy set is wrong or the column already exists.

All database checks run as ``pactscope_app`` unless a test says
otherwise (scratch-DB setup runs as superuser, labelled as such).
"""

import uuid

import psycopg
import pytest

from tests.conftest import (
    USER_A_ID,
    USER_B_ID,
    VERSION_A_ID,
)
from tests.integration.test_migration_007 import (
    _app_conn,
    _seed_version_with_pages,
    _set_tenant,
)
from tests.integration.test_migration_009 import (
    _commit,
    _policy_snapshot_with_risk,
    _seed_clause,
)
from tests.integration.test_migration_009_rls import _seed_org_b_version
from tests.integration.test_migration_compatibility import (
    _alembic,
    _alembic_version,
    _connect,
    _create_db,
    _drop_db,
    _url_for,
)

DB = "pactscope_migration_010"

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

# The provisional taxonomy (segmentation.CLAUSE_TYPES, docs/m1/06
# §2.2) — the exact list ck_clauses_clause_type enforces.
CLAUSE_TYPES = (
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

VERSION_B_ID = uuid.UUID("d0c00000-0000-4000-8000-0000000000b9")


def _insert_clause(
    conn,
    ordinal,
    clause_type="confidentiality",
    rival=None,
    classifier_version="m2c-rules-3",
    version_id=VERSION_A_ID,
):
    """Insert one clause row as the connected (app) role; return its id."""
    clause_id = uuid.uuid4()
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO clauses (id, document_version_id, clause_number, "
            "heading, clause_type, text_content, start_page, end_page, "
            "start_char, end_char, ordinal, classification_confidence, "
            "classifier_version, secondary_candidate) VALUES "
            "(%s, %s, %s, 'Synthetic', %s, 'Synthetic clause.', "
            "1, 1, 0, 17, %s, 'medium', %s, %s) RETURNING id",
            (
                str(clause_id),
                str(version_id),
                str(ordinal + 1),
                clause_type,
                ordinal,
                classifier_version,
                rival,
            ),
        )
        return cur.fetchone()[0]


def test_010_adds_secondary_candidate_zero_policy_drift():
    """E1 (010): the nullable ``secondary_candidate`` column and its
    taxonomy CHECK appear on ``clauses``; the thirty-four-policy set
    is byte-identical; every policy still calls private.is_member
    and none calls auth.uid() directly; the clause grants are
    unchanged (SELECT/INSERT/DELETE, no UPDATE)."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "009_m3b_risk_findings")
        before = _policy_snapshot_with_risk(DB)
        assert len(before) == 34

        _alembic(DB, "upgrade", "010_m3c_r1_x03_persistence")
        assert _alembic_version(DB) == "010_m3c_r1_x03_persistence"
        after = _policy_snapshot_with_risk(DB)
        assert {name for _, name in after} == EXPECTED_34
        assert len(after) == 34
        for key in before:
            assert after[key] == before[key], key
        for (table, name), policy in after.items():
            expr = policy["using"] + " " + policy["check"]
            assert "private.is_member" in expr, (table, name)
            assert "auth.uid()" not in expr, (table, name)

        # Table shape: the new column lands last (ALTER TABLE ADD
        # COLUMN appends), NULLABLE TEXT, with the taxonomy CHECK
        # listing every label.
        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT column_name, data_type, is_nullable "
                    "FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND table_name = 'clauses' "
                    "ORDER BY ordinal_position"
                )
                columns = cur.fetchall()
                assert [c[0] for c in columns] == [
                    "id",
                    "document_version_id",
                    "parent_clause_id",
                    "clause_number",
                    "heading",
                    "clause_type",
                    "text_content",
                    "start_page",
                    "end_page",
                    "start_char",
                    "end_char",
                    "ordinal",
                    "classification_confidence",
                    "classifier_version",
                    "created_at",
                    "secondary_candidate",
                ]
                name, data_type, nullable = columns[-1]
                assert name == "secondary_candidate"
                assert data_type == "text"
                assert nullable == "YES"
                cur.execute(
                    "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                    "WHERE conname = 'ck_clauses_secondary_candidate' "
                    "AND conrelid = 'clauses'::regclass"
                )
                definition = cur.fetchone()
                assert definition is not None
                for label in CLAUSE_TYPES:
                    assert f"'{label}'" in definition[0], label
                cur.execute("SELECT relrowsecurity FROM pg_class WHERE relname = 'clauses'")
                assert cur.fetchone()[0] is True
                cur.execute(
                    "SELECT has_table_privilege('pactscope_app', 'clauses', "
                    "'SELECT, INSERT, DELETE')"
                )
                assert cur.fetchone()[0] is True
                cur.execute("SELECT has_table_privilege('pactscope_app', 'clauses', 'UPDATE')")
                assert cur.fetchone()[0] is False
    finally:
        _drop_db(DB)


def test_010_checks_reject_invalid_rival():
    """The CHECK fails closed: a rival outside the taxonomy is
    rejected as the app role on the member's own version (RLS
    passes, the CHECK fires); every taxonomy label and NULL insert
    fine — including a rival equal to the primary label, which the
    taxonomy does not forbid (the classifier never produces one,
    and the database does not invent that semantics)."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "010_m3c_r1_x03_persistence")
        _seed_version_with_pages(DB)
        conn = _app_conn(DB, USER_A_ID)
        try:
            # Every taxonomy label is a legal rival.
            for ordinal, label in enumerate(CLAUSE_TYPES):
                _insert_clause(conn, ordinal, rival=label)
            # NULL rival and rival == primary label are legal too.
            _insert_clause(conn, 100, rival=None)
            _insert_clause(conn, 101, clause_type="indemnity", rival="indemnity")
            _commit(conn)

            def _expect_check_violation(rival):
                with conn.cursor() as cur:
                    with pytest.raises(psycopg.errors.CheckViolation):
                        cur.execute(
                            "INSERT INTO clauses (id, document_version_id, "
                            "clause_number, heading, clause_type, text_content, "
                            "start_page, end_page, start_char, end_char, ordinal, "
                            "classification_confidence, classifier_version, "
                            "secondary_candidate) VALUES (gen_random_uuid(), %s, "
                            "'9', 'Synthetic', 'confidentiality', 'Synthetic.', "
                            "1, 1, 0, 10, 999, 'medium', 'm2c-rules-3', %s)",
                            (str(VERSION_A_ID), rival),
                        )
                conn.rollback()
                _set_tenant(conn, USER_A_ID)

            for bad in ("not_a_type", "Indemnity", "", "CONFIDENTIALITY", "indemnity "):
                _expect_check_violation(bad)

            with conn.cursor() as cur:
                cur.execute(
                    "SELECT count(*) FROM clauses WHERE document_version_id = %s",
                    (str(VERSION_A_ID),),
                )
                assert cur.fetchone()[0] == len(CLAUSE_TYPES) + 2
                cur.execute(
                    "SELECT secondary_candidate FROM clauses "
                    "WHERE document_version_id = %s AND ordinal = 100",
                    (str(VERSION_A_ID),),
                )
                assert cur.fetchone()[0] is None
        finally:
            conn.close()
    finally:
        _drop_db(DB)


def test_010_upgrade_downgrade_upgrade_round_trip():
    """Downgrade to 009 drops the column and its CHECK and restores
    the thirty-four-policy set; re-upgrade restores the column and
    the CHECK. Rival data is deliberately NOT preserved across the
    downgrade (LOCAL-ONLY, the L1 rule)."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "010_m3c_r1_x03_persistence")
        assert _alembic_version(DB) == "010_m3c_r1_x03_persistence"
        assert len(_policy_snapshot_with_risk(DB)) == 34
        _seed_version_with_pages(DB)
        conn = _app_conn(DB, USER_A_ID)
        try:
            rival_id = _insert_clause(conn, 0, rival="indemnity")
            _commit(conn)
        finally:
            conn.close()

        _alembic(DB, "downgrade", "009_m3b_risk_findings")
        assert _alembic_version(DB) == "009_m3b_risk_findings"
        assert len(_policy_snapshot_with_risk(DB)) == 34
        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT count(*) FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND table_name = 'clauses' "
                    "AND column_name = 'secondary_candidate'"
                )
                assert cur.fetchone()[0] == 0
                cur.execute(
                    "SELECT count(*) FROM pg_constraint "
                    "WHERE conname = 'ck_clauses_secondary_candidate'"
                )
                assert cur.fetchone()[0] == 0
                # The clause row itself survives the downgrade (only
                # the rival value is gone with the column).
                cur.execute("SELECT count(*) FROM clauses WHERE id = %s", (str(rival_id),))
                assert cur.fetchone()[0] == 1

        _alembic(DB, "upgrade", "010_m3c_r1_x03_persistence")
        assert _alembic_version(DB) == "010_m3c_r1_x03_persistence"
        assert len(_policy_snapshot_with_risk(DB)) == 34
        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT secondary_candidate FROM clauses WHERE id = %s",
                    (str(rival_id),),
                )
                assert cur.fetchone()[0] is None
    finally:
        _drop_db(DB)


def test_010_backward_compat_seed_untouched():
    """Applying 010 to a seeded 009 database leaves versions, pages,
    clauses, and contracts byte-identical, and every pre-existing
    clause reads back with a NULL rival (no backfill, no NOT NULL
    violation on upgrade)."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "009_m3b_risk_findings")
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
        _alembic(DB, "upgrade", "010_m3c_r1_x03_persistence")
        assert _dump() == before
        assert _alembic_version(DB) == "010_m3c_r1_x03_persistence"
        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT secondary_candidate FROM clauses")
                assert [r[0] for r in cur.fetchall()] == [None]
    finally:
        _drop_db(DB)


def test_010_rls_member_non_member_clauses_with_rival():
    """The new column rides the existing clause policies: a member
    INSERTs a rivalled clause and reads it back; a non-member's
    INSERT with a rival raises the RLS violation, a non-member
    SELECT returns zero rows, a non-member DELETE affects zero
    rows, and cross-tenant isolation holds (B sees only B's
    rivalled clause) — all as the app role."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "010_m3c_r1_x03_persistence")
        _seed_version_with_pages(DB)
        _seed_org_b_version(DB)

        # Member A writes a rivalled clause on version A.
        conn = _app_conn(DB, USER_A_ID)
        try:
            clause_a = _insert_clause(conn, 0, rival="indemnity")
            _commit(conn)
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT clause_type, secondary_candidate, classifier_version "
                    "FROM clauses WHERE id = %s",
                    (str(clause_a),),
                )
                assert cur.fetchone() == ("confidentiality", "indemnity", "m2c-rules-3")
        finally:
            conn.close()

        # Non-member B: INSERT with a rival refused, SELECT empty,
        # DELETE affects zero rows — no leak of A's rivalled clause.
        conn = _app_conn(DB, USER_B_ID)
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM clauses")
                assert cur.fetchone()[0] == 0
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    cur.execute(
                        "INSERT INTO clauses (id, document_version_id, "
                        "clause_number, heading, clause_type, text_content, "
                        "start_page, end_page, start_char, end_char, ordinal, "
                        "classification_confidence, classifier_version, "
                        "secondary_candidate) VALUES (gen_random_uuid(), %s, "
                        "'1', 'Synthetic', 'confidentiality', 'Synthetic.', "
                        "1, 1, 0, 10, 0, 'medium', 'm2c-rules-3', 'indemnity')",
                        (str(VERSION_A_ID),),
                    )
                conn.rollback()
                _set_tenant(conn, USER_B_ID)
                cur.execute("DELETE FROM clauses")
                assert cur.rowcount == 0
            conn.rollback()
        finally:
            conn.close()

        # B's own rivalled clause on version B is visible to B only.
        conn = _app_conn(DB, USER_B_ID)
        try:
            clause_b = _insert_clause(conn, 0, rival="payment", version_id=VERSION_B_ID)
            _commit(conn, USER_B_ID)
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM clauses")
                assert cur.fetchone()[0] == 1
                cur.execute(
                    "SELECT secondary_candidate FROM clauses WHERE id = %s",
                    (str(clause_b),),
                )
                assert cur.fetchone()[0] == "payment"
        finally:
            conn.close()
        conn = _app_conn(DB, USER_A_ID)
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM clauses")
                assert cur.fetchone()[0] == 1
                cur.execute(
                    "SELECT secondary_candidate FROM clauses WHERE id = %s",
                    (str(clause_a),),
                )
                assert cur.fetchone()[0] == "indemnity"
        finally:
            conn.close()
    finally:
        _drop_db(DB)


def test_010_upgrade_refuses_unexpected_policy_set():
    """Fail-closed guard: with one policy dropped from the 009 set,
    the upgrade raises, stays at 009, and stores no rival column."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "009_m3b_risk_findings")
        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                cur.execute("DROP POLICY audit_events_select ON audit_events;")
        with pytest.raises(RuntimeError, match="010 verification failed"):
            _alembic(DB, "upgrade", "010_m3c_r1_x03_persistence")
        assert _alembic_version(DB) == "009_m3b_risk_findings"
        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT count(*) FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND table_name = 'clauses' "
                    "AND column_name = 'secondary_candidate'"
                )
                assert cur.fetchone()[0] == 0
    finally:
        _drop_db(DB)


def test_010_upgrade_refuses_existing_column():
    """Fail-closed guard: if ``secondary_candidate`` already exists
    (a partial earlier application), the upgrade raises instead of
    re-applying, stays at 009, and leaves the existing rows alone."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "009_m3b_risk_findings")
        _seed_clause(DB)
        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                cur.execute("ALTER TABLE clauses ADD COLUMN secondary_candidate TEXT;")
        with pytest.raises(RuntimeError, match="already exists"):
            _alembic(DB, "upgrade", "010_m3c_r1_x03_persistence")
        assert _alembic_version(DB) == "009_m3b_risk_findings"
        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM clauses")
                assert cur.fetchone()[0] == 1
    finally:
        _drop_db(DB)
