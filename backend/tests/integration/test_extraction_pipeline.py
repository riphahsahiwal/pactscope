"""Extraction pipeline tests (M1, doc 01 §5; AC-18, AC-19, AC-25,
AC-30, AC-32, AC-39, AC-40, AC-44, AC-45).

run_extraction is exercised directly (the API tests already cover
upload → background-task wiring). The worker is the real subprocess;
timeout and crash are forced through the settings the design
provides (a near-zero timeout; a 1 MiB RLIMIT_AS), never by
monkeypatching the worker.
"""

import io
import threading
import time
import uuid

from docx import Document as DocxDocument
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.core.config import get_settings
from app.services.ingestion import (
    _extraction_semaphore,
    run_extraction,
)
from app.services.storage import LocalFilesystemStorage
from tests.conftest import CONTRACT_A_ID, USER_A_ID

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def make_pdf(pages: list[str]) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for text in pages:
        c.drawString(72, 750, text)
        c.showPage()
    c.save()
    return buf.getvalue()


def _insert_queued_version(storage_key: str, mime: str) -> uuid.UUID:
    """A queued version row (superuser insert, as the seed does)."""
    from tests.conftest import _super_conn

    version_id = uuid.uuid4()
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            # The next free version number (the seeded DB already holds
            # version 1 for this contract).
            cur.execute(
                "INSERT INTO document_versions (id, contract_id, version_number, "
                "original_filename, storage_bucket, storage_object_key, mime_type, "
                "file_size_bytes, sha256, extraction_status, created_by) VALUES "
                "(%s, %s, COALESCE((SELECT MAX(version_number) FROM "
                "document_versions WHERE contract_id = %s), 0) + 1, "
                "'pipeline.pdf', 'pactscope-test', %s, %s, 10, %s, "
                "'queued', %s)",
                (
                    str(version_id),
                    str(CONTRACT_A_ID),
                    str(CONTRACT_A_ID),
                    storage_key,
                    mime,
                    "a" * 64,
                    str(USER_A_ID),
                ),
            )
    finally:
        conn.close()
    return version_id


def _version_row(version_id: uuid.UUID) -> dict:
    from tests.conftest import _super_conn

    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT extraction_status, page_count, extraction_metadata "
                "FROM document_versions WHERE id = %s",
                (str(version_id),),
            )
            row = cur.fetchone()
            return {"status": row[0], "page_count": row[1], "metadata": row[2] or {}}
    finally:
        conn.close()


def _page_texts(version_id: uuid.UUID) -> list[tuple[int, str, str]]:
    from tests.conftest import _super_conn

    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT page_number, text_content, extraction_quality "
                "FROM document_pages WHERE document_version_id = %s ORDER BY page_number",
                (str(version_id),),
            )
            return [(r[0], r[1], r[2]) for r in cur.fetchall()]
    finally:
        conn.close()


def _audit_event_types(version_id: uuid.UUID) -> list[str]:
    from tests.conftest import _super_conn

    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT event_type FROM audit_events WHERE resource_id = %s ORDER BY created_at",
                (str(version_id),),
            )
            return [r[0] for r in cur.fetchall()]
    finally:
        conn.close()


def _no_worker_processes() -> bool:
    """True when no `python -m app.workers.extract` process survives."""
    import subprocess

    out = subprocess.run(
        ["pgrep", "-f", "app.workers.extract"], capture_output=True, text=True
    ).stdout.strip()
    return out == ""


def _tmp_extract_dirs(storage: LocalFilesystemStorage) -> list[str]:
    tmp = storage.tmp_dir()
    return [p.name for p in tmp.iterdir() if p.name.startswith("extract-")]


# ---------------------------------------------------------------------------
# Happy path (AC-18, AC-19, AC-25, AC-30, AC-32)
# ---------------------------------------------------------------------------


