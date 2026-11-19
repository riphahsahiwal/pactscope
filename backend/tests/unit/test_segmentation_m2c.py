"""Unit tests for deterministic clause segmentation, m2c-rules-1
(docs/m2/01 §14, docs/m2/08 §2).

Pure-function tests only: no database, no network, no I/O. All
fixture text is synthetic, modelled on the DEV / M2-B evidence
that motivated each rule (never on the m2c-eval-1 TEST split).

The frozen ``m2a-rules-2`` behaviour is pinned alongside the new
rules: every new-rules test also asserts what the old version does
on the same input, so a change to the frozen path fails loudly.
"""

import pytest

from app.services.extraction import ExtractedPage
from app.services.segmentation import (
    _KEYWORD_PATTERNS_V1,
    ACTIVE_CLASSIFIER_VERSION,
    CLASSIFIER_VERSION,
    _classify,
    join_pages,
    segment_document,
    validate_spans,
)

NEW = ACTIVE_CLASSIFIER_VERSION
OLD = CLASSIFIER_VERSION


def _pages(*texts: str) -> list[ExtractedPage]:
    return [
        ExtractedPage(page_number=i + 1, text=t, quality="good", char_count=len(t))
        for i, t in enumerate(texts)
    ]


def _joined_text(pages: list[ExtractedPage]) -> str:
    return join_pages(pages).text


# --- version plumbing -------------------------------------------------


def test_unknown_classifier_version_rejected():
    with pytest.raises(ValueError):
        segment_document(_pages("1. Term\nOne year."), classifier_version="m9-rules-9")


def test_default_is_frozen_old_version():
    """The ``segment_document`` default stays ``m2a-rules-2`` so the
    existing evaluation harnesses keep measuring the frozen baseline
    unchanged; the production service passes ``m2c-rules-1``
    explicitly (docs/m2/01 §14)."""
    pages = _pages('A. Definitions\nA.1 "Widget" means a thing.\n\nB. Fees\nB.1 Pay the fee.')
    old_default = segment_document(pages)
    old_explicit = segment_document(pages, classifier_version=OLD)
    assert old_default == old_explicit
    assert all(c.classifier_version == OLD for c in old_default)
    # The old rules see no lettered boundary: one whole-document clause.
    assert len(old_default) == 1
    new = segment_document(pages, classifier_version=NEW)
    assert [c.clause_number for c in new] == ["A.1", "B.1"]
    assert all(c.classifier_version == NEW for c in new)


# --- lettered headings -------------------------------------------------


def test_lettered_upper_sections_and_subclauses():
    """Franchise-shaped DEV evidence: ``A.`` sections, ``A.1``
    sub-clauses, a section-body clause (``B.``), and ``B.1(a)``."""
    pages = _pages(
        "FRANCHISE AGREEMENT\n\n"
        "A. Definitions\n"
        'A.1 "Franchise System" means the system for operating a coffee house.\n'
        'A.2 "Territory" means the suburb of Katoomba.\n\n'
        "B. Grant of Franchise\n"
        "B. The Franchisor grants the Franchisee the right to operate a coffee house "
        "in the Territory under the Harbour City name and trade marks.\n"
        "B.1 The Franchisee must use the Harbour City trade marks only in connection "
        "with the Katoomba store.\n"
        "B.1(a) The Franchisee must display the trade marks on the storefront.\n\n"
        "C. Fees\n"
        "C.1 The Franchisee must pay an initial franchise fee of eighty-five thousand dollars."
    )
    clauses = segment_document(pages, classifier_version=NEW)
    assert [c.clause_number for c in clauses] == ["A.1", "A.2", "B", "B.1", "B.1(a)", "C.1"]
    assert [c.heading for c in clauses] == [
        "Definitions",
        None,
        "Grant of Franchise",
        "The Franchisee must use the Harbour City trade marks only in connection "
        "with the Katoomba store.",
        "The Franchisee must display the trade marks on the storefront.",
        "Fees",
    ]
    assert [c.parent_ordinal for c in clauses] == [None, None, None, 2, 3, None]
    assert clauses[2].text_content.startswith("B. Grant of Franchise\nB. The Franchisor grants")
    assert clauses[0].clause_type == "definitions"
    assert clauses[2].clause_type == "ip"  # "trade marks" is the ip signal
    assert clauses[5].clause_type == "payment"
    assert all(c.classification_confidence == "high" for c in clauses)
    validate_spans(clauses, _joined_text(pages))


