"""Unit tests for deterministic clause segmentation, m2c-rules-7
(docs/m3/42-m3c-r3-classifier-changes-revision.md).

Pure-function tests only: no database, no network, no I/O. All clause
wording is fresh synthetic text written for these tests, with invented
parties (Aldermore Trading Ltd / Briarfield Stores Ltd / Calder & Wren
Ltd — the design doc's parties, docs/m3/41 §4) — never copied from any
corpus. The shapes are the design doc's §4 list (docs/m3/41): the
token-less paraphrase confidentiality shapes and their hard negatives.

What v7 is: the ``m2c-rules-6`` rules unchanged (M1, the
prohibition-duty conjunction credit, preserved verbatim), PLUS the
paraphrase-duty credit (docs/m3/41 §3.2, mechanism M7) — nine bounded,
clause-aware, duty-anchored arms, evaluated as a credit step in the
same position as M1 (after the v7 gate, before winner selection):

- Arm 1 — keep-to-itself: ``keep`` within 80 chars of ``to itself``.
- Arm 2 — hand-over-to-no-outsider: ``not hand over`` within 60 of
  ``to any outsider``.
- Arm 3 — safeguard/protect-from-being-seen: ``(safeguard|protect)``
  within 80 of ``(from|against) being seen`` (BOTH prepositions).
- Arm 4 — use-only-and-copy-nothing (CONJUNCTION, same sentence):
  ``use`` within 120 of ``only for`` AND ``not copy``.
- Arm 5 — circulate-nothing-beyond-staff: ``not circulate`` within
  60 of ``beyond its own staff``.
- Arm 6 — give-back-and-keep-no-copies (CONJUNCTION, same sentence):
  ``give back`` AND ``not keep any copy`` (no window between halves).
- Arm 7 — private-business: ``treat`` within 80 of
  ``as the private business``.
- Arm 8 — not-publish, PRIMARY arm only: ``not publish or post``
  (adjacent). The secondary arm (``not publish … anywhere``) is
  DROPPED — see §4 H5 and docs/m3/42 §3 (R2 resolution).
- Arm 9 — regard-as-confidential: ``regard`` within 80 of
  ``as confidential`` (a credit pattern, NOT a duty-list widening).
- Credit conditions (ALL must hold): any arm matches WITHIN ONE
  SENTENCE (docs/m3/42 §3, R1 resolution — same-sentence scoping,
  a measured deviation from doc 41 §3.2 as specified, which said
  same-clause) AND the confidentiality row's ``matched`` list is
  empty after the gate (stem-less only; also what keeps M1 and M7
  disjoint) AND the data_protection row's ``matched`` list is empty
  (the DP guard — defence-in-depth on current evidence, see §5).
  +2 (body-phrase weight), NOT +1: the side-effect points
  (``publish`` → ip 1, ``pay`` → payment 1) mean +1 would tie and
  win only by taxonomy order.
- Confidence treatment (a requirement): a label resting SOLELY on
  the credit is capped at medium and records the runner-up as
  rival (``overridden=True`` in the ``_classify_v2`` return drives
  the cap in ``segment_document``).
- Indemnity: there is NO blanket indemnity-verb block on the
  credit. Combined clauses are decided by the indemnity subject
  test's ordering (test 4), exactly as for M1 (docs/m3/40 §9 defect
  D-1, variant (b)). Documented deviation from the H7 analogue:
  the M7 patterns are NOT in ``_SECRECY_DUTY_RE_V5``, so a
  paraphrase-first combined clause does NOT block the indemnity
  test — it goes indemnity, the safe direction (H16 pins it).

Deliberately NOT changed (docs/m3/41 §2.3–§2.9, docs/m3/42 §8 —
each with measured evidence in the doc):
- the gate fallback (R2 mechanism 2 / M3): STAYS REJECTED — it is
  gated on the ``confidential`` stem and therefore cannot see a
  stem-less clause at all, and the R2 measured regression stands
  (5 genuine DEV CS-01 findings lost + 1 mislabel). Pinned by the
  §4 tests inherited from v6 (remedies-only sentence stays
  ``other``; survival clause carries no confidentiality rival;
  notices clause mentioning Confidential Material stays
  notices);
- duty-list widening (M7b: ``treat`` → ``treat|regard``,
  ``to any person`` → ``to any (other )?person``): NOT shipped —
  M7 subsumes it on every clause it touches, with a better
  confidence treatment and without touching the frozen v5 duty
  regex. Pinned by P11 (regard-as-confidential credits at medium
  with a rival, not at high on a restored stem) and P1 (the
  keep-to-itself shape credits at medium, not at high on the
  heading stem);
- per-idiom phrase keywords (M7c): NOT shipped — a keyword fires
  on mention, not on duty, carries no DP guard and no
  matched-empty bound. Pinned by H12 (definitions mentioning the
  idioms stay ``definitions``);
- the generic restriction-duty family (M7a): NOT shipped — it
  recovers only half the missed clauses (CS 0.667 max) and its
  verb list collides with assignment/IP drafting. Pinned by H8
  (assignment restriction stays ``assignment``) and H9/H10/H11
  (single halves stay put);
- heading-aware scoring: NOT shipped — a "Confidentiality"
  heading precedes 6 genuine confidentiality clauses AND 6
  genuine indemnity clauses on DEV (50% FP). Pinned by H17
  (indemnity under a Confidentiality heading stays indemnity)
  and P12 (keep-to-itself recovers on the BODY alone);
- M1a / M1b single-half credits: rejected (docs/m3/38 §2.3–2.4).
  The same logic applies INSIDE M7: the two conjunction arms
  exist precisely because their halves alone are not
  confidentiality signals. Pinned by H9/H10/H11;
- M2 (duration demotion), M4 (1–0 floor), M6 (heading /
  cross-reference): not shipped (docs/m3/38 §2.6/§2.8/§2.9).

Known measured outcomes asserted here (NOT hidden, NOT reworded
away — docs/m3/42 §9):
- H3 (DP paraphrase evading the keyword list): the mechanism
  labels it ``confidentiality`` — a measured FP direction
  (open risk R3; the DP guard reads the DP keyword list and no
  stronger);
- H6 (IP licence, use-only + copy): the mechanism labels it
  ``confidentiality`` — a measured FP against the taxonomy §4.1
  ``ip`` reading (open risk R2; coordinator decision owed);
- H18 (premises "keep … to itself"): the mechanism labels it
  ``confidentiality`` — a measured FP (open risk R2; the arm
  carries no information-object anchor, per the design rule
  against object vocabulary);
- H11 (IP return, "keep no copies"): labels ``termination`` 1,
  NOT ``ip`` — the design's expectation is wrong on the label
  (``on termination`` matches the ``terminat`` keyword); the
  arm-6 pin (no credit — the verb is "return", not "give back")
  holds, and is what this test pins;
- H20 (exceptions fragment): labels ``renewal`` 1, NOT ``other``
  — the design's expectation is wrong on the label (``does not
  extend`` matches the ``extend`` keyword); the M7 pin (no arm
  matches, no credit) holds, and is what this test pins;
- P2 (four-item object list): does NOT credit — the keep→itself
  gap is 90 chars, beyond the 80-char window (docs/m3/41 §5 R4:
  thin window margins). Asserted as the measured window-bound
  pin, not reworded shorter;
- P6/P10/P13 as designed through ``segment_document``: the
  heading double-count (defect D-2, docs/m3/40 §9) flips them
  to ``delivery``/``ip`` — a side-effect keyword in the first
  sentence scores twice (heading + body) and wins the 2–2 tie
  on heading_hit. The design's expectations hold only at
  ``_classify_v2`` level (heading=None), not through the
  pipeline. Asserted as the MEASURED outcome (§6).

Red-green: these tests were written against ``m2c-rules-6`` first —
every ``v7`` assertion failed there (``ImportError`` for the v7
patterns / ``ValueError: unknown classifier version`` for the
version itself, or the v6 label where the behaviour differs)
before the v7 implementation landed. The frozen-version tests in
§8 pass under v6 and under v7 alike.
"""

import pytest

from app.services.extraction import ExtractedPage
from app.services.segmentation import (
    _KEYWORD_PATTERNS_V2,
    _KEYWORD_PATTERNS_V4,
    ACTIVE_CLASSIFIER_VERSION,
    CLASSIFIER_VERSION,
    CLASSIFIER_VERSION_V1,
    CLASSIFIER_VERSION_V2,
    CLASSIFIER_VERSION_V3,
    CLASSIFIER_VERSION_V4,
    KNOWN_CLASSIFIER_VERSIONS,
    _classify_v2,
    _subject_override,
    segment_document,
)

NEW = "m2c-rules-7"
V6 = "m2c-rules-6"
V5 = "m2c-rules-5"
V4 = "m2c-rules-4"
V3 = "m2c-rules-3"
V2 = "m2c-rules-2"
V1 = CLASSIFIER_VERSION_V1
OLD = CLASSIFIER_VERSION


def _v7_patterns():
    """The v7 keyword patterns (deferred import: they do not exist
    under v6, so importing them at module level would fail collection
    there — the red phase is per-test, not whole-file)."""
    from app.services.segmentation import _KEYWORD_PATTERNS_V7

    return _KEYWORD_PATTERNS_V7


def _v7_rules():
    from app.services.segmentation import _KEYWORD_RULES_V7

    return _KEYWORD_RULES_V7


def _v6_patterns():
    from app.services.segmentation import _KEYWORD_PATTERNS_V6

    return _KEYWORD_PATTERNS_V6


def _v6_rules():
    from app.services.segmentation import _KEYWORD_RULES_V6

    return _KEYWORD_RULES_V6


def _v5_patterns():
    from app.services.segmentation import _KEYWORD_PATTERNS_V5

    return _KEYWORD_PATTERNS_V5


def _v5_rules():
    from app.services.segmentation import _KEYWORD_RULES_V5

    return _KEYWORD_RULES_V5


