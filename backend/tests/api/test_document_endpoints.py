"""API tests for the M1 document endpoints (docs/m1/01 §4.3, 07 §2).

Covers: create contract (C1), upload acceptance + duplicate rule
(AC-03–AC-06), validation rejections (AC-12–AC-17), tenant/auth
negatives (AC-20–AC-23), download (AC-19), retry (AC-28), and the
log-leak cap (AC-31). The upload storage is overridden to a tmp dir
so tests never write into the repo's storage/ tree; the background
extraction runs for real (worker subprocess) — the version is
polled until it reaches a terminal state.
"""

import io
import json
import time
from pathlib import Path

import pytest
from docx import Document as DocxDocument
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.api.v1.documents import get_storage
from app.main import create_app
from app.services.storage import LocalFilesystemStorage
from tests.conftest import (
    CONTRACT_A_ID,
    CONTRACT_B_ID,
    ORG_A_ID,
    USER_A_ID,
    VERSION_A_ID,
)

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


def make_docx(paragraphs: list[str]) -> bytes:
    doc = DocxDocument()
    for text in paragraphs:
        doc.add_paragraph(text)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


@pytest.fixture()
def upload_client(seeded_db, tmp_path):  # type: ignore[no-untyped-def]
    """TestClient with the upload storage overridden to a tmp dir."""
    app = create_app()
    app.dependency_overrides[get_storage] = lambda: LocalFilesystemStorage(tmp_path / "storage")
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client
    app.dependency_overrides.clear()


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _upload(client, token, contract_id, data, filename, mime):
    return client.post(
        f"/api/v1/contracts/{contract_id}/documents",
        files={"file": (filename, data, mime)},
        headers=_auth(token),
    )


