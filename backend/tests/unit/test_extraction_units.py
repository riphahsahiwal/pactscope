"""Unit tests for the pure extraction functions (M1, doc 03; AC-07–AC-11).

No database, no worker, no network: parse_document/probe_document
run on in-memory bytes built with reportlab (PDF) and python-docx
(DOCX), both dev-only dependencies. The gold fixtures in Phase H
exercise the same paths end-to-end.
"""

import io
import unicodedata
import zipfile

import pytest
from docx import Document as DocxDocument
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.services.extraction import (
    EmptyExtraction,
    EncryptedDocument,
    ParserError,
    parse_document,
    probe_document,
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


def test_pdf_two_pages_real_numbering():
    """AC-07: PDF extraction preserves real source-page numbering."""
    data = make_pdf(
        ["Page one text, long enough to be good.", "Page two text, long enough to be good."]
    )
    result = parse_document(data, PDF_MIME)
    assert result.page_count == 2
    assert [p.page_number for p in result.pages] == [1, 2]
    assert "Page one text, long enough" in result.pages[0].text
    assert "Page two text, long enough" in result.pages[1].text
    assert all(p.quality == "good" for p in result.pages)
    assert result.pipeline_version == "m3c-extraction-1"


def test_pdf_unicode_nfc_preserved():
    """AC-11: meaningful Unicode is preserved, NFC-normalized.

    Note: reportlab's built-in Helvetica (WinAnsi) has no Greek or
    combining-accent glyphs — those render as ■ in the PDF itself,
    so they are exercised at the DOCX level below instead.
    """
    text = "Café — naïve — résumé — piñata"
    result = parse_document(make_pdf([text]), PDF_MIME)
    page = result.pages[0]
    assert unicodedata.is_normalized("NFC", page.text)
    assert "Café" in page.text
    assert "naïve" in page.text
    assert "—" in page.text


def test_docx_combining_accent_normalized_to_nfc():
    """AC-11: a decomposed e + combining acute becomes precomposed é."""
    decomposed = "Cafe\u0301 — Αθήνα"
    data = make_docx([decomposed])
    result = parse_document(data, DOCX_MIME)
    page = result.pages[0]
    assert unicodedata.is_normalized("NFC", page.text)
    assert "Café" in page.text
    assert "Αθήνα" in page.text


def test_pdf_empty_raises_empty_extraction():
    """AC-10: a PDF with no text and no images is EMPTY_EXTRACTION."""
    result_pages = make_pdf([""])
    with pytest.raises(EmptyExtraction):
        parse_document(result_pages, PDF_MIME)


def test_pdf_corrupt_raises_parser_error():
    with pytest.raises(ParserError):
        parse_document(b"%PDF-1.4\nnot a real pdf at all", PDF_MIME)


def test_pdf_bad_header_raises_parser_error():
    with pytest.raises(ParserError):
        parse_document(b"this is not a pdf", PDF_MIME)


def test_pdf_over_page_cap_raises_parser_error():
    """The worker-side defence-in-depth cap (doc 03 §4.2)."""
    data = make_pdf(["p"] * 3)
    with pytest.raises(ParserError):
        parse_document(data, PDF_MIME, max_pages=2)


def test_probe_pdf_page_count_without_full_extraction():
    data = make_pdf(["a", "b", "c"])
    probe = probe_document(data, PDF_MIME)
    assert probe.page_count == 3
    assert probe.mime == PDF_MIME


def test_probe_does_not_enforce_page_cap():
    """Doc 02 §2 step 8: the caller (ingestion) enforces the cap as
    413; the probe only reports the count."""
    data = make_pdf(["p"] * 3)
    probe = probe_document(data, PDF_MIME, max_pages=2)
    assert probe.page_count == 3


def test_docx_single_flowing_page():
    """AC-08: DOCX uses one flowing-text page; no fabricated pages."""
    data = make_docx(["First paragraph.", "Second paragraph."])
    result = parse_document(data, DOCX_MIME)
    assert result.page_count == 1
    assert len(result.pages) == 1
    page = result.pages[0]
    assert page.page_number == 1
    assert "First paragraph." in page.text
    assert "Second paragraph." in page.text
    assert "flowed" in page.metadata.get("pagination", "")
    assert page.metadata.get("normalization") == "NFC"


def test_docx_table_text_flattened_in_order():
    doc = DocxDocument()
    doc.add_paragraph("Before table.")
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Cell A"
    table.rows[0].cells[1].text = "Cell B"
    doc.add_paragraph("After table.")
    buf = io.BytesIO()
    doc.save(buf)
    result = parse_document(buf.getvalue(), DOCX_MIME)
    text = result.pages[0].text
    assert text.index("Before table.") < text.index("Cell A")
    assert "Cell A | Cell B" in text
    assert text.index("Cell B") < text.index("After table.")


def test_docx_empty_raises_empty_extraction():
    doc = DocxDocument()
    buf = io.BytesIO()
    doc.save(buf)
    with pytest.raises(EmptyExtraction):
        parse_document(buf.getvalue(), DOCX_MIME)


def test_docx_corrupt_zip_raises_parser_error():
    with pytest.raises(ParserError):
        parse_document(b"PK\x03\x04not a real zip", DOCX_MIME)


def test_docx_without_document_xml_raises_parser_error():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("other.txt", "hello")
    with pytest.raises(ParserError):
        parse_document(buf.getvalue(), DOCX_MIME)


def test_unsupported_mime_raises_parser_error():
    with pytest.raises(ParserError):
        parse_document(b"hello", "text/plain")


def test_encrypted_pdf_raises_encrypted_document():
    """M1 never decrypts: an encrypted PDF is rejected, not opened."""
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.encrypt("secret")
    buf = io.BytesIO()
    writer.write(buf)
    with pytest.raises(EncryptedDocument):
        parse_document(buf.getvalue(), PDF_MIME)


def test_determinism_same_bytes_same_pages():
    """Doc 03 §4.5: same bytes + same pipeline → identical rows."""
    data = make_pdf(["Deterministic text.", "Second page."])
    first = parse_document(data, PDF_MIME)
    second = parse_document(data, PDF_MIME)
    assert [(p.page_number, p.text, p.quality) for p in first.pages] == [
        (p.page_number, p.text, p.quality) for p in second.pages
    ]


def test_page_text_offsets_are_consistent():
    """AC-10: any span computed from a page's text lies within it
    (0 <= start <= end <= len(text)). M1 stores no offsets; the
    invariant is on spans a reader computes."""
    data = make_pdf(["Offset test text, long enough to be good."])
    result = parse_document(data, PDF_MIME)
    page = result.pages[0]
    needle = "Offset test"
    start = page.text.find(needle)
    assert start >= 0
    end = start + len(needle)
    assert 0 <= start <= end <= len(page.text)
    assert page.text[start:end] == needle
