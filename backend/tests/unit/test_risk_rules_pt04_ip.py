"""Unit tests for the M3-B-R2 risk-rule fixes (``m3b-rules-3``):
PT-04 positive-evidence pairing and IP-01/IP-03 recall
(``backend/app/services/risk_rules.py``).

Pure-function tests only: no database, no network, no I/O. All
fixture text is synthetic, invented for these tests — no text is
copied from any evaluation corpus (DEV or TEST). Clauses are
duck-typed ``SimpleNamespace`` fakes carrying exactly the
attributes the engine reads — the same shape as
``tests/unit/test_risk_rules.py``.

Red-green note: the behaviour-change tests below (PT-04 hard
negatives; the new IP-01/IP-03 positives) FAILED on the
pre-fix ``m3b-rules-2`` code and pass on ``m3b-rules-3``.
The preservation tests (PT-04 same-section / cross-reference /
same-clause pairs; the IP split-by-subject and licence
negatives) pass on both versions by design — they pin the
recall and hard-negative behaviour the fix must not lose.
"""

import uuid
from types import SimpleNamespace
from typing import Any

from app.services.risk_rules import evaluate_rules

DOC_VERSION = uuid.UUID("22222222-2222-4222-8222-222222222222")
CLASSIFIER = "m2c-rules-1"

_counter = [1000]


def _clause(
    clause_type: str,
    text: str,
    *,
    number: str | None = None,
    ordinal: int | None = None,
) -> SimpleNamespace:
    _counter[0] += 1
    index = _counter[0] if ordinal is None else ordinal
    return SimpleNamespace(
        id=uuid.uuid4(),
        clause_type=clause_type,
        classification_confidence="high",
        secondary_candidate=None,
        text_content=text,
        start_char=index * 1000,
        end_char=index * 1000 + len(text),
        start_page=1,
        end_page=1,
        parent_clause_id=None,
        ordinal=index,
        clause_number=number,
        heading=None,
    )


def _run(clauses: list[Any]) -> Any:
    pages = [SimpleNamespace(page_number=1, extraction_quality="good")]
    return evaluate_rules(
        clauses,
        pages,
        document_version_id=DOC_VERSION,
        classifier_version=CLASSIFIER,
    )


def _rule_ids(result: Any) -> set[str]:
    return {c.rule_id for c in result.candidates}


def _candidates(result: Any, rule_id: str) -> list[Any]:
    return [c for c in result.candidates if c.rule_id == rule_id]


# ---------------------------------------------------------------------------
# PT-04 — positive evidence of the payment-term relationship
# ---------------------------------------------------------------------------


def test_r2_pt04_same_section_pair_fires() -> None:
    """Preservation: two payment clauses in the same payment
    section, one stating a fee in one currency and the other
    billing costs in another, with no conversion stated — the
    shared section is positive evidence the clauses belong to
    one payment regime, so PT-04 must fire."""
    result = _run(
        [
            _clause(
                "payment",
                "The Customer must pay the Supplier a monthly fee of EUR 1,800 "
                "for the support services.",
                number="5.1",
            ),
            _clause(
                "payment",
                "The Customer must pay the Supplier back for spare parts used in "
                "the services. Those costs are billed in GBP and the Customer "
                "must pay each such bill in full.",
                number="5.2",
            ),
        ]
    )
    found = _candidates(result, "m3b-payment_terms-04")
    assert len(found) == 1 and found[0].severity == "medium"
    assert len(found[0].evidence) == 2


def test_r2_pt04_cross_reference_pair_fires() -> None:
    """Preservation: two payment clauses in different sections
    that cite each other by clause number are positively linked,
    so PT-04 must fire even though the sections differ."""
    result = _run(
        [
            _clause(
                "payment",
                "The fee is USD 1,000, payable as stated in clause 7.2.",
                number="5.1",
            ),
            _clause(
                "payment",
                "The additional charge under clause 5.1 is GBP 500, payable "
                "within 14 days of receiving the invoice.",
                number="7.2",
            ),
        ]
    )
    found = _candidates(result, "m3b-payment_terms-04")
    assert len(found) == 1 and found[0].severity == "medium"
    assert len(found[0].evidence) == 2