def test_extraction_pdf_happy_path(seeded_db, tmp_path):
    """AC-18/19/25: a queued PDF becomes ready, pages persist with
    real numbering, metadata records the pipeline, the contract
    status syncs, and an audit event is written."""
    storage = LocalFilesystemStorage(tmp_path / "storage")
    data = make_pdf(["Pipeline PDF page one, long enough to be good.", "Page two text here."])
    key = "happy.pdf"
    storage.put(key, data)
    version_id = _insert_queued_version(key, PDF_MIME)

    run_extraction(version_id, USER_A_ID, storage=storage, settings=get_settings())

    row = _version_row(version_id)
    assert row["status"] == "ready"
    assert row["page_count"] == 2
    assert row["metadata"]["pipeline_version"] == "m3c-extraction-1"
    assert row["metadata"]["parser"]["name"] == "pypdf"
    assert row["metadata"]["duration_ms"] >= 0
    pages = _page_texts(version_id)
    assert [p[0] for p in pages] == [1, 2]
    assert "Pipeline PDF page one" in pages[0][1]
    assert all(p[2] == "good" for p in pages)
    assert "document.extraction_completed" in _audit_event_types(version_id)
    assert _tmp_extract_dirs(storage) == []

    from tests.conftest import _super_conn

    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT status FROM contracts WHERE id = %s", (str(CONTRACT_A_ID),))
            assert cur.fetchone()[0] == "ready"
    finally:
        conn.close()


def test_extraction_docx_single_flowing_page(seeded_db, tmp_path):
    """AC-08/AC-19: a DOCX becomes one flowing-text page."""
    storage = LocalFilesystemStorage(tmp_path / "storage")
    doc = DocxDocument()
    doc.add_paragraph("DOCX pipeline paragraph one.")
    doc.add_paragraph("Paragraph two.")
    buf = io.BytesIO()
    doc.save(buf)
    key = "doc.docx"
    storage.put(key, buf.getvalue())
    version_id = _insert_queued_version(key, DOCX_MIME)

    run_extraction(version_id, USER_A_ID, storage=storage, settings=get_settings())

    row = _version_row(version_id)
    assert row["status"] == "ready"
    pages = _page_texts(version_id)
    assert len(pages) == 1
    assert pages[0][0] == 1
    assert "DOCX pipeline paragraph one." in pages[0][1]
    assert "Paragraph two." in pages[0][1]


def test_extraction_is_idempotent_for_non_queued(seeded_db, tmp_path):
    """A second run_extraction on a ready version is a no-op (AC-30)."""
    storage = LocalFilesystemStorage(tmp_path / "storage")
    data = make_pdf(["Idempotent extraction text, long enough to be good."])
    key = "idem.pdf"
    storage.put(key, data)
    version_id = _insert_queued_version(key, PDF_MIME)
    settings = get_settings()
    run_extraction(version_id, USER_A_ID, storage=storage, settings=settings)
    first = _version_row(version_id)
    assert first["status"] == "ready"
    run_extraction(version_id, USER_A_ID, storage=storage, settings=settings)
    second = _version_row(version_id)
    assert second == first
    assert len(_page_texts(version_id)) == 1


# ---------------------------------------------------------------------------
# Timeout, crash, cleanup (AC-39, AC-44, AC-45)
# ---------------------------------------------------------------------------


