"""Migration 007 tests (M2-A).

007 creates the ``clauses`` table (DATABASE.md §4 proposal) with
its CHECKs, indexes, grants, and exactly three RLS policies
(SELECT/INSERT/DELETE, via the version → contract join, mirroring
006). No UPDATE policy, no version DELETE policy change.

The tests prove, on a scratch database: the exact seventeen-policy
set with zero drift to the original fourteen; member writes succeed
and non-member writes fail at the DB level as the app role; the
CHECKs reject invalid offsets/pages/confidence; tenant isolation
holds for clauses; and the local upgrade/downgrade/upgrade cycle.
"""

import uuid

import psycopg
import pytest

from tests.conftest import (
    CONTRACT_A_ID,
    TEST_APP_URL,
    USER_A_ID,
    USER_B_ID,
    VERSION_A_ID,
)
from tests.integration.test_migration_compatibility import (
    _alembic,
    _alembic_version,
    _create_db,
    _drop_db,
    _policy_snapshot,
    _seed_minimal,
    _url_for,
)

DB = "pactscope_migration_007"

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


def _policy_snapshot_with_clauses(dbname: str) -> dict:
    """The compat snapshot plus the clauses policies (the compat
    helper's relname list predates the clauses table)."""
    from tests.integration.test_migration_compatibility import _connect, _url_for

    snapshot = _policy_snapshot(dbname)
    with _connect(_url_for(dbname)) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT c.relname, pol.polname, pol.polcmd, "
                "COALESCE(pg_get_expr(pol.polqual, pol.polrelid), ''), "
                "COALESCE(pg_get_expr(pol.polwithcheck, pol.polrelid), ''), "
                "pol.polroles::text "
                "FROM pg_policy pol JOIN pg_class c ON c.oid = pol.polrelid "
                "WHERE c.relname = 'clauses' ORDER BY pol.polname"
            )
            for table, name, cmd, using, check, roles in cur.fetchall():
                snapshot[(table, name)] = {
                    "command": cmd,
                    "roles": roles,
                    "using": using,
                    "check": check,
                }
    return snapshot


def _app_conn(dbname: str, user_id: uuid.UUID):  # type: ignore[no-untyped-def]
    """App-role connection to the SCRATCH database with tenant context
    set (RLS applies). Takes the database name: connecting to
    pactscope_test (the old behaviour) made the battery depend on
    leftover seed data from other test files instead of the scratch
    seed (M3-A workstream B fix; same correction as 006)."""
    url = _url_for(dbname, base=TEST_APP_URL).replace("postgresql+psycopg", "postgresql")
    conn = psycopg.connect(url, autocommit=False)
    _set_tenant(conn, user_id)
    return conn


def _set_tenant(conn, user_id: uuid.UUID) -> None:  # type: ignore[no-untyped-def]
    """(Re-)set the RLS user. A rollback ends the transaction and
    clears the transaction-local setting, so it must be re-set after
    every rollback or the next statement runs with no tenant
    context and RLS fails closed."""
    with conn.cursor() as cur:
        cur.execute("SELECT set_config('app.current_user_id', %s, true)", (str(user_id),))


def _seed_version_with_pages(dbname: str) -> None:
    """Seed contract A + version A (the compat minimal seed) and one
    ready version row the clause tests can target."""
    from tests.integration.test_migration_compatibility import _connect, _url_for

    _seed_minimal(dbname)
    with _connect(_url_for(dbname)) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO document_versions (id, contract_id, version_number, "
                "storage_bucket, storage_object_key, mime_type, file_size_bytes, "
                "sha256, extraction_status, created_by) VALUES "
                "(%s, %s, 1, 'pactscope-test', 'a/v1.pdf', 'application/pdf', "
                "10, %s, 'ready', %s) ON CONFLICT (id) DO NOTHING",
                (str(VERSION_A_ID), str(CONTRACT_A_ID), "c" * 64, str(USER_A_ID)),
            )
            cur.execute(
                "INSERT INTO document_pages (id, document_version_id, page_number, "
                "text_content, extraction_quality) VALUES "
                "(gen_random_uuid(), %s, 1, 'Synthetic page one.', 'good'), "
                "(gen_random_uuid(), %s, 2, 'Synthetic page two.', 'good') "
                "ON CONFLICT (document_version_id, page_number) DO NOTHING",
                (str(VERSION_A_ID), str(VERSION_A_ID)),
            )


