"""Unit tests for the heading/body interface (M3-B-R1, ``m3b-rules-2``).

Two parts:

- Rule-level regression tests: synthetic clause fixtures reproducing
  the six failing shapes of ``docs/m3/14`` §6.5 (a renewal phrase
  split across the heading/operative boundary, a whole clause stored
  as its heading, a notice phrase in the heading, "fails to pay" in
  the heading, a licence grant in the heading, a forum phrase in the
  heading). Each asserts the rule fires on the fixed interface.
  Red-green: each FAILED on the old strip interface (the rule
  abstained A-02 because the trigger text was deleted) and passes
  on the new one. Fixtures are invented synthetic wordings with the
  same structural shape — no evaluation-corpus text is copied.
- Interface unit tests for :mod:`app.services.risk_text`:
  the title test and the operative-text construction, including the
  guard that a genuine title heading is still stripped and never
  creates a candidate on its own.

Pure-function tests only: no database, no network, no I/O. Clauses
are duck-typed ``SimpleNamespace`` fakes carrying exactly the
attributes the engine reads — never ORM rows.
"""

import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.services.risk_rules import evaluate_rules
from app.services.risk_text import is_title_heading, operative_text

DOC_VERSION = uuid.UUID("22222222-2222-4222-8222-222222222222")
CLASSIFIER = "m2c-rules-1"

_counter = [0]


def _clause(
    clause_type: str,
    text: str,
    *,
    confidence: str = "high",
    secondary: str | None = None,
    number: str | None = None,
    heading: str | None = None,
    ordinal: int | None = None,
) -> SimpleNamespace:
    _counter[0] += 1
    index = _counter[0] if ordinal is None else ordinal
    return SimpleNamespace(
        id=uuid.uuid4(),
        clause_type=clause_type,
        classification_confidence=confidence,
        secondary_candidate=secondary,
        text_content=text,
        start_char=index * 1000,
        end_char=index * 1000 + len(text),
        start_page=1,
        end_page=1,
        parent_clause_id=None,
        ordinal=index,
        clause_number=number,
        heading=heading,
    )


def _run(clauses: list[Any]) -> Any:
    return evaluate_rules(
        clauses,
        [SimpleNamespace(page_number=1, extraction_quality="good")],
        document_version_id=DOC_VERSION,
        classifier_version=CLASSIFIER,
    )


def _categories(result: Any) -> set[str]:
    return {c.category for c in result.candidates}


# ---------------------------------------------------------------------------
# Rule-level regression tests — the six §6.5 shapes (synthetic wording)
# ---------------------------------------------------------------------------


def test_split_renewal_phrase_across_heading_boundary_fires():
    """PDF shape: the heading is the clause's first line and the line
    break falls mid-phrase ("shall renew" | "automatically"), so the
    contiguous renewal phrase exists only in the full text."""
    clause = _clause(
        "renewal",
        "3.2 At the end of the two-year period, this Agreement shall renew\n"
        "automatically for further periods of one year each.",
        heading="At the end of the two-year period, this Agreement shall renew",
        number="3.2",
    )
    result = _run([clause])
    assert "auto_renewal" in _categories(result)


def test_whole_clause_as_heading_fires():
    """DOCX shape: the whole single-line sub-clause is stored as the
    heading and the operative text is just the sub-clause number."""
    sentence = (
        "At the end of the two-year period, this Agreement shall renew "
        "automatically for further periods of one year each."
    )
    clause = _clause(
        "renewal",
        f"9.3 {sentence}",
        heading=sentence,
        number="9.3",
    )
    result = _run([clause])
    assert "auto_renewal" in _categories(result)


def test_notice_phrase_in_heading_fires():
    """The opt-out notice phrase sits in the stored heading while its
    tail sits in the operative text; the full text states a renewal
    with a short opt-out, so an auto-renewal candidate must fire
    (which rule fires — -01 on the unrecognised "days'" opt-out, or
    -02 once the opt-out pattern is fixed — is workstream C's
    business; the category assertion is robust to that fix)."""
    clause = _clause(
        "renewal",
        "4.2 At the end of the two-year period, this Agreement shall renew "
        "automatically for further periods of one year each, unless either "
        "Party gives 20 days'\n"
        "written notice before the renewal date that it does not wish to renew.",
        heading=(
            "At the end of the two-year period, this Agreement shall renew "
            "automatically for further periods of one year each, unless either "
            "Party gives 20 days'"
        ),
        number="4.2",
    )
    result = _run([clause])
    assert "auto_renewal" in _categories(result)


def test_fails_to_pay_in_heading_fires():
    """The late-payment phrase sits in the stored heading; the
    operative text states no consequence, so payment_terms-02 fires
    on the full text."""
    clause = _clause(
        "payment",
        "6.2 If the Customer fails to pay an instalment, the Service Provider shall\n"
        "send a reminder to the Customer.",
        heading="If the Customer fails to pay an instalment, the Service Provider shall",
        number="6.2",
    )
    result = _run([clause])
    assert "payment_terms" in _categories(result)


def test_licence_grant_in_heading_fires():
    """The licence-grant phrase sits in the stored heading; the
    operative text states no scope, so ip_ownership-02 fires on the
    full text."""
    clause = _clause(
        "ip",
        "9.2 The Provider grants the Customer a licence to use the scheduling reports\n"
        "produced under this Agreement.",
        heading="The Provider grants the Customer a licence to use the scheduling reports",
        number="9.2",
    )
    result = _run([clause])
    assert "ip_ownership" in _categories(result)


