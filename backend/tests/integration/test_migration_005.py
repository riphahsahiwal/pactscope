"""Migration 005 tests (M1, docs/m1/04 §2; checklist E1–E3).

Proves 005 against a SEEDED scratch database (not an empty one):
the pre-M1 seed labels (``complete``/``pending``) are remapped,
NULL page qualities are filled, the CHECK constraints pin the new
value sets, and the ten RLS policies show zero drift. Also proves
the local upgrade/downgrade/upgrade cycle (AC-42).
"""

import uuid

import psycopg
import pytest

from tests.integration.test_migration_compatibility import (
    _alembic,
    _alembic_version,
    _connect,
    _create_db,
    _drop_db,
    _policy_snapshot,
    _url_for,
)

DB = "pactscope_migration_005"


def _seed_old_labels(dbname: str) -> tuple[uuid.UUID, uuid.UUID]:
    """Seed rows carrying the PRE-005 labels, as the dev DB did."""
    org_id, user_id = uuid.uuid4(), uuid.uuid4()
    contract_id = uuid.uuid4()
    v_ready, v_queued = uuid.uuid4(), uuid.uuid4()
    with _connect(_url_for(dbname)) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO auth.users (id, email) VALUES (%s, 'old-labels@example.invalid')",
                (str(user_id),),
            )
            cur.execute(
                "INSERT INTO organizations (id, name, slug) VALUES (%s, 'Old Labels Org', %s)",
                (str(org_id), f"old-labels-{org_id}"),
            )
            cur.execute(
                "INSERT INTO organization_members (organization_id, user_id, role) "
                "VALUES (%s, %s, 'owner')",
                (str(org_id), str(user_id)),
            )
            cur.execute(
                "INSERT INTO contracts (id, organization_id, title, status, created_by) "
                "VALUES (%s, %s, 'Old Labels Contract', 'ready', %s)",
                (str(contract_id), str(org_id), str(user_id)),
            )
            for version_id, status, number in (
                (v_ready, "complete", 1),
                (v_queued, "pending", 2),
            ):
                cur.execute(
                    "INSERT INTO document_versions (id, contract_id, version_number, "
                    "original_filename, storage_bucket, storage_object_key, mime_type, "
                    "file_size_bytes, sha256, page_count, extraction_status, created_by) "
                    "VALUES (%s, %s, %s, 'old.pdf', 'pactscope-documents', %s, "
                    "'application/pdf', 10, %s, 1, %s, %s)",
                    (
                        str(version_id),
                        str(contract_id),
                        number,
                        f"old/{version_id}.pdf",
                        "b" * 64,
                        status,
                        str(user_id),
                    ),
                )
            # One page with text but NULL quality, one empty page NULL.
            cur.execute(
                "INSERT INTO document_pages (id, document_version_id, page_number, "
                "text_content, extraction_quality) VALUES (%s, %s, 1, 'Some text.', NULL)",
                (str(uuid.uuid4()), str(v_ready)),
            )
            cur.execute(
                "INSERT INTO document_pages (id, document_version_id, page_number, "
                "text_content, extraction_quality) VALUES (%s, %s, 1, '', NULL)",
                (str(uuid.uuid4()), str(v_queued)),
            )
    return v_ready, v_queued


def _statuses(dbname: str) -> dict[str, str]:
    with _connect(_url_for(dbname)) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, extraction_status FROM document_versions")
            return {str(row[0]): row[1] for row in cur.fetchall()}


def _qualities(dbname: str) -> list[str | None]:
    with _connect(_url_for(dbname)) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT extraction_quality FROM document_pages ORDER BY page_number")
            return [row[0] for row in cur.fetchall()]


def test_005_remaps_seed_labels_and_pins_value_sets():
    """E1: 005 on a seeded scratch DB remaps complete→ready and
    pending→queued, fills NULL qualities, and pins the CHECKs."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "004_move_is_member_to_private")
        v_ready, v_queued = _seed_old_labels(DB)
        before = _policy_snapshot(DB)
        assert len(before) == 10

        _alembic(DB, "upgrade", "005_m1_extraction_metadata")  # pin the 005 step; head is 006 now
        assert _alembic_version(DB) == "005_m1_extraction_metadata"

        statuses = _statuses(DB)
        assert statuses[str(v_ready)] == "ready"
        assert statuses[str(v_queued)] == "queued"
        assert sorted(_qualities(DB)) == ["empty", "good"]

        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'document_versions' "
                    "AND column_name = 'extraction_metadata'"
                )
                assert cur.fetchone() is not None
                cur.execute("SELECT conname FROM pg_constraint WHERE conname LIKE 'ck_document_%'")
                assert {row[0] for row in cur.fetchall()} == {
                    "ck_document_versions_extraction_status",
                    "ck_document_pages_extraction_quality",
                }
                # The old labels are now rejected by the CHECK.
                with pytest.raises(psycopg.errors.CheckViolation):
                    cur.execute(
                        "UPDATE document_versions SET extraction_status = 'complete' WHERE id = %s",
                        (str(v_ready),),
                    )

        # Zero drift: the ten RLS policies are exactly as 004 left them.
        after = _policy_snapshot(DB)
        assert after == before
        assert len(after) == 10
    finally:
        _drop_db(DB)


def test_005_upgrade_downgrade_upgrade_round_trip():
    """E3/AC-42: the local upgrade/downgrade/upgrade cycle on a
    seeded scratch DB. The remap is one-way by design (the downgrade
    drops the constraints and the column but does not restore the old
    labels — M1 versions legitimately carry ready/queued)."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "004_move_is_member_to_private")
        v_ready, _ = _seed_old_labels(DB)
        _alembic(DB, "upgrade", "005_m1_extraction_metadata")  # pin the 005 step; head is 006 now
        assert _statuses(DB)[str(v_ready)] == "ready"

        _alembic(DB, "downgrade", "004_move_is_member_to_private")
        assert _alembic_version(DB) == "004_move_is_member_to_private"
        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT count(*) FROM information_schema.columns "
                    "WHERE table_name = 'document_versions' "
                    "AND column_name = 'extraction_metadata'"
                )
                assert cur.fetchone()[0] == 0

        _alembic(DB, "upgrade", "005_m1_extraction_metadata")  # pin the 005 step; head is 006 now
        assert _alembic_version(DB) == "005_m1_extraction_metadata"
        # Labels stay remapped after the round-trip (one-way remap).
        assert _statuses(DB)[str(v_ready)] == "ready"
    finally:
        _drop_db(DB)