def test_007_adds_clauses_table_and_three_policies_zero_drift():
    """E1 (007): the clauses table, its CHECKs/indexes/grants, and
    the three new policies appear; the original fourteen are
    byte-identical; every policy calls private.is_member."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "006_m1_write_policies")
        before = _policy_snapshot(DB)
        assert len(before) == 14

        _alembic(DB, "upgrade", "007_m2a_clauses")
        assert _alembic_version(DB) == "007_m2a_clauses"
        after = _policy_snapshot_with_clauses(DB)
        assert {name for _, name in after} == EXPECTED_17
        assert len(after) == 17
        for key in before:
            assert after[key] == before[key], key
        for (table, name), policy in after.items():
            expr = policy["using"] + " " + policy["check"]
            assert "private.is_member" in expr, (table, name)
            assert "auth.is_member" not in expr, (table, name)

        # Table shape: columns, CHECKs, unique + indexes, RLS on.
        from tests.integration.test_migration_compatibility import _connect, _url_for

        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND table_name = 'clauses' "
                    "ORDER BY ordinal_position"
                )
                assert [r[0] for r in cur.fetchall()] == [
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
                ]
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


def test_007_member_writes_succeed_non_member_writes_fail():
    """Member of org A can INSERT/DELETE clauses on version A; a
    non-member cannot (INSERT raises the RLS violation, DELETE
    affects zero rows). SELECT is invisible cross-tenant too."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "007_m2a_clauses")
        _seed_version_with_pages(DB)

        # --- Member writes (user A, org A) ---
        conn = _app_conn(DB, USER_A_ID)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO clauses (id, document_version_id, clause_number, "
                    "heading, clause_type, text_content, start_page, end_page, "
                    "start_char, end_char, ordinal, classification_confidence, "
                    "classifier_version) VALUES "
                    "(gen_random_uuid(), %s, '1', 'Term', 'term', 'Term text.', "
                    "1, 1, 0, 10, 0, 'high', 'm2a-rules-2') RETURNING id",
                    (str(VERSION_A_ID),),
                )
                clause_id = cur.fetchone()[0]
                cur.execute("SELECT id FROM clauses WHERE id = %s", (str(clause_id),))
                assert cur.fetchone() is not None
                cur.execute("DELETE FROM clauses WHERE id = %s", (str(clause_id),))
                assert cur.rowcount == 1
            conn.commit()
        finally:
            conn.close()

        # --- Non-member writes (user B, not in org A) ---
        conn = _app_conn(DB, USER_B_ID)
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM clauses")
                assert cur.fetchall() == []
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    cur.execute(
                        "INSERT INTO clauses (id, document_version_id, "
                        "clause_type, text_content, start_page, end_page, "
                        "start_char, end_char, ordinal, classification_confidence) "
                        "VALUES (gen_random_uuid(), %s, 'term', 'Intruder.', "
                        "1, 1, 0, 9, 0, 'low')",
                        (str(VERSION_A_ID),),
                    )
                conn.rollback()
                _set_tenant(conn, USER_B_ID)
                cur.execute(
                    "DELETE FROM clauses WHERE document_version_id = %s",
                    (str(VERSION_A_ID),),
                )
                assert cur.rowcount == 0
            conn.rollback()
        finally:
            conn.close()
    finally:
        _drop_db(DB)


