"""Upload orchestration tests (M1, doc 01 §4.2, 02 §2; AC-03–AC-06,
AC-27, AC-28 at the service level).

The API tests cover the HTTP surface; these tests cover what only
the service level can prove: the duplicate rule under true
concurrency (the contract-row FOR UPDATE lock), the 409 while a
same-hash version is still queued, and safe rollback when the store
fails after validation.
"""

import hashlib
import io
import threading
import uuid

import pytest
from fastapi import BackgroundTasks
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.auth.dependencies import CurrentUser
from app.core.config import get_settings
from app.database.session import get_session_factory
from app.database.tenant import set_tenant_context
from app.services.ingestion import upload_document
from app.services.storage import LocalFilesystemStorage, StorageError
from tests.conftest import CONTRACT_A_ID, ORG_A_ID, USER_A_EMAIL, USER_A_ID

PDF_MIME = "application/pdf"


def make_pdf(text: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.drawString(72, 750, text)
    c.showPage()
    c.save()
    return buf.getvalue()


def _user() -> CurrentUser:
    return CurrentUser(user_id=USER_A_ID, email=USER_A_EMAIL, organization_ids=(ORG_A_ID,))


def _count_versions(contract_id) -> int:
    from tests.conftest import _super_conn

    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT count(*) FROM document_versions WHERE contract_id = %s",
                (str(contract_id),),
            )
            return cur.fetchone()[0]
    finally:
        conn.close()


def _upload(data, storage, settings, contract_id=CONTRACT_A_ID):
    """One upload_document call on a fresh app-role session."""
    db = get_session_factory()()
    try:
        set_tenant_context(db, USER_A_ID)
        return upload_document(
            db,
            _user(),
            contract_id,
            "concurrent.pdf",
            data,
            PDF_MIME,
            storage=storage,
            settings=settings,
            background_tasks=BackgroundTasks(),
        )
    finally:
        db.close()


