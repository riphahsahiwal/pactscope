"""Unit tests for layout-aware PDF extraction, m2c-rules-3
(docs/m3/28-m3c-segmentation-fix.md).

Pure-function tests only: no database, no network. PDFs are built
in-memory with reportlab (a dev-only dependency, as in
``test_extraction_units.py``); the clause wording is fresh synthetic
text written for these tests, never copied from any corpus.

Design under test (docs/m3/25 audit F8/F9): pypdf's ``visitor_text``
callback yields each text run's baseline y (``tm[5]``). Runs on one
visual line share a baseline; the gap between successive visual
lines is the document's modal line pitch for wrapped lines, and a
gap materially larger than the modal pitch marks a paragraph or
section break. ``parse_document`` inserts a blank line (``"\\n\\n"``)
at those breaks only, so the existing paragraph-expansion machinery
operates on PDFs exactly as it does on DOCX.

Red-green: these tests were written against the plain
``extract_text()`` pipeline first — every layout-break assertion
failed there (no ``"\\n\\n"`` is ever inserted) before the fix
landed. The uniform-PDF byte-identity tests pass before and after;
they pin the no-regression property instead.
"""

import io
import textwrap
from pathlib import Path

import pytest
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.services.extraction import (
    DOCX_MIME,
    PDF_MIME,
    parse_document,
)

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures"


def _draw_lines(c, lines, y, *, font="Helvetica", size=12.0, pitch=14.0):
    """Draw lines top-down; return the y after the last line."""
    c.setFont(font, size)
    for line in lines:
        c.drawString(72, y, line)
        y -= pitch
    return y


def make_layout_pdf(
    pages,
    *,
    para_extra=10.0,
    heading_before=12.0,
    heading_after=6.0,
    pitch=14.0,
):
    """Render pages of ``(kind, text)`` blocks.

    Kinds: ``"line"`` (one drawn line, uniform pitch), ``"head"``
    (14 pt bold heading with space before/after), ``"para"`` (body
    paragraph wrapped at 78 chars with ``para_extra`` points of
    space after it). ``pages`` is a list of pages; each page is a
    list of blocks.
    """
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for page in pages:
        y = 750
        for kind, text in page:
            if kind == "line":
                y = _draw_lines(c, [text], y, pitch=pitch)
            elif kind == "head":
                y -= heading_before
                y = _draw_lines(c, [text], y, font="Helvetica-Bold", size=14.0, pitch=pitch)
                y -= heading_after
            elif kind == "para":
                lines = textwrap.wrap(
                    text, width=78, break_long_words=False, break_on_hyphens=False
                )
                y = _draw_lines(c, lines, y, pitch=pitch)
                y -= para_extra
            else:  # pragma: no cover - test helper misuse
                raise ValueError(f"unknown block kind {kind!r}")
        c.showPage()
    c.save()
    return buf.getvalue()


def _plain_text(data: bytes, page_index: int = 0) -> str:
    """Plain pypdf extraction without any visitor (the old pipeline's
    output, NFC-normalised the same way ``parse_document`` does)."""
    import unicodedata

    reader = PdfReader(io.BytesIO(data))
    return unicodedata.normalize("NFC", reader.pages[page_index].extract_text() or "")


CONF_P1 = (
    "The Supplier must keep all pricing schedules secret. The Supplier must not "
    "share them with any other party or use them for any other purpose."
)
CONF_P2 = (
    "The Supplier must keep the delivery schedule secret as well. The Supplier "
    "must not disclose it to any other party without the Buyer's written consent."
)
PAY_P1 = (
    "The Buyer must pay the annual fee of EUR 120,000 in monthly instalments of "
    "EUR 10,000. The fee is payable within 30 days of invoice."
)
PAY_P2 = (
    "If the Buyer is late in paying the subscription fee, the Supplier may charge "
    "interest at 2 percent per month on the unpaid amount."
)

LAYOUT_DOC = [
    [
        ("line", "SERVICE AGREEMENT"),
        (
            "line",
            "Between Harbourlight Trading Ltd (the Supplier) and Kestrel Foods Ltd (the Buyer).",
        ),
        ("head", "CONFIDENTIALITY"),
        ("para", CONF_P1),
        ("para", CONF_P2),
        ("head", "PAYMENT"),
        ("para", PAY_P1),
        ("para", PAY_P2),
    ]
]


def test_uniform_pdf_byte_identical_to_plain_extraction():
    """No-regression pin (audit F9): on the existing uniform-layout
    corpora every gap equals the modal pitch, so no blank line is
    ever inserted and the stored text is byte-identical to plain
    ``extract_text()`` output. Three DEV PDFs (one per corpus
    family), every page."""
    for name in (
        "m2-eval/dev-nda-01.pdf",
        "m2c-eval/m2c-franchise-01.pdf",
        "m3b-r2-eval/m3b-r2-supply-01.pdf",
    ):
        data = open(f"{FIXTURES}/{name}", "rb").read()
        result = parse_document(data, PDF_MIME)
        for index, page in enumerate(result.pages):
            assert page.text == _plain_text(data, index), name
            assert page.metadata["layout_status"] == "ok", name
            assert page.metadata["layout_paragraph_breaks"] == 0, name
            assert page.metadata["layout_modal_pitch_pt"] == pytest.approx(14.0), name