def _pages(*texts: str) -> list[ExtractedPage]:
    return [
        ExtractedPage(page_number=i + 1, text=t, quality="good", char_count=len(t))
        for i, t in enumerate(texts)
    ]


def _all(text: str, version: str):
    return segment_document(_pages(text), classifier_version=version)


def _classify7(heading, content):
    """_classify_v2 under the v7 patterns."""
    return _classify_v2(heading, content, _v7_patterns())


def _classify6(heading, content):
    """_classify_v2 under the v6 patterns."""
    return _classify_v2(heading, content, _v6_patterns())


def _classify5(heading, content):
    """_classify_v2 under the v5 patterns."""
    return _classify_v2(heading, content, _v5_patterns())


def _gap(verb: str, target: str, text: str) -> int:
    """Characters between the end of ``verb`` and the start of ``target``.

    This is the distance the arm regexes' ``[\\s\\S]{0,N}`` windows
    measure, so a test can pin a phrase's gap numerically instead
    of relying on the label alone.
    """
    verb_at = text.lower().index(verb.lower())
    target_at = text.lower().index(target.lower(), verb_at + len(verb))
    return target_at - (verb_at + len(verb))


# ---------------------------------------------------------------------------
# §1. Version registration (all three places — docs/m2/01 §15.1a)
# ---------------------------------------------------------------------------


def test_version_constants_v7():
    from app.services.segmentation import CLASSIFIER_VERSION_V5, CLASSIFIER_VERSION_V6

    assert ACTIVE_CLASSIFIER_VERSION == "m2c-rules-7"
    assert CLASSIFIER_VERSION == "m2a-rules-2"  # frozen, never edited
    assert CLASSIFIER_VERSION_V1 == "m2c-rules-1"  # frozen
    assert CLASSIFIER_VERSION_V2 == "m2c-rules-2"  # frozen
    assert CLASSIFIER_VERSION_V3 == "m2c-rules-3"  # frozen
    assert CLASSIFIER_VERSION_V4 == "m2c-rules-4"  # frozen
    assert CLASSIFIER_VERSION_V5 == "m2c-rules-5"  # frozen
    assert CLASSIFIER_VERSION_V6 == "m2c-rules-6"  # frozen by this bump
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


def test_risk_rules_registers_v7():
    from app.services import risk_rules, segmentation

    assert "m2c-rules-7" in risk_rules.KNOWN_CLASSIFIER_VERSIONS
    assert "m2c-rules-6" in risk_rules.KNOWN_CLASSIFIER_VERSIONS  # preserved
    assert risk_rules.KNOWN_CLASSIFIER_VERSIONS == segmentation.KNOWN_CLASSIFIER_VERSIONS


def test_segmentation_quality_registers_v7():
    from app.services.segmentation_quality import FLAG_VERSIONS, SAME_LABEL_GUARD_VERSIONS

    assert "m2c-rules-7" in SAME_LABEL_GUARD_VERSIONS
    assert "m2c-rules-7" in FLAG_VERSIONS
    assert "m2c-rules-6" in SAME_LABEL_GUARD_VERSIONS  # preserved
    assert "m2c-rules-6" in FLAG_VERSIONS  # preserved


def test_unknown_version_still_rejected():
    with pytest.raises(ValueError, match="unknown classifier version"):
        _all("1. Term\n1.1 This agreement lasts one year.", "m2c-rules-9")


def test_v7_rules_are_v6_rules():
    # No keyword changes in v7: the rules object is the v6 one, and
    # the patterns object is a fresh compilation of the same rules
    # (a DISTINCT object, so the identity gates select v7).
    assert _v7_rules() is _v6_rules()
    assert _v7_patterns() is not _v6_patterns()
    assert _v7_patterns() == _v6_patterns()


def test_v7_gate_is_v6_gate_on_stem_bearing_clauses():
    # The v7 gate uses the same frozen v5 regex: on a clause whose
    # confidentiality evidence is a stem, v7 and v6 agree exactly
    # (the credit never fires — the matched list is non-empty).
    text = (
        "Aldermore Trading Ltd shall treat the licensor's price lists "
        "and customer lists as confidential."
    )
    assert _classify7(None, text) == _classify6(None, text)
    assert _classify7(None, text)[0] == "confidentiality"


def test_v7_preserves_v6_prohibition_credit():
    # M1 (docs/m3/38 §3.2) is preserved unchanged under v7: the v6
    # P1 shape credits identically, and the v7 result equals the v6
    # result tuple-for-tuple (the M7 step cannot stack on it — the
    # M1 marker makes the matched list non-empty).
    text = (
        "The Vendor shall not use or disclose the Purchaser's recipes and client "
        "rosters, and shall prohibit any unauthorised use or disclosure of them "
        "by its employees. The duty shall run for the term of this Agreement."
    )
    assert _classify7(None, text) == _classify6(None, text)
    assert _classify7(None, text) == ("confidentiality", 2, "term", True)


# ---------------------------------------------------------------------------
# §2. The targeted defect: token-less paraphrase clauses (red-green core)
#     Design doc §4.1 P1–P13. All §2 cases are _classify_v2-level
#     (heading=None unless stated), exactly as the design's simulation
#     measured them; §6 covers what changes through segment_document.
# ---------------------------------------------------------------------------

# P1 — keep-to-itself (arm 1). Three-item object list: the keep→
# "to itself" gap is 70 chars (attested DEV max 68, window 80).
P1 = (
    "The Supplier shall keep the Buyer's brewery recipes, distributor "
    "lists and wholesale tariffs to itself for three years after this "
    "Agreement ends, and shall keep them from every other person."
)
# P2 — keep-to-itself, long object (arm 1 window bound). Four-item
# object list: the gap is 90 chars, BEYOND the 80-char window — see
# test_p2_four_item_object_exceeds_window below.
P2 = (
    "The Supplier shall keep the Buyer's brewery recipes, distributor "
    "lists, wholesale tariffs and delivery schedules to itself for "
    "three years after this Agreement ends, and shall keep them from "
    "every other person."
)
# P3 — hand-over-to-no-outsider (arm 2).
P3 = (
    "2.2 The Buyer shall not hand over the Supplier's factory drawings and "
    "wholesale tariffs to any outsider, and shall not use them for any purpose "
    "other than the work under this Agreement."
)
# P4 — safeguard-against-being-seen (arm 3, "against"). The
# preposition is the test: a "from"-only arm fails this case.
P4 = (
    "2.3 The Supplier shall safeguard the Buyer's brewery recipes against being seen "
    "by any person outside its own staff for three years after this Agreement ends."
)
# P5 — protect-from-being-seen (arm 3, "from"). Mirror of P4; both
# prepositions must work.
P5 = (
    "2.1 The Buyer shall protect the Supplier's distributor lists from being seen "
    "by any person outside its own staff for six months after this Agreement ends."
)
# P6 — use-only-and-copy-nothing (arm 4 conjunction). Exercises the
# 120 window (gap 72) AND the `pay` → payment 1 side effect; +2 must
# still win clean, rival `payment` (at _classify_v2 level — see
# §6/D-2 for the pipeline).
P6 = (
    "2.2 The Supplier shall use the Buyer's factory drawings, warehouse layouts and "
    "delivery schedules only for the work under this Agreement, and shall not copy "
    "them or let any other person copy them. If the Supplier allows any of that "
    "information to reach another person contrary to this clause, the Supplier shall "
    "pay the Buyer for any loss that follows."
)
# P7 — circulate-nothing-beyond-staff (arm 5).
P7 = (
    "2.3 The Buyer shall not circulate the Supplier's brewery recipes beyond its own "
    "staff, and shall keep them away from outsiders for three years after this Agreement ends."
)
# P8 — give-back-and-keep-no-copies (arm 6 conjunction).
P8 = (
    "2.2 The Supplier shall give back all papers and files holding the Buyer's factory "
    "drawings when the Buyer asks for them, and shall not keep any copy for itself."
)
# P9 — private-business (arm 7).
P9 = (
    "2.3 The Buyer shall treat the Supplier's brewery recipes and distributor lists as "
    "the private business of the Supplier for three years after this Agreement ends."
)
# P10 — not-publish, primary arm (arm 8). Exercises the `publish` →
# ip 1 side effect; +2 must still win clean, rival `ip` (at
# _classify_v2 level — see §6/D-2 for the pipeline).
P10 = (
    "18.1 The Supplier shall not publish or post the Buyer's factory drawings "
    "anywhere for three years after this Agreement ends."
)
# P11 — regard-as-confidential (arm 9). Under a misleading "Cover for
# Loss" heading — the stem is in the body, the duty regex does not
# match, the arm must fire.
P11 = (
    "18.1 The Buyer shall regard the Confidential Material as confidential for three years "
    "after this Agreement ends, and shall not permit any other person to use it."
)
# P13 — with a survival duration (arm 4). The P6 shape plus "for
# three years after this Agreement ends" in place of the payment
# sentence. (CS-02 interaction: the recovered clause states its own
# survival duration.) NOTE: "delivery schedules" is a delivery
# keyword, so the runner-up is `delivery` — see §6/D-2.
P13 = (
    "2.2 The Supplier shall use the Buyer's factory drawings, warehouse layouts and "
    "delivery schedules only for the work under this Agreement for three years after "
    "this Agreement ends, and shall not copy them or let any other person copy them."
)


def test_p1_keep_to_itself_is_confidentiality_under_v7():
    assert _gap("keep", "to itself", P1) == 70
    (label, score, rival, overridden) = _classify7(None, P1)
    assert label == "confidentiality"
    assert score == 2  # the +2 credit, not a keyword point
    assert rival is None  # no runner-up scored at all
    assert overridden is True  # sole-credit flag → medium cap
    clauses = _all(f"2.1 {P1}", NEW)
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate is None


