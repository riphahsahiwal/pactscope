"""Unit tests for deterministic clause segmentation, m2c-rules-3
(docs/m3/28-m3c-segmentation-fix.md).

Pure-function tests only: no database, no network, no I/O. Layout
PDFs are built in-memory with reportlab; the clause wording is
fresh synthetic text written for these tests, never copied from any
corpus (in particular, nothing from the frozen ``m3b-r2-franchise-02``
failure — the general class is exercised, not that document).

What v3 is: the ``m2c-rules-2`` rules unchanged, PLUS (a) the
layout-aware extraction of ``test_extraction_layout_m3c.py`` (PDF
paragraph breaks now arrive as blank lines, so the existing
``_expand_paragraph_regions`` operates on PDFs exactly as on DOCX),
(b) a page-boundary guard in the paragraph expansion (a blank line
that is only the ``join_pages`` artefact never splits a region —
audit F4), and (c) per-clause uncertainty flags for workstream D's
diagnostic (audit §6, U1–U10; interface in docs/m3/28 §5).

Red-green: these tests were written against ``m2c-rules-2`` first —
every ``NEW`` assertion failed there (``ValueError: unknown
classifier version`` for the version itself; 2 clauses instead of 4
for the layout PDF; no page-boundary guard; empty
``uncertainty_flags``) before the v3 implementation landed.
"""

import io
import textwrap

import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.services.extraction import ExtractedPage, parse_document
from app.services.segmentation import (
    ACTIVE_CLASSIFIER_VERSION,
    CLASSIFIER_VERSION,
    CLASSIFIER_VERSION_V1,
    KNOWN_CLASSIFIER_VERSIONS,
    join_pages,
    segment_document,
    summarize_uncertainty,
    unrecognised_heading_lines,
    validate_spans,
)
from app.services.segmentation_quality import ClauseInput, diagnose

NEW = ACTIVE_CLASSIFIER_VERSION
V1 = CLASSIFIER_VERSION_V1
V2 = "m2c-rules-2"
OLD = CLASSIFIER_VERSION

PDF_MIME = "application/pdf"


def _pages(*texts: str) -> list[ExtractedPage]:
    return [
        ExtractedPage(page_number=i + 1, text=t, quality="good", char_count=len(t))
        for i, t in enumerate(texts)
    ]


def _all(text: str, version: str):
    return segment_document(_pages(text), classifier_version=version)


def _draw(c, lines, y, *, font="Helvetica", size=12.0, pitch=14.0):
    c.setFont(font, size)
    for line in lines:
        c.drawString(72, y, line)
        y -= pitch
    return y


