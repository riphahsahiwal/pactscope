"""Unit tests for deterministic clause segmentation, m2c-rules-4
(docs/m3/35-m3c-r1-classifier-changes.md).

Pure-function tests only: no database, no network, no I/O. All clause
wording is fresh synthetic text written for these tests, with invented
parties (Northgate Logistics Ltd / Harbourlight Trading Ltd /
Kestrel Foods Ltd) — never copied from any corpus. The shapes are the
DEV-attested shapes (docs/m3/32): the indemnity cover-promise
("shall indemnify and hold harmless ... for any and all losses ..."),
the delivery/IP/data loss triggers, and the section-4 hard negatives
of the R1 authorisation.

What v4 is: the ``m2c-rules-3`` rules unchanged, PLUS three
classification-only mechanisms (docs/m3/35 §2), each measured
independently on DEV:

(a) an indemnity subject test (new ``_subject_override`` test):
    an operative cover-promise — an indemnify / hold-harmless verb
    with a loss / claim / cost / liability object — beats a topic
    word in the loss trigger, unless a secrecy-duty verb or a cap
    statement comes first in the clause;
(b) a secrecy-duty requirement for the bare ``confidential`` stem:
    the stem scores only when the clause also states a secrecy duty
    ("keep ... confidential/secret", "must/shall not disclose/...",
    "duty of confidence", ...); a bare defined-term mention
    ("Confidential Material" as the object of a loss) scores nothing;
(c) "hold harmless" joins the indemnity keywords (phrase, weight 2
    in the body): it occurs ONLY in indemnity-gold clauses on DEV.

Deliberately NOT changed (docs/m3/35 §6): the taxonomy-order
tie-break (30 non-indemnity 1-1 DEV ties resolve correctly today);
the heading double-count for body-like headings (zeroing the heading
region would flip 7 currently-correct DEV winners — measured in
``~/workspace/r1c-scratch/headings_v3.txt``); re-weighting the
``indemnif`` stem; a "cover" keyword (generic, per docs/m3/32 §4).

Red-green: these tests were written against ``m2c-rules-3`` first —
every ``v4`` assertion failed there (``AttributeError`` for the v4
patterns / ``ValueError: unknown classifier version`` for the version
itself) before the v4 implementation landed. The frozen-version
tests in §7 pass under v3 and under v4 alike.
"""

import pytest

from app.services.extraction import ExtractedPage
from app.services.segmentation import (
    _KEYWORD_PATTERNS_V2,
    ACTIVE_CLASSIFIER_VERSION,
    CLASSIFIER_VERSION,
    CLASSIFIER_VERSION_V1,
    CLASSIFIER_VERSION_V2,
    KNOWN_CLASSIFIER_VERSIONS,
    _classify_v2,
    _subject_override,
    segment_document,
)

NEW = "m2c-rules-4"
V3 = "m2c-rules-3"
V2 = "m2c-rules-2"
V1 = CLASSIFIER_VERSION_V1
OLD = CLASSIFIER_VERSION


def _v4_patterns():
    """The v4 keyword patterns (deferred import: they do not exist
    under v3, so importing them at module level would fail collection
    there — the red phase is per-test, not whole-file)."""
    from app.services.segmentation import _KEYWORD_PATTERNS_V4

    return _KEYWORD_PATTERNS_V4


def _pages(*texts: str) -> list[ExtractedPage]:
    return [
        ExtractedPage(page_number=i + 1, text=t, quality="good", char_count=len(t))
        for i, t in enumerate(texts)
    ]


def _all(text: str, version: str):
    return segment_document(_pages(text), classifier_version=version)


def _classify4(heading, content):
    """_classify_v2 under the v4 patterns."""
    return _classify_v2(heading, content, _v4_patterns())


# ---------------------------------------------------------------------------
# §1. Version registration (all three places — docs/m2/01 §15.1a)
# ---------------------------------------------------------------------------


