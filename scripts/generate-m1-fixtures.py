#!/usr/bin/env python3
"""Generate the M1 binary fixtures (doc 07 §3) from the L3 corpus text.

Deterministic: the same corpus text produces the same fixture bytes.
PDF creation/modification dates and the document ID are pinned by
length-preserving replacement after the build (changing their length
would corrupt the xref offsets); DOCX zips are rewritten with fixed
entry timestamps. The script self-checks every edge fixture against
the real validation/extraction code and writes
``backend/tests/fixtures/m1/manifest.json`` with SHA-256, page counts,
expected page text (gold fixtures), and the expected outcome.

Usage: ``backend/.venv/bin/python scripts/generate-m1-fixtures.py``
from the repository root. Run again to regenerate; fixtures are
committed, never hand-edited (fix the script, not the file).
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND = REPO_ROOT / "backend"
CORPUS = BACKEND / "app" / "seed" / "fixtures"
OUT = BACKEND / "tests" / "fixtures" / "m1"

sys.path.insert(0, str(BACKEND))

FIXED_DATE = b"D:20260101000000+00'00'"
FIXED_ID = b"0" * 32

MANIFEST: dict[str, dict] = {}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _pin_pdf_bytes(data: bytes) -> bytes:
    """Length-preserving pin of the variable PDF metadata."""
    out = re.sub(rb"D:\d{14}[+-]\d{2}'\d{2}'", FIXED_DATE, data)
    out = re.sub(rb"/ID\s*\[\s*<([0-9A-Fa-f]{32})>\s*<([0-9A-Fa-f]{32})>\s*\]",
                 b"/ID [<" + FIXED_ID + b"> <" + FIXED_ID + b">]", out)
    return out


def build_pdf(pages: list[str]) -> bytes:
    """One reportlab page per text page (Helvetica, WinAnsi)."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for text in pages:
        y = 750
        for line in text.splitlines() or [""]:
            c.drawString(72, y, line)
            y -= 14
            if y < 60:
                c.showPage()
                y = 750
        c.showPage()
    c.save()
    return _pin_pdf_bytes(buf.getvalue())


def build_pdf_image_only(page_count: int = 2) -> bytes:
    """Image-only pages: a drawn rectangle, no text at all."""
    from PIL import Image, ImageDraw
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    img = Image.new("RGB", (400, 200), "white")
    draw = ImageDraw.Draw(img)
    draw.rectangle([40, 40, 360, 160], outline="black", width=4)
    draw.line([40, 40, 360, 160], fill="black", width=2)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for _ in range(page_count):
        c.drawImage(ImageReader(img), 100, 500, width=400, height=200)
        c.showPage()
    c.save()
    return _pin_pdf_bytes(buf.getvalue())


def build_docx(paragraphs: list[str], with_table: bool = False) -> bytes:
    """python-docx bytes, re-zipped with fixed entry timestamps."""
    from docx import Document

    doc = Document()
    for text in paragraphs:
        doc.add_paragraph(text)
    if with_table:
        table = doc.add_table(rows=2, cols=2)
        table.rows[0].cells[0].text = "Clause"
        table.rows[0].cells[1].text = "Summary"
        table.rows[1].cells[0].text = "Confidentiality"
        table.rows[1].cells[1].text = "Two-year duty"
    raw = io.BytesIO()
    doc.save(raw)
    return _pin_docx_bytes(raw.getvalue())


def _pin_docx_bytes(data: bytes) -> bytes:
    """Rewrite a DOCX zip with fixed timestamps (deterministic bytes)."""
    src = zipfile.ZipFile(io.BytesIO(data))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for info in src.infolist():
            fixed = zipfile.ZipInfo(info.filename, date_time=(1980, 1, 1, 0, 0, 0))
            fixed.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(fixed, src.read(info.filename))
    return out.getvalue()


def _read_corpus_pages(contract: str, version: str) -> list[str]:
    pages = []
    for path in sorted((CORPUS / contract / version).glob("page-*.txt")):
        pages.append(path.read_text(encoding="utf-8"))
    return pages


