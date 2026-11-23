"""Unit tests for deterministic clause segmentation, m2c-rules-2
(docs/m3/20-m3b-r2-classifier-changes.md).

Pure-function tests only: no database, no network, no I/O. Fixture
text is the R1 DEV corpus's attested phrasing (``m3b-r1-eval-1`` DEV
split only — never TEST) and the m2a–m2d DEV material the audit
names, plus fresh synthetic hard negatives. Every v2 test also
asserts what ``m2c-rules-1`` (and, where relevant, the frozen
``m2a-rules-2``) does on the same input, so a change to an old
version fails loudly.

Red-green: these tests were written against ``m2c-rules-1`` first —
every ``NEW`` assertion failed there (``ValueError: unknown
classifier version``) before the v2 implementation landed.
"""

import pytest

from app.services.extraction import ExtractedPage
from app.services.segmentation import (
    ACTIVE_CLASSIFIER_VERSION,
    CLASSIFIER_VERSION,
    CLASSIFIER_VERSION_V1,
    CLASSIFIER_VERSION_V2,
    CLASSIFIER_VERSION_V3,
    CLASSIFIER_VERSION_V4,
    KNOWN_CLASSIFIER_VERSIONS,
    _classify,
    join_pages,
    segment_document,
    validate_spans,
)

NEW = ACTIVE_CLASSIFIER_VERSION
V1 = CLASSIFIER_VERSION_V1
OLD = CLASSIFIER_VERSION


def _pages(*texts: str) -> list[ExtractedPage]:
    return [
        ExtractedPage(page_number=i + 1, text=t, quality="good", char_count=len(t))
        for i, t in enumerate(texts)
    ]


def _one(text: str, version: str):
    """The single clause of a one-clause synthetic document."""
    clauses = segment_document(_pages(text), classifier_version=version)
    assert len(clauses) == 1, [(c.clause_number, c.clause_type) for c in clauses]
    return clauses[0]


def _all(text: str, version: str):
    """All clauses of a synthetic document."""
    return segment_document(_pages(text), classifier_version=version)


def test_paragraph_split_unnumbered_section():
    """R2 DEV saas-01 shape: a DOCX section under an ALL-CAPS
    heading with three blank-line-separated paragraphs is THREE
    gold clauses (term, renewal, renewal), not one section clause.
    The first paragraph keeps the heading; the rest have no
    heading and classify on their own text. Under v1 the whole
    section is one clause. (First measured on R2 DEV: saas-01
    exact spans 4/35 under both versions; 31 of the 39 R2 DEV
    inexact spans are this shape.)"""
    text = (
        "SOFTWARE SUBSCRIPTION AGREEMENT\n\n"
        "Between Banksia Health Services Pty Ltd (the Customer) and Red Gum Software "
        "Pty Ltd (the Provider).\n\n"
        "TERM AND RENEWAL\n\n"
        "This agreement will start on 1 May 2030 and will continue for 2 years, "
        "ending on 30 April 2032, unless it is brought to an end earlier under the "
        "termination provisions of this agreement.\n\n"
        "At the end of the initial term, this agreement will renew automatically "
        "for further periods of one year each. The renewal will take effect without "
        "any further action by the parties.\n\n"
        "This agreement will renew automatically for further periods of one year "
        "each unless the Customer gives 20 days notice before the renewal date "
        "that it does not wish to renew."
    )
    clauses = _all(text, NEW)
    assert len(clauses) == 3, [(c.clause_number, c.clause_type) for c in clauses]
    assert clauses[0].clause_type == "term"
    assert clauses[0].heading == "TERM AND RENEWAL"
    assert clauses[1].clause_type == "renewal"
    assert clauses[1].heading is None
    assert clauses[2].clause_type == "renewal"
    assert clauses[2].heading is None
    assert all(c.clause_number is None for c in clauses)
    # Spans reconstruct the paragraphs exactly (no text lost/gained).
    assert (
        join_pages(_pages(text))
        .text[clauses[0].start_char : clauses[0].end_char]
        .startswith("TERM AND RENEWAL")
    )
    assert (
        join_pages(_pages(text))
        .text[clauses[2].start_char : clauses[2].end_char]
        .startswith("This agreement will renew automatically")
    )
    assert len(_all(text, V1)) == 1


def test_paragraph_split_numbered_subclause():
    """R2 DEV franchise-01 c35/c36 (and distribution-01 c31/c32,
    supply-01 c36/c37, service-01 c34) shape: a numbered sub-clause
    whose body is two blank-line-separated paragraphs is TWO gold
    clauses — the warranties paragraph (16.1) and the transfer
    paragraph (gold number 16.2, assignment). The continuation
    carries no number in the text, so the segmenter emits
    clause_number None rather than fabricating one; the span is
    what the evaluation matches."""
    text = (
        "16. Warranties\n\n"
        "16.1  The Franchisor gives the following warranty: the brand designs will "
        "match the description in schedule 2. The Franchisor will perform its "
        "obligations under this agreement with due care and skill.\n\n"
        "The Franchisor may transfer this agreement to a company in the same group, "
        "provided it tells the Franchisee 30 days before the transfer."
    )
    clauses = _all(text, NEW)
    assert len(clauses) == 2, [(c.clause_number, c.clause_type) for c in clauses]
    assert clauses[0].clause_number == "16.1"
    assert clauses[0].clause_type == "warranties"
    assert clauses[1].clause_number is None
    assert clauses[1].clause_type == "assignment"
    assert clauses[1].heading is None
    assert len(_all(text, V1)) == 1