def test_version_constants_v4():
    # This test tracks the ACTIVE version (it is the v4 file's
    # version-constants test, not a historical-version exercise):
    # ACTIVE moved to v7 in M3-C-R3 workstream C2; v6 stays registered/frozen.
    from app.services.segmentation import (
        CLASSIFIER_VERSION_V3,
        CLASSIFIER_VERSION_V4,
        CLASSIFIER_VERSION_V5,
        CLASSIFIER_VERSION_V6,
    )

    assert ACTIVE_CLASSIFIER_VERSION == "m2c-rules-7"
    assert CLASSIFIER_VERSION == "m2a-rules-2"  # frozen, never edited
    assert CLASSIFIER_VERSION_V1 == "m2c-rules-1"  # frozen
    assert CLASSIFIER_VERSION_V2 == "m2c-rules-2"  # frozen
    assert CLASSIFIER_VERSION_V3 == "m2c-rules-3"  # frozen by the v4 bump
    assert CLASSIFIER_VERSION_V4 == "m2c-rules-4"  # frozen by the v5 bump
    assert CLASSIFIER_VERSION_V5 == "m2c-rules-5"  # frozen by the v6 bump
    assert CLASSIFIER_VERSION_V6 == "m2c-rules-6"  # frozen by the v7 bump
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


def test_risk_rules_registers_v4():
    from app.services import risk_rules, segmentation

    assert "m2c-rules-4" in risk_rules.KNOWN_CLASSIFIER_VERSIONS
    assert risk_rules.KNOWN_CLASSIFIER_VERSIONS == segmentation.KNOWN_CLASSIFIER_VERSIONS


def test_unknown_version_still_rejected():
    with pytest.raises(ValueError, match="unknown classifier version"):
        _all("1. Term\n1.1 This agreement lasts one year.", "m2c-rules-9")


# ---------------------------------------------------------------------------
# §2. The targeted defect: the c19 shape (red-green core)
# ---------------------------------------------------------------------------

# Numbered form: the pivot shape (docs/m3/32 §1) with invented parties.
C19_NUMBERED = (
    "7. Cover for Loss\n"
    "7.1 Northgate Logistics Ltd shall indemnify and hold harmless "
    "Harbourlight Trading Ltd for any and all losses howsoever arising "
    "from the use of the Confidential Material. Northgate Logistics Ltd "
    "shall bear its own costs of any claim."
)
# Unnumbered form: same body under an ALL-CAPS heading.
C19_UNNUMBERED = (
    "COVER FOR LOSS\n"
    "Northgate Logistics Ltd shall indemnify and hold harmless "
    "Harbourlight Trading Ltd for any and all losses howsoever arising "
    "from the use of the Confidential Material. Northgate Logistics Ltd "
    "shall bear its own costs of any claim."
)
# R2 form: "will indemnify", no "hold harmless" — the keyword (c)
# cannot help here; the gate (b) and the subject test (a) must.
C19_WILL_FORM = (
    "7. Cover for Loss\n"
    "7.1 Northgate Logistics Ltd will indemnify Harbourlight Trading Ltd "
    "for any and all losses howsoever arising from the use of the "
    "Confidential Material. Northgate Logistics Ltd will bear its own "
    "costs of any claim."
)


def test_c19_numbered_is_indemnity_under_v4():
    (label, score, rival, overridden) = _classify4("Cover for Loss", C19_NUMBERED)
    assert label == "indemnity"
    # Defence in depth: the gate alone gives a clean win (conf 0 vs
    # indemnity 3), so no rival is recorded and no override is needed.
    assert rival is None
    assert overridden is False
    assert score == 3  # indemnif 1 + "hold harmless" phrase 2


def test_c19_numbered_segmented_under_v4():
    clauses = _all(C19_NUMBERED, NEW)
    assert len(clauses) == 1
    assert clauses[0].clause_type == "indemnity"
    assert clauses[0].secondary_candidate is None
    assert clauses[0].classification_confidence == "high"  # numbered
    assert clauses[0].classifier_version == "m2c-rules-4"


def test_c19_unnumbered_is_indemnity_under_v4():
    clauses = _all(C19_UNNUMBERED, NEW)
    assert len(clauses) == 1
    assert clauses[0].clause_type == "indemnity"
    assert clauses[0].secondary_candidate is None
    assert clauses[0].classification_confidence == "medium"  # unnumbered