def test_lettered_lower_sections():
    """Lowercase lettered sections (``a.`` / ``a.1``): a short title
    after the letter is a section heading; a body sentence after a
    lowercase letter stays a list marker (old behaviour)."""
    pages = _pages(
        "SPONSORSHIP AGREEMENT\n\n"
        "a. Definitions\n"
        'a.1 "Event" means the Coastline Trail Festival.\n'
        'a.2 "Sponsorship Rights" means the rights set out in clause b.2.\n\n'
        "b. Sponsorship Fee and Rights\n"
        "b.1 The Sponsor must pay the Organiser a sponsorship fee of one hundred thousand dollars."
    )
    clauses = segment_document(pages, classifier_version=NEW)
    assert [c.clause_number for c in clauses] == ["a.1", "a.2", "b.1"]
    assert clauses[0].heading == "Definitions"
    assert clauses[2].heading == "Sponsorship Fee and Rights"
    assert clauses[2].clause_type == "payment"
    validate_spans(clauses, _joined_text(pages))


def test_lowercase_letter_body_sentence_is_marker_not_section():
    """``a.`` followed by a body sentence is a sub-clause marker
    under the preceding clause (frozen behaviour, kept in v1)."""
    pages = _pages(
        "1. Confidentiality\nEach party shall keep confidential information secret.\n"
        "a. A court order requires disclosure.\n"
        "b. The information is public.\n"
    )
    clauses = segment_document(pages, classifier_version=NEW)
    assert [c.clause_number for c in clauses] == ["1", "1a.", "1b."]
    assert [c.parent_ordinal for c in clauses] == [None, 0, 0]
    old = segment_document(pages, classifier_version=OLD)
    assert [c.clause_number for c in old] == [c.clause_number for c in clauses]


# --- title-case unnumbered headings ------------------------------------


def test_title_case_unnumbered_headings_docx():
    """SaaS-shaped DEV evidence: title-case headings on their own
    lines, DOCX blank-line paragraph gaps, plus the ambiguous
    General Notes clause (``other``/low — a correct abstention)."""
    pages = _pages(
        "SOFTWARE AS A SERVICE SUBSCRIPTION AGREEMENT\n\n"
        "Between Sydney Harbour Software Pty Ltd and Melbourne Retail Group Pty Ltd.\n\n"
        "This Agreement is made on 3 April 2028 between the Provider and the Customer.\n\n"
        "Service Description\n\n"
        "The Provider must make the HarbourStock platform available to the Customer "
        "over the internet from the start date, and must provide online help.\n\n"
        "Subscription Fees\n\n"
        "The Customer must pay a subscription fee of four thousand two hundred "
        "dollars per month.\n\n"
        "Term\n\n"
        "This Agreement starts on the date it is signed and continues for twelve months.\n\n"
        "General Notes\n\n"
        "General notes: the parties will speak each month while this Agreement runs.\n\n"
        "Governing Law\n\n"
        "This Agreement is governed by the laws of New South Wales.\n\n"
        "Signed for Sydney Harbour Software Pty Ltd: ________________________ Date: __________\n"
    )
    clauses = segment_document(pages, classifier_version=NEW)
    assert [c.heading for c in clauses] == [
        "Service Description",
        "Subscription Fees",
        "Term",
        "General Notes",
        "Governing Law",
    ]
    assert [c.clause_type for c in clauses] == [
        "delivery",
        "payment",
        "term",
        "other",
        "governing_law",
    ]
    assert clauses[3].classification_confidence == "low"
    assert all(c.clause_number is None for c in clauses)
    assert all(c.classification_confidence == "medium" for c in clauses[:3])
    assert all("Signed for" not in c.text_content for c in clauses)
    validate_spans(clauses, _joined_text(pages))


def test_title_case_heading_old_version_drops_preamble_sections():
    """Frozen behaviour, pinned: with no numbered anchor the
    unnumbered sections are dropped as preamble (the SaaS baseline
    shape) — only the numbered closing clauses survive."""
    pages = _pages(
        "SOFTWARE AS A SERVICE SUBSCRIPTION AGREEMENT\n\n"
        "Service Description\n\n"
        "The Provider must make the platform available.\n\n"
        "Clause 1: General Provisions\n\n"
        "1.1 Neither party may assign its rights without consent.\n"
    )
    old = segment_document(pages, classifier_version=OLD)
    assert len(old) == 1
    assert old[0].clause_number == "1.1"
    new = segment_document(pages, classifier_version=NEW)
    assert len(new) == 2
    assert new[0].heading == "Service Description"
    assert new[0].clause_type == "delivery"


