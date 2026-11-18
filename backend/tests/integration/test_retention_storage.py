"""Retention + storage tests (M1, doc 04 §5; checklist B1).

When retention deletes an old temporary document version, its stored
object goes with it. A dry run reports the objects and deletes
nothing; an applied run deletes the objects after the database
transaction commits.
"""

import uuid

from app.seed.retention import cleanup_old_temp_records
from app.services.storage import LocalFilesystemStorage
from tests.integration.test_retention import OLD, _insert_temp_contract, _temp_conn


def _insert_temp_version(conn, contract_id, version_id, key, created_at) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO document_versions "
            "(id, contract_id, version_number, original_filename, "
            " storage_bucket, storage_object_key, mime_type, "
            " file_size_bytes, sha256, extraction_status, created_at) "
            "VALUES (%s, %s, 1, 'test.pdf', 'pactscope-documents', %s, "
            " 'application/pdf', 4, %s, 'ready', %s)",
            (
                str(version_id),
                str(contract_id),
                key,
                "a" * 64,
                created_at,
            ),
        )


def test_retention_dry_run_reports_stored_objects(seeded_db, tmp_path):
    contract_id = uuid.uuid4()
    version_id = uuid.uuid4()
    key = f"{version_id}.pdf"
    storage = LocalFilesystemStorage(tmp_path / "storage")
    storage.put(key, b"fake-pdf-bytes")
    conn = _temp_conn()
    try:
        _insert_temp_contract(conn, contract_id, OLD)
        _insert_temp_version(conn, contract_id, version_id, key, OLD)
        conn.commit()
        report = cleanup_old_temp_records(conn, dry_run=True, storage=storage)
        assert report["stored_objects_to_delete"] == [key]
        assert report["deleted"]["document_versions"] == 1
        # Dry run deletes nothing — row and file both survive.
        assert storage.exists(key) is True
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM document_versions WHERE id = %s", (str(version_id),))
            assert cur.fetchone()[0] == 1
        conn.rollback()
    finally:
        conn.close()


def test_retention_apply_deletes_stored_objects(seeded_db, tmp_path):
    contract_id = uuid.uuid4()
    version_id = uuid.uuid4()
    key = f"{version_id}.pdf"
    storage = LocalFilesystemStorage(tmp_path / "storage")
    storage.put(key, b"fake-pdf-bytes")
    conn = _temp_conn()
    try:
        _insert_temp_contract(conn, contract_id, OLD)
        _insert_temp_version(conn, contract_id, version_id, key, OLD)
        conn.commit()
        report = cleanup_old_temp_records(conn, dry_run=False, storage=storage)
        assert report["stored_objects_to_delete"] == [key]
        assert report["deleted"]["document_versions"] == 1
        assert storage.exists(key) is False
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM document_versions WHERE id = %s", (str(version_id),))
            assert cur.fetchone()[0] == 0
    finally:
        conn.close()