def test_r2_pt04_same_clause_pair_fires() -> None:
    """Preservation: both currencies in one payment clause — the
    clause itself joins them, so PT-04 must fire."""
    result = _run(
        [
            _clause(
                "payment",
                "The fee is USD 1,000 and the additional charge is GBP 500, both "
                "payable within 30 days of receiving the invoice.",
            )
        ]
    )
    found = _candidates(result, "m3b-payment_terms-04")
    assert len(found) == 1 and len(found[0].evidence) == 1


def test_r2_pt04_different_sections_no_link_does_not_fire() -> None:
    """Hard negative: a fee clause and a costs clause in different
    sections that share nothing but a currency mention — no
    cross-reference, no shared section, no shared payment item —
    must NOT fire. A shared currency alone is not evidence of a
    payment-term relationship."""
    result = _run(
        [
            _clause(
                "payment",
                "The Customer must pay the Supplier a monthly fee of NZD 18,000 for the services.",
                number="4.1",
            ),
            _clause(
                "payment",
                "The Customer must pay the Supplier back for spare parts used in "
                "the services. Those costs are billed in USD and the Customer "
                "must pay each such bill in full.",
                number="9.2",
            ),
        ]
    )
    assert "m3b-payment_terms-04" not in _rule_ids(result)


def test_r2_pt04_shared_party_and_date_do_not_link() -> None:
    """Hard negative: the two clauses name the same parties and
    the same date, in different sections, with different
    currencies — a shared party name or date alone must NOT
    establish the conflict."""
    result = _run(
        [
            _clause(
                "payment",
                "On 1 June 2029 the Customer must pay the Supplier a fee of "
                "NZD 5,000 for the assessment work.",
                number="3.1",
            ),
            _clause(
                "payment",
                "On 1 June 2029 the Customer must pay the Supplier for materials "
                "used, billed in USD, and the Customer must pay each such bill "
                "in full.",
                number="8.1",
            ),
        ]
    )
    assert "m3b-payment_terms-04" not in _rule_ids(result)


def test_r2_pt04_shared_amount_figure_does_not_link() -> None:
    """Hard negative: both clauses state the same figure (5,000)
    but in different currencies, in different sections, with no
    other link — a shared amount figure alone must NOT establish
    the conflict."""
    result = _run(
        [
            _clause(
                "payment",
                "The Customer must pay the Supplier a fee of NZD 5,000 each month.",
                number="2.1",
            ),
            _clause(
                "payment",
                "The Customer must pay the Supplier a charge of USD 5,000 for the extra work.",
                number="7.1",
            ),
        ]
    )
    assert "m3b-payment_terms-04" not in _rule_ids(result)


def test_r2_pt04_cap_sentence_currency_does_not_count() -> None:
    """Hard negative: the second currency appears only in a cap
    sentence ("total amount payable must not exceed USD 10,000")
    in the same section as the fee clause. A ceiling states a
    limit, not the currency the payment is made in, so the pair
    must NOT fire even though the sections match."""
    result = _run(
        [
            _clause(
                "payment",
                "The Customer must pay the Supplier a fee of NZD 5,000 each month.",
                number="4.1",
            ),
            _clause(
                "payment",
                "The total amount payable in any month must not exceed USD 10,000.",
                number="4.2",
            ),
        ]
    )
    assert "m3b-payment_terms-04" not in _rule_ids(result)


def test_r2_pt04_passing_currency_mention_does_not_count() -> None:
    """Hard negative: the second currency appears only in a
    "for reference" sentence with no payment wording, in the
    same section as the fee clause. A passing mention is not a
    payment term, so the pair must NOT fire."""
    result = _run(
        [
            _clause(
                "payment",
                "The Customer must pay the Supplier a fee of NZD 5,000 each month.",
                number="4.1",
            ),
            _clause(
                "payment",
                "The fee must be paid by bank transfer. The USD figure in "
                "schedule 2 is shown for reference only.",
                number="4.2",
            ),
        ]
    )
    assert "m3b-payment_terms-04" not in _rule_ids(result)


def test_r2_pt04_stated_equivalence_is_a_conversion() -> None:
    """A clause stating one amount as the equivalent of another
    ("NZD 5,000, equivalent to USD 3,000") states the conversion
    between the two currencies, so PT-04 must NOT fire."""
    result = _run(
        [
            _clause(
                "payment",
                "The fee is NZD 5,000, equivalent to USD 3,000, payable within "
                "14 days after the invoice date.",
            )
        ]
    )
    assert "m3b-payment_terms-04" not in _rule_ids(result)