def test_c19_will_form_is_indemnity_under_v4():
    # No "hold harmless": indemnity 1 vs confidentiality 0 after the
    # gate — a clean win with no rival.
    (label, score, rival, overridden) = _classify4("Cover for Loss", C19_WILL_FORM)
    assert label == "indemnity"
    assert score == 1
    assert rival is None
    assert overridden is False


def test_c19_is_still_confidentiality_under_v2_patterns():
    # Frozen reproduction: the v2/v3 rules (same patterns object) keep
    # the old answer — the fix is v4-only.
    (label, _score, rival, overridden) = _classify_v2(
        "Cover for Loss", C19_NUMBERED, _KEYWORD_PATTERNS_V2
    )
    assert label == "confidentiality"
    assert rival == "indemnity"
    assert overridden is False


# ---------------------------------------------------------------------------
# §3. The subject test on its own (mechanism (a))
# ---------------------------------------------------------------------------

# Delivery loss trigger (R2 DEV supply-01-c16 shape): the loss trigger
# names a delivery failure; the operative verb is indemnify.
DELIVERY_TRIGGER = (
    "7. Cover for Loss\n"
    "7.1 Northgate Logistics Ltd will indemnify Harbourlight Trading Ltd "
    "for all claims arising from Northgate's failure to deliver the Goods "
    "on time."
)
# IP loss trigger: the trade-mark phrase outscores indemnity 2-1, so
# the override must beat a HIGHER keyword scorer, not just a tie.
IP_TRIGGER = (
    "7. Cover for Loss\n"
    "7.1 Northgate Logistics Ltd will indemnify Harbourlight Trading Ltd "
    "for all claims arising from Northgate's use of Harbourlight's trade "
    "marks."
)


def test_subject_test_beats_delivery_topic_word():
    (label, _score, rival, overridden) = _classify4("Cover for Loss", DELIVERY_TRIGGER)
    assert label == "indemnity"
    assert rival == "delivery"  # the tie is recorded, not hidden
    assert overridden is True


def test_subject_test_beats_higher_ip_scorer():
    (label, _score, rival, overridden) = _classify4("Cover for Loss", IP_TRIGGER)
    assert label == "indemnity"
    assert rival == "ip"
    assert overridden is True


def test_subject_override_fires_on_verb_plus_loss_object():
    # Direct unit test of the new subject test (v4-only flag): the
    # verb + loss object fires even when the keyword winner is a
    # different type; without the flag (v2/v3 behaviour) it does not.
    from app.services.segmentation import _score_types

    text = "the supplier shall indemnify the customer for any and all losses"
    scored = _score_types(None, text, _v4_patterns(), _v4_rules())
    assert _subject_override(text, "confidentiality", scored, indemnity_test=True) == "indemnity"
    assert _subject_override(text, "confidentiality", scored) is None


def test_subject_override_fires_only_with_loss_object():
    # The verb alone, with no loss/claim/cost object, is not a
    # cover-promise: the test must not fire on a bare mention.
    from app.services.segmentation import _score_types

    text = "the supplier shall indemnify the customer in accordance with clause 9"
    scored = _score_types(None, text, _v4_patterns(), _v4_rules())
    assert _subject_override(text, "indemnity", scored) is None


def _v4_rules():
    from app.services.segmentation import _KEYWORD_RULES_V4

    return _KEYWORD_RULES_V4


# ---------------------------------------------------------------------------
# §4. The secrecy-duty gate on its own (mechanism (b))
# ---------------------------------------------------------------------------


def test_gate_removes_bare_defined_term_credit():
    # "Confidential Material" as the object of a loss, with no secrecy
    # duty anywhere: the confidentiality stem scores nothing, so the
    # clause is not a confidentiality tie at all.
    (label, score, rival, _overridden) = _classify4(
        "Cover for Loss",
        "Northgate Logistics Ltd shall indemnify Harbourlight Trading Ltd "
        "for any losses from the use of the Confidential Material.",
    )
    assert label == "indemnity"
    assert rival is None
    assert score == 1  # indemnif only; "hold harmless" absent here