def test_paragraph_split_single_paragraph_no_split():
    """A section with one paragraph is still one clause under v2 —
    the split fires only on a second paragraph."""
    text = (
        "CONFIDENTIALITY\n\n"
        "The Customer will keep the Provider's pricing secret for 6 months after "
        "this agreement ends. This duty does not apply to pricing that is already "
        "public."
    )
    clauses = _all(text, NEW)
    assert len(clauses) == 1
    assert clauses[0].clause_type == "confidentiality"
    assert len(_all(text, V1)) == 1


def test_paragraph_split_mid_sentence_wrap_no_split():
    """A blank line inside a sentence is a wrap, not a paragraph
    break (m2a dev-service-01 4.2, m2b supply-01 5.1, m2b
    support-01 c01, m2c franchise-01 C.1, m2d publishing-01 4.1
    shapes): the second block starts lowercase and the first ends
    without terminal punctuation, so the numbered clause stays
    ONE clause under v2."""
    text = (
        "4. Liability\n\n"
        "4.2 Subject to clause 4.1, each party's total aggregate liability in any "
        "12-month period is limited to 250,000\n\n"
        "it was advised that such loss was possible. This limit applies to every "
        "claim arising under or in connection with this agreement."
    )
    clauses = _all(text, NEW)
    assert len(clauses) == 1, [(c.clause_number, c.clause_type) for c in clauses]
    assert clauses[0].clause_number == "4.2"
    assert clauses[0].clause_type == "liability_cap"


def test_paragraph_split_same_provision_no_split():
    """A second paragraph of the SAME provision stays part of its
    clause (R1 franchise-01 3.1, m2a dev-supply-01 c03/c06
    shapes): the royalty paragraph scores payment, the same label
    as the first paragraph, so in a numbered document it does not
    split — even though the break is a clean sentence boundary."""
    text = (
        "3. Fees\n\n"
        "3.1 The Franchisee must pay the Franchisor a royalty of NZD 2,000 each "
        "month.\n\n"
        "The royalty must be paid within 14 days after the end of each month. If "
        "payment is more than 14 days late, the Franchisor may charge interest."
    )
    clauses = _all(text, NEW)
    assert len(clauses) == 1, [(c.clause_number, c.clause_type) for c in clauses]
    assert clauses[0].clause_number == "3.1"
    assert clauses[0].clause_type == "payment"


def test_assignment_transfer_this_agreement():
    """'may transfer this agreement to a company in the same group'
    is assignment: the phrase 'transfer … agreement' is
    assignment in every DEV hit (R2 5/5; zero hits in m2b/m2c/R1),
    while bare 'transfer' is payment/ip in the older corpora and
    stays out as a keyword."""
    text = (
        "The Supplier may transfer this agreement to a company in the same group, "
        "provided it tells the Distributor 30 days before the transfer."
    )
    assert _one(text, NEW).clause_type == "assignment"
    assert _one(text, V1).clause_type == "other"


def _joined_text(pages: list[ExtractedPage]) -> str:
    return join_pages(pages).text


# --- version plumbing -------------------------------------------------


def test_version_constants():
    # M3-C-R3 workstream C2: m2c-rules-7 is active; m2c-rules-6 stays listed as
    # known/frozen (never edited, still runnable and selectable),
    # alongside the older frozen versions. This pins the
    # registration surface (docs/m2/01 §15.1a): ACTIVE and the
    # KNOWN tuple must move together, in segmentation.py and in
    # risk_rules.py.
    from app.services.segmentation import CLASSIFIER_VERSION_V5

    assert ACTIVE_CLASSIFIER_VERSION == "m2c-rules-7"
    assert CLASSIFIER_VERSION == "m2a-rules-2"  # frozen, never edited
    assert CLASSIFIER_VERSION_V1 == "m2c-rules-1"  # preserved, runnable
    assert CLASSIFIER_VERSION_V2 == "m2c-rules-2"  # frozen since M3-C
    assert CLASSIFIER_VERSION_V3 == "m2c-rules-3"  # frozen since M3-C-R1
    assert CLASSIFIER_VERSION_V4 == "m2c-rules-4"  # frozen since M3-C-R2
    assert CLASSIFIER_VERSION_V5 == "m2c-rules-5"  # frozen since M3-C-R3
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


def test_unknown_classifier_version_rejected():
    with pytest.raises(ValueError):
        segment_document(_pages("1. Term\nOne year."), classifier_version="m9-rules-9")


def test_default_is_still_frozen_old_version():
    """The ``segment_document`` default stays ``m2a-rules-2`` so the
    existing evaluation harnesses keep measuring the frozen baseline
    unchanged; the production service passes the active version
    explicitly (docs/m2/01 §16)."""
    pages = _pages('A. Definitions\nA.1 "Widget" means a thing.\n\nB. Fees\nB.1 Pay the fee.')
    old_default = segment_document(pages)
    old_explicit = segment_document(pages, classifier_version=OLD)
    assert old_default == old_explicit
    assert all(c.classifier_version == OLD for c in old_default)
    assert all(c.secondary_candidate is None for c in old_default)
    new = segment_document(pages, classifier_version=NEW)
    assert [c.clause_number for c in new] == ["A.1", "B.1"]
    assert all(c.classifier_version == NEW for c in new)


def test_old_versions_unchanged_on_r2_probes():
    """``m2c-rules-1`` still produces exactly the R1 DEV mislabels
    (the frozen behaviour the new version must improve on, not
    rewrite in place)."""
    assert _one(FM_R1, V1).clause_type == "termination"
    assert _one(RENEWAL_NDA_C05, V1).clause_type == "term"
    assert _one(DELIVERY_SUPPLY_C02, V1).clause_type == "payment"
    assert _one(NOTICES_DIST_C20, V1).clause_type == "delivery"
    assert _one(IP_SUPPLY_C09, V1).clause_type == "delivery"