# ---------------------------------------------------------------------------
# IP-01 — ownership of newly created work, wider phrasings and
# pre-existing-material patterns
# ---------------------------------------------------------------------------


def test_r2_ip01_owns_and_shall_own_fire() -> None:
    """Ownership of created work stated with "owns" / "shall own"
    — the plainest ownership phrasings — must fire IP-01 when no
    pre-existing-material pattern is present."""
    result = _run([_clause("ip", "The Supplier owns all reports created under this agreement.")])
    assert len(_candidates(result, "m3b-ip_ownership-01")) == 1
    result = _run(
        [
            _clause(
                "ip",
                "The Customer shall own all training notes created under this agreement.",
            )
        ]
    )
    assert len(_candidates(result, "m3b-ip_ownership-01")) == 1


def test_r2_ip01_owner_and_property_phrasings_fire() -> None:
    """Ownership stated as "is the owner of" / "are the property
    of" must fire IP-01 when no pre-existing-material pattern is
    present."""
    result = _run(
        [
            _clause(
                "ip",
                "The Customer is the owner of all survey results created under this agreement.",
            )
        ]
    )
    assert len(_candidates(result, "m3b-ip_ownership-01")) == 1
    result = _run(
        [
            _clause(
                "ip",
                "All survey results created under this agreement are the property of the Customer.",
            )
        ]
    )
    assert len(_candidates(result, "m3b-ip_ownership-01")) == 1


def test_r2_ip01_bare_retain_ownership_abstains() -> None:
    """The bare infinitive "retain ownership" is the same
    pre-existing-material pattern as "retains ownership": a clause
    that states created-work ownership and also retains ownership
    of its background material must NOT fire IP-01."""
    result = _run(
        [
            _clause(
                "ip",
                "All reports created under this agreement belong to the Customer. "
                "The Supplier shall retain ownership of its background materials.",
            )
        ]
    )
    assert "m3b-ip_ownership-01" not in _rule_ids(result)


def test_r2_ip01_retains_all_rights_abstains() -> None:
    """Retaining all rights in background material is a
    pre-existing-material pattern: IP-01 must NOT fire."""
    result = _run(
        [
            _clause(
                "ip",
                "All reports created under this agreement belong to the Customer. "
                "The Supplier retains all rights in its background materials.",
            )
        ]
    )
    assert "m3b-ip_ownership-01" not in _rule_ids(result)


def test_r2_ip01_background_material_abstains() -> None:
    """A clause that addresses background material ("remains the
    property of") states its position on pre-existing material,
    so IP-01 must NOT fire even though it also states created-work
    ownership."""
    result = _run(
        [
            _clause(
                "ip",
                "All reports created under this agreement belong to the Customer. "
                "The Supplier's background technology remains the property of "
                "the Supplier.",
            )
        ]
    )
    assert "m3b-ip_ownership-01" not in _rule_ids(result)


def test_r2_ip01_work_made_before_the_agreement_abstains() -> None:
    """An ownership statement about work made before the agreement
    is about pre-existing material, not created work: IP-01 must
    NOT fire."""
    result = _run(
        [
            _clause(
                "ip",
                "All reports made before this agreement belong to the Supplier.",
            )
        ]
    )
    assert "m3b-ip_ownership-01" not in _rule_ids(result)


# ---------------------------------------------------------------------------
# IP-03 — conflicting ownership: wider statement shapes, split
# ownership by subject, licence vs ownership
# ---------------------------------------------------------------------------


def test_r2_ip03_owns_conflict_fires() -> None:
    """Two clauses giving the same work to different parties with
    "owns" must fire IP-03."""
    result = _run(
        [
            _clause("ip", "The Customer owns the Deliverables created under this agreement."),
            _clause("ip", "The Supplier owns the Deliverables created under this agreement."),
        ]
    )
    found = _candidates(result, "m3b-ip_ownership-03")
    assert len(found) == 1 and found[0].severity == "high"
    assert len(found[0].evidence) == 2


def test_r2_ip03_shall_own_against_belongs_to_fires() -> None:
    """A "shall own" statement conflicts with a "belongs to"
    statement for the same work: IP-03 must fire."""
    result = _run(
        [
            _clause("ip", "The Customer shall own the Deliverables."),
            _clause("ip", "The Deliverables belong to the Supplier."),
        ]
    )
    found = _candidates(result, "m3b-ip_ownership-03")
    assert len(found) == 1 and len(found[0].evidence) == 2