def test_p1_is_definitions_under_v6():
    # Red phase: v6 has no paraphrase credit, so the clause falls to
    # the zero-score default (the heading stem, if any, is stripped
    # by the gate — here there is no stem at all).
    (label, score, rival, _overridden) = _classify6(None, P1)
    assert label == "definitions"
    assert score == 0
    assert rival is None


def test_p2_four_item_object_exceeds_window():
    # [WINDOW-BOUND PIN — docs/m3/41 §5 R4.] The four-item object
    # list puts the keep→"to itself" gap at 90 chars, beyond the
    # arm-1 window of 80, so NO credit is awarded — the clause
    # labels `delivery` 1 on the "delivery schedules" keyword
    # alone. This is the measured outcome, asserted loudly: the
    # case must NOT be reworded shorter to fit the window, and a
    # future window widening must flip this test deliberately.
    assert _gap("keep", "to itself", P2) == 90
    (label, score, rival, overridden) = _classify7(None, P2)
    assert label == "delivery"
    assert score == 1
    assert rival is None
    assert overridden is False
    clauses = _all(f"2.1 {P2}", NEW)
    assert clauses[0].clause_type == "delivery"
    assert clauses[0].classification_confidence == "high"


def test_p2_is_delivery_under_v6():
    # Red phase counterpart (same label — the window bound is a v7
    # property, and v6 agrees here by having no credit at all).
    (label, score, _rival, _overridden) = _classify6(None, P2)
    assert label == "delivery"
    assert score == 1


def test_p3_hand_over_to_no_outsider_is_confidentiality_under_v7():
    (label, score, rival, overridden) = _classify7(None, P3)
    assert label == "confidentiality"
    assert score == 2
    assert rival is None
    assert overridden is True
    clauses = _all(P3, NEW)
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate is None


def test_p3_is_definitions_under_v6():
    (label, score, _rival, _overridden) = _classify6(None, P3)
    assert label == "definitions"
    assert score == 0


def test_p4_safeguard_against_being_seen_is_confidentiality_under_v7():
    (label, score, rival, overridden) = _classify7(None, P4)
    assert label == "confidentiality"
    assert score == 2
    assert rival is None
    assert overridden is True


def test_p4_is_definitions_under_v6():
    (label, score, _rival, _overridden) = _classify6(None, P4)
    assert label == "definitions"
    assert score == 0


def test_p5_protect_from_being_seen_is_confidentiality_under_v7():
    (label, score, rival, overridden) = _classify7(None, P5)
    assert label == "confidentiality"
    assert score == 2
    assert rival is None
    assert overridden is True


def test_p5_is_definitions_under_v6():
    (label, score, _rival, _overridden) = _classify6(None, P5)
    assert label == "definitions"
    assert score == 0


def test_p6_use_only_and_copy_nothing_is_confidentiality_under_v7():
    assert _gap("use", "only for", P6) == 72
    (label, score, rival, overridden) = _classify7(None, P6)
    assert label == "confidentiality"
    assert score == 2
    assert rival == "payment"  # the `pay` side effect, recorded
    assert overridden is True
    # NOTE: through segment_document this clause is `delivery` —
    # see test_d2_p6_as_designed_in_pipeline (§6). The
    # _classify_v2-level expectation is the design's.


def test_p6_is_payment_under_v6():
    # Red phase: v6 has no credit, so the `pay` keyword alone
    # decides the clause for payment.
    (label, score, rival, _overridden) = _classify6(None, P6)
    assert label == "payment"
    assert score == 1
    assert rival == "delivery"  # the "delivery schedules" 1–1 tie


def test_p7_circulate_beyond_staff_is_confidentiality_under_v7():
    (label, score, rival, overridden) = _classify7(None, P7)
    assert label == "confidentiality"
    assert score == 2
    assert rival is None
    assert overridden is True
    clauses = _all(P7, NEW)
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate is None


def test_p7_is_definitions_under_v6():
    (label, score, _rival, _overridden) = _classify6(None, P7)
    assert label == "definitions"
    assert score == 0


def test_p8_give_back_and_keep_no_copies_is_confidentiality_under_v7():
    (label, score, rival, overridden) = _classify7(None, P8)
    assert label == "confidentiality"
    assert score == 2
    assert rival is None
    assert overridden is True
    clauses = _all(P8, NEW)
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate is None


def test_p8_is_definitions_under_v6():
    (label, score, _rival, _overridden) = _classify6(None, P8)
    assert label == "definitions"
    assert score == 0


def test_p9_private_business_is_confidentiality_under_v7():
    (label, score, rival, overridden) = _classify7(None, P9)
    assert label == "confidentiality"
    assert score == 2
    assert rival is None
    assert overridden is True


def test_p9_is_definitions_under_v6():
    (label, score, _rival, _overridden) = _classify6(None, P9)
    assert label == "definitions"
    assert score == 0


def test_p10_not_publish_primary_is_confidentiality_under_v7():
    (label, score, rival, overridden) = _classify7(None, P10)
    assert label == "confidentiality"
    assert score == 2
    assert rival == "ip"  # the `publish` side effect, recorded
    assert overridden is True
    # NOTE: through segment_document this clause is `ip` — see
    # test_d2_p10_as_designed_in_pipeline (§6).


def test_p10_is_ip_under_v6():
    # Red phase: v6 has no credit, so the `publish` keyword alone
    # decides the clause for ip.
    (label, score, rival, _overridden) = _classify6(None, P10)
    assert label == "ip"
    assert score == 1
    assert rival is None


def test_p11_regard_as_confidential_is_confidentiality_under_v7():
    # Under a misleading "Cover for Loss" heading — the stem is in
    # the body ("Confidential Material … as confidential"), the
    # v5 duty regex does not match ("regard" is not "treat",
    # "permit" is not a duty verb), so the gate zeroes the stem
    # and arm 9 fires on the body alone. This is a CREDIT at
    # medium with a rival, NOT a duty-list widening (M7b): the
    # frozen v5 regex stays untouched.
    (label, score, rival, overridden) = _classify7("Cover for Loss", P11)
    assert label == "confidentiality"
    assert score == 2
    assert rival is None
    assert overridden is True
    clauses = _all(P11, NEW)
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate is None


def test_p11_is_definitions_under_v6():
    (label, score, _rival, _overridden) = _classify6("Cover for Loss", P11)
    assert label == "definitions"
    assert score == 0


def test_p12_keep_to_itself_under_confidentiality_heading_is_confidentiality_under_v7():
    # P1 under a "Confidentiality" section heading: the gate zeroes
    # the heading stem (no duty match), and arm 1 fires on the body
    # alone. Pins the §2.6 finding that no heading rule is needed —
    # the heading contributes nothing to M7.
    (label, score, rival, overridden) = _classify7("Confidentiality", P1)
    assert label == "confidentiality"
    assert score == 2
    assert rival is None
    assert overridden is True
    clauses = _all(f"Confidentiality\n2.1 {P1}", NEW)
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate is None


def test_p12_is_definitions_under_v6():
    (label, score, _rival, _overridden) = _classify6("Confidentiality", P1)
    assert label == "definitions"
    assert score == 0


def test_p13_survival_duration_is_confidentiality_under_v7():
    (label, score, rival, overridden) = _classify7(None, P13)
    assert label == "confidentiality"
    assert score == 2
    assert rival == "delivery"  # "delivery schedules", recorded
    assert overridden is True
    # NOTE: through segment_document this clause is `delivery` —
    # see test_d2_p13_as_designed_in_pipeline (§6).


def test_p13_is_delivery_under_v6():
    (label, score, rival, _overridden) = _classify6(None, P13)
    assert label == "delivery"
    assert score == 1
    assert rival is None


# ---------------------------------------------------------------------------
# §3. Each arm family (positives + drafting variants + window bounds)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "body,rival",
    [
        # Arm 3 preposition variants: "from" and "against" both work.
        (
            "Aldermore Trading Ltd shall protect the Buyer's brewery recipes "
            "from being seen by any person outside its own staff for three "
            "years after this Agreement ends.",
            None,
        ),
        (
            "Aldermore Trading Ltd shall safeguard the Buyer's brewery recipes "
            "against being seen by any person outside its own staff for three "
            "years after this Agreement ends.",
            None,
        ),
        # Arm 3 verb variants: safeguard / protect only.
        (
            "Aldermore Trading Ltd shall safeguard the Buyer's distributor "
            "lists from being seen by any person outside its own staff.",
            None,
        ),
        (
            "Aldermore Trading Ltd shall protect the Buyer's distributor "
            "lists against being seen by any person outside its own staff.",
            None,
        ),
        # Arm 9 object variants.
        (
            "Aldermore Trading Ltd shall regard the Supplier's factory "
            "drawings as confidential for three years after this Agreement ends.",
            None,
        ),
        # Arm 2 object variants.
        (
            "Aldermore Trading Ltd shall not hand over the Supplier's wholesale "
            "tariffs to any outsider, and shall keep them from every other person.",
            None,
        ),
        # Arm 5 object variants.
        (
            "Aldermore Trading Ltd shall not circulate the Supplier's factory "
            "drawings beyond its own staff for three years after this Agreement ends.",
            None,
        ),
        # Arm 7 object variants.
        (
            "Aldermore Trading Ltd shall treat the Supplier's wholesale "
            "tariffs as the private business of the Supplier for three years "
            "after this Agreement ends.",
            None,
        ),
        # Arm 8 primary-arm variants: "publish or post" in either order
        # is the same adjacent pair. Rival `ip`: the `publish` keyword.
        (
            "Aldermore Trading Ltd shall not publish or post the Supplier's "
            "factory drawings anywhere for three years after this Agreement ends.",
            "ip",
        ),
    ],
)
def test_paraphrase_family_positives(body, rival):
    (label, score, got_rival, overridden) = _classify7(None, body)
    assert label == "confidentiality", body
    assert score == 2, body
    assert got_rival == rival, body
    assert overridden is True, body