def test_wrapped_title_like_line_is_not_a_heading():
    """A wrapped body line that merely looks title-case (a short
    fragment after a mid-sentence line, e.g. ``Schedule 1``) is
    body text, not a heading — the previous-line guard blocks it."""
    pages = _pages(
        "1. Definitions\n"
        '1.1 "Territory" means the suburb of Katoomba and the surrounding area within a '
        "radius of five kilometres from the Katoomba store, as shown on the map in\n"
        "Schedule 1.\n\n"
        "2. Term\nThis Agreement starts on the date it is signed."
    )
    clauses = segment_document(pages, classifier_version=NEW)
    assert [c.clause_number for c in clauses] == ["1.1", "2"]
    assert all("Schedule 1" not in (c.heading or "") for c in clauses)


def test_table_rows_are_not_title_case_headings():
    """Flattened table rows (``|`` separators) never become headings."""
    pages = _pages(
        "1. Fees\n"
        "1.1 The Franchisee must pay the fee in the instalments set out below.\n"
        "Instalment | Amount (AUD) | Due date\n"
        "First instalment | 45,000 | 1 April 2028\n\n"
        "2. Term\nThis Agreement starts on the date it is signed."
    )
    clauses = segment_document(pages, classifier_version=NEW)
    assert [c.clause_number for c in clauses] == ["1.1", "2"]


# --- section-body clauses ------------------------------------------------


def test_section_body_clause_attaches_heading():
    """Research Article 4 shape (DEV): the section heading line and
    the section-body line share one top-level number. The body line
    is a clause (not a duplicate-number ambiguity), the heading
    attaches to it, and the label comes from the body — the frozen
    rule forced this region to ``other``/low."""
    pages = _pages(
        "RESEARCH COLLABORATION AGREEMENT\n\n"
        "Article 4: Sharing and Confidentiality\n"
        "Article 4 The parties must keep each other's unpublished research data\n"
        "confidential, must share results with each other promptly, and must not\n"
        "publish any joint result without first giving the other party thirty days to review it.\n"
        "Article 4.1 Where the research involves personal data about study participants, "
        "each party must handle that data only as the ethics approval requires.\n"
        "Article 4.2 For twelve months after this Agreement ends, neither party may "
        "employ any researcher who worked on the research program for the other party.\n"
    )
    new = segment_document(pages, classifier_version=NEW)
    assert [c.clause_number for c in new] == ["4", "4.1", "4.2"]
    assert new[0].heading == "Sharing and Confidentiality"
    assert new[0].clause_type == "confidentiality"
    assert new[0].classification_confidence == "high"
    assert new[0].ambiguous is False
    assert new[1].clause_type == "data_protection"
    assert new[2].clause_type == "non_solicitation"  # "may employ any researcher"
    assert [c.parent_ordinal for c in new] == [None, 0, 0]
    old = segment_document(pages, classifier_version=OLD)
    # Old rules: the duplicate top number forces the Article 4
    # region to ``other``/low and the sub-clauses keep their own
    # (inherited) labels -- the heading + body never form one
    # correct clause.
    assert len(old) == 3
    assert old[0].clause_type == "other"
    assert old[0].classification_confidence == "low"
    validate_spans(new, _joined_text(pages))


def test_genuine_duplicate_number_still_ambiguous_in_v1():
    """A repeated top-level number that is NOT a section-body
    continuation stays ambiguous in v1 (frozen behaviour kept)."""
    pages = _pages(
        "1. Confidentiality\nEach party shall keep information secret.\n\n"
        "1. Confidentiality\nThe same heading appears again with a duplicate number."
    )
    clauses = segment_document(pages, classifier_version=NEW)
    assert len(clauses) == 1
    assert clauses[0].ambiguous is True
    assert clauses[0].clause_type == "other"
    assert clauses[0].classification_confidence == "low"


# --- DOCX long single-line sub-clauses ------------------------------------