def test_gate_keeps_credit_when_secrecy_duty_present():
    # Every attested confidentiality shape keeps its credit: the duty
    # verb ("keep ... confidential", "shall not disclose") is present.
    for body in (
        "Northgate Logistics Ltd shall keep Harbourlight's pricing "
        "confidential for six months after this Agreement ends.",
        "Northgate Logistics Ltd shall keep the price lists and customer "
        "lists confidential for three years after this Agreement ends.",
        "Harbourlight Trading Ltd shall keep Northgate's methods and "
        "pricing confidential, and shall not disclose them to any person "
        "outside its own staff.",
    ):
        (label, _score, _rival, _overridden) = _classify4("Confidentiality", body)
        assert label == "confidentiality", body


def test_gate_keeps_credit_for_keep_secret_form():
    (label, _score, _rival, _overridden) = _classify4(
        "Confidentiality",
        "Northgate Logistics Ltd will keep Harbourlight's pricing schedules "
        "secret, and will not disclose them to any person outside its own staff.",
    )
    assert label == "confidentiality"


def test_gate_does_not_disturb_definitions_clause():
    # The definitions clause defines "Confidential Material" ("means")
    # and states no secrecy duty: the gate removes its confidentiality
    # point, and "means" still wins.
    (label, _score, rival, _overridden) = _classify4(
        "Definitions",
        '"Confidential Material" means all business information '
        "Harbourlight Trading Ltd shares with Northgate Logistics Ltd "
        "under this Agreement, including price lists and customer lists.",
    )
    assert label == "definitions"
    assert rival is None


def test_standalone_exceptions_fragment_scores_nothing():
    # A bare exceptions sentence states no secrecy duty, so the
    # ``confidential`` stem scores nothing. At the ``_classify_v2``
    # level that is a 0 score (the returned label at score 0 is the
    # taxonomy-first type — a pre-existing ``_classify_v2`` quirk
    # that ``segment_document`` never surfaces, because a 0-score
    # clause goes to the inheritance branch instead). At the
    # ``segment_document`` level the fragment is ``other`` with low
    # confidence. In a real document this sentence stays inside its
    # parent confidentiality clause; as a standalone segment it
    # carries no operative duty of its own.
    text = (
        "The confidentiality duty does not apply to information that is "
        "already public or required by law to be disclosed."
    )
    (label, score, rival, _overridden) = _classify4(None, text)
    assert score == 0
    assert rival is None
    clauses = _all(text, NEW)
    assert len(clauses) == 1
    assert clauses[0].clause_type == "other"
    assert clauses[0].classification_confidence == "low"


# ---------------------------------------------------------------------------
# §5. Hard negatives — R1 authorisation §4 (each shape: positive AND
#     negative case). A mechanism that fixes c19 but breaks any shape
#     here is not acceptable.
# ---------------------------------------------------------------------------