def test_ownership_phrase_in_heading_fires():
    """The created-work ownership phrase sits in the stored heading
    with no pre-existing-material pattern anywhere, so
    ip_ownership-01 fires on the full text."""
    clause = _clause(
        "ip",
        "8.3 All user manuals created under this Agreement shall belong to the Supplier\n"
        "as soon as they are created.",
        heading="All user manuals created under this Agreement shall belong to the Supplier",
        number="8.3",
    )
    result = _run([clause])
    assert "ip_ownership" in _categories(result)


def test_forum_phrase_in_heading_fires():
    """The governing-law forum phrase sits in the stored heading
    while the dispute-resolution clause names a different forum, so
    governing_law-03 fires on the full text."""
    governing = _clause(
        "governing_law",
        "10.2 The courts of Singapore shall have exclusive jurisdiction over any\n"
        "dispute arising from this Agreement.",
        heading="The courts of Singapore shall have exclusive jurisdiction over any",
        number="10.2",
    )
    dispute = _clause(
        "dispute_resolution",
        "Any dispute may be referred to arbitration in Hong Kong.",
        heading="Dispute Resolution",
        number="11.1",
    )
    result = _run([governing, dispute])
    assert "governing_law" in _categories(result)


# ---------------------------------------------------------------------------
# Guard: a genuine title heading still never creates a candidate
# ---------------------------------------------------------------------------


def test_genuine_title_heading_alone_still_never_fires():
    """Heading is a hint, body is the evidence: a clause whose
    heading is a genuine title ("Termination") and whose body states
    no exit right fires no termination rule — the title guard, not
    the trigger wording, enforces this."""
    clause = _clause(
        "termination",
        "Termination\nThis clause records the date the agreement was signed.",
        heading="Termination",
        number="6.1",
    )
    result = _run([clause])
    assert not [c for c in result.candidates if c.category == "termination_rights"]


# ---------------------------------------------------------------------------
# Interface unit tests: the title test
# ---------------------------------------------------------------------------

TITLE_HEADINGS = [
    "Termination",
    "Payment",
    "Renewal",
    "Governing Law",
    "Limitation of Liability",
    "Term and Renewal",
    "Delivery and Payment",
    "DEFINITIONS",
    "Dispute Resolution",
    "Fees payable on delivery",
]

BODY_HEADINGS = [
    # First sentence of a DOCX single-line sub-clause (up to 200 chars).
    "At the end of the two-year period, this Agreement shall renew "
    "automatically for further periods of one year each, unless either "
    "Party gives 20 days' written notice before the renewal",
    # First line of a PDF clause, broken mid-phrase.
    "At the end of the two-year period, this Agreement shall renew",
    "The Supplier shall indemnify the Customer against losses arising from a",
    "Either Party may end this Agreement by giving the other Party 30 days'",
    # A short sentence is still body: it states a proposition.
    "The fee is USD 100.",
    "Either Party may end this Agreement.",
    # A verbless fragment that IS the whole clause cannot be a title.
    "USD 100 per month",
]


@pytest.mark.parametrize("heading", TITLE_HEADINGS)
def test_title_headings_recognised(heading: str) -> None:
    text = f"{heading}\nThe body of the clause follows here in full."
    assert is_title_heading(heading, text) is True


@pytest.mark.parametrize("heading", BODY_HEADINGS)
def test_body_headings_not_titles(heading: str) -> None:
    if heading == "USD 100 per month":
        # Whole-clause fragment: the text is just the number + heading.
        text = f"8.1 {heading}"
    else:
        text = f"9.9 {heading} and the rest of the clause body follows."
    assert is_title_heading(heading, text) is False


def test_title_heading_empty_or_none_is_not_a_title() -> None:
    assert is_title_heading(None, "Some clause text.") is False
    assert is_title_heading("", "Some clause text.") is False
    assert is_title_heading("   ", "Some clause text.") is False


# ---------------------------------------------------------------------------
# Interface unit tests: operative-text construction
# ---------------------------------------------------------------------------


def test_operative_text_removes_genuine_title_only() -> None:
    text = "Termination\nThis clause records the date the agreement was signed."
    assert operative_text(text, "Termination") == (
        "\nThis clause records the date the agreement was signed."
    )


def test_operative_text_keeps_body_heading_verbatim() -> None:
    heading = "At the end of the two-year period, this Agreement shall renew"
    # The stored shape: the heading is the clause's first line and the
    # sentence continues on the next line, so the full text must be
    # returned unchanged — the renewal phrase spans the boundary.
    stored = (
        "3.2 At the end of the two-year period, this Agreement shall renew\n"
        "automatically for further periods of one year each."
    )
    assert operative_text(stored, heading) == stored
    assert "shall renew\n automatically" not in operative_text(stored, heading)
    assert "shall renew" in operative_text(stored, heading)


def test_operative_text_keeps_body_text_sharing_the_title_line() -> None:
    # A title followed by body on the same line: only the title is
    # removed, the body on that line is kept (old semantics, kept).
    text = "1. Termination. Either Party may end this Agreement at any time."
    assert operative_text(text, "Termination") == (
        "1. . Either Party may end this Agreement at any time."
    )


def test_operative_text_without_heading_is_full_text() -> None:
    text = "The fee for the Services is USD 1,000."
    assert operative_text(text, None) == text
    assert operative_text(text, "") == text


def test_operative_text_heading_not_in_text_is_full_text() -> None:
    text = "The fee for the Services is USD 1,000."
    assert operative_text(text, "Payment") == text


def test_operative_text_title_beyond_first_line_is_full_text() -> None:
    # The heading occurrence must sit inside the first line; a
    # matching string on a later line is body text, never removed.
    text = "The term is two years.\nTermination of the prior agreement is noted."
    assert operative_text(text, "Termination") == text