def test_extraction_timeout_kills_worker_and_fails_cleanly(seeded_db, tmp_path):
    """AC-39/AC-45: a near-zero timeout SIGTERMs the worker group,
    the version fails with EXTRACTION_TIMEOUT, no pages persist, no
    temp dir and no worker process are left behind."""
    storage = LocalFilesystemStorage(tmp_path / "storage")
    data = make_pdf(["Timeout test text, long enough to be good."])
    key = "timeout.pdf"
    storage.put(key, data)
    version_id = _insert_queued_version(key, PDF_MIME)
    # model_copy: get_settings() is a cached singleton — never mutate it.
    settings = get_settings().model_copy(
        update={"extraction_timeout_seconds": 0, "extraction_worker_kill_grace_seconds": 5}
    )  # the worker cannot finish in 0s

    run_extraction(version_id, USER_A_ID, storage=storage, settings=settings)

    row = _version_row(version_id)
    assert row["status"] == "failed"
    assert row["metadata"]["error_code"] == "EXTRACTION_TIMEOUT"
    assert _page_texts(version_id) == []
    assert _tmp_extract_dirs(storage) == []
    assert _audit_event_types(version_id) == ["document.extraction_failed"]
    assert _no_worker_processes()  # AC-45: no orphan worker process


def test_extraction_worker_crash_fails_cleanly(seeded_db, tmp_path):
    """AC-44: a worker that dies (here: a 1 MiB RLIMIT_AS the
    interpreter cannot even start under) fails the version with
    WORKER_CRASHED, persists no partial pages, and leaves no temp
    dir behind."""
    storage = LocalFilesystemStorage(tmp_path / "storage")
    data = make_pdf(["Crash test text, long enough to be good."])
    key = "crash.pdf"
    storage.put(key, data)
    version_id = _insert_queued_version(key, PDF_MIME)
    # model_copy: get_settings() is a cached singleton — never mutate it.
    settings = get_settings().model_copy(update={"extraction_worker_max_rss_mb": 1})

    run_extraction(version_id, USER_A_ID, storage=storage, settings=settings)

    row = _version_row(version_id)
    assert row["status"] == "failed"
    assert row["metadata"]["error_code"] == "WORKER_CRASHED"
    assert _page_texts(version_id) == []
    assert _tmp_extract_dirs(storage) == []
    assert _no_worker_processes()  # AC-45: no orphan worker process


def test_extraction_missing_stored_bytes_fails_cleanly(seeded_db, tmp_path):
    """A version whose stored bytes are gone fails with
    STORAGE_READ_FAILED instead of hanging in `processing`."""
    storage = LocalFilesystemStorage(tmp_path / "storage")
    version_id = _insert_queued_version("gone.pdf", PDF_MIME)

    run_extraction(version_id, USER_A_ID, storage=storage, settings=get_settings())

    row = _version_row(version_id)
    assert row["status"] == "failed"
    assert row["metadata"]["error_code"] == "STORAGE_READ_FAILED"
    assert _page_texts(version_id) == []


# ---------------------------------------------------------------------------
# Concurrency bound (AC-40)
# ---------------------------------------------------------------------------


def test_extraction_semaphore_bounds_concurrency():
    """AC-40: at most `limit` workers run at once; the same limit
    returns the same semaphore (one bound per process)."""
    sem = _extraction_semaphore(2)
    assert _extraction_semaphore(2) is sem
    assert sem.acquire(blocking=False)
    assert sem.acquire(blocking=False)
    assert not sem.acquire(blocking=False)
    sem.release()
    assert sem.acquire(blocking=False)
    sem.release()
    sem.release()


def test_three_concurrent_extractions_all_complete(seeded_db, tmp_path):
    """Three extractions at once do not deadlock: the semaphore
    serialises the third, every job reaches a terminal state, and
    no temp dirs remain."""
    storage = LocalFilesystemStorage(tmp_path / "storage")
    settings = get_settings()
    version_ids = []
    for i in range(3):
        data = make_pdf([f"Concurrent extraction number {i}, long enough text."])
        key = f"concurrent-{i}.pdf"
        storage.put(key, data)
        version_ids.append(_insert_queued_version(key, PDF_MIME))

    errors: list[Exception] = []

    def _run(vid):
        try:
            run_extraction(vid, USER_A_ID, storage=storage, settings=settings)
        except Exception as exc:  # noqa: BLE001 — collected, asserted below
            errors.append(exc)

    threads = [threading.Thread(target=_run, args=(vid,)) for vid in version_ids]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert not errors
    for vid in version_ids:
        assert _version_row(vid)["status"] == "ready"
    assert _tmp_extract_dirs(storage) == []
    assert _page_texts(version_ids[0])[0][1].startswith("Concurrent extraction number 0")


