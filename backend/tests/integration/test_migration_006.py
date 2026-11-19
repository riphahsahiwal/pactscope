"""Migration 006 tests (M1; AC-42, AC-20–AC-23 at the DB level).

006 adds the four RLS write policies the M1 upload/extraction
paths need (versions INSERT/UPDATE, pages INSERT/DELETE). Without
them the application role could SELECT but not write: an UPDATE
matched zero rows and SQLAlchemy reported StaleDataError (found by
the M1 state tests, 2026-11-18).

The tests prove, on a scratch database: the exact fourteen-policy
set with zero drift to the original ten; member writes succeed;
non-member writes fail (RLS violation on INSERT, zero rows on
UPDATE/DELETE); and the local upgrade/downgrade/upgrade cycle.
"""

import uuid

import psycopg
import pytest

from tests.conftest import TEST_APP_URL, USER_A_ID, USER_B_ID
from tests.integration.test_migration_compatibility import (
    _alembic,
    _alembic_version,
    _create_db,
    _drop_db,
    _policy_snapshot,
    _seed_minimal,
    _url_for,
)

DB = "pactscope_migration_006"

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


def _app_conn(dbname: str, user_id: uuid.UUID):
    """App-role connection to the SCRATCH database with tenant context
    set (RLS applies). Takes the database name: connecting to
    pactscope_test (the old behaviour) made the battery depend on
    leftover seed data from other test files instead of the scratch
    seed — it failed with a UniqueViolation on a leftover version row
    once 008 landed (M3-A workstream B fix)."""
    url = _url_for(dbname, base=TEST_APP_URL).replace("postgresql+psycopg", "postgresql")
    conn = psycopg.connect(url, autocommit=False)
    with conn.cursor() as cur:
        cur.execute("SELECT set_config('app.current_user_id', %s, true)", (str(user_id),))
    return conn


def test_006_adds_four_write_policies_zero_drift():
    """E1 (006): the four new policies appear, the original ten are
    byte-identical, every policy calls private.is_member."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "005_m1_extraction_metadata")
        before = _policy_snapshot(DB)
        assert len(before) == 10

        _alembic(DB, "upgrade", "006_m1_write_policies")
        assert _alembic_version(DB) == "006_m1_write_policies"
        after = _policy_snapshot(DB)
        assert {name for _, name in after} == EXPECTED_14
        assert len(after) == 14
        for key in before:
            assert after[key] == before[key], key
        for (table, name), policy in after.items():
            expr = policy["using"] + " " + policy["check"]
            assert "private.is_member" in expr, (table, name)
            assert "auth.is_member" not in expr, (table, name)
    finally:
        _drop_db(DB)


def test_006_member_writes_succeed_non_member_writes_fail():
    """AC-20/AC-21 at the DB level: a member of org A can INSERT /
    UPDATE versions and INSERT / DELETE pages on contract A; a
    non-member cannot (INSERT raises the RLS violation, UPDATE and
    DELETE silently affect zero rows)."""
    from tests.conftest import CONTRACT_A_ID, VERSION_A_ID

    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "006_m1_write_policies")
        _seed_minimal(DB)

        # --- Member writes (user A, org A) ---
        conn = _app_conn(DB, USER_A_ID)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO document_versions (id, contract_id, version_number, "
                    "storage_bucket, storage_object_key, mime_type, file_size_bytes, "
                    "sha256, extraction_status, created_by) VALUES "
                    "(gen_random_uuid(), %s, 2, 'pactscope-test', 'a/v2.pdf', "
                    "'application/pdf', 10, %s, 'queued', %s) RETURNING id",
                    (str(CONTRACT_A_ID), "d" * 64, str(USER_A_ID)),
                )
                new_version_id = cur.fetchone()[0]
                cur.execute(
                    "UPDATE document_versions SET extraction_status = 'processing' WHERE id = %s",
                    (str(new_version_id),),
                )
                assert cur.rowcount == 1
                cur.execute(
                    "INSERT INTO document_pages (id, document_version_id, page_number, "
                    "text_content, extraction_quality) VALUES "
                    "(gen_random_uuid(), %s, 1, 'Member page.', 'good') RETURNING id",
                    (str(new_version_id),),
                )
                new_page_id = cur.fetchone()[0]
                cur.execute("DELETE FROM document_pages WHERE id = %s", (str(new_page_id),))
                assert cur.rowcount == 1
            conn.commit()
        finally:
            conn.close()

        # --- Non-member writes (user B, not in org A) ---
        conn = _app_conn(DB, USER_B_ID)
        try:
            with conn.cursor() as cur:
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    cur.execute(
                        "INSERT INTO document_versions (id, contract_id, version_number, "
                        "storage_bucket, storage_object_key, mime_type, file_size_bytes, "
                        "sha256, extraction_status, created_by) VALUES "
                        "(gen_random_uuid(), %s, 3, 'pactscope-test', 'a/v3.pdf', "
                        "'application/pdf', 10, %s, 'queued', %s)",
                        (str(CONTRACT_A_ID), "e" * 64, str(USER_B_ID)),
                    )
                conn.rollback()
                cur.execute(
                    "UPDATE document_versions SET extraction_status = 'processing' WHERE id = %s",
                    (str(VERSION_A_ID),),
                )
                assert cur.rowcount == 0
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    cur.execute(
                        "INSERT INTO document_pages (id, document_version_id, page_number, "
                        "text_content, extraction_quality) VALUES "
                        "(gen_random_uuid(), %s, 1, 'Intruder page.', 'good')",
                        (str(VERSION_A_ID),),
                    )
                conn.rollback()
                cur.execute(
                    "DELETE FROM document_pages WHERE document_version_id = %s",
                    (str(VERSION_A_ID),),
                )
                assert cur.rowcount == 0
            conn.rollback()
        finally:
            conn.close()
    finally:
        _drop_db(DB)


def test_006_upgrade_downgrade_upgrade_round_trip():
    """E3/AC-42: downgrade to 005 restores the ten-policy set;
    re-upgrade restores all fourteen."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "006_m1_write_policies")
        assert len(_policy_snapshot(DB)) == 14

        _alembic(DB, "downgrade", "005_m1_extraction_metadata")
        assert _alembic_version(DB) == "005_m1_extraction_metadata"
        assert len(_policy_snapshot(DB)) == 10

        _alembic(DB, "upgrade", "006_m1_write_policies")
        assert _alembic_version(DB) == "006_m1_write_policies"
        assert len(_policy_snapshot(DB)) == 14
    finally:
        _drop_db(DB)