def test_docx_long_single_line_subclause_splits_in_v1():
    """Manufacturing §4/§5 DEV evidence, diagnosed: DOCX flowing
    text puts a whole clause body on ONE line, so a long single
    sentence (>200 chars, no sentence break) tripped the frozen
    length-cap rejection and merged the sub-clauses. In v1 the
    boundary is detected; in v0 it is not."""
    body41 = (
        "4.1 The Manufacturer warrants that the Components will conform to the "
        "Specifications, will be of satisfactory quality, and will be free from defects "
        "in materials and workmanship for twelve months from delivery."
    )
    body42 = (
        "4.2 If any Component does not conform to the Specifications, the Manufacturer "
        "must repair or replace it at no charge within twenty working days after the "
        "Customer notifies the defect, or refund the price paid for that Component."
    )
    assert len(body41) > 200 and len(body42) > 200
    pages = _pages(
        "MANUFACTURING AND SUPPLY AGREEMENT\n\n"
        "4 Quality and Inspection\n\n" + body41 + "\n\n" + body42 + "\n\n"
        "5 Liability\n\n"
        "5.1 Each party's total liability is limited to the price paid."
    )
    new = segment_document(pages, classifier_version=NEW)
    assert [c.clause_number for c in new] == ["4.1", "4.2", "5.1"]
    assert new[0].heading == "Quality and Inspection"
    assert new[0].clause_type == "warranties"
    assert new[1].clause_type == "warranties"  # inherits from sibling 4.1
    old = segment_document(pages, classifier_version=OLD)
    assert [c.clause_number for c in old] == ["4", "5.1"]
    validate_spans(new, _joined_text(pages))


# --- parent resolution and inheritance --------------------------------------


def test_parent_is_same_section_only():
    """A depth-2 clause's parent must be in its own section: the
    frozen stack made the unnumbered SERVICES clause the parent of
    every later depth-2 clause (and parent-first inheritance then
    handed 2.2 the SERVICES delivery label)."""
    pages = _pages(
        "CLEANING SERVICES AGREEMENT\n\n"
        "SERVICES\nThe Supplier shall provide the cleaning services described in Schedule 1.\n\n"
        "1. FEES AND PAYMENT\n1.1 The Customer shall pay the fees in Schedule 2.\n\n"
        "2. CONFIDENTIALITY\n"
        "2.1 Each party shall keep the other party's confidential information "
        "strictly confidential.\n"
        "2.2 The duty in clause 2.1 continues for two years after this Agreement ends.\n"
    )
    clauses = segment_document(pages, classifier_version=NEW)
    assert [c.clause_number for c in clauses] == [None, "1.1", "2.1", "2.2"]
    assert [c.parent_ordinal for c in clauses] == [None, None, None, None]
    assert clauses[3].clause_type == "confidentiality"  # inherits from sibling 2.1
    assert clauses[3].classification_confidence == "medium"
    old = segment_document(pages, classifier_version=OLD)
    assert [c.parent_ordinal for c in old] == [None, 0, 0, 0]


def test_parent_first_inheritance_prefers_parent_over_sibling():
    """A no-keyword sub-clause inherits from its section-body parent,
    not from a previous sibling with a different label."""
    pages = _pages(
        "Article 4: Sharing and Confidentiality\n"
        "Article 4 The parties must keep each other's unpublished research data confidential.\n"
        "Article 4.1 Where the research involves personal data, each party must handle "
        "that data only as the ethics approval requires.\n"
        "Article 4.2 The duties in this Article bind the parties and their group companies.\n"
    )
    clauses = segment_document(pages, classifier_version=NEW)
    assert clauses[2].clause_type == "confidentiality"  # parent Article 4, not sibling 4.1
    assert clauses[2].classification_confidence == "medium"


# --- keyword fixes (DEV / m2b evidence) --------------------------------------