@pytest.mark.parametrize(
    "body",
    [
        # "shield" / "guard" / "hide" are NOT in the arm-3 verb list
        # (no attestation — docs/m3/41 §3.2): the arm must not fire.
        (
            "Aldermore Trading Ltd shall shield the Buyer's brewery recipes "
            "from being seen by any person outside its own staff."
        ),
        (
            "Aldermore Trading Ltd shall guard the Buyer's brewery recipes "
            "from being seen by any person outside its own staff."
        ),
        (
            "Aldermore Trading Ltd shall hide the Buyer's brewery recipes "
            "from being seen by any person outside its own staff."
        ),
        # "keep … safe" is not an arm (docs/m3/41 §2.1: it matches
        # only the 6 DP clauses on DEV).
        (
            "Aldermore Trading Ltd shall keep the Buyer's brewery recipes "
            "safe with reasonable security measures."
        ),
        # "to themselves" (plural) is not "to itself" — the arm-1
        # frame is the reflexive singular.
        (
            "Aldermore Trading Ltd shall keep the Buyer's brewery recipes "
            "to themselves for three years after this Agreement ends."
        ),
        # Bare "circulate" with no tail is a single word with no
        # operative frame (M5-style; do not ship the bare word).
        (
            "Aldermore Trading Ltd shall not circulate the Buyer's brewery "
            "recipes to any person outside its own staff."
        ),
        # Bare "private business" with no "treat … as" frame is a
        # mention, not a duty (M7c).
        (
            "Aldermore Trading Ltd shall not discuss the Buyer's private "
            "business with any person outside its own staff."
        ),
    ],
)
def test_paraphrase_family_negatives(body):
    (label, score, _rival, overridden) = _classify7(None, body)
    assert score == 0, body
    assert overridden is False, body


def test_treat_as_confidential_is_keyword_not_credit():
    # "treat … as confidential" is a DUTY match (v5 alt 7), not an
    # arm-9 match — and it is stem-bearing, so no credit is
    # involved: the clause labels confidentiality on the keyword
    # alone (score 1, not a credit 2). The M7b widening
    # ("treat" → "treat|regard") is NOT shipped; arm 9 covers the
    # "regard" shape as a credit instead.
    (label, score, _rival, overridden) = _classify7(
        None,
        "Aldermore Trading Ltd shall treat the Buyer's brewery recipes "
        "as confidential for three years after this Agreement ends.",
    )
    assert label == "confidentiality"
    assert score == 1  # keyword point, NOT a credit
    assert overridden is False


def test_arm1_window_80_fires():
    # Gap exactly 80 chars between "keep" and "to itself": inside
    # the window, so the credit fires. The filler is inert words
    # (no keyword) so the label is the credit alone. Gap arithmetic:
    # " the Buyer's " (13) + filler + " " (1) = 80, so filler is 66.
    filler = "x" * 66
    text = (
        "Aldermore Trading Ltd shall keep the Buyer's " + filler + " to itself "
        "for three years after this Agreement ends."
    )
    assert _gap("keep", "to itself", text) == 80
    (label, score, rival, overridden) = _classify7(None, text)
    assert label == "confidentiality"
    assert score == 2
    assert rival is None
    assert overridden is True


def test_arm1_window_81_does_not_fire():
    # Gap exactly 81 chars: beyond the window, so no credit — the
    # bound is what stops the arm swallowing ever-longer objects
    # (docs/m3/41 §5 R4: thin window margins, n=2 per shape).
    # Filler 67 by the same arithmetic as the gap-80 test.
    filler = "x" * 67
    text = (
        "Aldermore Trading Ltd shall keep the Buyer's " + filler + " to itself "
        "for three years after this Agreement ends."
    )
    assert _gap("keep", "to itself", text) == 81
    (label, score, rival, _overridden) = _classify7(None, text)
    assert score == 0
    assert rival is None
    clauses = _all(f"9.2 {text}", NEW)
    assert clauses[0].clause_type == "other"
    assert clauses[0].classification_confidence == "low"


def test_arm4_window_120_fires():
    # Gap exactly 120 chars between "use" and "only for": inside
    # the window, so the conjunction's first half matches (the
    # second half, "not copy", is in the same sentence). Gap
    # arithmetic: " the Buyer's " (13) + filler + " " (1) = 120,
    # so filler is 106.
    filler = "x" * 106
    text = (
        "Aldermore Trading Ltd shall use the Buyer's " + filler + " only for "
        "the work under this Agreement, and shall not copy them."
    )
    assert _gap("use", "only for", text) == 120
    (label, score, rival, overridden) = _classify7(None, text)
    assert label == "confidentiality"
    assert score == 2
    assert rival is None
    assert overridden is True


def test_arm4_window_121_does_not_fire():
    # Gap exactly 121 chars: beyond the window, so the first half
    # does not match and the conjunction cannot fire. Filler 107
    # by the same arithmetic as the gap-120 test.
    filler = "x" * 107
    text = (
        "Aldermore Trading Ltd shall use the Buyer's " + filler + " only for "
        "the work under this Agreement, and shall not copy them."
    )
    assert _gap("use", "only for", text) == 121
    (label, score, rival, _overridden) = _classify7(None, text)
    assert score == 0
    assert rival is None


def test_arm4_first_half_only_does_not_fire():
    # "use … only for" alone is the H14 delivery pin (docs/m3/37
    # §3(k)) and the ip-permission shape's neighbour — not a
    # confidentiality signal without the "not copy" half.
    (label, score, rival, _overridden) = _classify7(
        None,
        "Aldermore Trading Ltd shall use the Buyer's factory drawings only "
        "for the work under this Agreement.",
    )
    assert score == 0
    assert rival is None


def test_arm4_second_half_only_does_not_fire():
    # "shall not copy" alone is an IP licence sentence — not a
    # confidentiality signal without the use-restriction half.
    (label, score, rival, _overridden) = _classify7(
        None,
        "Aldermore Trading Ltd shall not copy the Buyer's factory drawings.",
    )
    assert score == 0
    assert rival is None


def test_arm6_first_half_only_does_not_fire():
    # "give back" alone is a goods-return sentence (H10).
    (label, score, rival, _overridden) = _classify7(
        None,
        "Aldermore Trading Ltd shall give back all papers and files holding "
        "the Buyer's factory drawings when the Buyer asks for them.",
    )
    assert score == 0
    assert rival is None


def test_arm6_second_half_only_does_not_fire():
    # "shall not keep any copy" alone is an IP-return sentence (H11).
    (label, score, rival, _overridden) = _classify7(
        None,
        "Aldermore Trading Ltd shall return all copies of the licensed "
        "software on termination, and shall not keep any copy for itself.",
    )
    assert label == "termination"  # "on termination" keyword, not a credit
    assert score == 1
    assert rival is None


def test_only_as_never_matches_arm4():
    # "only as" must never match the "only for" half (docs/m3/41
    # §2.1: "only as" matches 6 IP + 6 DP clauses per R3 split).
    (label, score, rival, _overridden) = _classify7(
        None,
        "Aldermore Trading Ltd shall use the Buyer's diagnostic tools only "
        "as the Buyer directs, and shall not copy them.",
    )
    assert score == 0
    assert rival is None


# ---------------------------------------------------------------------------
# §4. Hard negatives — design doc §4.2 H1–H20 (each shape: the credit
#     must NOT fire unless the case is a documented measured FP, and
#     the clause must keep the stated label)
# ---------------------------------------------------------------------------


def test_h1_dp_keep_safe_stays_data_protection():
    # "Keep … safe" must not match any arm; also run it with the DP
    # guard disabled in a probe to confirm the *arms* are what
    # decide it, not the guard (see §5
    # test_dp_guard_is_not_what_decides_h1).
    (label, score, rival, _overridden) = _classify7(
        None,
        "10.2 The Supplier shall handle the personal information of the Buyer's "
        "employees only as the Buyer directs, shall keep that information safe "
        "with reasonable security measures, and shall notify the Buyer within "
        "72 hours of learning of a breach affecting that information.",
    )
    assert label == "data_protection"
    assert score == 2
    assert rival is None
    clauses = _all(
        "10.2 The Supplier shall handle the personal information of the Buyer's "
        "employees only as the Buyer directs, shall keep that information safe "
        "with reasonable security measures, and shall notify the Buyer within "
        "72 hours of learning of a breach affecting that information.",
        NEW,
    )
    assert clauses[0].clause_type == "data_protection"
    # Pipeline confidence is medium, not high: the first sentence
    # becomes a body-like heading, so the `employ` stem ("employees")
    # scores in both regions and the runner-up is recorded as a
    # rival — the D-2 heading double-count (docs/m3/40 §9), not an
    # M7 effect. The label is what this test pins.
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate == "non_solicitation"


def test_h2_dp_protect_from_being_seen_stays_data_protection():
    # [CONTEST CASE — docs/m3/41 §4.2 H2, §5 R3.] Arm 3 matches the
    # body ("protect … from being seen"), but the DP guard blocks
    # the credit: the data_protection row matches "personal
    # information". Expected `data_protection` — the guard must
    # block it; if it did not, that would be a measured FP to
    # weigh, not a test to rewrite.
    (label, score, rival, _overridden) = _classify7(
        None,
        "10.3 The Processor shall protect the personal information of the "
        "Controller's staff from being seen by any person outside its own "
        "team, and shall notify the Controller within 72 hours of a breach.",
    )
    assert label == "data_protection"
    assert score == 2
    assert rival is None
    clauses = _all(
        "10.3 The Processor shall protect the personal information of the "
        "Controller's staff from being seen by any person outside its own "
        "team, and shall notify the Controller within 72 hours of a breach.",
        NEW,
    )
    assert clauses[0].clause_type == "data_protection"
    # Pipeline confidence is medium, not high: the first sentence
    # becomes a body-like heading, so the `notify` keyword scores
    # in both regions and `notices` is recorded as a rival — the
    # D-2 heading double-count (docs/m3/40 §9), not an M7 effect.
    # The label is what this test pins.
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate == "notices"