# --- attested DEV phrasings -------------------------------------------
# Verbatim ``expected_text`` from the m3b-r1-eval-1 DEV manifest.

FM_R1 = (
    "11. Events outside a party's control\n"
    "11.1 If a flood, fire or government order stops a party from performing, that party "
    "is not liable for the delay while the event goes on. If the event lasts more than "
    "60 days, either party may end this agreement."
)
FM_R1_EPIDEMIC = (
    "11. Events outside a party's control\n"
    "11.1 If a flood, fire, epidemic or government order stops a party from performing, "
    "that party is not liable for the delay while the event goes on, as long as it tells "
    "the other party within 5 working days. If the event lasts more than 60 days, either "
    "party may end this agreement."
)
FM_M2C_MANUFACTURING = (
    "7 General\n\n"
    "7.1 Neither party is liable for a failure to perform caused by an event outside "
    "its reasonable control, including flood, bushfire, strike or a government order, "
    "provided it notifies the other party promptly and takes reasonable steps to resume "
    "performance as soon as it can."
)
FM_M2D_CONSTRUCTION = (
    "Delays\n\n"
    "If a flood, severe storm, wildfire, or government order stops the Contractor from "
    "working, the Contractor will not be liable for the delay while that event "
    "continues, provided it tells the Owner within 5 working days. If the event lasts "
    "more than 60 days, either party may end this Contract under the Ending the "
    "Contract section."
)
RENEWAL_NDA_C05 = (
    "3.2 When the first two-year term ends, this agreement renews automatically for "
    "further terms of one year each unless either party gives written notice that it "
    "does not want to renew."
)
RENEWAL_SERVICE_C03 = (
    "2.1(a) The term of this agreement is three years from 1 March 2029. When the term "
    "ends, this agreement renews automatically for further periods of one year each "
    "unless either party gives the other party written notice of non-renewal at least "
    "14 days before the end of the term."
)
RENEWAL_SAAS_C03 = (
    "TERM AND RENEWAL\n\n"
    "This agreement renews automatically for further subscription periods of one year "
    "each unless either party gives 20 days written notice before the renewal date "
    "that it does not want to renew."
)
RENEWAL_NDA_C06_EXTEND = (
    "3.3 The parties may agree in writing to extend this agreement for a further "
    "period on terms they agree at the time. No extension takes effect unless both "
    "parties have signed a written extension."
)
RENEWAL_FRANCHISE_C06 = (
    "4.1(a) When the first five-year term ends, this agreement renews automatically "
    "for further terms of five years each unless the Franchisee gives written notice "
    "that it does not want to renew."
)
# m2a DEV gold TERM that also says "renews automatically" — the
# trap the renewal subject test must not spring (docs/m3/20 §2).
TERM_M2A_C14_TRAP = (
    "7. TERM AND RENEWAL\n"
    "7.1 This Agreement starts on the Effective Date and continues for an initial "
    "term of 24 months, then renews automatically for successive 12-month periods "
    "unless either party gives 90 days' written notice."
)
# m2c DEV gold TERM: "renews" without "automatically".
TERM_M2C_MANUFACTURING_C12 = (
    "6 Term\n\n"
    "6.1 This Agreement starts on the date it is signed and continues for three "
    "years, then renews for further periods of twelve months each unless either "
    "party gives ninety days' written notice."
)
DELIVERY_SUPPLY_C02 = (
    "2. Delivery and payment\n"
    "2.1 The Supplier must deliver the produce to the Customer's warehouse in "
    "Dunedin by the dates in schedule 1. The price for the produce is NZD 28,000, "
    "payable in full on delivery."
)
DELIVERY_DIST_C05 = (
    "3. Supply and payment\n\n"
    "3.1 The Supplier must deliver the products to the Distributor's Christchurch "
    "warehouse by the dates in schedule 1."
)
PAYMENT_GENUINE = (
    "4. Payment\n"
    "4.1 The Customer must pay the monthly fee of 40,000 rupees within 14 days of "
    "receiving a correct invoice. If payment is more than 14 days late, the Supplier "
    "may charge interest of 1% per month on the unpaid amount."
)
NOTICES_DIST_C20 = "10.2 Any notice about a fault must be sent to the person named in schedule 2."
NOTICES_DIST_C21 = (
    "10.3 Any party that learns of a problem with the products must tell the other "
    "party at once. That party must notify the other party within 7 days after it "
    "learns of the problem."
)
NOTICES_NDA_C17 = (
    "12.2 Any notice about a delivery must be sent to the Disclosing Party's "
    "Queenstown office by email."
)
NOTICES_SERVICE_C18 = (
    "10.2 Any notice about a delivery must be sent to the Customer's Hamilton office by email."
)
NOTICES_SUPPLY_C17 = (
    "12.1 The Customer must raise any claim about the produce within 30 days after delivery."
)
NOTICES_FRANCHISE_C25 = (
    "13.2 The Franchisee must notify the Franchisor within 72 hours after finding "
    "any food-safety problem in the restaurant."
)
DATA_PROTECTION_FRANCHISE_C24 = (
    "13. Reporting\n"
    "13.1 The Franchisee must notify the Franchisor within 48 hours after finding a "
    "data breach."
)
# m2a DEV gold DELIVERY whose only notices word is "notify".
DELIVERY_M2A_SUPPLY_C03 = (
    "DELIVERY AND ACCEPTANCE\n\n"
    "The Seller shall deliver the Goods to the Buyer's warehouse by the Delivery "
    "Date, packed so that they arrive undamaged.\n\n"
    "The Buyer shall inspect the Goods within 5 business days of delivery and "
    "notify the Seller of any defect in that period."
)
TERMINATION_CARRY_OUT = (
    "3.2 If either party fails to carry out an important duty under this agreement, "
    "the other party has the right to terminate this agreement at once by giving "
    "written notice, and no time to fix the failure applies."
)
DELIVERY_CARRY_OUT_RESEARCH = (
    "Article 2.1 The Institute must carry out the research program described in Schedule 1."
)
TERMINATION_CARRY_OUT_M2D = (
    "Ending the Contract\n\n"
    "Either party may end this Contract by giving the other party 30 days' written "
    "notice if the other party fails to carry out a material duty and does not fix "
    "that failure within the notice period. If the Owner ends this Contract under "
    "this clause, it will pay for all work completed up to the end date."
)
TERMINATION_NON_PAYMENT = (
    "15. Ending for non-payment\n"
    "15.1 The Supplier may end this agreement at once if the Buyer fails to pay any "
    "amount when due. The Supplier must give written notice, and no time to fix the "
    "failure applies. If the Supplier ends this agreement under this clause, the "
    "Buyer must pay all fees for the rest of the term."
)
ASSIGNMENT_NO_EXIT = (
    "8.2 If the Customer's ownership changes, the Service Provider must be told at "
    "once, but the Service Provider has no right to end this agreement because of "
    "the change."
)
ASSIGNMENT_M2D_C13 = (
    "8. Assignment\n"
    "8.1 Neither party may assign its rights or duties under this Contract to any "
    "other person without the other party's written consent, except that the "
    "Contractor may assign to a company in the same group. If the Owner's "
    "ownership changes, the Contractor may end this Contract by giving 30 days' "
    "notice."
)
IP_SUPPLY_C09 = (
    "6.2 All delivery dockets made under this agreement belong to the Supplier as "
    "soon as they are made."
)
IP_SUPPLY_C10 = (
    "6.3 All delivery dockets made under this agreement belong to the Customer, and "
    "the Supplier has no right in them."
)
IP_FRANCHISE_C02 = (
    "2. Grant of franchise\n"
    "2.1 The Franchisor gives the Franchisee the right to run a burger restaurant "
    "under the Kiwi Burger name in Dunedin."
)
IP_OWNS_SAAS = (
    "Intellectual Property\n\n"
    "The Provider owns the HarbourStock platform and all intellectual property in "
    "it. Nothing in this Agreement transfers any ownership to the Customer, and the "
    "Customer must not copy, reverse-engineer or resell the platform."
)
# m2b / m2c DEV gold WARRANTIES whose operative verb is "owns".
WARRANTIES_LICENCE_OWNS = (
    "Article 5: Warranties\n"
    "Article 5.1 The Licensor warrants that it owns the Licensed Software or has "
    "the right to licence it, and that the Licensed Software will perform in line "
    "with the user guides when used as those guides direct."
)
WARRANTIES_FRANCHISE_OWNS = (
    "E. Warranties\n"
    "E.1 The Franchisor warrants that it owns the Harbour City trade marks or has "
    "the right to license them, and that the Franchise System as described in the "
    "operations manual is fit for operating a coffee house in the Territory."
)
DELIVERY_SAAS_ACCESS = (
    "SUBSCRIPTION\n\n"
    "The Provider must give the Customer access to the scheduling software for the "
    "subscription period. The Customer must not share its login details with anyone "
    "outside its own staff."
)