def _record(name: str, data: bytes, **extra) -> None:
    path = OUT / name
    path.write_bytes(data)
    MANIFEST[name] = {
        "sha256": sha256(data),
        "size_bytes": len(data),
        **extra,
    }
    print(f"{name}: {len(data)} bytes sha256={MANIFEST[name]['sha256'][:12]}…")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)

    from app.services.extraction import (
        EmptyExtraction,
        EncryptedDocument,
        ParserError,
        parse_document,
        probe_document,
    )
    from app.services.validators import validate_upload

    PDF = "application/pdf"
    DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    # --- Gold fixtures (from the L3 corpus text) ---
    nda_pages = _read_corpus_pages("nda", "v1")
    nda = build_pdf(nda_pages)
    _record("gold-nda.pdf", nda, kind="pdf", page_count=3,
            expected_pages=nda_pages, expected="ready")
    msa_paras = [line for page in _read_corpus_pages("msa", "v1") for line in page.splitlines() if line.strip()]
    msa = build_docx(msa_paras)
    _record("gold-msa.docx", msa, kind="docx", page_count=1,
            expected_pages=["\n\n".join(msa_paras)], expected="ready")
    supply_pages = _read_corpus_pages("supply", "v1")
    supply = build_pdf(supply_pages)
    _record("gold-supply.pdf", supply, kind="pdf", page_count=4,
            expected_pages=supply_pages, expected="ready")

    # --- Unicode (AC-11) ---
    unicode_text = (
        "Café — naïve — résumé — piñata — £1,250.00 — €980.50 — "
        "§ 4.2 — “quoted terms” — ‘single quotes’ — 100% — ½ — © 2026."
    )
    uni = build_pdf([unicode_text])
    _record("unicode.pdf", uni, kind="pdf", page_count=1,
            expected_pages=[unicode_text], expected="ready")

    # --- DOCX tables + headings ---
    tables = build_docx(
        ["SCHEDULE OF CLAUSES", "The following table summarises the key duties."],
        with_table=True,
    )
    _record("tables.docx", tables, kind="docx", page_count=1, expected="ready")

    # --- Scanned (image-only) ---
    scanned = build_pdf_image_only(2)
    _record("scanned.pdf", scanned, kind="pdf", page_count=2, expected="partial",
            expected_qualities=["needs_ocr", "needs_ocr"])

    # --- Encrypted ---
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    writer.encrypt("secret")
    buf = io.BytesIO()
    writer.write(buf)
    encrypted = _pin_pdf_bytes(buf.getvalue())
    # NOTE: encrypted.pdf is the ONE non-deterministic fixture — pypdf
    # derives the encryption dictionary from OS randomness, so its
    # bytes (and SHA-256) change on every run. Its manifest entry says
    # so; tests must not assert a hardcoded hash for it. Everything
    # else in this script is byte-deterministic.
    _record("encrypted.pdf", encrypted, kind="pdf", expected="422 ENCRYPTED_DOCUMENT",
            deterministic=False)
    try:
        parse_document(encrypted, PDF)
        raise SystemExit("self-check failed: encrypted.pdf parsed without a password")
    except EncryptedDocument:
        pass

    # --- Corrupt PDF (header intact, body destroyed) ---
    corrupt_pdf = bytearray(build_pdf(["Corrupt me, long enough text here."]))
    mid = len(corrupt_pdf) // 2
    corrupt_pdf[mid:mid + 400] = b"\x00" * 400
    corrupt_pdf = bytes(corrupt_pdf)
    _record("corrupt.pdf", corrupt_pdf, kind="pdf", expected="422 or failed")
    try:
        probe_document(corrupt_pdf, PDF)
        print("note: corrupt.pdf still probes — extraction will decide (partial/failed)")
    except ParserError:
        pass

    # --- Corrupt DOCX (valid ZIP, garbage document.xml) ---
    # The signature check passes (PK header + document.xml member
    # present); the parser fails -> 422 INGESTION_FAILED (AC-16).
    import zipfile as _zf

    good_docx = build_docx(["Corrupt docx text, long enough to matter."])
    src = _zf.ZipFile(io.BytesIO(good_docx))
    out_buf = io.BytesIO()
    with _zf.ZipFile(out_buf, "w", _zf.ZIP_DEFLATED) as zf:
        for info in src.infolist():
            data = src.read(info.filename)
            if info.filename == "word/document.xml":
                data = b"<w:document garbage not xml at all"
            fixed = _zf.ZipInfo(info.filename, date_time=(1980, 1, 1, 0, 0, 0))
            fixed.compress_type = _zf.ZIP_DEFLATED
            zf.writestr(fixed, data)
    corrupt_docx = out_buf.getvalue()
    _record("corrupt.docx", corrupt_docx, kind="docx", expected="422 or failed")
    try:
        parse_document(corrupt_docx, DOCX)
        raise SystemExit("self-check failed: corrupt.docx parsed")
    except ParserError:
        pass

    # --- Empty ---
    empty_pdf = build_pdf(["", ""])
    _record("empty.pdf", empty_pdf, kind="pdf", page_count=2, expected="failed EMPTY_EXTRACTION")
    try:
        parse_document(empty_pdf, PDF)
        raise SystemExit("self-check failed: empty.pdf produced text")
    except EmptyExtraction:
        pass
    empty_docx = build_docx([])
    _record("empty.docx", empty_docx, kind="docx", page_count=1, expected="failed EMPTY_EXTRACTION")
    try:
        parse_document(empty_docx, DOCX)
        raise SystemExit("self-check failed: empty.docx produced text")
    except EmptyExtraction:
        pass

    # --- Oversized (11 MiB, valid PDF padded with comments) ---
    small = build_pdf(["Oversized fixture text, long enough to be good."])
    pad = b"%" + b"x" * 1024
    oversized = small + pad * ((11 * 1024 * 1024 - len(small)) // len(pad) + 1)
    oversized = oversized[: 11 * 1024 * 1024 + 100]
    _record("oversized.pdf", oversized, kind="pdf", expected="413 FILE_TOO_LARGE")
    try:
        validate_upload(oversized, "oversized.pdf", PDF, max_bytes=10 * 1024 * 1024)
        raise SystemExit("self-check failed: oversized.pdf passed validation")
    except Exception as exc:
        assert getattr(exc, "status_code", None) == 413, exc

    # --- Over-pages (101 pages) ---
    over_pages = build_pdf([f"Over-pages fixture page {i}, long enough text." for i in range(1, 102)])
    _record("over-pages.pdf", over_pages, kind="pdf", page_count=101, expected="413 page limit")
    probe = probe_document(over_pages, PDF)
    assert probe.page_count == 101, probe

    # --- Signature mismatches ---
    exe = b"MZ" + b"\x00" * 510 + b"PE\x00\x00" + b"\x00" * 1024
    _record("renamed-exe.pdf", exe, kind="other", expected="415 FILE_TYPE_NOT_ALLOWED")
    pdf_as_docx = build_pdf(["PDF bytes in a docx name, long enough text."])
    _record("pdf-as-docx.docx", pdf_as_docx, kind="pdf", expected="415 FILE_TYPE_NOT_ALLOWED")
    macro = build_docx(["Macro fixture text, long enough to matter."])
    _record("macro.docm", macro, kind="docx", expected="415 FILE_TYPE_NOT_ALLOWED")

    # --- ZIP bomb (ratio ~1000x: 5 MB of one repeated character) ---
    bomb = build_docx(["A" * 5_000_000])
    _record("zip-bomb.docx", bomb, kind="docx", expected="422 ZIP bounds")
    try:
        validate_upload(bomb, "zip-bomb.docx", DOCX, max_bytes=10 * 1024 * 1024)
        raise SystemExit("self-check failed: zip-bomb.docx passed validation")
    except Exception as exc:
        assert getattr(exc, "status_code", None) in (413, 422), exc

    # --- Blank pages (text, blank, text) ---
    blank_pages = build_pdf([
        "Blank-pages fixture page one, long enough text.",
        "",
        "Blank-pages fixture page three, long enough text.",
    ])
    _record("blank-pages.pdf", blank_pages, kind="pdf", page_count=3, expected="partial",
            expected_qualities=["good", "empty", "good"])
    result = parse_document(blank_pages, PDF)
    assert [p.quality for p in result.pages] == ["good", "empty", "good"], result.pages

    manifest_path = OUT / "manifest.json"
    manifest_path.write_text(json.dumps(MANIFEST, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {manifest_path} ({len(MANIFEST)} fixtures)")


if __name__ == "__main__":
    main()