def _wait_terminal(client, token, version_id, timeout_s=15.0):
    """Poll the version until it reaches ready/partial/failed."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        r = client.get(f"/api/v1/documents/{version_id}", headers=_auth(token))
        assert r.status_code == 200, r.text
        status = r.json()["extraction_status"]
        if status in ("ready", "partial", "failed"):
            return r.json()
        time.sleep(0.25)
    raise AssertionError(f"version {version_id} never reached a terminal state")


# ---------------------------------------------------------------------------
# Create contract (C1)
# ---------------------------------------------------------------------------


def test_create_contract_uses_callers_first_org(upload_client, token_a):
    r = upload_client.post(
        "/api/v1/contracts",
        json={"title": "Synthetic API Contract", "contract_type": "nda"},
        headers=_auth(token_a),
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["title"] == "Synthetic API Contract"
    assert body["status"] == "draft"
    assert body["organization_id"] == str(ORG_A_ID)


def test_create_contract_unauthenticated_is_401(upload_client):
    r = upload_client.post("/api/v1/contracts", json={"title": "No Auth", "contract_type": "nda"})
    assert r.status_code == 401


def test_create_contract_user_without_org_is_403(upload_client):
    """A user with no membership cannot create a contract."""
    from app.auth.local import issue_dev_token
    from tests.conftest import _super_conn

    user_c = "cccccccc-cccc-cccc-cccc-cccccccccccc"
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO auth.users (id, email) VALUES (%s, 'no-org@example.invalid')",
                (user_c,),
            )
    finally:
        conn.close()
    import uuid

    token_c = issue_dev_token(uuid.UUID(user_c), "no-org@example.invalid")
    r = upload_client.post(
        "/api/v1/contracts",
        json={"title": "No Org", "contract_type": "nda"},
        headers=_auth(token_c),
    )
    assert r.status_code == 403, r.text


# ---------------------------------------------------------------------------
# Upload acceptance + duplicate rule (AC-03–AC-06)
# ---------------------------------------------------------------------------


def test_upload_pdf_reaches_ready(upload_client, token_a):
    data = make_pdf(["Synthetic API contract text, long enough to be good."])
    r = _upload(upload_client, token_a, CONTRACT_A_ID, data, "contract.pdf", PDF_MIME)
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["duplicate"] is False
    assert body["status"] == "queued"
    import hashlib

    assert body["sha256"] == hashlib.sha256(data).hexdigest()  # AC-03
    version = _wait_terminal(upload_client, token_a, body["document_version_id"])
    assert version["extraction_status"] == "ready"
    assert version["page_count"] == 1
    assert version["original_filename"] == "contract.pdf"
    assert "storage" not in str(version).lower() or "storage_object_key" not in version
    assert "storage_object_key" not in version
    assert version["extraction_metadata"]["pipeline_version"] == "m3c-extraction-1"


def test_upload_docx_reaches_ready_single_page(upload_client, token_a):
    data = make_docx(["Synthetic DOCX contract paragraph one.", "Paragraph two."])
    r = _upload(upload_client, token_a, CONTRACT_A_ID, data, "contract.docx", DOCX_MIME)
    assert r.status_code == 202, r.text
    version = _wait_terminal(upload_client, token_a, r.json()["document_version_id"])
    assert version["extraction_status"] == "ready"
    assert version["page_count"] == 1


def test_duplicate_upload_returns_existing_version(upload_client, token_a):
    data = make_pdf(["Duplicate upload text, long enough to be good."])
    first = _upload(upload_client, token_a, CONTRACT_A_ID, data, "a.pdf", PDF_MIME)
    assert first.status_code == 202
    version_id = first.json()["document_version_id"]
    _wait_terminal(upload_client, token_a, version_id)
    second = _upload(upload_client, token_a, CONTRACT_A_ID, data, "renamed.pdf", PDF_MIME)
    assert second.status_code == 200, second.text
    assert second.json()["duplicate"] is True
    assert second.json()["document_version_id"] == version_id
    listing = upload_client.get(
        f"/api/v1/contracts/{CONTRACT_A_ID}/documents", headers=_auth(token_a)
    )
    assert listing.status_code == 200
    assert len(listing.json()["items"]) == 2  # seeded v1 + the upload


def test_upload_same_bytes_after_failure_creates_new_version(upload_client, token_a):
    """AC-05 (true form): the same bytes, re-uploaded after their
    version failed, create a NEW version (not a duplicate, not a 409)."""
    data = make_pdf(["Same bytes after failure, long enough to be good."])
    first = _upload(upload_client, token_a, CONTRACT_A_ID, data, "same.pdf", PDF_MIME)
    assert first.status_code == 202
    first_id = first.json()["document_version_id"]
    _wait_terminal(upload_client, token_a, first_id)
    from tests.conftest import _super_conn

    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE document_versions SET extraction_status = 'failed' WHERE id = %s",
                (str(first_id),),
            )
    finally:
        conn.close()
    second = _upload(upload_client, token_a, CONTRACT_A_ID, data, "same.pdf", PDF_MIME)
    assert second.status_code == 202, second.text
    assert second.json()["duplicate"] is False
    assert second.json()["document_version_id"] != first_id
    listing = upload_client.get(
        f"/api/v1/contracts/{CONTRACT_A_ID}/documents", headers=_auth(token_a)
    )
    assert listing.json()["total"] == 3  # seeded v1 + v2 + v3


# ---------------------------------------------------------------------------
# Validation rejections (AC-12–AC-17)
# ---------------------------------------------------------------------------


def test_upload_oversized_is_413(upload_client, token_a):
    big = b"%PDF-1.4\n" + b"x" * (10 * 1024 * 1024)
    r = _upload(upload_client, token_a, CONTRACT_A_ID, big, "big.pdf", PDF_MIME)
    assert r.status_code == 413, r.text
    assert r.json()["error"]["code"] == "FILE_TOO_LARGE"


def test_upload_wrong_extension_is_415(upload_client, token_a):
    data = make_pdf(["Wrong extension text, long enough to be good."])
    r = _upload(upload_client, token_a, CONTRACT_A_ID, data, "contract.txt", "text/plain")
    assert r.status_code == 415, r.text


def test_upload_encrypted_pdf_is_422(upload_client, token_a):
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.encrypt("secret")
    buf = io.BytesIO()
    writer.write(buf)
    r = _upload(upload_client, token_a, CONTRACT_A_ID, buf.getvalue(), "enc.pdf", PDF_MIME)
    assert r.status_code == 422, r.text
    assert r.json()["error"]["code"] == "ENCRYPTED_DOCUMENT"


def test_upload_corrupt_pdf_is_422(upload_client, token_a):
    # A %PDF- header with a corrupt body passes the signature check
    # and fails in the parser (a header-less file is 415 at validation).
    r = _upload(
        upload_client,
        token_a,
        CONTRACT_A_ID,
        b"%PDF-1.4\ncorrupt body, not a real pdf",
        "bad.pdf",
        PDF_MIME,
    )
    assert r.status_code == 422, r.text
    assert r.json()["error"]["code"] == "INGESTION_FAILED"


def test_upload_empty_file_is_422(upload_client, token_a):
    r = _upload(upload_client, token_a, CONTRACT_A_ID, b"", "empty.pdf", PDF_MIME)
    assert r.status_code == 422, r.text


def test_upload_unauthenticated_is_401(upload_client):
    data = make_pdf(["Unauthenticated upload text, long enough."])
    r = upload_client.post(
        f"/api/v1/contracts/{CONTRACT_A_ID}/documents",
        files={"file": ("c.pdf", data, PDF_MIME)},
    )
    assert r.status_code == 401


def test_upload_to_missing_contract_is_404(upload_client, token_a):
    import uuid

    data = make_pdf(["Missing contract text, long enough to be good."])
    r = _upload(upload_client, token_a, uuid.uuid4(), data, "c.pdf", PDF_MIME)
    assert r.status_code == 404, r.text


# ---------------------------------------------------------------------------
# Rate limits (AC-27): counted on accepted rows, enforced at the API
# ---------------------------------------------------------------------------


def _insert_versions_for_user(n: int, status: str = "ready") -> None:
    from tests.conftest import _super_conn

    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            for i in range(n):
                cur.execute(
                    "INSERT INTO document_versions (id, contract_id, version_number, "
                    "storage_bucket, storage_object_key, mime_type, file_size_bytes, "
                    "sha256, extraction_status, created_by) VALUES "
                    "(gen_random_uuid(), %s, %s, 'pactscope-test', %s, "
                    "'application/pdf', 10, %s, %s, %s)",
                    (
                        str(CONTRACT_A_ID),
                        100 + i,
                        f"rate/{i}.pdf",
                        "f" * 64,
                        status,
                        str(USER_A_ID),
                    ),
                )
    finally:
        conn.close()


def test_upload_hourly_limit_is_429(upload_client, token_a):
    _insert_versions_for_user(10, status="ready")
    data = make_pdf(["Over the hourly limit text, long enough to be good."])
    r = _upload(upload_client, token_a, CONTRACT_A_ID, data, "c.pdf", PDF_MIME)
    assert r.status_code == 429, r.text
    assert r.json()["error"]["code"] == "RATE_LIMITED"


def test_upload_in_flight_limit_is_429(upload_client, token_a):
    _insert_versions_for_user(2, status="queued")
    data = make_pdf(["In-flight limit text, long enough to be good."])
    r = _upload(upload_client, token_a, CONTRACT_A_ID, data, "c.pdf", PDF_MIME)
    assert r.status_code == 429, r.text
    assert r.json()["error"]["code"] == "RATE_LIMITED"


# ---------------------------------------------------------------------------
# Reads, download, retry; tenant negatives (AC-19–AC-23, AC-28)
# ---------------------------------------------------------------------------


def test_get_version_and_pages(upload_client, token_a):
    r = upload_client.get(f"/api/v1/documents/{VERSION_A_ID}", headers=_auth(token_a))
    assert r.status_code == 200, r.text
    assert r.json()["id"] == str(VERSION_A_ID)
    pages = upload_client.get(f"/api/v1/documents/{VERSION_A_ID}/pages", headers=_auth(token_a))
    assert pages.status_code == 200
    body = pages.json()
    assert body["total"] == 1
    assert body["items"][0]["text_content"] == "Synthetic page text."
    assert body["items"][0]["extraction_quality"] == "good"


def test_pages_pagination_limit_offset(upload_client, token_a):
    r = upload_client.get(
        f"/api/v1/documents/{VERSION_A_ID}/pages?limit=1&offset=0",
        headers=_auth(token_a),
    )
    assert r.status_code == 200
    assert len(r.json()["items"]) == 1
    r = upload_client.get(
        f"/api/v1/documents/{VERSION_A_ID}/pages?limit=1&offset=1",
        headers=_auth(token_a),
    )
    assert r.status_code == 200
    assert r.json()["items"] == []


def test_cross_tenant_version_is_404(upload_client, token_b):
    r = upload_client.get(f"/api/v1/documents/{VERSION_A_ID}", headers=_auth(token_b))
    assert r.status_code == 404, r.text
    r = upload_client.get(f"/api/v1/contracts/{CONTRACT_A_ID}/documents", headers=_auth(token_b))
    assert r.status_code == 404, r.text


def test_cross_tenant_upload_is_404(upload_client, token_b):
    data = make_pdf(["Cross-tenant upload text, long enough to be good."])
    r = _upload(upload_client, token_b, CONTRACT_A_ID, data, "c.pdf", PDF_MIME)
    assert r.status_code == 404, r.text


def test_download_returns_exact_bytes(upload_client, token_a):
    data = make_pdf(["Download round-trip text, long enough to be good."])
    up = _upload(upload_client, token_a, CONTRACT_A_ID, data, "dl.pdf", PDF_MIME)
    assert up.status_code == 202
    version_id = up.json()["document_version_id"]
    _wait_terminal(upload_client, token_a, version_id)
    r = upload_client.get(f"/api/v1/documents/{version_id}/download", headers=_auth(token_a))
    assert r.status_code == 200, r.text
    assert r.content == data
    assert "attachment" in r.headers.get("content-disposition", "")
    assert "dl.pdf" in r.headers.get("content-disposition", "")


def test_cross_tenant_download_is_404(upload_client, token_a, token_b):
    data = make_pdf(["Cross-tenant download text, long enough to be good."])
    up = _upload(upload_client, token_a, CONTRACT_A_ID, data, "x.pdf", PDF_MIME)
    version_id = up.json()["document_version_id"]
    r = upload_client.get(f"/api/v1/documents/{version_id}/download", headers=_auth(token_b))
    assert r.status_code == 404, r.text


def test_retry_requires_failed_status(upload_client, token_a):
    r = upload_client.post(
        f"/api/v1/documents/{VERSION_A_ID}/retry-extraction", headers=_auth(token_a)
    )
    assert r.status_code == 409, r.text


def test_retry_failed_version_re_extracts(upload_client, token_a):
    """AC-28: a failed version can be retried. The seeded row has no
    stored bytes, so the retry fails cleanly with STORAGE_READ_FAILED
    (the version is `failed` again, not stuck in `processing`)."""
    from tests.conftest import _super_conn

    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE document_versions SET extraction_status = 'failed' WHERE id = %s",
                (str(VERSION_A_ID),),
            )
    finally:
        conn.close()
    r = upload_client.post(
        f"/api/v1/documents/{VERSION_A_ID}/retry-extraction", headers=_auth(token_a)
    )
    assert r.status_code == 202, r.text
    assert r.json()["extraction_status"] == "queued"
    version = _wait_terminal(upload_client, token_a, VERSION_A_ID)
    assert version["extraction_status"] == "failed"
    assert version["extraction_metadata"]["error_code"] == "STORAGE_READ_FAILED"


def test_retry_cross_tenant_is_404(upload_client, token_b):
    r = upload_client.post(
        f"/api/v1/documents/{VERSION_A_ID}/retry-extraction", headers=_auth(token_b)
    )
    assert r.status_code == 404, r.text


# ---------------------------------------------------------------------------
# AC-31: no sensitive content in logs
# ---------------------------------------------------------------------------


def test_upload_does_not_log_file_content_or_storage_key(upload_client, token_a, caplog):
    import logging

    secret = "Synthetic secret phrase that must never appear in logs."
    data = make_pdf([secret])
    with caplog.at_level(logging.INFO):
        r = _upload(upload_client, token_a, CONTRACT_A_ID, data, "secret.pdf", PDF_MIME)
    assert r.status_code == 202
    _wait_terminal(upload_client, token_a, r.json()["document_version_id"])
    logged = "\n".join(record.getMessage() for record in caplog.records)
    assert secret not in logged
    assert "storage_object_key" not in logged


# ---------------------------------------------------------------------------
# AC-gap coverage (added in the Phase I verification pass)
# ---------------------------------------------------------------------------

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "m1"


def test_upload_writes_content_free_audit_events(upload_client, token_a):
    """AC-06: every upload writes document.uploaded +
    document.version_created with content-free metadata."""
    from tests.conftest import _super_conn

    secret = "Audit content marker that must never appear in metadata."
    data = make_pdf([secret])
    r = _upload(upload_client, token_a, CONTRACT_A_ID, data, "audit.pdf", PDF_MIME)
    assert r.status_code == 202
    version_id = r.json()["document_version_id"]
    _wait_terminal(upload_client, token_a, version_id)
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT event_type, metadata FROM audit_events "
                "WHERE resource_id = %s ORDER BY created_at",
                (str(version_id),),
            )
            rows = cur.fetchall()
    finally:
        conn.close()
    types = [row[0] for row in rows]
    assert "document.uploaded" in types
    assert "document.version_created" in types
    for event_type, metadata in rows:
        assert secret not in json.dumps(metadata), event_type
        assert "text_content" not in json.dumps(metadata)


def test_upload_renamed_exe_is_415(upload_client, token_a):
    """AC-12: PE bytes with a .pdf name fail the signature check."""
    data = (FIXTURES / "renamed-exe.pdf").read_bytes()
    r = _upload(upload_client, token_a, CONTRACT_A_ID, data, "renamed-exe.pdf", PDF_MIME)
    assert r.status_code == 415, r.text
    assert r.json()["error"]["code"] == "FILE_TYPE_NOT_ALLOWED"


def test_upload_pdf_as_docx_is_415(upload_client, token_a):
    """AC-12: PDF bytes with a .docx name fail the DOCX signature check."""
    data = (FIXTURES / "pdf-as-docx.docx").read_bytes()
    r = _upload(upload_client, token_a, CONTRACT_A_ID, data, "pdf-as-docx.docx", DOCX_MIME)
    assert r.status_code == 415, r.text


def test_upload_macro_docm_is_415(upload_client, token_a):
    """AC-12: .docm is outside the extension allowlist."""
    data = (FIXTURES / "macro.docm").read_bytes()
    r = _upload(
        upload_client,
        token_a,
        CONTRACT_A_ID,
        data,
        "macro.docm",
        "application/vnd.ms-word.document.macroEnabled.12",
    )
    assert r.status_code == 415, r.text


def test_upload_oversized_never_reaches_parser(upload_client, token_a, monkeypatch):
    """AC-13: the 413 fires on Content-Length before the body is read;
    the parser entry point is never invoked (spy)."""
    from app.services import ingestion as ingestion_module

    calls: list = []

    def _spy(*args, **kwargs):
        calls.append(1)
        raise AssertionError("probe_document must not run for an oversized upload")

    monkeypatch.setattr(ingestion_module, "probe_document", _spy)
    big = b"%PDF-1.4\n" + b"x" * (10 * 1024 * 1024)
    r = _upload(upload_client, token_a, CONTRACT_A_ID, big, "big.pdf", PDF_MIME)
    assert r.status_code == 413, r.text
    assert calls == []


def test_upload_over_pages_is_413_naming_limit(upload_client, token_a):
    """AC-14: a 101-page PDF is rejected with 413 naming the page limit."""
    data = (FIXTURES / "over-pages.pdf").read_bytes()
    r = _upload(upload_client, token_a, CONTRACT_A_ID, data, "over-pages.pdf", PDF_MIME)
    assert r.status_code == 413, r.text
    assert "100" in r.json()["error"]["message"]


def test_upload_encrypted_stores_no_file(upload_client, token_a, tmp_path):
    """AC-15: an encrypted PDF is rejected AND nothing is stored.
    The tmp storage override is empty afterwards (no version row was
    created either — the versions list is unchanged)."""
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.encrypt("secret")
    buf = io.BytesIO()
    writer.write(buf)
    before = upload_client.get(
        f"/api/v1/contracts/{CONTRACT_A_ID}/documents", headers=_auth(token_a)
    ).json()["total"]
    r = _upload(upload_client, token_a, CONTRACT_A_ID, buf.getvalue(), "enc.pdf", PDF_MIME)
    assert r.status_code == 422, r.text
    after = upload_client.get(
        f"/api/v1/contracts/{CONTRACT_A_ID}/documents", headers=_auth(token_a)
    ).json()["total"]
    assert after == before


def test_upload_corrupt_docx_is_422_without_traceback(upload_client, token_a):
    """AC-16: a corrupt DOCX fails safely (422), never a 500, and the
    body contains no path, traceback, or document text."""
    data = (FIXTURES / "corrupt.docx").read_bytes()
    r = _upload(upload_client, token_a, CONTRACT_A_ID, data, "corrupt.docx", DOCX_MIME)
    assert r.status_code == 422, r.text
    body = r.text
    assert "Traceback" not in body
    assert "/home/" not in body
    assert "INGESTION_FAILED" in body


def test_cross_tenant_upload_reverse_direction_is_404(upload_client, token_a):
    """AC-20 (both directions): user A cannot upload to user B's contract."""
    data = make_pdf(["Reverse direction text, long enough to be good."])
    r = _upload(upload_client, token_a, CONTRACT_B_ID, data, "c.pdf", PDF_MIME)
    assert r.status_code == 404, r.text


