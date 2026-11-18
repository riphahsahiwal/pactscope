"""Unit tests for deterministic clause segmentation (M2-A, docs/m2/01).

Pure-function tests only: no database, no network, no I/O. All
fixture text is synthetic.
"""

import pytest

from app.services.extraction import ExtractedPage
from app.services.segmentation import (
    CLASSIFIER_VERSION,
    PAGE_SEPARATOR,
    join_pages,
    segment_document,
    validate_spans,
)


def _pages(*texts: str) -> list[ExtractedPage]:
    return [
        ExtractedPage(page_number=i + 1, text=t, quality="good", char_count=len(t))
        for i, t in enumerate(texts)
    ]


def _joined_text(pages: list[ExtractedPage]) -> str:
    return join_pages(pages).text


def test_join_pages_single_separator_and_offsets():
    """The offset system: pages joined with ONE "\\n", page starts
    recorded exactly (docs/m2/01 §1)."""
    pages = _pages("AAA", "BBB")
    joined = join_pages(pages)
    assert joined.text == "AAA\nBBB"
    assert joined.page_starts == ((1, 0), (2, 4))
    assert joined.page_of(0) == 1
    assert joined.page_of(3) == 1  # the separator belongs to page 1's tail
    assert joined.page_of(4) == 2
    assert PAGE_SEPARATOR == "\n"


def test_docx_single_page_no_separator():
    """A DOCX is one page row: offsets live in the single flowing
    text, no pagination invented."""
    pages = _pages("1. Term\nThis agreement lasts one year.")
    joined = join_pages(pages)
    assert joined.text == pages[0].text
    assert joined.page_starts == ((1, 0),)
    clauses = segment_document(pages)
    assert len(clauses) == 1
    assert clauses[0].start_page == 1 and clauses[0].end_page == 1
    assert clauses[0].text_content == joined.text


def test_numbered_headings_and_subclauses_with_parents():
    """Numbered headings, a 1.1 sub-clause and (a)/(b) markers keep
    their hierarchy via parent ordinals; numbering is preserved."""
    pages = _pages(
        "1. Confidentiality\nEach party shall keep confidential information secret.\n\n"
        "1.1 Exceptions\nDisclosure required by law is permitted.\n"
        "(a) A court order requires disclosure.\n"
        "(b) The information is public.\n\n"
        "2. Term\nThis agreement shall remain in effect for two years."
    )
    clauses = segment_document(pages)
    assert [c.clause_number for c in clauses] == ["1", "1.1", "1.1(a)", "1.1(b)", "2"]
    assert [c.heading for c in clauses] == [
        "Confidentiality",
        "Exceptions",
        "A court order requires disclosure.",
        "The information is public.",
        "Term",
    ]
    assert [c.parent_ordinal for c in clauses] == [None, 0, 1, 1, None]
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "high"  # numbered + keyword
    assert clauses[4].clause_type == "term"
    assert all(c.classifier_version == CLASSIFIER_VERSION for c in clauses)


def test_unnumbered_all_caps_heading():
    """An ALL-CAPS line is an unnumbered heading: medium confidence
    with a keyword match (heading without number). The document's
    first ALL-CAPS line is the title, not a heading — so the
    fixture leads with a title line (docs/m2/02 §3.2)."""
    pages = _pages(
        "TEST AGREEMENT\n\n"
        "CONFIDENTIALITY\nEach party shall keep confidential information secret.\n\n"
        "TERMINATION\nEither party may terminate this agreement on notice."
    )
    clauses = segment_document(pages)
    assert len(clauses) == 2
    assert clauses[0].clause_number is None
    assert clauses[0].heading == "CONFIDENTIALITY"
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[1].clause_type == "termination"
    assert all("TEST AGREEMENT" not in c.text_content for c in clauses)


def test_first_line_all_caps_is_title_not_heading():
    """The document's first ALL-CAPS line is the title, not a
    section heading: it produces no clause of its own, and the
    section heading attaches to the first sub-clause under it."""
    pages = _pages(
        "MUTUAL NON-DISCLOSURE AGREEMENT\n\nBetween A and B.\n\n"
        '1. Definitions\n1.1 "Confidential Information" means data marked confidential.'
    )
    clauses = segment_document(pages)
    assert len(clauses) == 1
    assert clauses[0].clause_number == "1.1"
    assert clauses[0].heading == "Definitions"
    assert clauses[0].clause_type == "definitions"
    assert all("MUTUAL NON-DISCLOSURE" not in c.text_content for c in clauses)