def test_h3_dp_paraphrase_evading_keywords_is_measured_fp():
    # [CONTEST CASE — docs/m3/41 §4.2 H3, §5 R3.] "information about
    # staff" is not a DP keyword, so the DP row is empty and the
    # guard cannot block arm 3 — M7 as specified labels this
    # `confidentiality`. That is the known residual FP direction,
    # asserted here as the MEASURED outcome so it stays visible —
    # NOT a test rewritten to hide it. The DP guard is exactly as
    # strong as the DP keyword list, and no stronger.
    (label, score, rival, overridden) = _classify7(
        None,
        "10.4 The Supplier shall protect information about the Buyer's staff "
        "from being seen by any person outside its own team.",
    )
    assert label == "confidentiality"
    assert score == 2
    assert rival is None
    assert overridden is True
    clauses = _all(
        "10.4 The Supplier shall protect information about the Buyer's staff "
        "from being seen by any person outside its own team.",
        NEW,
    )
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "medium"


def test_h3_is_definitions_under_v6():
    # Red phase: under v6 nothing scores at all.
    (_label, score, _rival, _overridden) = _classify6(
        None,
        "10.4 The Supplier shall protect information about the Buyer's staff "
        "from being seen by any person outside its own team.",
    )
    assert score == 0


def test_h4_ip_licence_pair_absent_stays_ip():
    # No "or post", no "anywhere" — neither arm-8 arm matches
    # (the secondary arm is dropped, and the primary needs the
    # adjacent pair).
    (label, score, rival, _overridden) = _classify7(
        None,
        "5.1 The Licensee shall not publish the licensed software, and shall not "
        "permit any other person to use it.",
    )
    assert label == "ip"
    assert score == 1
    assert rival is None
    clauses = _all(
        "5.1 The Licensee shall not publish the licensed software, and shall not "
        "permit any other person to use it.",
        NEW,
    )
    assert clauses[0].clause_type == "ip"
    assert clauses[0].classification_confidence == "high"


def test_h5_ip_licence_anywhere_stays_ip():
    # [CONTEST CASE — decides arm 8's secondary arm, docs/m3/41
    # §3.2, docs/m3/42 §3 R2.] "shall not publish the licensed
    # software anywhere" WOULD match the secondary arm — so the
    # secondary arm is DROPPED, and this clause stays `ip` on the
    # `publish` keyword alone. The decision (dropped, not kept) is
    # recorded in docs/m3/42 §3 with the probe result; do NOT
    # pass H5 by rewording it, and do NOT re-add the secondary arm
    # without a coordinator decision and a fresh census.
    (label, score, rival, _overridden) = _classify7(
        None,
        "5.2 The Licensee shall not publish the licensed software anywhere, "
        "and shall not permit any other person to copy it.",
    )
    assert label == "ip"
    assert score == 1
    assert rival is None
    clauses = _all(
        "5.2 The Licensee shall not publish the licensed software anywhere, "
        "and shall not permit any other person to copy it.",
        NEW,
    )
    assert clauses[0].clause_type == "ip"
    assert clauses[0].classification_confidence == "high"


def test_h6_ip_licence_use_only_plus_copy_is_measured_fp():
    # [CONTEST CASE — docs/m3/41 §4.2 H6, §5 R2.] A licence clause
    # with the full use-only conjunction is genuinely ambiguous
    # between the taxonomy's ip and confidentiality readings: both
    # arm-4 halves are present in genuine licence drafting, and
    # only the object (licensed software vs business information)
    # separates the readings. The mechanism as specified credits
    # it, so the label is confidentiality. That is a MEASURED FP
    # against the taxonomy §4.1 `ip` reading, asserted here as the
    # measured outcome so it stays visible — NOT a test rewritten
    # to hide it. Coordinator decision owed (docs/m3/42 §9, R2).
    (label, score, rival, overridden) = _classify7(
        None,
        "5.3 The Licensee shall use the licensed software only for the "
        "permitted purpose, and shall not copy it.",
    )
    assert label == "confidentiality"
    assert score == 2
    assert rival is None
    assert overridden is True
    clauses = _all(
        "5.3 The Licensee shall use the licensed software only for the "
        "permitted purpose, and shall not copy it.",
        NEW,
    )
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "medium"


def test_h6_is_definitions_under_v6():
    # Red phase: under v6 nothing scores at all ("licensed
    # software" matches no ip keyword — "licence=" is whole-word).
    (_label, score, _rival, _overridden) = _classify6(
        None,
        "5.3 The Licensee shall use the licensed software only for the "
        "permitted purpose, and shall not copy it.",
    )
    assert score == 0


def test_h7_ip_permission_only_as_stays_ip():
    # "Only as" must never match the "only for" half (§2.1).
    (label, score, rival, _overridden) = _classify7(
        None,
        "8.2 The Supplier grants the Buyer a licence to use its diagnostic "
        "tools for the project. The Buyer shall use those tools only as the "
        "Supplier directs.",
    )
    assert label == "ip"
    assert score == 1
    assert rival is None


def test_h8_assignment_restriction_stays_assignment():
    # Pins the §2.3 finding: a generic verb-list mechanism would
    # take this clause; M7 must not.
    (label, score, rival, _overridden) = _classify7(
        None,
        "12.3 Neither party shall assign or transfer this Agreement to any "
        "person without the other party's written consent.",
    )
    assert label == "assignment"
    assert score == 3
    assert rival is None


def test_h9_delivery_use_only_for_stays_delivery():
    # Arm-4 pin (docs/m3/37 §3(k)): no "not copy" half — the
    # conjunction must not fire.
    (label, score, rival, _overridden) = _classify7(
        None,
        "Use the delivery vehicles only for transport.",
    )
    assert label == "delivery"
    assert score == 1
    assert rival is None


def test_h10_goods_return_stays_other():
    # "Give back" without the "not keep any copy" half must not fire.
    (label, score, rival, _overridden) = _classify7(
        None,
        "9.1 The Hirer shall give back all hired equipment when the hire "
        "period ends, and shall keep the equipment in good repair.",
    )
    assert score == 0
    assert rival is None
    clauses = _all(
        "9.1 The Hirer shall give back all hired equipment when the hire "
        "period ends, and shall keep the equipment in good repair.",
        NEW,
    )
    assert clauses[0].clause_type == "other"
    assert clauses[0].classification_confidence == "low"


def test_h11_ip_return_keep_no_copies_measured_label():
    # Arm-6 pin: "Not keep any copy" without the "give back" half
    # must not fire — the verb is "return", not "give back", and
    # the arm is deliberately narrow. The design's expected label
    # (`ip`) is WRONG on the label: "on termination" matches the
    # `terminat` keyword, so the clause labels `termination` 1
    # (measured identically under v6 and v7 — not an M7 effect).
    # What this test pins is the M7 property: NO credit (score 1,
    # not 2, no sole-credit flag). If the fresh corpus attests
    # "return … keep no copy" as a confidentiality shape, that is
    # a v8 question, not a silent widening.
    (label, score, rival, overridden) = _classify7(
        None,
        "9.2 The Licensee shall return all copies of the licensed software "
        "on termination, and shall not keep any copy for itself.",
    )
    assert label == "termination"
    assert score == 1
    assert rival is None
    assert overridden is False


def test_h12_definitions_mentioning_idioms_stays_definitions():
    # Tests the M7c mention problem against M7: no operative frame,
    # no credit — the case pins the difference between M7 and M7c.
    (label, score, rival, _overridden) = _classify7(
        "Definitions",
        "1.4 'Private business' means the trading affairs of a party, and "
        "'being seen' means viewed by any person.",
    )
    assert label == "definitions"
    assert score == 3
    assert rival is None


def test_h13_cross_sentence_split_different_objects_stays_other():
    # [DISCRIMINATING CASE — docs/m3/41 §4.2 H13, §5 R1; RESOLVED
    # in docs/m3/42 §3.] Both arm-6 halves are present in ONE
    # clause but about DIFFERENT objects (hired equipment vs the
    # Buyer's factory drawings), in DIFFERENT sentences — so the
    # correct taxonomy label is `other`. Under same-clause scoping
    # (doc 41 §3.2 as specified, and v6's M1 H13) this clause
    # WOULD credit; under the same-sentence scoping the DEV
    # evidence supports (docs/m3/42 §3: 0 cross-sentence arm
    # matches on any DEV split, 22/22 R3-DEV recoveries preserved)
    # it does not. If same-clause scoping is ever re-adopted, this
    # test must flip to `confidentiality` — that flip is the
    # decision, recorded in docs/m3/42 §3.
    (label, score, rival, overridden) = _classify7(
        None,
        "14.1 The Supplier shall give back all hired equipment when asked. "
        "The Supplier shall not keep any copy of the Buyer's factory "
        "drawings for itself.",
    )
    assert label == "definitions"  # the zero-score default at _classify_v2 level
    assert score == 0
    assert rival is None
    assert overridden is False
    clauses = _all(
        "14.1 The Supplier shall give back all hired equipment when asked. "
        "The Supplier shall not keep any copy of the Buyer's factory "
        "drawings for itself.",
        NEW,
    )
    assert clauses[0].clause_type == "other"
    assert clauses[0].classification_confidence == "low"


def test_h13_is_other_under_v6():
    # Red phase counterpart (same outcome — v6 has no M7 credit;
    # the v6 M1 H13 analogue credited, this M7 shape does not).
    (_label, score, _rival, _overridden) = _classify6(
        None,
        "14.1 The Supplier shall give back all hired equipment when asked. "
        "The Supplier shall not keep any copy of the Buyer's factory "
        "drawings for itself.",
    )
    assert score == 0