# (a) Confidentiality clause mentioning liability: stays confidentiality.
CONF_MENTIONING_LIABILITY = (
    "3. Confidentiality\n"
    "3.1 Northgate Logistics Ltd shall keep Harbourlight's pricing "
    "confidential and shall not disclose it to any person. Northgate's "
    "liability for any breach of this clause shall not exceed the fees "
    "paid in the previous year."
)
# (b) Indemnity involving confidential information: the loss trigger
#     is a disclosure of the defined term.
INDEMNITY_CONFIDENTIAL_INFO = (
    "7. Cover for Loss\n"
    "7.1 Northgate Logistics Ltd shall indemnify Harbourlight Trading Ltd "
    "for any losses arising from the disclosure of the Confidential "
    "Material by Northgate's staff."
)
# (c) Indemnification for a disclosure / data incident: the trigger
#     is personal data, which outscores indemnity 2-1 on keywords.
INDEMNITY_DATA_INCIDENT = (
    "7. Cover for Loss\n"
    "7.1 Northgate Logistics Ltd shall indemnify Harbourlight Trading Ltd "
    "for all claims arising from any unauthorised disclosure of personal "
    "data by Northgate's staff."
)
# (d1) BOTH duties, secrecy first: confidentiality primary, indemnity
#      rival (taxonomy §4.1: one primary, rival recorded).
BOTH_SECRECY_FIRST = (
    "2. Confidentiality and Indemnity\n"
    "2.1 Harbourlight Trading Ltd shall keep Northgate's pricing "
    "confidential and shall not disclose it to any person. Northgate "
    "Logistics Ltd shall indemnify Harbourlight Trading Ltd for any "
    "losses arising from a breach of this clause."
)
# (d2) BOTH duties, indemnity first: indemnity primary, confidentiality
#      rival.
BOTH_INDEMNITY_FIRST = (
    "7. Indemnity and Confidentiality\n"
    "7.1 Northgate Logistics Ltd shall indemnify and hold harmless "
    "Harbourlight Trading Ltd for any and all losses arising from a "
    "breach of this Agreement. Harbourlight Trading Ltd shall keep "
    "Northgate's pricing confidential and shall not disclose it."
)
# (f) Indemnity with ordinary confidentiality vocabulary in the trigger.
INDEMNITY_CONF_VOCAB = (
    "7. Cover for Loss\n"
    "7.1 Northgate Logistics Ltd shall indemnify and hold harmless "
    "Harbourlight Trading Ltd for any and all losses arising from the use "
    "of the Confidential Material, including the loss of any confidential "
    "information."
)
# (g1) Liability cap citing the indemnity (taxonomy §4.1 worked
#      overlap): no indemnify VERB, so the subject test must not fire.
CAP_CITING_INDEMNITY = (
    "8. Limitation of Liability\n"
    "8.1 The Supplier's liability under the indemnity in clause 7 is "
    "limited to EUR 100,000."
)
# (g2) Liability cap with an indemnity carve-out.
CAP_WITH_CARVE_OUT = (
    "8. Limitation of Liability\n"
    "8.1 Neither party's total liability under this Agreement shall exceed "
    "the fees paid in the previous year. This cap does not apply to the "
    "indemnity in clause 7."
)
# (g3) Indemnity carrying its own cap in a later sentence: the verb
#      comes BEFORE the cap, so the subject test still fires.
INDEMNITY_WITH_OWN_CAP = (
    "7. Cover for Loss\n"
    "7.1 Northgate Logistics Ltd shall indemnify Harbourlight Trading Ltd "
    "for all claims arising from Northgate's breach of this Agreement. "
    "The indemnity in this clause is limited to EUR 50,000."
)


def test_hn_confidentiality_mentioning_liability():
    (label, _s, rival, overridden) = _classify4("Confidentiality", CONF_MENTIONING_LIABILITY)
    assert label == "confidentiality"
    assert overridden is False
    assert rival is None


def test_hn_indemnity_involving_confidential_information():
    (label, _s, rival, overridden) = _classify4("Cover for Loss", INDEMNITY_CONFIDENTIAL_INFO)
    assert label == "indemnity"
    assert rival is None
    assert overridden is False  # clean win after the gate; no override needed


def test_hn_indemnification_for_data_incident():
    (label, _s, rival, overridden) = _classify4("Cover for Loss", INDEMNITY_DATA_INCIDENT)
    assert label == "indemnity"
    assert rival == "data_protection"
    assert overridden is True  # keywords alone give data_protection 2-1


def test_hn_both_duties_secrecy_first():
    # The secrecy duty comes first, so the subject test is blocked and
    # keyword arithmetic decides: a 2-2 tie, confidentiality by
    # taxonomy order, indemnity recorded as the rival — not collapsed
    # to a forced high-confidence label.
    (label, _s, rival, overridden) = _classify4("Confidentiality and Indemnity", BOTH_SECRECY_FIRST)
    assert label == "confidentiality"
    assert rival == "indemnity"
    assert overridden is False


def test_hn_both_duties_indemnity_first():
    (label, _s, rival, overridden) = _classify4(
        "Indemnity and Confidentiality", BOTH_INDEMNITY_FIRST
    )
    assert label == "indemnity"
    assert rival == "confidentiality"
    assert overridden is False  # keywords already give indemnity 4-2


def test_hn_indemnity_with_confidentiality_vocabulary():
    (label, _s, rival, _o) = _classify4("Cover for Loss", INDEMNITY_CONF_VOCAB)
    assert label == "indemnity"
    assert rival is None


def test_hn_cap_citing_indemnity_stays_liability_cap():
    (label, _s, rival, overridden) = _classify4("Limitation of Liability", CAP_CITING_INDEMNITY)
    assert label == "liability_cap"
    assert rival is None
    assert overridden is False