# --- Task 1: force majeure ----------------------------------------------


def test_force_majeure_r1_dev_clauses():
    """All five R1 DEV force-majeure clauses: v1 says termination,
    v2 says force_majeure (medium — the exit sentence is a real
    rival, recorded, never high)."""
    for text in (FM_R1, FM_R1_EPIDEMIC):
        new = _one(text, NEW)
        assert new.clause_type == "force_majeure"
        assert new.classification_confidence == "medium"
        assert new.secondary_candidate == "termination"
        assert _one(text, V1).clause_type == "termination"


def test_force_majeure_m2_dev_clauses_still_win():
    """The m2c / m2d DEV force-majeure clauses already passed under
    v1; they must still pass under v2 (and the bare-``event`` stem
    was not deleted to get there)."""
    for text in (FM_M2C_MANUFACTURING, FM_M2D_CONSTRUCTION):
        assert _one(text, NEW).clause_type == "force_majeure"
        assert _one(text, V1).clause_type == "force_majeure"


def test_force_majeure_textbook_records_exit_rival():
    """A textbook force-majeure clause (taxonomy §2.15 example) is
    labelled force_majeure — and the 60-day exit sentence is a
    serious rival (termination scores 4), so the honest output is
    medium confidence with the rival recorded, not a clean high.
    A force-majeure clause with NO exit sentence is the clean
    high (see the m2c manufacturing clause below)."""
    text = (
        "Force Majeure\n\n"
        "If a flood, earthquake, war, or government order prevents a party from "
        "performing, that party is not liable for the delay while the event "
        "continues, provided it tells the other party within 5 working days. If "
        "the event lasts more than 60 days, either party may end the agreement."
    )
    new = _one(text, NEW)
    assert new.clause_type == "force_majeure"
    assert new.classification_confidence == "medium"
    assert new.secondary_candidate == "termination"


def test_force_majeure_no_exit_sentence_is_high():
    """The m2c DEV force-majeure clause has relief language and no
    exit sentence: a clean win — high confidence, no rival."""
    new = _one(FM_M2C_MANUFACTURING, NEW)
    assert new.clause_type == "force_majeure"
    assert new.classification_confidence == "high"
    assert new.secondary_candidate is None