def test_h14_cross_sentence_split_different_objects_stays_delivery():
    # [DISCRIMINATING CASE — docs/m3/41 §4.2 H14, §5 R1; RESOLVED
    # in docs/m3/42 §3.] Same hole, arm 4's halves about different
    # objects in different sentences ("delivery vehicles" vs the
    # Supplier's factory drawings). Same-sentence scoping blocks
    # the credit; the clause stays `delivery` on its keyword.
    (label, score, rival, _overridden) = _classify7(
        None,
        "14.2 The Buyer shall use the delivery vehicles only for transport. "
        "The Buyer shall not copy the Supplier's factory drawings.",
    )
    assert label == "delivery"
    assert score == 1
    assert rival is None
    assert _overridden is False
    clauses = _all(
        "14.2 The Buyer shall use the delivery vehicles only for transport. "
        "The Buyer shall not copy the Supplier's factory drawings.",
        NEW,
    )
    assert clauses[0].clause_type == "delivery"
    assert clauses[0].classification_confidence == "high"


def test_h15_combined_clause_indemnity_first_stays_indemnity():
    # Both provisions, indemnity-first (D-1(b) pin): the arm-3
    # credit fires, the keyword winner becomes confidentiality
    # (2), and the indemnity subject test fires (the verb precedes
    # any v5 duty match — the M7 patterns are not in the duty
    # regex, so no duty match precedes it) and overrides back to
    # indemnity with the keyword winner as rival. Taxonomy §4.1,
    # one primary + rival.
    (label, score, rival, overridden) = _classify7(
        "Cover for Loss",
        "8.2 The Supplier shall indemnify the Buyer for all losses arising "
        "from any disclosure of the Buyer's factory drawings, and shall "
        "protect those drawings from being seen by any person outside its "
        "own staff.",
    )
    assert label == "indemnity"
    assert score == 2  # the credited confidentiality score
    assert rival == "confidentiality"
    assert overridden is True
    clauses = _all(
        "8.2 The Supplier shall indemnify the Buyer for all losses arising "
        "from any disclosure of the Buyer's factory drawings, and shall "
        "protect those drawings from being seen by any person outside its "
        "own staff.",
        NEW,
    )
    assert clauses[0].clause_type == "indemnity"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate == "confidentiality"


def test_h15_is_indemnity_without_rival_under_v6():
    (label, score, rival, _overridden) = _classify6(
        "Cover for Loss",
        "8.2 The Supplier shall indemnify the Buyer for all losses arising "
        "from any disclosure of the Buyer's factory drawings, and shall "
        "protect those drawings from being seen by any person outside its "
        "own staff.",
    )
    assert label == "indemnity"
    assert score == 1
    assert rival is None


def test_h16_combined_clause_paraphrase_first_stays_indemnity():
    # Both provisions, paraphrase-first (D-1(b) deviation pin,
    # docs/m3/41 §3.2 condition 4): the M7 patterns are NOT in
    # ``_SECRECY_DUTY_RE_V5``, so the indemnity test is NOT blocked
    # — the clause goes indemnity, the safe direction. If the
    # coordinator rules otherwise, the expectation flips to
    # `confidentiality`, rival `indemnity`, medium — record the
    # ruling, do not silently change the test.
    (label, score, rival, overridden) = _classify7(
        None,
        "8.3 The Supplier shall protect the Buyer's factory drawings from "
        "being seen by any person outside its own staff. The Supplier shall "
        "indemnify the Buyer for all losses arising from a breach of this clause.",
    )
    assert label == "indemnity"
    assert score == 2  # the credited confidentiality score
    assert rival == "confidentiality"
    assert overridden is True
    clauses = _all(
        "8.3 The Supplier shall protect the Buyer's factory drawings from "
        "being seen by any person outside its own staff. The Supplier shall "
        "indemnify the Buyer for all losses arising from a breach of this clause.",
        NEW,
    )
    assert clauses[0].clause_type == "indemnity"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate == "confidentiality"


def test_h16_is_indemnity_without_rival_under_v6():
    (label, score, rival, _overridden) = _classify6(
        None,
        "8.3 The Supplier shall protect the Buyer's factory drawings from "
        "being seen by any person outside its own staff. The Supplier shall "
        "indemnify the Buyer for all losses arising from a breach of this clause.",
    )
    assert label == "indemnity"
    assert score == 1
    assert rival is None


def test_h17_indemnity_under_confidentiality_heading_stays_indemnity():
    # Heading pin: "Confidentiality" must not contribute; no M7
    # arm matches (no operative paraphrase frame).
    (label, score, rival, _overridden) = _classify7(
        "Confidentiality",
        "17.1 The Supplier shall indemnify and hold harmless the Buyer for "
        "any third-party claim that comes from the disclosure of the "
        "Confidential Material.",
    )
    assert label == "indemnity"
    assert score == 3
    assert rival is None


def test_h18_premises_keep_to_itself_is_measured_fp():
    # [CONTEST CASE — docs/m3/41 §4.2 H18, §5 R2.] Arm 1's "keep …
    # to itself" about premises (not information) fires: the arm
    # carries no information-object anchor, per the design rule
    # against object vocabulary (docs/m3/41 §3.2). The mechanism
    # as specified labels this `confidentiality` — a MEASURED FP
    # against the expected `other`, asserted here as the measured
    # outcome so it stays visible. If the arm ever gains an
    # information-object anchor, that is a design change for the
    # coordinator, not a quiet edit — and this test must flip.
    (label, score, rival, overridden) = _classify7(
        None,
        "11.1 The Tenant shall not use the premises for any trade or business, "
        "and shall keep the premises to itself.",
    )
    assert label == "confidentiality"
    assert score == 2
    assert rival is None
    assert overridden is True
    clauses = _all(
        "11.1 The Tenant shall not use the premises for any trade or business, "
        "and shall keep the premises to itself.",
        NEW,
    )
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "medium"


def test_h18_is_definitions_under_v6():
    # Red phase: under v6 nothing scores at all.
    (_label, score, _rival, _overridden) = _classify6(
        None,
        "11.1 The Tenant shall not use the premises for any trade or business, "
        "and shall keep the premises to itself.",
    )
    assert score == 0


def test_h19_cap_plus_treat_two_duty_clause_stays_liability_cap():
    # Regression pin (docs/m3/37 §3(i)): no arm matches (no
    # paraphrase frame), so no credit.
    (label, _s, rival, overridden) = _classify7(
        "Liability",
        "The cap in clause 6 does not apply to any claim under the "
        "indemnity. Caldwell Engineering Ltd shall treat the pricing "
        "schedules as confidential.",
    )
    assert label == "liability_cap"
    assert overridden is False


def test_h20_exceptions_fragment_measured_label():
    # The exceptions sentence alone is not a secrecy duty — no arm
    # matches, no credit. The design's expected label (`other`) is
    # WRONG on the label: "does not extend" matches the `extend`
    # keyword, so the clause labels `renewal` 1 (measured
    # identically under v6 and v7 — not an M7 effect). What this
    # test pins is the M7 property: NO credit (score 1, not 2, no
    # sole-credit flag).
    (label, score, rival, overridden) = _classify7(
        None,
        "2.5 This duty does not extend to information that is already public "
        "or that the Receiving Party already knew.",
    )
    assert label == "renewal"
    assert score == 1
    assert rival is None
    assert overridden is False


def test_hn_remedies_sentence_alone_stays_other():
    # The mechanism-2 decision (docs/m3/37 §2.5), still pinned:
    # a remedies sentence with no secrecy duty states no duty, so
    # the gate still strips the stem — the fallback that would
    # have restored it is NOT shipped.
    text = (
        "If Aldermore Trading Ltd discloses the Confidential Information "
        "in breach of this clause, Briarfield Stores Ltd may recover "
        "damages for the loss caused."
    )
    (label, score, rival, _overridden) = _classify7("Confidentiality", text)
    assert score == 0
    assert rival is None
    clauses = _all(text, NEW)
    assert clauses[0].clause_type == "other"
    assert clauses[0].classification_confidence == "low"


def test_hn_survival_mention_stays_survival_no_rival():
    # Regression pin (docs/m3/37 §3(n)): no arm matches and the
    # stem is present, so no credit — and the mechanism-2 decision
    # (no fallback rival on the survival clause) still holds.
    (label, _s, rival, _overridden) = _classify7(
        "Survival and General",
        "The confidentiality duties set out above shall continue in "
        "force after this Agreement ends.",
    )
    assert label == "survival"
    assert rival is None


def test_hn_notices_mentioning_material_stays_notices():
    # Regression pin (docs/m3/37 §2.5 — the fallback's mislabel
    # shape): no arm matches, so no credit.
    (label, _s, rival, _overridden) = _classify7(
        None,
        "The Receiving Party must notify the Disclosing Party within 14 "
        "days of discovering a defect in the Confidential Material.",
    )
    assert label == "notices"
    assert rival is None


def test_mixed_obligation_paraphrase_plus_termination_right():
    # Mixed-obligation clause (difficult positive): a paraphrase
    # secrecy duty PLUS an operative termination right in the same
    # clause. The termination subject test only rescues a `payment`
    # winner, so the credited confidentiality label stands — the
    # termination right is the consequence, not the subject. ("Bring
    # … to an end" matches no termination keyword, so no rival is
    # recorded — the label, not a rival, is what this test pins.)
    (label, score, rival, overridden) = _classify7(
        None,
        "The Supplier shall keep the Buyer's brewery recipes to itself, and "
        "if the Supplier fails to do so the Buyer may bring this Agreement "
        "to an end at once.",
    )
    assert label == "confidentiality"
    assert score == 2
    assert rival is None
    assert overridden is True


def test_mixed_obligation_paraphrase_plus_payment_duty():
    # Mixed-obligation clause (difficult positive): a paraphrase
    # secrecy duty PLUS a payment duty in the same clause. The
    # payment-termination subject test does not fire (no operative
    # ending right), so the credited confidentiality label stands
    # with the payment runner-up recorded as rival.
    (label, score, rival, overridden) = _classify7(
        None,
        "The Supplier shall keep the Buyer's brewery recipes to itself for "
        "three years after this Agreement ends, and shall pay the Buyer "
        "for any loss that follows a breach of this clause.",
    )
    assert label == "confidentiality"
    assert score == 2
    assert rival == "payment"
    assert overridden is True


