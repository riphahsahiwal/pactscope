"""Unit tests for upload validators (M1, doc 02 §2–§4, §6; doc 07 §2).

Pure functions only — no database, no storage, no network. The
ZIP-bomb fixture is built here (a tiny, highly compressible DOCX-like
ZIP), never committed as a binary.
"""

import io
import zipfile

import pytest

from app.services.validators import (
    UploadValidationError,
    check_zip_bounds,
    detect_content_type,
    sanitize_filename,
    validate_declared_mime,
    validate_extension,
    validate_magic_mime,
    validate_signature,
    validate_size,
    validate_upload,
)

# A minimal valid 1-page PDF (hand-built, text "Hello").
MINIMAL_PDF = (
    b"%PDF-1.4\n"
    b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R>>endobj\n"
    b"4 0 obj<</Length 44>>stream\n"
    b"BT /F1 24 Tf 100 700 Td (Hello) Tj ET\n"
    b"endstream endobj\n"
    b"trailer<</Root 1 0 R>>\n"
    b"%%EOF\n"
)


def make_docx_bytes(paragraphs: tuple[str, ...] = ("Hello",)) -> bytes:
    """Build a minimal valid DOCX in memory (python-docx)."""
    from docx import Document

    doc = Document()
    for text in paragraphs:
        doc.add_paragraph(text)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def make_zip_bomb() -> bytes:
    """A DOCX-shaped ZIP whose uncompressed size is ~1000x its size.

    One highly compressible entry (2 MiB of zeros) plus the required
    word/document.xml member, so it passes the signature check and
    must fail only on the decompression bounds.
    """
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", b"<Types/>")
        zf.writestr("word/document.xml", b"<w:document/>")
        zf.writestr("word/big.xml", b"\x00" * (2 * 1024 * 1024))
    return buf.getvalue()


def test_size_empty_rejected_422() -> None:
    with pytest.raises(UploadValidationError) as exc:
        validate_size(b"", 10_485_760)
    assert exc.value.status_code == 422
    assert exc.value.code == "INGESTION_FAILED"


def test_size_over_cap_rejected_413() -> None:
    with pytest.raises(UploadValidationError) as exc:
        validate_size(b"x" * 11, 10)
    assert exc.value.status_code == 413
    assert exc.value.code == "FILE_TOO_LARGE"


def test_extension_allowlist() -> None:
    assert validate_extension("Contract.PDF") == "pdf"
    assert validate_extension("agreement.docx") == "docx"
    for bad in ("notes.doc", "macro.docm", "readme.txt", "file.zip", "noext", "photo.png"):
        with pytest.raises(UploadValidationError) as exc:
            validate_extension(bad)
        assert exc.value.status_code == 415


def test_declared_mime_must_match_extension() -> None:
    assert validate_declared_mime("application/pdf", "pdf") == "application/pdf"
    with pytest.raises(UploadValidationError) as exc:
        validate_declared_mime("text/plain", "pdf")
    assert exc.value.status_code == 415
    with pytest.raises(UploadValidationError):
        validate_declared_mime(None, "docx")


def test_signature_pdf_ok_docx_ok() -> None:
    assert validate_signature(MINIMAL_PDF, "pdf") == "pdf"
    assert validate_signature(make_docx_bytes(), "docx") == "docx"


def test_signature_mismatch_rejected() -> None:
    # Renamed executable with a .pdf name.
    pe_bytes = b"MZ" + b"\x00" * 100
    assert detect_content_type(pe_bytes) is None
    with pytest.raises(UploadValidationError) as exc:
        validate_signature(pe_bytes, "pdf")
    assert exc.value.status_code == 415
    # PDF bytes with a .docx name.
    with pytest.raises(UploadValidationError):
        validate_signature(MINIMAL_PDF, "docx")
    # A ZIP that is not a DOCX (no word/document.xml).
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("xl/workbook.xml", b"<workbook/>")
    with pytest.raises(UploadValidationError):
        validate_signature(buf.getvalue(), "docx")
    # Plain text with a .pdf name.
    with pytest.raises(UploadValidationError):
        validate_signature(b"hello world, not a pdf", "pdf")


def test_magic_mime_cross_check() -> None:
    # libmagic agrees on the gold shapes; a PE binary disagrees.
    validate_magic_mime(MINIMAL_PDF)
    validate_magic_mime(make_docx_bytes())
    with pytest.raises(UploadValidationError) as exc:
        validate_magic_mime(b"MZ" + b"\x00" * 100)
    assert exc.value.status_code == 415


def test_sanitize_filename() -> None:
    assert sanitize_filename("../../../etc/passwd") == "passwd"
    assert sanitize_filename("C:\\Users\\x\\contract.pdf") == "contract.pdf"
    assert sanitize_filename("my contract (final) v2.pdf") == "my contract _final_ v2.pdf"
    assert sanitize_filename("") == "document"
    assert sanitize_filename("///") == "document"
    long = "a" * 200 + ".pdf"
    cleaned = sanitize_filename(long)
    assert len(cleaned) == 120
    assert cleaned.endswith(".pdf")
    with pytest.raises(UploadValidationError) as exc:
        sanitize_filename("bad\x00name.pdf")
    assert exc.value.status_code == 422


def test_zip_bounds_valid_docx_passes() -> None:
    check_zip_bounds(make_docx_bytes())


def test_zip_bomb_rejected() -> None:
    bomb = make_zip_bomb()
    # The bomb is small on disk but ~1000x when decompressed.
    assert len(bomb) < 10 * 1024
    with pytest.raises(UploadValidationError) as exc:
        check_zip_bounds(bomb)
    assert exc.value.status_code == 422
    assert exc.value.code == "INGESTION_FAILED"


def test_zip_bounds_entry_count() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for i in range(1001):
            zf.writestr(f"entry-{i}.txt", b"x")
    with pytest.raises(UploadValidationError):
        check_zip_bounds(buf.getvalue())


def test_validate_upload_happy_paths() -> None:
    ext, mime, name = validate_upload(
        MINIMAL_PDF, "Contract.pdf", "application/pdf", max_bytes=10_485_760
    )
    assert (ext, mime, name) == ("pdf", "application/pdf", "Contract.pdf")
    ext, mime, name = validate_upload(
        make_docx_bytes(),
        "agreement.docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        max_bytes=10_485_760,
    )
    assert ext == "docx"


def test_validate_upload_first_failure_wins() -> None:
    # Oversized AND wrong type: the size check (step 3) fires first.
    with pytest.raises(UploadValidationError) as exc:
        validate_upload(b"x" * 20, "notes.txt", "text/plain", max_bytes=10)
    assert exc.value.status_code == 413