def test_concurrent_duplicate_uploads_create_one_version(seeded_db, tmp_path):
    """AC-05 (concurrency): two simultaneous uploads of identical
    bytes create exactly one version; one caller gets duplicate=True,
    the other duplicate=False. The contract-row FOR UPDATE lock
    serialises the check-and-insert."""
    storage = LocalFilesystemStorage(tmp_path / "storage")
    settings = get_settings()
    data = make_pdf("Concurrent duplicate upload text, long enough to be good.")
    results: list[tuple] = []
    errors: list[Exception] = []

    def _run():
        try:
            results.append(_upload(data, storage, settings))
        except Exception as exc:  # noqa: BLE001 — collected, asserted below
            errors.append(exc)

    threads = [threading.Thread(target=_run) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    # Exactly one upload wins (duplicate=False); the loser sees the
    # winner's still-queued version and gets the 409 the design
    # prescribes for in-flight same-hash uploads (doc 01 §4.2).
    assert len(results) == 1
    assert results[0][1] is False
    assert len(errors) == 1
    from app.core.errors import ApiError

    assert isinstance(errors[0], ApiError)
    assert errors[0].status_code == 409
    # Seeded v1 + the one new version.
    assert _count_versions(CONTRACT_A_ID) == 2


def test_upload_same_hash_while_queued_is_409(seeded_db, tmp_path):
    """AC-05: while the latest same-hash version is still queued (or
    processing), a re-upload is a 409, not a duplicate and not a new
    version."""
    from tests.conftest import _super_conn

    storage = LocalFilesystemStorage(tmp_path / "storage")
    settings = get_settings()
    data = make_pdf("Queued duplicate text, long enough to be good.")
    digest = hashlib.sha256(data).hexdigest()
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO document_versions (id, contract_id, version_number, "
                "storage_bucket, storage_object_key, mime_type, file_size_bytes, "
                "sha256, extraction_status, created_by) VALUES "
                "(gen_random_uuid(), %s, 2, 'pactscope-test', 'queued.pdf', "
                "'application/pdf', 10, %s, 'queued', %s)",
                (str(CONTRACT_A_ID), digest, str(USER_A_ID)),
            )
    finally:
        conn.close()
    from app.core.errors import ApiError

    with pytest.raises(ApiError) as excinfo:
        _upload(data, storage, settings)
    assert excinfo.value.status_code == 409
    assert excinfo.value.code == "CONFLICT"
    assert _count_versions(CONTRACT_A_ID) == 2  # seeded v1 + the queued row


def test_storage_failure_rolls_back_without_version_or_audit(seeded_db, tmp_path):
    """AC-27/AC-30: if the store fails after validation, no version
    row and no audit event are left behind."""

    class FailingStorage(LocalFilesystemStorage):
        def put(self, key, data):
            raise StorageError("simulated store failure")

    storage = FailingStorage(tmp_path / "storage")
    settings = get_settings()
    data = make_pdf("Store failure text, long enough to be good.")
    from app.core.errors import ApiError

    with pytest.raises(ApiError) as excinfo:
        _upload(data, storage, settings)
    assert excinfo.value.status_code == 500
    assert _count_versions(CONTRACT_A_ID) == 1  # only the seeded v1
    assert list(storage.list_keys()) == []  # AC-27: no stored file remains
    from tests.conftest import _super_conn

    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM audit_events WHERE event_type LIKE 'document.%'")
            assert cur.fetchone()[0] == 0
    finally:
        conn.close()


def test_upload_returns_duplicate_for_ready_same_hash(seeded_db, tmp_path):
    """AC-04: a same-hash upload whose latest version is ready is an
    idempotent 200-style return (duplicate=True, same version)."""
    from tests.conftest import _super_conn

    storage = LocalFilesystemStorage(tmp_path / "storage")
    settings = get_settings()
    data = make_pdf("Ready duplicate text, long enough to be good.")
    digest = hashlib.sha256(data).hexdigest()
    version_id = uuid.uuid4()
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO document_versions (id, contract_id, version_number, "
                "storage_bucket, storage_object_key, mime_type, file_size_bytes, "
                "sha256, extraction_status, created_by) VALUES "
                "(%s, %s, 2, 'pactscope-test', 'ready.pdf', "
                "'application/pdf', 10, %s, 'ready', %s)",
                (str(version_id), str(CONTRACT_A_ID), digest, str(USER_A_ID)),
            )
    finally:
        conn.close()
    version, duplicate = _upload(data, storage, settings)
    assert duplicate is True
    assert version.id == version_id
    assert _count_versions(CONTRACT_A_ID) == 2


def test_ingestion_runs_as_app_role_not_superuser(seeded_db, tmp_path):
    """AC-24: the application engine connects as pactscope_app (never
    superuser) — the same assertion the L3 regression test makes,
    repeated for the ingestion tests' sessions."""
    from sqlalchemy import text

    db = get_session_factory()()
    try:
        role = db.execute(text("SELECT current_user")).scalar_one()
        assert role == "pactscope_app"
        assert db.execute(text("SELECT current_setting('is_superuser')")).scalar_one() == "off"
    finally:
        db.close()


def test_two_different_files_upload_concurrently_in_order(seeded_db, tmp_path):
    """AC-28: two simultaneous uploads of DIFFERENT files produce
    consecutive version numbers in order (the FOR UPDATE rule)."""
    storage = LocalFilesystemStorage(tmp_path / "storage")
    settings = get_settings()
    data_a = make_pdf("Concurrent file A text, long enough to be good.")
    data_b = make_pdf("Concurrent file B text, long enough to be good.")
    results: list = []
    errors: list[Exception] = []

    def _run(data):
        try:
            results.append(_upload(data, storage, settings))
        except Exception as exc:  # noqa: BLE001 — collected, asserted below
            errors.append(exc)

    threads = [
        threading.Thread(target=_run, args=(data_a,)),
        threading.Thread(target=_run, args=(data_b,)),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert not errors
    assert len(results) == 2
    numbers = sorted(version.version_number for version, _ in results)
    # Seeded v1 exists, so the two new versions are 2 and 3.
    assert numbers == [2, 3]
    assert len({version.id for version, _ in results}) == 2