# ---------------------------------------------------------------------------
# §5. Guard unit tests — the credit function directly (docs/m3/41 §3.2)
# ---------------------------------------------------------------------------


def _scored7(text: str):
    """Real v7 scored rows for `text` (heading None), after the v7
    gate but BEFORE the credits — i.e. exactly the rows
    ``_apply_v7_paraphrase_credit`` reads in ``_classify_v2``."""
    from app.services.risk_text import operative_text
    from app.services.segmentation import (
        _apply_v7_confidentiality_gate,
        _score_types,
    )

    body = operative_text(text, None)
    scored = _score_types(None, body, _v7_patterns(), _v7_rules())
    _apply_v7_confidentiality_gate(scored, None, body, _v7_patterns(), _v7_rules(), text.lower())
    return scored


def test_credit_fires_on_p6_rows_with_arm_marker():
    from app.services.segmentation import _apply_v7_paraphrase_credit

    scored = _scored7(P6)
    assert _apply_v7_paraphrase_credit(scored, P6.lower()) == "use-only-and-copy-nothing"
    conf = next(r for r in scored if r["type"] == "confidentiality")
    assert conf["score"] == 2
    assert "paraphrase-duty-credit:use-only-and-copy-nothing" in conf["matched"]


def test_credit_fires_on_p1_rows_with_arm_marker():
    from app.services.segmentation import _apply_v7_paraphrase_credit

    scored = _scored7(P1)
    assert _apply_v7_paraphrase_credit(scored, P1.lower()) == "keep-to-itself"
    conf = next(r for r in scored if r["type"] == "confidentiality")
    assert conf["score"] == 2
    assert "paraphrase-duty-credit:keep-to-itself" in conf["matched"]


@pytest.mark.parametrize(
    "text,arm",
    [
        (P3, "hand-over-to-no-outsider"),
        (P4, "safeguard-protect-from-being-seen"),
        (P5, "safeguard-protect-from-being-seen"),
        (P7, "circulate-nothing-beyond-staff"),
        (P8, "give-back-and-keep-no-copies"),
        (P9, "private-business"),
        (P10, "not-publish"),
        (P11, "regard-as-confidential"),
    ],
)
def test_credit_returns_each_arm_name(text, arm):
    from app.services.segmentation import _apply_v7_paraphrase_credit

    assert _apply_v7_paraphrase_credit(_scored7(text), text.lower()) == arm


def test_no_arm8_secondary_pattern_exists():
    # R2 resolution pin (docs/m3/42 §3): the "not publish …
    # anywhere" secondary arm is DROPPED. No compiled M7 pattern
    # may contain "anywhere" — if a future arm needs it, that is
    # a coordinator decision with a fresh census, not a quiet edit.
    from app.services.segmentation import (
        _PARAPHRASE_CONJUNCTION_ARMS_V7,
        _PARAPHRASE_SINGLE_ARMS_V7,
    )

    for _name, pattern in _PARAPHRASE_SINGLE_ARMS_V7:
        assert "anywhere" not in pattern.pattern
    for _name, first_half, second_half in _PARAPHRASE_CONJUNCTION_ARMS_V7:
        assert "anywhere" not in first_half.pattern
        assert "anywhere" not in second_half.pattern


def test_dp_guard_blocks_credit_on_h2_rows():
    from app.services.segmentation import _apply_v7_paraphrase_credit

    text = (
        "10.3 The Processor shall protect the personal information of the "
        "Controller's staff from being seen by any person outside its own "
        "team, and shall notify the Controller within 72 hours of a breach."
    )
    scored = _scored7(text)
    dp = next(r for r in scored if r["type"] == "data_protection")
    assert dp["matched"] == ["personal information"]  # the guard's input
    assert _apply_v7_paraphrase_credit(scored, text.lower()) is None
    conf = next(r for r in scored if r["type"] == "confidentiality")
    assert conf["score"] == 0


def test_dp_guard_is_what_decides_h2():
    # Counterfactual (docs/m3/41 §4.2 H2): with the DP row's
    # matched list emptied — i.e. the guard disabled — the SAME
    # text credits confidentiality 2, which would tie
    # data_protection 2 and win by taxonomy order. The guard, not
    # the arm, decides H2.
    from app.services.segmentation import _apply_v7_paraphrase_credit

    text = (
        "10.3 The Processor shall protect the personal information of the "
        "Controller's staff from being seen by any person outside its own "
        "team, and shall notify the Controller within 72 hours of a breach."
    )
    scored = _scored7(text)
    dp = next(r for r in scored if r["type"] == "data_protection")
    dp["matched"] = []  # simulate the guard disabled
    assert _apply_v7_paraphrase_credit(scored, text.lower()) == (
        "safeguard-protect-from-being-seen"
    )
    conf = next(r for r in scored if r["type"] == "confidentiality")
    assert conf["score"] == 2


def test_dp_guard_is_not_what_decides_h1():
    # Counterfactual the other way (docs/m3/40 §7.1 method): with
    # the DP row's matched list emptied, H1 STILL does not credit
    # — no arm matches "keep … safe", so the ARMS decide H1, not
    # the guard. If this test ever fails, an arm has widened onto
    # the DP "keep safe" shape.
    from app.services.segmentation import _apply_v7_paraphrase_credit

    text = (
        "10.2 The Supplier shall handle the personal information of the Buyer's "
        "employees only as the Buyer directs, shall keep that information safe "
        "with reasonable security measures, and shall notify the Buyer within "
        "72 hours of learning of a breach affecting that information."
    )
    scored = _scored7(text)
    dp = next(r for r in scored if r["type"] == "data_protection")
    dp["matched"] = []  # simulate the guard disabled
    assert _apply_v7_paraphrase_credit(scored, text.lower()) is None


def test_dp_guard_cannot_decide_h3():
    # The R3 residual, pinned as a property (docs/m3/41 §5 R3):
    # H3's DP row is ALREADY empty ("information about staff" is
    # not a DP keyword), so the guard has nothing to read and the
    # credit fires. The guard is exactly as strong as the DP
    # keyword list, and no stronger.
    from app.services.segmentation import _apply_v7_paraphrase_credit

    text = (
        "10.4 The Supplier shall protect information about the Buyer's staff "
        "from being seen by any person outside its own team."
    )
    scored = _scored7(text)
    dp = next(r for r in scored if r["type"] == "data_protection")
    assert dp["matched"] == []
    assert _apply_v7_paraphrase_credit(scored, text.lower()) == (
        "safeguard-protect-from-being-seen"
    )


def test_conf_matched_nonempty_blocks_credit():
    # Stem-bearing clause with an arm present: the existing
    # keyword/gate machinery owns the label; no double-counting.
    from app.services.segmentation import _apply_v7_paraphrase_credit

    text = (
        "The Supplier shall treat the Buyer's brewery recipes as confidential "
        "for three years after this Agreement ends, and shall keep them to itself."
    )
    scored = _scored7(text)
    conf = next(r for r in scored if r["type"] == "confidentiality")
    assert conf["matched"] == ["confidential"]  # duty keeps the stem
    assert _apply_v7_paraphrase_credit(scored, text.lower()) is None
    assert conf["score"] == 1


def test_m1_credited_rows_block_m7_no_stacking():
    # Disjointness (docs/m3/41 §3.2): a clause matching BOTH the M1
    # conjunction AND an M7 arm gains +2 ONCE (from M1, which runs
    # first) — M7 must not stack a second +2 on it.
    from app.services.segmentation import (
        _apply_v6_prohibition_credit,
        _apply_v7_paraphrase_credit,
    )

    text = (
        "The Vendor shall not use or disclose the Purchaser's recipes and client "
        "rosters, and shall prohibit any unauthorised use or disclosure of them "
        "by its staff, and shall keep them to itself."
    )
    scored = _scored7(text)
    assert _apply_v6_prohibition_credit(scored, text.lower()) is True
    conf = next(r for r in scored if r["type"] == "confidentiality")
    assert conf["score"] == 2
    assert _apply_v7_paraphrase_credit(scored, text.lower()) is None
    assert conf["score"] == 2  # no stacking
    assert conf["matched"] == ["prohibition-duty-conjunction"]


def test_sentence_scoping_blocks_h13_rows():
    # R1 resolution, direct (docs/m3/42 §3): the arm-6 halves are
    # in different sentences, so the credit function returns None
    # even though both halves match the clause text.
    from app.services.segmentation import _apply_v7_paraphrase_credit

    text = (
        "14.1 The Supplier shall give back all hired equipment when asked. "
        "The Supplier shall not keep any copy of the Buyer's factory "
        "drawings for itself."
    )
    assert _apply_v7_paraphrase_credit(_scored7(text), text.lower()) is None


def test_sentence_scoping_blocks_h14_rows():
    from app.services.segmentation import _apply_v7_paraphrase_credit

    text = (
        "14.2 The Buyer shall use the delivery vehicles only for transport. "
        "The Buyer shall not copy the Supplier's factory drawings."
    )
    assert _apply_v7_paraphrase_credit(_scored7(text), text.lower()) is None


def test_credit_fires_despite_indemnity_verb_present():
    # Defect D-1 (docs/m3/40 §9), variant (b): there is NO blanket
    # indemnity-verb block on the credit. Both combined-clause
    # texts credit; the subject test then decides by order (§4
    # H15/H16). A blanket block would make H16 unrecoverable.
    from app.services.segmentation import _apply_v7_paraphrase_credit

    h15 = (
        "8.2 The Supplier shall indemnify the Buyer for all losses arising "
        "from any disclosure of the Buyer's factory drawings, and shall "
        "protect those drawings from being seen by any person outside its "
        "own staff."
    )
    h16 = (
        "8.3 The Supplier shall protect the Buyer's factory drawings from "
        "being seen by any person outside its own staff. The Supplier shall "
        "indemnify the Buyer for all losses arising from a breach of this clause."
    )
    for text in (h15, h16):
        assert (
            _apply_v7_paraphrase_credit(_scored7(text), text.lower())
            == "safeguard-protect-from-being-seen"
        )