def test_force_majeure_hard_negatives_stay_termination():
    """Hard negatives containing terminate / notice / delay / end:
    a late-delivery ending (taxonomy §2.15 counterexample) and a
    standalone ending right that merely mentions a flood as its
    trigger are termination, not force majeure — the subject test
    needs event-relief language, not just an event word."""
    late_delivery = (
        "9. Ending\n9.1 If the Supplier is late delivering, the Customer may end the agreement."
    )
    assert _one(late_delivery, NEW).clause_type == "termination"
    assert _one(late_delivery, V1).clause_type == "termination"
    flood_trigger_only = (
        "9. Ending\n"
        "9.1 If a flood occurs, either party may end this agreement at once by "
        "giving written notice."
    )
    assert _one(flood_trigger_only, NEW).clause_type == "termination"
    # An event word with no relief language is not force majeure.
    event_list_no_relief = (
        "7. Repairs\n"
        "7.1 If a flood damages the warehouse, the Supplier must repair it within "
        "30 days."
    )
    assert _one(event_list_no_relief, NEW).clause_type != "force_majeure"


def test_force_majeure_relief_without_exit_is_uncertain_not_forced():
    """Event + relief but no exit sentence and no keyword hit at all
    ('a flood stops the Contractor from working' matches no FM
    keyword): the honest output is force_majeure at medium
    confidence via the subject test alone — never a forced
    high-confidence label, and never label inheritance overwriting
    it with a neighbour's label."""
    text = "If a flood stops the Contractor from working, work will pause until the flood ends."
    new = _one(text, NEW)
    assert new.clause_type == "force_majeure"
    assert new.classification_confidence == "medium"
    assert _one(text, V1).clause_type == "other"


def test_force_majeure_relief_without_exit_scores_cleanly():
    """The same relief shape with attested keyword phrasing ('a
    flood prevents a party from performing … not liable for the
    delay') scores force_majeure outright: high, no rival."""
    text = (
        "11. Events outside a party's control\n"
        "11.1 If a flood prevents a party from performing, that party must tell "
        "the other party promptly and is not liable for the delay."
    )
    new = _one(text, NEW)
    assert new.clause_type == "force_majeure"
    assert new.classification_confidence == "high"
    assert new.secondary_candidate is None


# --- Task 2: the other interactions --------------------------------------


def test_renewal_dev_clauses():
    """R1 DEV renewal clauses: v1 says term (or other, in isolation),
    v2 says renewal."""
    for text in (
        RENEWAL_NDA_C05,
        RENEWAL_SERVICE_C03,
        RENEWAL_SAAS_C03,
        RENEWAL_NDA_C06_EXTEND,
        RENEWAL_FRANCHISE_C06,
    ):
        assert _one(text, NEW).clause_type == "renewal", text
    assert _one(RENEWAL_NDA_C05, V1).clause_type == "term"
    assert _one(RENEWAL_SERVICE_C03, V1).clause_type == "term"
    assert _one(RENEWAL_NDA_C06_EXTEND, V1).clause_type == "other"


def test_renewal_term_traps_stay_term():
    """Two DEV gold-TERM clauses that mention renewal: the m2a clause
    whose subject is the initial term (v2: term, medium, rival
    renewal — a recorded tie, not a silent taxonomy-order win) and
    the m2c clause that renews without 'automatically'."""
    trap = _one(TERM_M2A_C14_TRAP, NEW)
    assert trap.clause_type == "term"
    assert trap.classification_confidence == "medium"
    assert trap.secondary_candidate == "renewal"
    assert _one(TERM_M2A_C14_TRAP, V1).clause_type == "term"
    assert _one(TERM_M2C_MANUFACTURING_C12, NEW).clause_type == "term"
    assert _one(TERM_M2C_MANUFACTURING_C12, V1).clause_type == "term"


def test_delivery_vs_payment_dev_clauses():
    """R1 DEV delivery clauses mislabelled payment: v2 says delivery
    (medium, rival payment); a genuine payment clause is untouched
    in both versions."""
    for text in (DELIVERY_SUPPLY_C02, DELIVERY_DIST_C05):
        new = _one(text, NEW)
        assert new.clause_type == "delivery", text
        assert new.classification_confidence == "medium"
        assert new.secondary_candidate == "payment"
        assert _one(text, V1).clause_type == "payment"
    assert _one(PAYMENT_GENUINE, NEW).clause_type == "payment"
    assert _one(PAYMENT_GENUINE, V1).clause_type == "payment"


def test_notices_dev_clauses():
    """R1 DEV notices clauses: v2 says notices; the 'notify' keyword
    and the notice-method subject test do the work. The
    data-breach notice stays data_protection (taxonomy §2.18
    exclusion), and a delivery clause that merely tells the seller
    about a defect stays delivery."""
    for text in (
        NOTICES_DIST_C20,
        NOTICES_DIST_C21,
        NOTICES_NDA_C17,
        NOTICES_SERVICE_C18,
        NOTICES_SUPPLY_C17,
        NOTICES_FRANCHISE_C25,
    ):
        assert _one(text, NEW).clause_type == "notices", text
    assert _one(DATA_PROTECTION_FRANCHISE_C24, NEW).clause_type == "data_protection"
    assert _one(DATA_PROTECTION_FRANCHISE_C24, V1).clause_type == "other"
    assert _one(DELIVERY_M2A_SUPPLY_C03, NEW).clause_type == "delivery"
    assert _one(DELIVERY_M2A_SUPPLY_C03, V1).clause_type == "delivery"