def test_r2_ip03_property_of_against_belongs_to_fires() -> None:
    """A "are the property of" statement conflicts with a "belongs
    to" statement for the same work: IP-03 must fire."""
    result = _run(
        [
            _clause(
                "ip",
                "The Deliverables created under this agreement are the property of the Customer.",
            ),
            _clause("ip", "The Deliverables belong to the Supplier."),
        ]
    )
    found = _candidates(result, "m3b-ip_ownership-03")
    assert len(found) == 1 and len(found[0].evidence) == 2


def test_r2_ip03_assignment_against_retained_ownership_fires() -> None:
    """An assignment of all right, title and interest in the work
    to one party conflicts with the other party retaining
    ownership of the same work: IP-03 must fire. An assignment is
    an ownership transfer, not a licence."""
    result = _run(
        [
            _clause(
                "ip",
                "The Supplier assigns all right, title and interest in the "
                "Deliverables to the Customer.",
            ),
            _clause("ip", "The Supplier retains ownership of the Deliverables."),
        ]
    )
    found = _candidates(result, "m3b-ip_ownership-03")
    assert len(found) == 1 and len(found[0].evidence) == 2


def test_r2_ip03_transfer_of_ownership_fires() -> None:
    """A transfer of ownership of the work to one party conflicts
    with the work belonging to the other party: IP-03 must fire."""
    result = _run(
        [
            _clause(
                "ip",
                "The Supplier transfers ownership of the Deliverables to the Customer.",
            ),
            _clause("ip", "The Deliverables belong to the Supplier."),
        ]
    )
    found = _candidates(result, "m3b-ip_ownership-03")
    assert len(found) == 1 and len(found[0].evidence) == 2


def test_r2_ip03_same_clause_owns_conflict_fires() -> None:
    """One clause giving the same work to both parties with "owns"
    must fire IP-03 on a single span."""
    result = _run(
        [
            _clause(
                "ip",
                "The Customer owns the Deliverables and the Supplier owns the Deliverables.",
            )
        ]
    )
    found = _candidates(result, "m3b-ip_ownership-03")
    assert len(found) == 1 and len(found[0].evidence) == 1


def test_r2_ip03_same_head_different_subject_no_fire() -> None:
    """Split ownership by subject: "packaging designs" to one
    party and "product designs" to the other share the head noun
    "design" but are different work — IP-03 must NOT fire. The
    head noun alone does not identify the work."""
    result = _run(
        [
            _clause(
                "ip",
                "All packaging designs created under this agreement belong to the Customer.",
            ),
            _clause(
                "ip",
                "All product designs created under this agreement belong to the Supplier.",
            ),
        ]
    )
    assert "m3b-ip_ownership-03" not in _rule_ids(result)


def test_r2_ip03_licence_against_retained_ownership_no_fire() -> None:
    """Licence versus ownership is not a conflict: a licence to
    use the work plus retained ownership of the same work by the
    licensor is consistent, so IP-03 must NOT fire."""
    result = _run(
        [
            _clause(
                "ip",
                "The Supplier grants the Customer a licence to use the Deliverables.",
            ),
            _clause("ip", "The Supplier retains ownership of the Deliverables."),
        ]
    )
    assert "m3b-ip_ownership-03" not in _rule_ids(result)


def test_r2_ip03_split_by_subject_no_fire() -> None:
    """Split ownership by subject: one party keeps its earlier
    templates, the other owns the deliverables — different work,
    so IP-03 must NOT fire."""
    result = _run(
        [
            _clause("ip", "The Supplier keeps ownership of its earlier templates."),
            _clause("ip", "The Customer owns the Deliverables."),
        ]
    )
    assert "m3b-ip_ownership-03" not in _rule_ids(result)


def test_r2_ip03_joint_ownership_no_fire() -> None:
    """Joint ownership by both parties in one clause is not a
    conflict between owners: IP-03 must NOT fire."""
    result = _run(
        [
            _clause(
                "ip",
                "The Deliverables created under this agreement are jointly owned "
                "by the Customer and the Supplier.",
            )
        ]
    )
    assert "m3b-ip_ownership-03" not in _rule_ids(result)