def test_multiline_clause_and_table_content_stays_in_clause():
    """A clause spans many lines; a flattened table stays in its
    containing clause (docs/m1/06 §2.4) — no table-aware split."""
    pages = _pages(
        "1. Payment Terms\nThe buyer shall pay the price set out below.\n"
        "Item | Price\nWidgets | 100\nGadgets | 200\n"
        "Payment is due within thirty days of the invoice date.\n"
        "Late payment bears interest."
    )
    clauses = segment_document(pages)
    assert len(clauses) == 1
    assert "Widgets | 100" in clauses[0].text_content
    assert clauses[0].text_content.endswith("Late payment bears interest.")
    assert clauses[0].clause_type == "payment"


def test_clause_spanning_multiple_pages():
    """A clause starting on page 1 and continuing on page 2 records
    start_page 1 / end_page 2, and its text is the exact slice of
    the concatenated text."""
    pages = _pages(
        "1. Liability Cap\nThe aggregate liability of either party shall not exceed",
        "the fees paid in the twelve months before the claim.\n\n2. Term\nOne year.",
    )
    joined = _joined_text(pages)
    clauses = segment_document(pages)
    assert len(clauses) == 2
    first = clauses[0]
    assert first.start_page == 1 and first.end_page == 2
    assert first.text_content == joined[first.start_char : first.end_char]
    assert "shall not exceed" in first.text_content
    assert "twelve months" in first.text_content
    assert first.clause_type == "liability_cap"
    assert clauses[1].clause_number == "2"
    assert clauses[1].start_page == 2 and clauses[1].end_page == 2


def test_preamble_before_first_heading():
    """Text before the first heading (title, parties, recitals) is
    preamble, not a clause — it is dropped, not emitted
    (docs/m2/02 §3.2). Only the headed clause survives."""
    pages = _pages(
        "This agreement is made between two synthetic parties.\n\n"
        "1. Term\nThis agreement shall remain in effect for one year."
    )
    clauses = segment_document(pages)
    assert len(clauses) == 1
    assert clauses[0].clause_number == "1"
    assert clauses[0].heading == "Term"
    assert clauses[0].clause_type == "term"
    assert "synthetic parties" not in clauses[0].text_content


def test_bare_number_at_region_end_is_wrapped_text():
    """A bare number on the last line of a clause region is a
    wrapped sentence fragment ("... in the case of clause\\n4."),
    not a failed split attempt — the clause keeps its keyword
    label instead of being forced to other/low."""
    pages = _pages(
        "5. Survival\n5.1 The duties in clauses 2 and 4 continue after this "
        "Agreement ends, for three years in the case of clause 2 and for six "
        "months in the case of clause\n4.\n\n"
        "6. Liability\n6.1 Liability is capped at the fees paid."
    )
    clauses = segment_document(pages)
    assert len(clauses) == 2
    assert clauses[0].clause_number == "5.1"
    assert clauses[0].clause_type == "survival"
    assert clauses[0].classification_confidence == "high"
    assert clauses[0].ambiguous is False


def test_no_headings_single_clause_keyword_only_medium():
    """No headings at all: one clause covering the whole document.
    A keyword match with no heading is medium confidence."""
    pages = _pages(
        "Each party shall keep all confidential information secret "
        "and shall not disclose it to any other person."
    )
    clauses = segment_document(pages)
    assert len(clauses) == 1
    assert clauses[0].clause_number is None
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].text_content == _joined_text(pages)


def test_ambiguous_duplicate_number_not_split():
    """A repeated top-level number is ambiguous: do NOT split — one
    clause, low confidence, type ``other`` (docs/m2/01 §4)."""
    pages = _pages(
        "1. Confidentiality\nEach party shall keep information secret.\n\n"
        "1. Confidentiality\nThe same heading appears again with a duplicate number."
    )
    clauses = segment_document(pages)
    assert len(clauses) == 1
    assert clauses[0].ambiguous is True
    assert clauses[0].clause_type == "other"
    assert clauses[0].classification_confidence == "low"


def test_ambiguous_bare_number_line_not_split():
    """A bare number line ("2.") is a failed split attempt: the
    region stays whole as one low-confidence ``other`` clause."""
    pages = _pages("Some introductory text with no clear heading.\n2.\nMore text follows here.")
    clauses = segment_document(pages)
    assert len(clauses) == 1
    assert clauses[0].ambiguous is True
    assert clauses[0].clause_type == "other"
    assert clauses[0].classification_confidence == "low"


def test_lowercase_numbered_line_is_body_not_boundary():
    """A numbered line whose text starts lowercase ("1. the parties
    agree ...") is body text, not a heading — no split."""
    pages = _pages("Preamble text here.\n1. the parties agree to proceed.\nMore body text.")
    clauses = segment_document(pages)
    assert len(clauses) == 1
    assert clauses[0].clause_number is None