def test_termination_vs_delivery_carry_out():
    """'Carry out an important/material duty' is a breach trigger,
    not delivery performance: v2 says termination; the genuine
    delivery 'carry out the research program' is untouched."""
    new = _one(TERMINATION_CARRY_OUT, NEW)
    assert new.clause_type == "termination"
    assert new.secondary_candidate == "delivery"
    assert _one(TERMINATION_CARRY_OUT, V1).clause_type == "delivery"
    assert _one(DELIVERY_CARRY_OUT_RESEARCH, NEW).clause_type == "delivery"
    assert _one(DELIVERY_CARRY_OUT_RESEARCH, V1).clause_type == "delivery"
    m2d = _one(TERMINATION_CARRY_OUT_M2D, NEW)
    assert m2d.clause_type == "termination"
    assert m2d.classification_confidence == "medium"
    assert m2d.secondary_candidate == "delivery"


def test_termination_vs_payment_non_payment():
    """Ending for non-payment: the exit right is the subject, the
    payment words are the ground and the consequence. v2 says
    termination (medium, rival payment); v1 says payment."""
    new = _one(TERMINATION_NON_PAYMENT, NEW)
    assert new.clause_type == "termination"
    assert new.classification_confidence == "medium"
    assert new.secondary_candidate == "payment"
    assert _one(TERMINATION_NON_PAYMENT, V1).clause_type == "payment"


def test_termination_right_with_payment_consequence():
    """R2 DEV saas-01 c07: a voluntary termination right whose
    consequence is paying out the remaining subscription fees.
    The ending right is the subject, the payment words are the
    consequence — the same operative-effect test as the
    non-payment case, without a non-payment ground. v2 says
    termination (medium, rival payment); v1 says payment."""
    text = (
        "ENDING THE AGREEMENT\n\n"
        "The Customer has the right to terminate this agreement by giving 30 days' "
        "written notice. If the Customer terminates the agreement under this clause, "
        "the Customer must pay for all subscription fees for the remainder of the "
        "then-current subscription period."
    )
    new = _one(text, NEW)
    assert new.clause_type == "termination"
    assert new.classification_confidence == "medium"
    assert new.secondary_candidate == "payment"
    assert _one(text, V1).clause_type == "payment"


def test_payment_late_in_paying():
    """R2 DEV saas-01 c12 (and service-01 c11, supply-01 c12,
    franchise-01 c12): 'late in paying the subscription fee' is
    payment — 'paying' is the attested -ing form of the payment
    keyword 'pay', and it appears only in gold-payment clauses
    across DEV (4/4). v2 says payment; v1 says other (no keyword
    fires: 'paying' is not the whole word 'pay', 'fee' singular
    is not 'fees')."""
    text = (
        "If the Customer is late in paying the subscription fee, the Provider will "
        "contact the Customer to discuss the delay."
    )
    assert _one(text, NEW).clause_type == "payment"
    assert _one(text, V1).clause_type == "other"


def test_assignment_negated_exit_stays_assignment():
    """A change-of-control clause that expressly denies the exit
    right ('no right to end') is assignment, not termination; the
    m2d clause with a real exit right is assignment in both."""
    new = _one(ASSIGNMENT_NO_EXIT, NEW)
    assert new.clause_type == "assignment"
    assert _one(ASSIGNMENT_NO_EXIT, V1).clause_type == "termination"
    assert _one(ASSIGNMENT_M2D_C13, NEW).clause_type == "assignment"
    assert _one(ASSIGNMENT_M2D_C13, V1).clause_type == "assignment"


def test_ip_dev_clauses():
    """R1 DEV ip clauses: 'belong to' / 'right to run' / 'owns' are
    ownership statements, not delivery topics. The warranties
    clauses that merely say a party 'owns' something it warrants
    about stay warranties in both versions."""
    for text in (IP_SUPPLY_C09, IP_SUPPLY_C10):
        new = _one(text, NEW)
        assert new.clause_type == "ip", text
        assert new.secondary_candidate == "delivery"
        assert _one(text, V1).clause_type == "delivery"
    assert _one(IP_FRANCHISE_C02, NEW).clause_type == "ip"
    assert _one(IP_FRANCHISE_C02, V1).clause_type == "other"
    assert _one(IP_OWNS_SAAS, NEW).clause_type == "ip"
    assert _one(IP_OWNS_SAAS, V1).clause_type == "ip"
    for text in (WARRANTIES_LICENCE_OWNS, WARRANTIES_FRANCHISE_OWNS):
        assert _one(text, NEW).clause_type == "warranties", text
        assert _one(text, V1).clause_type == "warranties"


def test_confidentiality_with_subordinate_notify_stays_confidentiality():
    """R1 DEV nda-01 c03 / saas-01 c12: a confidentiality duty with
    a subordinate breach-notification sentence is confidentiality,
    not notices — the notices subject test only rescues clauses
    the keywords gave to delivery / other / termination. (First
    measured as v2 regressions on the full-doc DEV run, fixed by
    the winner guard in the notices test.)"""
    nda_c03 = (
        "2.2 The Receiving Party must keep the Disclosing Party's customer names, "
        "email addresses and phone numbers confidential, must not share that "
        "information with any third party, and must notify the Disclosing Party "
        "within 72 hours after finding any unauthorised sharing of that "
        "information. This duty runs for six months after this agreement ends."
    )
    saas_c12 = (
        "CONFIDENTIALITY\n\n"
        "Each party must keep the other party's business information confidential "
        "and must notify the other party within 72 hours after finding any "
        "unauthorised sharing of it."
    )
    for text in (nda_c03, saas_c12):
        assert _one(text, NEW).clause_type == "confidentiality", text
        assert _one(text, V1).clause_type == "confidentiality"