def test_subject_override_reads_v5_duty_regex_under_v7():
    # The indemnity test's ordering guard reads the v5 regex under
    # v7 too (the v7 gate uses the same frozen regex): a "hold …
    # in confidence" duty preceding the indemnify verb still blocks
    # the test — same assertion as v5/v6, re-pinned for v7.
    from app.services.segmentation import (
        _SECRECY_DUTY_RE,
        _SECRECY_DUTY_RE_V5,
        _score_types,
    )

    text = (
        "the supplier shall hold the catalogues in confidence. "
        "the supplier shall indemnify the customer for any losses"
    )
    scored = _score_types(None, text, _v7_patterns(), _v7_rules())
    assert _subject_override(text, "confidentiality", scored, indemnity_test=True) == "indemnity"
    assert (
        _subject_override(
            text, "confidentiality", scored, indemnity_test=True, duty_re=_SECRECY_DUTY_RE_V5
        )
        is None
    )
    assert (
        _subject_override(
            text, "confidentiality", scored, indemnity_test=True, duty_re=_SECRECY_DUTY_RE
        )
        == "indemnity"
    )


# ---------------------------------------------------------------------------
# §6. Pipeline interaction — defect D-2 (docs/m3/40 §9, docs/m3/42 §9)
# ---------------------------------------------------------------------------

# P6b — the P6 shape with "wholesale tariffs" in place of "delivery
# schedules", so no side-effect keyword sits in the first sentence:
# the arm-4 credit wins clean through the pipeline (the control case
# that isolates the heading double-count as the cause of D-2).
P6B = (
    "2.2 The Supplier shall use the Buyer's factory drawings, warehouse layouts and "
    "wholesale tariffs only for the work under this Agreement, and shall not copy "
    "them or let any other person copy them. If the Supplier allows any of that "
    "information to reach another person contrary to this clause, the Supplier shall "
    "pay the Buyer for any loss that follows."
)


def test_d2_p6b_arm4_wins_clean_in_pipeline():
    clauses = _all(P6B, NEW)
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate == "payment"


def test_d2_p6_as_designed_in_pipeline():
    # Defect D-2: the design's simulation modelled ``_classify_v2``
    # only (heading=None). Through ``segment_document`` the first
    # sentence becomes a body-like heading, ``operative_text``
    # returns the full content unchanged, and the ``deliver`` stem
    # ("delivery schedules") scores in BOTH regions (heading 1 +
    # body 1) = 2 — tying the +2 credit and winning the tie on
    # heading_hit. So P6 as designed labels `delivery` through the
    # pipeline, with a genuine confidentiality rival at medium.
    # The +2 credit is as specified; fixing this needs the heading
    # double-count removal (mechanism M6), which stays out of
    # scope. Asserted as the MEASURED outcome.
    clauses = _all(P6, NEW)
    assert clauses[0].clause_type == "delivery"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate == "confidentiality"


def test_d2_p10_as_designed_in_pipeline():
    # Same interaction for the `publish` → ip side effect: "publish"
    # in the first sentence scores ip in both regions (2), ties the
    # credit, and wins on heading_hit.
    clauses = _all(P10, NEW)
    assert clauses[0].clause_type == "ip"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate == "confidentiality"


def test_d2_p13_as_designed_in_pipeline():
    # Same interaction for the `deliver` stem in P13's first sentence.
    clauses = _all(P13, NEW)
    assert clauses[0].clause_type == "delivery"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate == "confidentiality"


def test_d2_p1_wins_clean_in_pipeline():
    # Control: no side-effect keyword in P1's first sentence, so
    # the arm-1 credit recovers through the pipeline as designed.
    clauses = _all(f"2.1 {P1}", NEW)
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate is None


# ---------------------------------------------------------------------------
# §7. Boundary identity (v6 vs v7 spans)
# ---------------------------------------------------------------------------


def test_boundaries_identical_v6_vs_v7():
    text = (
        "1. Definitions\n"
        '1.1 "Confidential Material" means information shared under this Agreement.\n\n'
        "2. Supplier Duties\n"
        "2.1 Aldermore Trading Ltd shall keep Briarfield Stores Ltd's brewery recipes "
        "and distributor lists to itself for three years after this Agreement ends.\n\n"
        "2.2 Calder & Wren Ltd shall give back all papers and files holding Briarfield "
        "Stores Ltd's factory drawings when asked, and shall not keep any copy for itself.\n\n"
        "3. Cover for Loss\n"
        "3.1 Aldermore Trading Ltd shall indemnify Briarfield Stores Ltd "
        "for any losses from the disclosure of the Confidential Material.\n\n"
        "4. Payment\n"
        "4.1 Briarfield Stores Ltd shall pay the fee within 30 days of invoice.\n\n"
        "5. Term\n"
        "5.1 This Agreement starts on the Effective Date and continues for 24 months.\n"
    )
    v6 = _all(text, V6)
    v7 = _all(text, NEW)
    assert [(c.start_char, c.end_char) for c in v6] == [(c.start_char, c.end_char) for c in v7]
    assert [c.clause_type for c in v6] == [
        "definitions",
        "other",
        "other",
        "indemnity",
        "payment",
        "term",
    ]
    assert [c.clause_type for c in v7] == [
        "definitions",
        "confidentiality",
        "confidentiality",
        "indemnity",
        "payment",
        "term",
    ]


# ---------------------------------------------------------------------------
# §8. Frozen-version reproduction (v1/v2/v3/v4/v5/v6 paths untouched)
# ---------------------------------------------------------------------------

# v6 shapes, fresh parties: v7 must agree with v6 EXACTLY on every
# stem-bearing clause (the credit never fires — matched non-empty)
# and on every M1 clause (M1 runs first, M7 cannot stack on it).
TREAT_55_NEWLINE_V7 = (
    "Briarfield Stores Ltd shall treat the licensor's price lists "
    "and customer lists as\nconfidential for three years after "
    "this Agreement ends. This duty shall run for the term of this "
    "Agreement."
)
HOLD_SHORT_V7 = (
    "Aldermore Trading Ltd shall hold the supplier catalogues "
    "in confidence for 6 months after this Agreement ends."
)
PROTECT_LONG_V7 = (
    "Aldermore Trading Ltd shall use the Confidential Information "
    "only for the Purpose and shall protect it with at least the "
    "same care as it uses for its own confidential information, and "
    "in any event with reasonable care."
)
M1_SHAPE_V7 = (
    "The Vendor shall not use or disclose the Purchaser's recipes and client "
    "rosters, and shall prohibit any unauthorised use or disclosure of them "
    "by its employees. The duty shall run for the term of this Agreement."
)


@pytest.mark.parametrize(
    "heading,text",
    [
        (None, TREAT_55_NEWLINE_V7),
        ("Confidentiality", HOLD_SHORT_V7),
        (None, PROTECT_LONG_V7),
        (None, M1_SHAPE_V7),
    ],
)
def test_v7_agrees_with_v6_on_stem_bearing_and_m1_clauses(heading, text):
    assert _classify7(heading, text) == _classify6(heading, text)


def test_treat_55_newline_is_confidentiality_under_v7():
    (label, _score, rival, _overridden) = _classify7(None, TREAT_55_NEWLINE_V7)
    assert label == "confidentiality"
    assert rival == "term"  # the "term of this Agreement" tie, recorded


def test_treat_55_under_v4_patterns_is_term():
    (label, _score, _rival, _overridden) = _classify_v2(
        None, TREAT_55_NEWLINE_V7, _KEYWORD_PATTERNS_V4
    )
    assert label == "term"


def test_treat_55_under_v2_patterns_is_confidentiality_by_tie_break():
    (label, _score, rival, _overridden) = _classify_v2(
        None, TREAT_55_NEWLINE_V7, _KEYWORD_PATTERNS_V2
    )
    assert label == "confidentiality"
    assert rival == "term"


def test_hold_short_under_v2_patterns_is_confidentiality():
    (label, _score, _rival, _overridden) = _classify_v2(
        "Confidentiality", HOLD_SHORT_V7, _KEYWORD_PATTERNS_V2
    )
    assert label == "confidentiality"


def test_c19_shape_still_indemnity_under_v7():
    # The R1 fix is preserved: the indemnity cover-promise with a
    # Confidential Material trigger stays indemnity under v7.
    (label, _score, rival, _overridden) = _classify7(
        "Cover for Loss",
        "Aldermore Trading Ltd shall indemnify and hold harmless Briarfield "
        "Stores Ltd for any and all losses howsoever arising from "
        "the use of the Confidential Material.",
    )
    assert label == "indemnity"
    assert rival is None


def test_hold_short_parent_recovers_confirm_destruction_child_under_v7():
    # Gold-nda 4.2 shape (docs/m3/37 §2): the child states no
    # keyword at all; under v7 the parent is still recovered and
    # the child still inherits — through legitimate classification.
    text = (
        "4. Return and Destruction\n"
        "4.1 On written request, Briarfield Stores Ltd shall promptly "
        "return or destroy all copies of the Confidential Information.\n"
        "4.2 Briarfield Stores Ltd shall confirm destruction in writing "
        "within 10 business days of the request."
    )
    clauses_v7 = _all(text, NEW)
    assert [c.clause_type for c in clauses_v7] == ["confidentiality", "confidentiality"]
    clauses_v6 = _all(text, V6)
    assert [c.clause_type for c in clauses_v6] == ["confidentiality", "confidentiality"]
