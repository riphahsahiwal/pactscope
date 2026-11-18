"""Ingestion state-machine tests (M1, doc 01 §6; AC-26).

sync_contract_status derives the contract summary status from the
latest version; reset_stale_processing fails stuck ``processing``
jobs. Both run through the app-role session with tenant context set,
exactly as the API and the startup lifespan do.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.database.session import get_session_factory
from app.database.tenant import set_tenant_context
from app.models.tables import AuditEvent, Contract, DocumentVersion
from app.services.ingestion import reset_stale_processing, sync_contract_status
from tests.conftest import (
    CONTRACT_A_ID,
    CONTRACT_B_ID,
    USER_A_ID,
    VERSION_A_ID,
)


def _app_session():
    db = get_session_factory()()
    set_tenant_context(db, USER_A_ID)
    return db


def _set_version_status(status: str | None) -> None:
    """Superuser-side status change (bypasses RLS, as a fixture would)."""
    from tests.conftest import _super_conn

    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE document_versions SET extraction_status = %s WHERE id = %s",
                (status, str(VERSION_A_ID)),
            )
    finally:
        conn.close()


@pytest.mark.parametrize(
    ("version_status", "expected_contract_status"),
    [
        (None, "draft"),
        ("queued", "uploaded"),
        ("processing", "processing"),
        ("ready", "ready"),
        ("partial", "ready"),
        ("failed", "failed"),
    ],
)
def test_sync_contract_status_map(seeded_db, version_status, expected_contract_status):
    """AC-26 (status side): every version state maps to the right
    contract summary; NULL status means no usable version → draft."""
    _set_version_status(version_status)
    db = _app_session()
    try:
        contract = db.execute(select(Contract).where(Contract.id == CONTRACT_A_ID)).scalars().one()
        sync_contract_status(db, contract)
        db.commit()
        assert contract.status == expected_contract_status
    finally:
        db.close()


def test_sync_contract_status_no_versions_is_draft(seeded_db):
    """Contract A with its only version deleted → draft."""
    from tests.conftest import _super_conn

    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM document_pages WHERE document_version_id = %s", (str(VERSION_A_ID),)
            )
            cur.execute("DELETE FROM document_versions WHERE id = %s", (str(VERSION_A_ID),))
    finally:
        conn.close()
    db = _app_session()
    try:
        contract = db.execute(select(Contract).where(Contract.id == CONTRACT_A_ID)).scalars().one()
        sync_contract_status(db, contract)
        db.commit()
        assert contract.status == "draft"
    finally:
        db.close()


def test_reset_stale_processing_fails_old_jobs_only(seeded_db):
    """AC-26: a processing version older than the threshold is failed
    with STALE_JOB + audit event; a recent one is left alone."""
    from tests.conftest import _super_conn

    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            # Version A: processing, created 1 hour ago → stale.
            cur.execute(
                "UPDATE document_versions SET extraction_status = 'processing', "
                "created_at = %s WHERE id = %s",
                (datetime.now(UTC) - timedelta(hours=1), str(VERSION_A_ID)),
            )
            # A second, recent processing version on contract B.
            cur.execute(
                "INSERT INTO document_versions (id, contract_id, version_number, "
                "storage_bucket, storage_object_key, mime_type, file_size_bytes, "
                "sha256, extraction_status, created_by) VALUES "
                "(gen_random_uuid(), %s, 1, 'pactscope-test', 'synthetic-b/v1.pdf', "
                "'application/pdf', 10, %s, 'processing', %s) RETURNING id",
                (str(CONTRACT_B_ID), "c" * 64, str(USER_A_ID)),
            )
            recent_id = cur.fetchone()[0]
    finally:
        conn.close()

    db = _app_session()
    try:
        reset_count = reset_stale_processing(db, stale_minutes=15)
        assert reset_count == 1
        # reset_stale_processing commits: the transaction-local tenant
        # setting does not survive a commit, so re-set it before the
        # verification queries (same rule as run_extraction).
        set_tenant_context(db, USER_A_ID)
        stale = (
            db.execute(select(DocumentVersion).where(DocumentVersion.id == VERSION_A_ID))
            .scalars()
            .one()
        )
        assert stale.extraction_status == "failed"
        assert stale.extraction_metadata.get("error_code") == "STALE_JOB"
        # The recent version lives on contract B (org B), which user A
        # cannot see through RLS at all — verify it via the superuser
        # connection instead: it must still be `processing`.
        from tests.conftest import _super_conn as _super

        super_conn = _super()
        try:
            with super_conn.cursor() as cur:
                cur.execute(
                    "SELECT extraction_status FROM document_versions WHERE id = %s",
                    (str(recent_id),),
                )
                assert cur.fetchone()[0] == "processing"
        finally:
            super_conn.close()
        events = (
            db.execute(
                select(AuditEvent).where(AuditEvent.event_type == "document.extraction_failed")
            )
            .scalars()
            .all()
        )
        assert len(events) == 1
        assert events[0].metadata_["error_code"] == "STALE_JOB"
    finally:
        db.close()


def test_reset_stale_processing_nothing_stale_returns_zero(seeded_db):
    db = _app_session()
    try:
        assert reset_stale_processing(db, stale_minutes=15) == 0
    finally:
        db.close()