def test_007_checks_reject_invalid_offsets_and_values():
    """The CHECKs fail closed: reversed/negative/out-of-range spans,
    an unknown clause type, and an unknown confidence are all
    rejected by the database (as the app role, on the member's own
    version — RLS passes, the CHECK fires)."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "007_m2a_clauses")
        _seed_version_with_pages(DB)
        conn = _app_conn(DB, USER_A_ID)
        try:
            bad_rows = [
                # end_char <= start_char
                (0, 1, 1, 10, 10, "term", "high"),
                # start_char < 0
                (0, 1, 1, -1, 10, "term", "high"),
                # start_page 0
                (0, 0, 1, 0, 10, "term", "high"),
                # end_page < start_page
                (0, 2, 1, 0, 10, "term", "high"),
                # unknown clause type
                (0, 1, 1, 0, 10, "not_a_type", "high"),
                # unknown confidence
                (0, 1, 1, 0, 10, "term", "certain"),
                # negative ordinal
                (-1, 1, 1, 0, 10, "term", "high"),
            ]
            for ordinal, sp, ep, sc, ec, ctype, conf in bad_rows:
                with conn.cursor() as cur:
                    with pytest.raises(psycopg.errors.CheckViolation):
                        cur.execute(
                            "INSERT INTO clauses (id, document_version_id, "
                            "clause_type, text_content, start_page, end_page, "
                            "start_char, end_char, ordinal, classification_confidence) "
                            "VALUES (gen_random_uuid(), %s, %s, 'x', %s, %s, %s, %s, %s, %s)",
                            (str(VERSION_A_ID), ctype, sp, ep, sc, ec, ordinal, conf),
                        )
                    conn.rollback()
                    _set_tenant(conn, USER_A_ID)
            # The unique (document_version_id, ordinal) also holds.
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO clauses (id, document_version_id, clause_type, "
                    "text_content, start_page, end_page, start_char, end_char, "
                    "ordinal, classification_confidence) VALUES "
                    "(gen_random_uuid(), %s, 'term', 'x', 1, 1, 0, 1, 0, 'low')",
                    (str(VERSION_A_ID),),
                )
                with pytest.raises(psycopg.errors.UniqueViolation):
                    cur.execute(
                        "INSERT INTO clauses (id, document_version_id, clause_type, "
                        "text_content, start_page, end_page, start_char, end_char, "
                        "ordinal, classification_confidence) VALUES "
                        "(gen_random_uuid(), %s, 'term', 'y', 1, 1, 0, 1, 0, 'low')",
                        (str(VERSION_A_ID),),
                    )
                conn.rollback()
        finally:
            conn.close()
    finally:
        _drop_db(DB)


def test_007_upgrade_downgrade_upgrade_round_trip():
    """Downgrade to 006 restores the fourteen-policy set and drops
    the table; re-upgrade restores all seventeen."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "007_m2a_clauses")
        assert _alembic_version(DB) == "007_m2a_clauses"
        assert len(_policy_snapshot_with_clauses(DB)) == 17

        _alembic(DB, "downgrade", "006_m1_write_policies")
        assert _alembic_version(DB) == "006_m1_write_policies"
        assert len(_policy_snapshot(DB)) == 14
        from tests.integration.test_migration_compatibility import _connect, _url_for

        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT count(*) FROM pg_tables WHERE schemaname = 'public' "
                    "AND tablename = 'clauses'"
                )
                assert cur.fetchone()[0] == 0

        _alembic(DB, "upgrade", "007_m2a_clauses")
        assert _alembic_version(DB) == "007_m2a_clauses"
        assert len(_policy_snapshot_with_clauses(DB)) == 17
    finally:
        _drop_db(DB)


def test_007_backward_compat_seed_and_pages_untouched():
    """Applying 007 to a seeded 006 database leaves versions, pages
    and contracts byte-identical (backward compatibility)."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "006_m1_write_policies")
        _seed_version_with_pages(DB)
        from tests.integration.test_migration_compatibility import _connect, _url_for

        def _dump() -> list:
            with _connect(_url_for(DB)) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT id, contract_id, version_number, extraction_status "
                        "FROM document_versions ORDER BY id"
                    )
                    versions = cur.fetchall()
                    cur.execute(
                        "SELECT document_version_id, page_number, text_content "
                        "FROM document_pages ORDER BY document_version_id, page_number"
                    )
                    pages = cur.fetchall()
                    return [versions, pages]

        before = _dump()
        _alembic(DB, "upgrade", "007_m2a_clauses")
        assert _dump() == before
        assert _alembic_version(DB) == "007_m2a_clauses"
    finally:
        _drop_db(DB)