def test_hn_cap_citing_indemnity_subject_test_does_not_fire():
    from app.services.segmentation import _score_types

    text = CAP_CITING_INDEMNITY.lower()
    scored = _score_types(None, text, _v4_patterns(), _v4_rules())
    assert _subject_override(text, "liability_cap", scored, indemnity_test=True) is None


def test_hn_cap_with_indemnity_carve_out():
    (label, _s, rival, overridden) = _classify4("Limitation of Liability", CAP_WITH_CARVE_OUT)
    assert label == "liability_cap"
    assert overridden is False


def test_hn_indemnity_with_own_cap_stays_indemnity():
    (label, _s, rival, _o) = _classify4("Cover for Loss", INDEMNITY_WITH_OWN_CAP)
    assert label == "indemnity"
    assert rival is None


def test_hn_indemnity_with_own_cap_subject_test_fires():
    # The cap statement comes AFTER the verb, so the cap guard does
    # not block the test (taxonomy §2.10: a cap on the indemnity
    # itself, where the span's subject is the promise to cover).
    from app.services.segmentation import _score_types

    text = INDEMNITY_WITH_OWN_CAP.lower()
    scored = _score_types(None, text, _v4_patterns(), _v4_rules())
    assert _subject_override(text, "indemnity", scored, indemnity_test=True) == "indemnity"


def test_hn_multi_clause_cap_and_indemnity():
    # (h) Multi-clause references: a cap clause that cites the
    # indemnity, next to the indemnity clause itself — each keeps its
    # own label; the reference does not collapse them.
    doc = (
        "7. Cover for Loss\n"
        "7.1 Northgate Logistics Ltd shall indemnify Harbourlight Trading "
        "Ltd for all claims arising from Northgate's breach of this "
        "Agreement.\n"
        "\n"
        "8. Limitation of Liability\n"
        "8.1 Neither party's total liability under this Agreement shall "
        "exceed the fees paid in the previous year. This cap does not "
        "apply to the indemnity in clause 7."
    )
    clauses = _all(doc, NEW)
    assert [c.clause_type for c in clauses] == ["indemnity", "liability_cap"]


# ---------------------------------------------------------------------------
# §6. Rival behaviour: contested stays contested; correct stays correct
# ---------------------------------------------------------------------------


def test_rival_recorded_on_delivery_tie_not_hidden():
    clauses = _all(DELIVERY_TRIGGER, NEW)
    assert len(clauses) == 1
    assert clauses[0].clause_type == "indemnity"
    assert clauses[0].secondary_candidate == "delivery"
    assert clauses[0].classification_confidence == "medium"


def test_rival_not_blindly_trusted_termination_notices_tie():
    # A correctly-labelled 1-1 tie keeps its primary under v4: the
    # rival is a runner-up, not the gold label.
    (label, _s, rival, overridden) = _classify4(
        None,
        "Either party may terminate this Agreement by giving 30 days' written notice.",
    )
    assert label == "termination"
    assert rival == "notices"
    assert overridden is False


def test_rival_not_blindly_trusted_confidentiality_term_tie():
    (label, _s, rival, overridden) = _classify4(
        None,
        "Northgate Logistics Ltd shall keep Harbourlight's methods and "
        "pricing confidential. The duty shall apply during the term of "
        "this Agreement.",
    )
    assert label == "confidentiality"
    assert rival == "term"
    assert overridden is False


def test_survival_heading_tie_keeps_label_loses_spurious_rival():
    # The survival clause's only confidentiality point is the bare
    # stem ("The confidentiality duties set out above ...") with no
    # secrecy duty, so the gate removes it: survival still wins, but
    # the spurious confidentiality rival disappears. Label unchanged;
    # rival availability changes (docs/m3/35 §4).
    (label, _s, rival, overridden) = _classify4(
        "SURVIVAL AND GENERAL",
        "SURVIVAL AND GENERAL\n"
        "The confidentiality duties set out above shall continue in force "
        "after this Agreement ends.",
    )
    assert label == "survival"
    assert rival is None
    assert overridden is False