def test_layout_pdf_inserts_blank_lines_at_paragraph_breaks_only():
    """The audit's resolving signal (F8): a 24 pt gap (14 pt pitch +
    10 pt paragraph spacing) is a break; a 14 pt gap is a wrap.
    Six breaks in the fixture: before/after each of the two
    headings and between the two paragraphs of each section. The
    wrapped mid-sentence line break stays a single newline."""
    data = make_layout_pdf(LAYOUT_DOC)
    result = parse_document(data, PDF_MIME)
    assert result.page_count == 1
    page = result.pages[0]
    assert page.text.count("\n\n") == 6
    assert page.metadata["layout_status"] == "ok"
    assert page.metadata["layout_paragraph_breaks"] == 6
    assert page.metadata["layout_modal_pitch_pt"] == pytest.approx(14.0)
    # A wrapped line inside one sentence keeps its single newline.
    assert "must not\nshare them" in page.text
    # The paragraph break is a blank line between the sentences.
    assert "other purpose.\n\nThe Supplier must keep the delivery schedule" in page.text
    # Stored text still ends with exactly one newline.
    assert page.text.endswith("amount.\n") and not page.text.endswith("amount.\n\n")


def test_paragraph_spacing_threshold_calibration():
    """Operating point (docs/m3/28 §2): a gap counts as a paragraph
    break when it is >= 1.4x the modal pitch AND >= 4 pt above it
    (for 14 pt pitch: >= 19.6 pt). 4 pt of extra spacing (18 pt
    gap) misses — conservative under-split; 6 pt (20 pt) fires;
    8 pt and 10 pt fire; a 1 pt jitter gap (15 pt) does not."""
    two_paras = [[("para", CONF_P1), ("para", CONF_P2)]]
    cases = [(4.0, False), (1.0, False), (6.0, True), (8.0, True), (10.0, True)]
    for extra, expect_break in cases:
        data = make_layout_pdf(two_paras, para_extra=extra)
        page = parse_document(data, PDF_MIME).pages[0]
        assert ("\n\n" in page.text) is expect_break, f"para_extra={extra}"
        assert page.metadata["layout_paragraph_breaks"] == (1 if expect_break else 0)


def test_mixed_font_line_stays_aligned():
    """pypdf splits one visual line into several plain-text lines
    when the font changes mid-line (a bold word). The visitor
    fragments zip 1:1 with those plain lines, so the line's y is
    still known and the paragraph break after it is still found —
    and the words are not glued or split."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setFont("Helvetica", 12)
    c.drawString(72, 750, "The Supplier must keep all ")
    w = c.stringWidth("The Supplier must keep all ", "Helvetica", 12)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(72 + w, 750, "pricing schedules")
    w2 = w + c.stringWidth("pricing schedules", "Helvetica-Bold", 12)
    c.setFont("Helvetica", 12)
    c.drawString(72 + w2, 750, " secret.")
    # Paragraph spacing (10 pt) after the mixed-font line: gap 24 pt.
    y = 726.0
    for line in textwrap.wrap(CONF_P2, width=78, break_long_words=False, break_on_hyphens=False):
        c.drawString(72, y, line)
        y -= 14
    c.save()
    data = buf.getvalue()
    page = parse_document(data, PDF_MIME).pages[0]
    # The bold word is part of the same visual line, not a break.
    assert "pricing schedules" in page.text
    assert page.text.count("\n\n") == 1
    assert page.metadata["layout_status"] == "ok"


def test_two_column_layout_falls_back_to_plain_text():
    """Out-of-order geometry (a second column restarts at the top of
    the page, so a y-gap goes negative) is not a paragraph signal:
    extraction falls back to the plain text unchanged and says so
    in the metadata, instead of guessing breaks."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setFont("Helvetica", 12)
    y = 750
    for line in ["Left column first line here.", "Left column second line here."]:
        c.drawString(72, y, line)
        y -= 14
    y = 750
    for line in ["Right column first line here.", "Right column second line here."]:
        c.drawString(320, y, line)
        y -= 14
    c.save()
    data = buf.getvalue()
    page = parse_document(data, PDF_MIME).pages[0]
    assert page.text == _plain_text(data)
    assert "\n\n" not in page.text
    assert page.metadata["layout_status"] == "unordered"
    assert page.metadata["layout_paragraph_breaks"] == 0


def test_single_line_and_empty_pages_do_not_break():
    """One visual line has no gap to measure; a page with no text
    has no geometry at all. Both extract unchanged."""
    data = make_layout_pdf([[("line", "One single line of text, long enough to be good.")]])
    page = parse_document(data, PDF_MIME).pages[0]
    assert page.text == _plain_text(data)
    assert page.metadata["layout_paragraph_breaks"] == 0
    assert page.metadata["layout_modal_pitch_pt"] is None

    data = make_layout_pdf([[("line", "First page text, long enough to be good.")], [("line", "")]])
    result = parse_document(data, PDF_MIME)
    assert result.pages[1].text == ""
    assert result.pages[1].metadata["layout_status"] == "no_geometry"


def test_docx_extraction_unchanged():
    """DOCX already carries real paragraph boundaries (blank lines
    from ``_docx_body_text``); the layout change is PDF-only and
    the DOCX path gains no layout metadata."""
    from docx import Document as DocxDocument

    doc = DocxDocument()
    doc.add_paragraph("SERVICE AGREEMENT")
    doc.add_paragraph(CONF_P1)
    doc.add_paragraph(CONF_P2)
    buf = io.BytesIO()
    doc.save(buf)
    result = parse_document(buf.getvalue(), DOCX_MIME)
    assert result.page_count == 1
    assert result.pages[0].text.count("\n\n") == 2
    assert "layout_status" not in result.pages[0].metadata