def test_keyword_fixes_v1():
    """Each keyword change, with the DEV/m2b clause shape that
    motivated it (docs/m2/08 §2). The scorer's default stays the
    frozen rules; v1 patterns are passed explicitly."""
    cases = [
        # "must pay" — research 3.1, franchise C.2, licence 3.1.
        (
            "Funding",
            "Article 3.1 The Partner must pay the Institute a total of four hundred "
            "thousand dollars.",
            "payment",
        ),
        # "bear interest" — M2-B supply 3.2 / licence 3.2 / manufacturing 3.2.
        (
            "Price and Payment",
            "3.2 Amounts overdue bear interest at two per cent per month, and the Seller "
            "may suspend further deliveries.",
            "payment",
        ),
        # "carry out" — research 2.1's only delivery signal.
        (
            "Research Program",
            "Article 2.1 The Institute must carry out the research program described "
            "in Schedule 1.",
            "delivery",
        ),
        # "belong" — research 2.2's only ip signal.
        (
            None,
            "Article 2.2 The Project Results belong jointly to the parties in equal shares.",
            "ip",
        ),
        # "publish" — research 5.1.
        (
            "Publication",
            "Article 5.1 Each party may publish the Project Results in academic journals.",
            "ip",
        ),
        # "employ" — research 4.2 / consult G.1 non-solicitation.
        (
            None,
            "Article 4.2 Neither party may employ any researcher who worked on the "
            "research program.",
            "non_solicitation",
        ),
        # "trade mark" — franchise grant clauses / reseller 2.1.
        (
            "Grant of Franchise",
            "B. The Franchisor grants the right to operate under the Harbour City "
            "name and trade marks.",
            "ip",
        ),
        # "warrants that" — manufacturing 4.1 (beats the trailing "from delivery").
        (
            "Quality and Inspection",
            "4.1 The Manufacturer warrants that the Components will conform to the Specifications, "
            "and will be free from defects for twelve months from delivery.",
            "warranties",
        ),
        # "install" — licence 4.2's only delivery signal.
        (
            None,
            "Article 4.2 The Licensor shall install the Licensed Software on the Licensee's "
            "servers by remote connection.",
            "delivery",
        ),
        # "fault" — support Service Levels (after the "provide" fix).
        (
            "Service Levels",
            "The Provider shall answer support calls within fifteen minutes, shall fix critical "
            "faults within four hours, and shall send a monthly report of every fault raised.",
            "delivery",
        ),
        # "delivered by hand" — M2-B reseller 11.4 notices.
        (
            None,
            "11.4 Any notice must be in writing and sent by email, or delivered by hand to its "
            "registered office.",
            "notices",
        ),
    ]
    for heading, body, expected in cases:
        label, _score = _classify(heading, body, _KEYWORD_PATTERNS_V1)
        assert label == expected, (heading, body, label)


def test_provider_and_provided_do_not_score_delivery_v1():
    """The defined party term "Provider" and the "provided that"
    conjunction must not score delivery in v1 (frozen stems did)."""
    # "The Provider must keep the platform available" scores via "availab", not "provide".
    label, _ = _classify(
        "Service Availability",
        "The Provider must keep the platform available for at least ninety-nine "
        "per cent of each month.",
        _KEYWORD_PATTERNS_V1,
    )
    assert label == "delivery"
    # A force-majeure clause whose only delivery hit was "provided" now scores force_majeure.
    label, _ = _classify(
        "General",
        "7.1 Neither party is liable for a failure to perform caused by an event outside "
        "its reasonable control, provided it notifies the other party promptly.",
        _KEYWORD_PATTERNS_V1,
    )
    assert label == "force_majeure"
    # ... while the genuine verb still scores delivery.
    label, _ = _classify(
        "Services",
        "1.2 The Supplier shall provide a named account manager and shall give "
        "thirty days' notice of any change.",
        _KEYWORD_PATTERNS_V1,
    )
    assert label == "delivery"


def test_licensed_defined_term_does_not_score_ip_v1():
    """Whole-word "licence"/"license": "Licensed Software" (a defined
    term in nearly every licence clause) must not score ip by itself."""
    label, score = _classify(
        None,
        "Article 4.1 The Licensee may test the Licensed Software for fourteen days after delivery.",
        _KEYWORD_PATTERNS_V1,
    )
    assert label == "delivery"
    assert score == 1
    # The genuine grant word still scores.
    label, _ = _classify(
        None,
        "2.1 The Vendor grants the Reseller a non-exclusive licence to sell the Terminals.",
        _KEYWORD_PATTERNS_V1,
    )
    assert label == "ip"


def test_every_span_reconstructs_exact_text_v1():
    """The evidence invariant holds for the new rules on a mixed
    lettered + title-case + numbered document."""
    pages = _pages(
        "FRANCHISE AGREEMENT\n\n"
        "A. Definitions\n"
        'A.1 "Territory" means the suburb of Katoomba.\n\n'
        "Service Description\n\n"
        "The Provider must make the platform available to the Customer.\n\n"
        "1. Term\nThis Agreement starts on the date it is signed and continues for ten years."
    )
    clauses = segment_document(pages, classifier_version=NEW)
    joined = _joined_text(pages)
    validate_spans(clauses, joined)
    assert [c.clause_number for c in clauses] == ["A.1", None, "1"]
    for prev, cur in zip(clauses, clauses[1:], strict=False):
        assert prev.end_char <= cur.start_char


def test_determinism_run_twice_identical_v1():
    pages = _pages(
        'A. Definitions\nA.1 "Widget" means a thing.\n\n'
        "B. Fees\nB.1 The Buyer must pay the fee within thirty days."
    )
    assert segment_document(pages, classifier_version=NEW) == segment_document(
        pages, classifier_version=NEW
    )