def test_correctly_labelled_clauses_keep_primary_under_v4():
    # Spot-checks from the DEV 1-1 tie census (docs/m3/32 §2.3): ties
    # that resolve correctly today must resolve the same way under v4.
    cases = [
        # (heading, body, expected label, expected rival)
        (
            None,
            "Either party may end this Agreement at any time by giving 30 days' written notice.",
            "termination",
            None,  # termination 4 ("may end" + "end this agreement")
            # vs notices 1: a clean win, no rival — the 1-1 tie form
            # is covered by test_rival_not_blindly_trusted_..._tie.
        ),
        (
            None,
            "At the end of the first year, this Agreement renews "
            "automatically for further periods of one year each, unless "
            "either party gives written notice before the renewal date.",
            "renewal",
            "notices",
        ),
        (
            None,
            "Neither party may assign its rights under this Agreement "
            "without the other party's written consent.",
            "assignment",
            None,
        ),
    ]
    for heading, body, expected, rival in cases:
        (label, _s, got_rival, _o) = _classify4(heading, body)
        assert label == expected, body
        assert got_rival == rival, body


# ---------------------------------------------------------------------------
# §7. Boundaries unchanged + frozen versions reproduce
# ---------------------------------------------------------------------------

BOUNDARY_DOC = (
    "1. Definitions\n"
    '1.1 "Confidential Material" means all business information '
    "Harbourlight Trading Ltd shares with Northgate Logistics Ltd under "
    "this Agreement, including price lists and customer lists.\n"
    "\n"
    "2. Confidentiality\n"
    "2.1 Northgate Logistics Ltd shall keep Harbourlight's pricing "
    "confidential and shall not disclose it to any person.\n"
    "\n"
    "7. Cover for Loss\n"
    "7.1 Northgate Logistics Ltd shall indemnify and hold harmless "
    "Harbourlight Trading Ltd for any and all losses howsoever arising "
    "from the use of the Confidential Material.\n"
    "\n"
    "8. Limitation of Liability\n"
    "8.1 Neither party's total liability under this Agreement shall "
    "exceed the fees paid in the previous year.\n"
    "\n"
    "9. Termination\n"
    "9.1 Either party may end this Agreement at any time by giving 30 "
    "days' written notice.\n"
    "\n"
    "10. Payment\n"
    "10.1 Harbourlight Trading Ltd shall pay the monthly fee within 14 "
    "days of receiving a correct invoice."
)


def _rows(clauses):
    return [(c.start_char, c.end_char, c.clause_type, c.classification_confidence) for c in clauses]


def test_boundaries_identical_v3_vs_v4():
    v3 = _all(BOUNDARY_DOC, V3)
    v4 = _all(BOUNDARY_DOC, NEW)
    assert [(c.start_char, c.end_char) for c in v4] == [(c.start_char, c.end_char) for c in v3]
    assert len(v4) == len(v3) == 6
    # Only the indemnity label changes; every other label is identical.
    assert [c.clause_type for c in v3] == [
        "definitions",
        "confidentiality",
        "confidentiality",  # the c19 shape, mislabelled under v3
        "liability_cap",
        "termination",
        "payment",
    ]
    assert [c.clause_type for c in v4] == [
        "definitions",
        "confidentiality",
        "indemnity",
        "liability_cap",
        "termination",
        "payment",
    ]


def test_v3_rows_equal_v2_rows_on_plain_text():
    # The v3/v2 classification rules are identical (docs/m3/28 §6);
    # v4 must not disturb that frozen relationship either.
    v2 = _all(BOUNDARY_DOC, V2)
    v3 = _all(BOUNDARY_DOC, V3)
    assert [(c.start_char, c.end_char, c.clause_type) for c in v3] == [
        (c.start_char, c.end_char, c.clause_type) for c in v2
    ]


def test_frozen_versions_still_selectable():
    for version in (OLD, V1, V2, V3):
        clauses = _all("1. Term\n1.1 This agreement lasts for one year.", version)
        assert clauses[0].clause_type == "term"
        assert clauses[0].classifier_version == version


def test_v4_rows_carry_v4_version_and_flags_shape():
    clauses = _all(BOUNDARY_DOC, NEW)
    assert all(c.classifier_version == "m2c-rules-4" for c in clauses)
    # v4 inherits the v3 uncertainty-flag machinery (docs/m3/28 §5):
    # flags are a tuple (possibly empty) on every row.
    assert all(isinstance(c.uncertainty_flags, tuple) for c in clauses)