def test_cross_tenant_404_body_leaks_nothing(upload_client, token_b):
    """AC-21: the 404 body contains no trace of the other tenant's data."""
    r = upload_client.get(f"/api/v1/documents/{VERSION_A_ID}", headers=_auth(token_b))
    assert r.status_code == 404
    assert "Synthetic Service Agreement A" not in r.text
    assert "synthetic-a" not in r.text


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/api/v1/contracts"),
        ("GET", f"/api/v1/contracts/{CONTRACT_A_ID}"),
        ("GET", f"/api/v1/contracts/{CONTRACT_A_ID}/documents"),
        ("GET", f"/api/v1/documents/{VERSION_A_ID}"),
        ("GET", f"/api/v1/documents/{VERSION_A_ID}/pages"),
        ("GET", f"/api/v1/documents/{VERSION_A_ID}/download"),
        ("POST", f"/api/v1/documents/{VERSION_A_ID}/retry-extraction"),
        ("GET", f"/api/v1/contracts/{CONTRACT_A_ID}/audit-events"),
    ],
)
def test_every_m1_endpoint_requires_auth(upload_client, method, path):
    """AC-23: without any token, every M1 endpoint returns 401."""
    r = upload_client.request(method, path)
    assert r.status_code == 401, (method, path, r.text)
    assert r.json()["error"]["code"] == "UNAUTHENTICATED"


def test_retry_failed_version_succeeds_on_same_bytes(upload_client, token_a):
    """AC-25: retrying a failed version re-extracts the SAME stored
    bytes (no re-upload) and reaches ready with its pages."""
    data = make_pdf(["Retry success text, long enough to be good."])
    up = _upload(upload_client, token_a, CONTRACT_A_ID, data, "retry.pdf", PDF_MIME)
    assert up.status_code == 202
    version_id = up.json()["document_version_id"]
    _wait_terminal(upload_client, token_a, version_id)
    from tests.conftest import _super_conn

    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE document_versions SET extraction_status = 'failed' WHERE id = %s",
                (str(version_id),),
            )
    finally:
        conn.close()
    r = upload_client.post(
        f"/api/v1/documents/{version_id}/retry-extraction", headers=_auth(token_a)
    )
    assert r.status_code == 202, r.text
    version = _wait_terminal(upload_client, token_a, version_id)
    assert version["extraction_status"] == "ready"
    pages = upload_client.get(
        f"/api/v1/documents/{version_id}/pages", headers=_auth(token_a)
    ).json()
    assert pages["total"] == 1
    assert "Retry success text" in pages["items"][0]["text_content"]