def test_extraction_reproducible_across_versions(seeded_db, tmp_path):
    """AC-09: the same bytes extracted twice produce byte-identical
    page rows (text, quality, metadata except timestamps)."""
    storage = LocalFilesystemStorage(tmp_path / "storage")
    data = make_pdf(["Reproducible extraction text, long enough to be good.", "Second page."])
    # Two stored objects with identical bytes (as two uploads would
    # create): storage keys are unique per version.
    storage.put("repro-1.pdf", data)
    storage.put("repro-2.pdf", data)
    settings = get_settings()
    v1 = _insert_queued_version("repro-1.pdf", PDF_MIME)
    v2 = _insert_queued_version("repro-2.pdf", PDF_MIME)
    run_extraction(v1, USER_A_ID, storage=storage, settings=settings)
    run_extraction(v2, USER_A_ID, storage=storage, settings=settings)
    pages1 = _page_texts(v1)
    pages2 = _page_texts(v2)
    assert pages1 == pages2
    assert len(pages1) == 2


def test_extraction_empty_pdf_marks_failed(seeded_db, tmp_path):
    """AC-18: a valid file with no text and no images is failed with
    EMPTY_EXTRACTION, never ready."""
    from pathlib import Path

    storage = LocalFilesystemStorage(tmp_path / "storage")
    fixture = Path(__file__).resolve().parents[1] / "fixtures" / "m1" / "empty.pdf"
    storage.put("empty.pdf", fixture.read_bytes())
    version_id = _insert_queued_version("empty.pdf", PDF_MIME)
    run_extraction(version_id, USER_A_ID, storage=storage, settings=get_settings())
    row = _version_row(version_id)
    assert row["status"] == "failed"
    assert row["metadata"]["error_code"] == "EMPTY_EXTRACTION"
    assert _page_texts(version_id) == []


def test_extraction_semaphore_caps_concurrent_workers(seeded_db, tmp_path):
    """AC-40: with slow workers, at most 2 run at once — the third
    waits in queued and still completes. The worker is wrapped with
    a counting slow stand-in (the semaphore discipline under test is
    the real one; the parse itself is stubbed only for timing)."""
    import app.services.ingestion as ingestion_module

    storage = LocalFilesystemStorage(tmp_path / "storage")
    settings = get_settings()
    version_ids = []
    for i in range(3):
        data = make_pdf([f"Semaphore test number {i}, long enough text."])
        key = f"sem-{i}.pdf"
        storage.put(key, data)
        version_ids.append(_insert_queued_version(key, PDF_MIME))

    real_run_worker = ingestion_module._run_worker
    in_flight = {"current": 0, "max": 0}
    lock = threading.Lock()

    def _slow_worker(*args, **kwargs):
        with lock:
            in_flight["current"] += 1
            in_flight["max"] = max(in_flight["max"], in_flight["current"])
        try:
            time.sleep(0.5)
            return real_run_worker(*args, **kwargs)
        finally:
            with lock:
                in_flight["current"] -= 1

    ingestion_module._run_worker = _slow_worker
    try:
        errors: list[Exception] = []

        def _run(vid):
            try:
                run_extraction(vid, USER_A_ID, storage=storage, settings=settings)
            except Exception as exc:  # noqa: BLE001 — collected, asserted below
                errors.append(exc)

        threads = [threading.Thread(target=_run, args=(vid,)) for vid in version_ids]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        assert not errors
        assert in_flight["max"] == 2, in_flight
        for vid in version_ids:
            assert _version_row(vid)["status"] == "ready"
    finally:
        ingestion_module._run_worker = real_run_worker