def make_layout_pdf(pages, *, para_extra=10.0, pitch=14.0):
    """Render pages of ``(kind, text)`` blocks (``"line"`` / ``"head"``
    14 pt bold with 12 pt before + 6 pt after / ``"para"`` wrapped at
    78 chars with ``para_extra`` points after it)."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for page in pages:
        y = 750
        for kind, text in page:
            if kind == "line":
                y = _draw(c, [text], y, pitch=pitch)
            elif kind == "head":
                y -= 12
                y = _draw(c, [text], y, font="Helvetica-Bold", size=14.0, pitch=pitch)
                y -= 6
            elif kind == "para":
                lines = textwrap.wrap(
                    text, width=78, break_long_words=False, break_on_hyphens=False
                )
                y = _draw(c, lines, y, pitch=pitch)
                y -= para_extra
            else:  # pragma: no cover - test helper misuse
                raise ValueError(f"unknown block kind {kind!r}")
        c.showPage()
    c.save()
    return buf.getvalue()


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


# ---------------------------------------------------------------------------
# Version registration
# ---------------------------------------------------------------------------


def test_m3c_version_registered():
    """v7 is the active version; v6, v5, v4, v3, v1, v2 and the frozen default stay
    runnable and selectable; an unknown version still raises."""
    assert ACTIVE_CLASSIFIER_VERSION == "m2c-rules-7"
    assert KNOWN_CLASSIFIER_VERSIONS == (
        "m2a-rules-2",
        "m2c-rules-1",
        "m2c-rules-2",
        "m2c-rules-3",
        "m2c-rules-4",
        "m2c-rules-5",
        "m2c-rules-6",
        "m2c-rules-7",
    )
    assert CLASSIFIER_VERSION == "m2a-rules-2"
    assert CLASSIFIER_VERSION_V1 == "m2c-rules-1"
    sample = "1. Payment\nThe Buyer must pay the fee."
    for version in (
        "m2a-rules-2",
        "m2c-rules-1",
        "m2c-rules-2",
        "m2c-rules-3",
        "m2c-rules-4",
        "m2c-rules-5",
        "m2c-rules-6",
        "m2c-rules-7",
    ):
        assert segment_document(_pages(sample), classifier_version=version)
    with pytest.raises(ValueError, match="unknown classifier version"):
        segment_document(_pages(sample), classifier_version="m2c-rules-9")


def test_m3c_segmenter_rules_are_v2_rules():
    """On stored text with no blank lines (the old corpora's shape)
    v4 emits exactly v2's clauses: same spans, labels, confidence,
    numbers and headings — only ``classifier_version`` (and the new
    uncertainty flags) differ. The v4 delta lives in classification
    (docs/m3/35), not in the rules that split this text; the v3
    extraction/page-boundary delta is unchanged."""
    text = (
        "1. Payment\nThe Buyer must pay the annual fee within 30 days of invoice. "
        "The Buyer must pay interest on any late payment.\n"
        "2. Term\nThis agreement starts on 1 January 2031 and continues for 24 months."
    )
    v2 = _all(text, V2)
    v4 = _all(text, NEW)
    assert len(v2) == len(v4) == 2
    for a, b in zip(v2, v4, strict=True):
        assert (
            a.start_char,
            a.end_char,
            a.clause_type,
            a.clause_number,
            a.heading,
            a.classification_confidence,
        ) == (
            b.start_char,
            b.end_char,
            b.clause_type,
            b.clause_number,
            b.heading,
            b.classification_confidence,
        )
        assert a.classifier_version == "m2c-rules-2"
        assert b.classifier_version == "m2c-rules-7"
    assert all(c.uncertainty_flags == () for c in v2)


# ---------------------------------------------------------------------------
# Layout PDF: the general class (unnumbered ALL-CAPS headings, several
# operative paragraphs per section)
# ---------------------------------------------------------------------------


def test_layout_pdf_unnumbered_sections_split_per_paragraph():
    """The frozen failure's SHAPE, fresh wording: a PDF with
    unnumbered ALL-CAPS headings and two operative paragraphs under
    each section. Under v2 the segmenter emits one clause per
    section (2); under v7, with layout paragraph breaks in the
    extracted text, it emits one clause per paragraph (4) — the same
    count the DOCX paragraph split already achieves on the same
    shape. Spans are exact and validate."""
    data = make_layout_pdf(LAYOUT_DOC)
    doc = parse_document(data, PDF_MIME)
    assert doc.pages[0].text.count("\n\n") == 6
    v2 = segment_document(doc.pages, classifier_version=V2)
    assert len(v2) == 4, [(c.clause_number, c.clause_type) for c in v2]
    v6 = segment_document(doc.pages, classifier_version=NEW)
    assert len(v6) == 4, [(c.clause_number, c.clause_type) for c in v6]
    assert [c.clause_type for c in v6] == [
        "confidentiality",
        "confidentiality",
        "payment",
        "payment",
    ]
    assert v6[0].heading == "CONFIDENTIALITY"
    assert v6[2].heading == "PAYMENT"
    assert all(c.clause_number is None for c in v6)
    assert all(c.classifier_version == "m2c-rules-7" for c in v6)
    # Each clause holds at most its heading's own after-spacing
    # blank line (the first clause of each section); no clause
    # spans a paragraph break. Spans reconstruct.
    joined = join_pages(doc.pages)
    validate_spans(v6, joined.text)
    assert [c.text_content.count("\n\n") for c in v6] == [1, 0, 1, 0]
    assert v6[0].text_content.startswith("CONFIDENTIALITY")
    assert v6[1].text_content.startswith("The Supplier must keep the delivery schedule")
    assert v6[3].text_content.startswith("If the Buyer is late in paying")


def test_layout_pdf_wrapped_lines_do_not_split():
    """A wrapped multi-sentence paragraph is still ONE clause: the
    layout break is between paragraphs, never inside a wrapped
    paragraph, and the clean-sentence guard would refuse a
    mid-sentence split anyway."""
    doc = [
        [
            ("line", "SERVICE AGREEMENT"),
            ("head", "CONFIDENTIALITY"),
            ("para", CONF_P1),
        ]
    ]
    data = make_layout_pdf(doc)
    parsed = parse_document(data, PDF_MIME)
    clauses = segment_document(parsed.pages, classifier_version=NEW)
    assert len(clauses) == 1
    assert clauses[0].clause_type == "confidentiality"
    # The paragraph wraps mid-phrase ("must not\nshare them") and
    # stays one clause: the layout break is between paragraphs,
    # never inside a wrapped paragraph.
    assert "must not share them" in clauses[0].text_content.replace("\n", " ")
    assert clauses[0].text_content.startswith("CONFIDENTIALITY")


def test_uniform_pdf_transfer_pair_stays_merged():
    """The remaining gap, stated not hidden: two provisions separated
    by a SINGLE newline with no layout spacing carry no signal at
    all, so v3 keeps them whole (1 clause) rather than guessing —
    and flags the region U1 so workstream D's diagnostic can see
    the possible merge."""
    text = (
        "16. Warranties\n"
        "16.1 The Supplier warrants that the goods will match the description.\n"
        "The Supplier may transfer this agreement to a company in the same group."
    )
    clauses = _all(text, NEW)
    assert len(clauses) == 1
    assert "U1" in clauses[0].uncertainty_flags


def test_layout_pdf_page_spanning_clause_keeps_join_artefact():
    """A clause spanning a page break keeps the ``"\\n\\n"`` join
    artefact INSIDE its span (audit F11): the span reconstructs
    exactly, start/end pages are the real source pages, and no
    layout break is invented at the page boundary."""
    long_para = (
        "The Buyer must pay the annual fee of EUR 120,000 in monthly instalments "
        "of EUR 10,000. The fee is payable within 30 days of invoice. The Buyer "
        "must pay interest on any late payment at 2 percent per month."
    )
    # Force the paragraph across two pages: page 1 holds the title, the
    # heading, and the first two wrapped lines; page 2 holds the last
    # wrapped line. (Built by hand-drawing the wrapped lines across
    # the page break.)
    lines = textwrap.wrap(long_para, width=78, break_long_words=False, break_on_hyphens=False)
    assert len(lines) == 3
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setFont("Helvetica", 12)
    c.drawString(72, 750, "SERVICE AGREEMENT")
    c.setFont("Helvetica-Bold", 14)
    c.drawString(72, 724, "PAYMENT")
    c.setFont("Helvetica", 12)
    c.drawString(72, 704, lines[0])
    c.drawString(72, 690, lines[1])
    c.showPage()
    c.setFont("Helvetica", 12)
    c.drawString(72, 750, lines[2])
    c.save()
    parsed = parse_document(buf.getvalue(), PDF_MIME)
    assert parsed.page_count == 2
    clauses = segment_document(parsed.pages, classifier_version=NEW)
    assert len(clauses) == 1
    clause = clauses[0]
    assert clause.clause_type == "payment"
    assert clause.start_page == 1 and clause.end_page == 2
    assert "\n\n" in clause.text_content  # the join artefact, inside the span
    validate_spans(clauses, join_pages(parsed.pages).text)
    assert "U5" in clause.uncertainty_flags  # a page break inside the region


def test_page_boundary_blank_line_never_splits_under_v3():
    """Audit F4: the only ``"\\n\\n"`` a uniform PDF's joined text
    contains is the page-break artefact, and the clean-sentence
    guard passes at it — so under v2 a numberless region spanning a
    page break splits there. Under v3 the artefact is not a
    paragraph break: the region stays one clause and carries U5.
    (The genuine paragraph break at a page end is unknowable from
    the text — v3 under-segments conservatively and flags it.)"""
    page1 = [
        ("line", "SERVICE AGREEMENT"),
        ("head", "CONFIDENTIALITY"),
        ("para", CONF_P1),
    ]
    page2 = [("para", CONF_P2)]
    data = make_layout_pdf([page1, page2], para_extra=0.0)
    parsed = parse_document(data, PDF_MIME)
    assert parsed.page_count == 2
    # No layout break is inserted BETWEEN the two paragraphs (uniform
    # pitch on both pages); the only blank lines on page 1 are the
    # heading's own before/after spacing.
    assert parsed.pages[0].text.count("\n\n") == 2
    assert parsed.pages[1].text.count("\n\n") == 0
    v2 = segment_document(parsed.pages, classifier_version=V2)
    assert len(v2) == 2, [(c.clause_number, c.clause_type) for c in v2]
    v3 = segment_document(parsed.pages, classifier_version=NEW)
    assert len(v3) == 1, [(c.clause_number, c.clause_type) for c in v3]
    assert v3[0].clause_type == "confidentiality"
    assert "U5" in v3[0].uncertainty_flags
    validate_spans(v3, join_pages(parsed.pages).text)


def test_docx_behaviour_identical_under_v3():
    """DOCX behaviour is unchanged: the R2 DEV DOCX (one clause per
    blank-line paragraph) produces identical clause rows under v3
    and v2, excluding ``classifier_version`` and the new flags."""
    from docx import Document as DocxDocument

    doc = DocxDocument()
    doc.add_paragraph("SERVICE AGREEMENT")
    doc.add_paragraph("CONFIDENTIALITY")
    doc.add_paragraph(CONF_P1)
    doc.add_paragraph(CONF_P2)
    doc.add_paragraph("PAYMENT")
    doc.add_paragraph(PAY_P1)
    doc.add_paragraph(PAY_P2)
    buf = io.BytesIO()
    doc.save(buf)
    from app.services.extraction import DOCX_MIME

    parsed = parse_document(buf.getvalue(), DOCX_MIME)
    v2 = segment_document(parsed.pages, classifier_version=V2)
    v3 = segment_document(parsed.pages, classifier_version=NEW)
    assert len(v2) == len(v3) == 4
    for a, b in zip(v2, v3, strict=True):
        assert (
            a.start_char,
            a.end_char,
            a.clause_type,
            a.clause_number,
            a.heading,
            a.classification_confidence,
        ) == (
            b.start_char,
            b.end_char,
            b.clause_type,
            b.clause_number,
            b.heading,
            b.classification_confidence,
        )


# ---------------------------------------------------------------------------
# Uncertainty flags (interface for workstream D; docs/m3/28 §5)
# ---------------------------------------------------------------------------


def test_uncertainty_u1_clean_sentence_joints():
    """U1: a region holding clean-sentence single-newline joints may
    contain a merged provision. v2 carries no flags at all."""
    text = (
        "1. Payment\n"
        "The Buyer must pay the fee within 30 days of invoice.\n"
        "The Buyer must pay interest on any late payment."
    )
    v3 = _all(text, NEW)
    assert len(v3) == 1
    assert "U1" in v3[0].uncertainty_flags
    assert _all(text, V2)[0].uncertainty_flags == ()


def test_uncertainty_u3_single_clause_section_with_joints():
    """U3: a section heading whose region is a single clause that
    still holds U1 joints — the frozen failure's shape."""
    text = (
        "SERVICE AGREEMENT\n"
        "CONFIDENTIALITY\n"
        "The Supplier must keep all pricing schedules secret.\n"
        "The Supplier must not share them with any other party."
    )
    clause = _all(text, NEW)[0]
    assert "U1" in clause.uncertainty_flags
    assert "U3" in clause.uncertainty_flags


def test_uncertainty_u6_ambiguous_region_and_u7_weak_line():
    """U6: an ambiguous region (duplicate top-level number) stays
    one clause, type ``other``, low confidence. U7: a weak-boundary
    line inside the region that did not split it."""
    text = (
        "1. Payment\nThe Buyer must pay the fee.\n1. Term\nThis agreement starts on 1 January 2031."
    )
    clause = _all(text, NEW)[0]
    assert clause.ambiguous is True
    assert clause.clause_type == "other"
    assert clause.classification_confidence == "low"
    assert "U6" in clause.uncertainty_flags
    assert "U7" in clause.uncertainty_flags


def test_uncertainty_u7_without_u6_on_trailing_bare_number():
    """U7 without U6: a bare number on the region's LAST line is a
    wrapped sentence fragment, not a failed split — the clause
    keeps its label and confidence, and NEITHER flag fires (the
    segmenter's own rule, docs/m2/01 §4, mirrored by the D
    diagnostic: a weak line only marks a region when more content
    follows it in the same region)."""
    text = "1. Payment\nThe Buyer must pay the fee.\n4."
    clause = _all(text, NEW)[0]
    assert clause.ambiguous is False
    assert clause.clause_type == "payment"
    assert clause.classification_confidence == "high"
    assert "U7" not in clause.uncertainty_flags
    assert "U6" not in clause.uncertainty_flags


def test_uncertainty_u8_other_low_multi_sentence():
    """U8: an ``other``/low clause holding more than one sentence —
    unclassified as well as un-split."""
    text = "1. General\nThis agreement covers general matters. It also covers other matters."
    clause = _all(text, NEW)[0]
    assert clause.clause_type == "other"
    assert clause.classification_confidence == "low"
    assert "U8" in clause.uncertainty_flags


def test_uncertainty_u2_long_region_vs_document_median():
    """U2: a clause at least 3.0x the document's median clause
    (length or sentence count) is flagged; the short clauses are
    not — and U2 is not assessed at all with fewer than 4 clauses
    (the D diagnostic's bar, docs/m3/28 §5)."""
    long_body = (
        "The Supplier must keep the pricing schedules secret and must not share "
        "them with any other party. "
    ) * 6
    text = (
        "1. Payment\nThe Buyer must pay the fee.\n"
        "2. Term\nThis agreement starts on 1 January 2031.\n"
        "3. Delivery\nThe Supplier must deliver the goods on time.\n"
        f"4. Confidentiality\n{long_body}"
    )
    clauses = _all(text, NEW)
    assert len(clauses) == 4
    assert "U2" not in clauses[0].uncertainty_flags
    assert "U2" not in clauses[1].uncertainty_flags
    assert "U2" not in clauses[2].uncertainty_flags
    assert "U2" in clauses[3].uncertainty_flags
    # Same long clause, but only 3 clauses in the document: the
    # median has too few points, so U2 is not assessed.
    short_text = (
        "1. Payment\nThe Buyer must pay the fee.\n"
        "2. Term\nThis agreement starts on 1 January 2031.\n"
        f"3. Confidentiality\n{long_body}"
    )
    assert all("U2" not in c.uncertainty_flags for c in _all(short_text, NEW))


def test_uncertainty_u9_trailing_heading_like_block():
    """U9: a heading-like block that produced no clause and no
    heading — here the duplicate ``1. Term`` line: its number
    repeats the top-level ``1``, so the segmenter drops the
    boundary and the line sits inside the kept-whole region as a
    blank-line block (the region is ambiguous, so it carries U6
    and U7 too — signals overlap by design)."""
    text = (
        "1. Payment\n\n"
        "The Buyer must pay the fee.\n\n"
        "1. Term\n\n"
        "This agreement starts on 1 January 2031."
    )
    clauses = _all(text, NEW)
    assert len(clauses) == 1
    assert "U9" in clauses[0].uncertainty_flags
    assert "U6" in clauses[0].uncertainty_flags
    assert "U7" in clauses[0].uncertainty_flags


def test_uncertainty_u10_same_label_paragraphs_stayed_whole():
    """U10: a numbered region whose clean-sentence continuation
    stayed whole because the guard declined it (same label as the
    first paragraph) — a known conservative merge, not a bug."""
    text = (
        "16. Warranties\n\n"
        "16.1 The Franchisor warrants that the goods will match the description.\n\n"
        "The Franchisor also warrants that the goods will be free from defects."
    )
    clauses = _all(text, NEW)
    assert len(clauses) == 1
    assert clauses[0].clause_type == "warranties"
    assert "U10" in clauses[0].uncertainty_flags


def test_summarize_uncertainty_and_unrecognised_headings():
    """The pure-function interface for workstream D: flag -> clause
    ordinals, and the document-level U4 list of heading-shaped lines
    that produced no boundary. The U4 positive case is a title-case
    line the segmenter declined to split on (previous line ends
    mid-sentence, so the heading guard fails); the first-content
    ALL-CAPS title line is NOT U4 (it is the document title, per
    the D diagnostic)."""
    text = (
        "1. Payment\n"
        "1.1 The Buyer must pay the fee within 30 days of invoice.\n"
        "The Buyer must pay interest on any late payment."
    )
    clauses = _all(text, NEW)
    summary = summarize_uncertainty(clauses)
    assert summary == {"U1": [0]}
    assert summarize_uncertainty(_all(text, V2)) == {}
    u4_text = "1. Payment\nThe Buyer must pay the fee within\nGeneral Notes\n30 days of invoice."
    u4_clauses = _all(u4_text, NEW)
    assert len(u4_clauses) == 1
    assert summarize_uncertainty(u4_clauses) == {}
    joined = join_pages(_pages(u4_text))
    assert unrecognised_heading_lines(joined.text, u4_clauses) == [
        (u4_text.index("General Notes"), "General Notes")
    ]
    # The first-content ALL-CAPS title line is not U4.
    title_text = (
        "SERVICE AGREEMENT\n"
        "1. Payment\n"
        "The Buyer must pay the fee within 30 days of invoice.\n"
        "The Buyer must pay interest on any late payment."
    )
    title_clauses = _all(title_text, NEW)
    assert unrecognised_heading_lines(join_pages(_pages(title_text)).text, title_clauses) == []
    # A clean document has no unrecognised heading lines.
    clean = "1. Payment\nThe Buyer must pay the fee."
    assert unrecognised_heading_lines(join_pages(_pages(clean)).text, _all(clean, NEW)) == []


def _diagnose_flags(text, clauses):
    """Run workstream D's diagnostic over v3 segmentation output and
    return (per-clause flag sets from its evidence, U4 evidence as
    (start_char, detail) pairs). The contract test below compares
    these with the segmenter's own flags."""
    joined = join_pages(_pages(text))
    inputs = [
        ClauseInput(
            ordinal=c.ordinal,
            clause_number=c.clause_number,
            heading=c.heading,
            clause_type=c.clause_type,
            text_content=c.text_content,
            start_char=c.start_char,
            end_char=c.end_char,
            start_page=c.start_page,
            end_page=c.end_page,
            classification_confidence=c.classification_confidence,
            ambiguous=c.ambiguous,
        )
        for c in clauses
    ]
    report = diagnose(joined.text, joined.page_starts, inputs, NEW)
    per_clause = {c.ordinal: set() for c in clauses}
    u4 = []
    for signal in report.signals:
        if signal.signal == "U4":
            u4 = sorted((ev.start_char, ev.detail) for ev in signal.evidence)
            continue
        for ev in signal.evidence:
            if ev.clause_ordinal is not None:
                per_clause[ev.clause_ordinal].add(signal.signal)
    return per_clause, u4


def test_flags_agree_with_diagnostic():
    """Contract test (docs/m3/28 §5): the segmenter's per-clause
    uncertainty flags agree clause-for-clause with workstream D's
    diagnostic recomputed from the same segmentation output, and
    the document-level U4 lists agree too. Four shapes: U1 joints,
    a U2 long clause, a U10 same-label pair, and a U4 declined
    title-case heading."""
    long_body = (
        "The Supplier must keep the pricing schedules secret and must not share "
        "them with any other party. "
    ) * 6
    docs = [
        (
            "1. Payment\n"
            "The Buyer must pay the fee within 30 days of invoice.\n"
            "The Buyer must pay interest on any late payment."
        ),
        (
            "1. Payment\nThe Buyer must pay the fee.\n"
            "2. Term\nThis agreement starts on 1 January 2031.\n"
            "3. Delivery\nThe Supplier must deliver the goods on time.\n"
            f"4. Confidentiality\n{long_body}"
        ),
        (
            "16. Warranties\n\n"
            "16.1 The Franchisor warrants that the goods will match the description.\n\n"
            "The Franchisor also warrants that the goods will be free from defects."
        ),
        ("1. Payment\nThe Buyer must pay the fee within\nGeneral Notes\n30 days of invoice."),
    ]
    for text in docs:
        clauses = _all(text, NEW)
        expected, expected_u4 = _diagnose_flags(text, clauses)
        assert {c.ordinal: set(c.uncertainty_flags) for c in clauses} == expected
        joined = join_pages(_pages(text))
        assert unrecognised_heading_lines(joined.text, clauses) == expected_u4