def test_payment_by_instalments_without_pay_keyword():
    """R1 DEV supply-01 c03: 'The annual fee for the produce is NZD
    240,000, paid in monthly instalments of NZD 20,000' carries no
    v1 payment keyword, so under v1 it reached payment only by
    inheriting its (mislabelled) sibling's label. Under v2 the
    sibling is correctly delivery, so the clause needs its own
    signal: 'instalment'."""
    text = (
        "2.2 The annual fee for the produce is NZD 240,000, paid in monthly "
        "instalments of NZD 20,000."
    )
    assert _one(text, NEW).clause_type == "payment"
    assert _one(text, V1).clause_type == "other"


def test_renewal_at_end_of_initial_term_is_renewal():
    """R2 DEV c05 (all five contracts): 'At the end of the initial
    term, this agreement will renew automatically for further
    periods of one year each.' Gold renewal. The first-period
    exclusion must block only a clause whose SUBJECT is the first
    period ('starts on … continues for an initial term of 24
    months'), not a clause where 'initial term' is only the time
    the renewal takes effect. (First measured as 5 R2 DEV errors
    under v2: the renewal test never fired.)"""
    texts = [
        "3.2 At the end of the initial term, this agreement will renew automatically "
        "for further periods of one year each. The renewal will take effect without "
        "any further action by the parties.",
        "3.2 At the end of the initial term, this agreement will renew automatically "
        "for further periods of five years each. The renewal will take effect without "
        "any further action by the parties.",
        "3.2 At the end of the initial term, this agreement will renew automatically "
        "for further periods of two years each. No further action will be needed for "
        "the renewal to take effect.",
        "3.2 The term of this agreement is two years. At the end of that term, this "
        "agreement will renew automatically for further periods of one year each "
        "unless the Customer gives notice of non-renewal at least 14 days before "
        "the end of the term.",
    ]
    for text in texts:
        got = _one(text, NEW)
        assert got.clause_type == "renewal", text
        assert got.classification_confidence == "medium"
        assert got.secondary_candidate == "term"
        assert _one(text, V1).clause_type == "term"


def test_data_protection_personal_information_breach_notice():
    """R2 DEV nda-01 c18 / franchise-01 c24 / supply-01 c24: a
    data-protection clause that handles 'personal information' and
    notifies about 'a breach of that security' is data_protection,
    not notices (taxonomy §2.18) and not force_majeure (v1 gave it
    force_majeure in full-document context via inheritance from a
    sibling)."""
    texts = [
        "10.2  The Receiving Party will handle the personal information of the "
        "Disclosing Party's staff only as the Disclosing Party directs, will keep "
        "that information secure, will notify the Disclosing Party within 72 hours "
        "of discovering a breach of that security, and will delete the information "
        "within 30 days after this agreement comes to an end.",
        "10.2  The Franchisor will handle the personal information of the "
        "Franchisee's staff only as the Franchisee directs, will keep that "
        "information secure, will notify the Franchisee within 48 hours of "
        "discovering a breach of that security, and will delete the information "
        "within 30 days after this agreement comes to an end.",
    ]
    for text in texts:
        assert _one(text, NEW).clause_type == "data_protection", text
        assert _one(text, V1).clause_type == "other"


def test_definitions_will_have_the_meaning():
    """R2 DEV service-01 c01: 'In this agreement, "Services" will
    have the meaning set out in the engineering services described
    in schedule 1, including the supply of diagnostic kits…' Gold
    definitions. Under v2 the heading-once strip leaves definitions
    at 1 ('defin' in the heading only) and delivery's 'supply of'
    phrase scores 2 — a heading-once side effect, fixed by the
    'will have the meaning' definitions phrase."""
    text = (
        "Clause 1. Definitions\n\n"
        '1.1  In this agreement, "Services" will have the meaning set out in the '
        "engineering services described in schedule 1, including the supply of "
        "diagnostic kits and the training described in that schedule."
    )
    assert _one(text, NEW).clause_type == "definitions"
    assert _one(text, V1).clause_type == "definitions"


def test_confidentiality_keep_secret():
    """R2 DEV nda-01 c03: 'The Receiving Party will keep the pricing
    schedules and customer lists of the Disclosing Party secret… The
    duty will apply during the term of this agreement.' Gold
    confidentiality. The operative word is 'secret' — no
    'confidential' word appears in the clause at all — and 'term'
    wins the 0-vs-1 contest under both versions without it.
    ('secret' is confidentiality in every DEV corpus: m2b 1, m2c 2,
    m2d 1, R1 1, R2 12, zero other-label hits.)"""
    text = (
        "2.2 The Receiving Party will keep the pricing schedules and customer lists "
        "of the Disclosing Party secret, and will not disclose them to any person "
        "outside its own staff who need them for the assessment. The duty will "
        "apply during the term of this agreement."
    )
    got = _one(text, NEW)
    # Confidence varies with the heading the segmenter derives (in
    # the full document the heading is the wrapped first sentence
    # and the scores tie 1–1 → medium, rival term; in isolation
    # the whole first sentence is the heading and 'secret' scores
    # twice → clean win, high). The label is what this test pins.
    assert got.clause_type == "confidentiality", got
    assert _one(text, V1).clause_type == "term"