def test_classification_keyword_matrix():
    """Each taxonomy type is reachable by its keywords; an unmatched
    clause is ``other`` with low confidence."""
    cases = [
        ("1. Definitions\n'Services' means the work described here.", "definitions"),
        ("1. Termination\nEither party may terminate on thirty days notice.", "termination"),
        ("1. Renewal\nThis agreement shall automatically renew each year.", "renewal"),
        ("1. Payment\nThe buyer shall pay each invoice within thirty days.", "payment"),
        ("1. Warranties\nThe supplier warrants the goods conform to specification.", "warranties"),
        ("1. Indemnity\nEach party shall indemnify the other against losses.", "indemnity"),
        ("1. Intellectual Property\nAll intellectual property remains with its owner.", "ip"),
        ("1. Dispute Resolution\nDisputes shall be resolved by arbitration.", "dispute_resolution"),
        ("1. Assignment\nNeither party may assign its rights without consent.", "assignment"),
        ("1. Force Majeure\nNeither party is liable for force majeure events.", "force_majeure"),
        (
            "1. Data Protection\nPersonal data shall be handled under data protection law.",
            "data_protection",
        ),
        ("1. Notices\nNotices shall be sent in writing to the addresses given.", "notices"),
        (
            "1. Entire Agreement\nThis is the entire agreement between the parties.",
            "entire_agreement",
        ),
        ("1. Survival\nThese duties survive termination of the agreement.", "survival"),
        ("1. Miscellaneous\nThe parties acknowledge the recitals above.", "other"),
    ]
    for text, expected in cases:
        clauses = segment_document(_pages(text))
        assert len(clauses) == 1, text
        assert clauses[0].clause_type == expected, text
        if expected == "other":
            assert clauses[0].classification_confidence == "low", text
        else:
            assert clauses[0].classification_confidence == "high", text


def test_numbered_heading_without_keyword_is_low_other():
    """A numbered heading with no keyword match is low confidence
    and ``other`` — the segmenter never forces a label."""
    clauses = segment_document(_pages("1. Recitals\nThe parties acknowledge the background above."))
    assert len(clauses) == 1
    assert clauses[0].clause_type == "other"
    assert clauses[0].classification_confidence == "low"


def test_determinism_run_twice_identical():
    """Same input + same pipeline version → identical clauses."""
    pages = _pages(
        "1. Confidentiality\nKeep it secret.\n\n1.1 Exceptions\nAs required by law.\n\n"
        "2. Governing Law\nThe laws of Pakistan shall apply."
    )
    first = segment_document(pages)
    second = segment_document(pages)
    assert first == second
    assert [c.ordinal for c in first] == [0, 1, 2]


def test_empty_document_no_clauses():
    """Empty / whitespace-only text produces no clauses."""
    assert segment_document(_pages("")) == []
    assert segment_document(_pages("   \n\n  ")) == []
    assert segment_document([]) == []


def test_every_span_reconstructs_exact_text():
    """Every stored span reconstructs its exact supporting text
    (the evidence invariant) on a multi-page, multi-clause doc."""
    pages = _pages(
        "1. Confidentiality\nSecret stuff here.\n\n2. Term\nOne year.\n",
        "3. Payment\nPay within thirty days.\n\n4. Notices\nWrite to us.",
    )
    joined = _joined_text(pages)
    clauses = segment_document(pages)
    assert len(clauses) == 4
    validate_spans(clauses, joined)
    for clause in clauses:
        assert joined[clause.start_char : clause.end_char] == clause.text_content
    # Ordinals are dense and in document order.
    assert [c.ordinal for c in clauses] == [0, 1, 2, 3]
    # Spans do not overlap and are in order.
    for prev, cur in zip(clauses, clauses[1:], strict=False):
        assert prev.end_char <= cur.start_char


def test_validate_spans_rejects_bad_spans():
    """validate_spans fails closed: reversed span, out-of-range
    span, and text that does not match its span are all rejected."""
    pages = _pages("1. Term\nOne year.")
    clauses = segment_document(pages)
    joined = _joined_text(pages)
    validate_spans(clauses, joined)
    bad = clauses[0]
    with pytest.raises(ValueError):
        validate_spans([bad.__class__(**{**bad.__dict__, "start_char": 5, "end_char": 2})], joined)
    with pytest.raises(ValueError):
        validate_spans([bad.__class__(**{**bad.__dict__, "end_char": len(joined) + 10})], joined)
    with pytest.raises(ValueError):
        validate_spans(
            [bad.__class__(**{**bad.__dict__, "text_content": "fabricated text"})], joined
        )