def test_assignment_ownership_change_grants_end_right():
    """R2 DEV distribution-01 c24 / saas-01 c26: 'If the ownership
    of the Distributor changes, the Supplier will be entitled to
    bring this agreement to an end on 30 days' notice.' Gold
    assignment. The ending right is CONDITIONED on the ownership
    change — that is what makes it assignment, not termination —
    and 'ownership of' here is a change-of-control phrase, not an
    IP ownership statement. (First measured as a v2 regression:
    ip won on the 'ownership of' keyword.)"""
    texts = [
        "12.1 If the ownership of the Distributor changes, the Supplier will be "
        "entitled to bring this agreement to an end on 30 days' notice.",
        "12.1 If the ownership of the Customer changes, the Provider will be "
        "entitled to bring this agreement to an end on 30 days' notice.",
    ]
    for text in texts:
        got = _one(text, NEW)
        assert got.clause_type == "assignment", text
        assert got.classification_confidence == "medium"
        assert got.secondary_candidate == "ip"
        assert _one(text, V1).clause_type == "ip"


def test_ip_ownership_statement_still_ip():
    """Guards the assignment fix above: a genuine IP ownership
    statement ('keeps/retains ownership of its background
    platform / pre-existing materials and grants a licence') stays
    ip under both versions — 'ownership of' without a change word
    nearby is IP, not assignment."""
    texts = [
        "The Provider keeps ownership of its background platform and grants the "
        "Customer a licence to use it for the Customer's own business.",
        "6.2 The Supplier retains ownership of its pre-existing materials and "
        "grants the Customer a licence to use them for the Services.",
    ]
    for text in texts:
        assert _one(text, NEW).clause_type == "ip", text
        assert _one(text, V1).clause_type == "ip"


def test_delivery_access_phrasing():
    """'Must give the Customer access to the software' is delivery
    (v1: other/low — no keyword at all)."""
    new = _one(DELIVERY_SAAS_ACCESS, NEW)
    assert new.clause_type == "delivery"
    assert _one(DELIVERY_SAAS_ACCESS, V1).clause_type == "other"


# --- Task 2: segmentation boundary (D1 c05) ------------------------------


def test_wrapped_date_line_is_not_a_section_heading():
    """R1 DEV nda-01 c04/c05: the wrapped continuation line '14
    January 2031.' is body text of clause 3.1, not a section
    heading that attaches to 3.2. Under v2 the spans are exact;
    under v1 clause 3.2 absorbs the date line (pinned)."""
    pages = _pages(
        "3. Term\n"
        "3.1 This agreement starts on 15 January 2029 and runs for two years, ending on\n"
        "14 January 2031.\n"
        "3.2 When the first two-year term ends, this agreement renews automatically for\n"
        "further terms of one year each unless either party gives written notice that\n"
        "it does not want to renew.\n"
    )
    new = segment_document(pages, classifier_version=NEW)
    assert [c.clause_number for c in new] == ["3.1", "3.2"]
    assert new[0].text_content.endswith("14 January 2031.")
    assert new[1].text_content.startswith("3.2 When the first two-year term ends")
    assert new[1].clause_type == "renewal"
    validate_spans(new, _joined_text(pages))
    old = segment_document(pages, classifier_version=V1)
    assert [c.clause_number for c in old] == ["3.1", "3.2"]
    assert old[1].text_content.startswith("14 January 2031.")
    assert old[1].clause_type == "term"


# --- Task 3: structural fixes --------------------------------------------


def test_secondary_candidate_is_persisted():
    """The rival is a first-class output of the classifier
    (``SegmentedClause.secondary_candidate``) and — since migration
    010 (M3-C-R1, X-03 Option A, docs/m3/34) — it IS stored on the
    persisted ``clauses`` table, bound to the row's
    ``classifier_version``. This replaces the M3-C pin that asserted
    the residual (no column, X-03 unable to fire on persisted rows);
    the residual is closed by the authorized migration, so the pin
    now asserts the closure. Persistence itself is covered by
    ``test_x03_persistence.py``; this pins the model + in-memory
    agreement."""
    from app.models.tables import Clause

    assert hasattr(Clause, "secondary_candidate")
    assert _one(FM_R1, NEW).secondary_candidate == "termination"
    assert _one(FM_R1, V1).secondary_candidate is None


def test_frozen_classify_default_untouched():
    """``_classify`` with two arguments keeps the frozen m2a-rules-2
    matchers (``test_m2b_comparison.py`` depends on this)."""
    label, _score = _classify("Term and Renewal", TERM_M2A_C14_TRAP)
    assert label == "term"


# --- determinism / spans ---------------------------------------------------


def test_every_span_reconstructs_exact_text_v2():
    pages = _pages(
        "FRANCHISE AGREEMENT\n\n"
        "A. Definitions\n"
        'A.1 "Territory" means the suburb of Katoomba.\n\n'
        "Service Description\n\n"
        "The Provider must make the platform available to the Customer.\n\n"
        "11. Events outside a party's control\n"
        "11.1 If a flood, fire or government order stops a party from performing, that "
        "party is not liable for the delay while the event goes on.\n\n"
        "1. Term\nThis Agreement starts on the date it is signed and continues for ten years."
    )
    clauses = segment_document(pages, classifier_version=NEW)
    joined = _joined_text(pages)
    validate_spans(clauses, joined)
    assert [c.clause_number for c in clauses] == ["A.1", None, "11.1", "1"]
    for prev, cur in zip(clauses, clauses[1:], strict=False):
        assert prev.end_char <= cur.start_char


def test_determinism_run_twice_identical_v2():
    pages = _pages(
        'A. Definitions\nA.1 "Widget" means a thing.\n\n'
        "B. Fees\nB.1 The Buyer must pay the fee within thirty days.\n\n"
        "11. Events outside a party's control\n"
        "11.1 If a flood stops a party from performing, that party is not liable "
        "for the delay while the event goes on."
    )
    assert segment_document(pages, classifier_version=NEW) == segment_document(
        pages, classifier_version=NEW
    )
