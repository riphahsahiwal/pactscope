"""Unit tests for deterministic clause segmentation, m2c-rules-5
(docs/m3/37-m3c-r2-classifier-changes.md).

Pure-function tests only: no database, no network, no I/O. All clause
wording is fresh synthetic text written for these tests, with invented
parties (Wexford Components Ltd / Marlowe Distribution Ltd / Ashfield
Foods Ltd) — never copied from any corpus. The shapes are the
DEV-attested shapes (docs/m3/33): the fresh corpus's two dominant
duty phrasings ("hold ... in confidence", "treat [long noun phrase]
as confidential"), the gold-NDA duty phrasings ("protect ... with
the same care", "use ... only for", "disclose only the minimum",
"return or destroy ... Confidential Information", "shall not pass
... to any person"), and the section-3.5 difficult-clause shapes.

What v5 is: the ``m2c-rules-4`` rules unchanged, PLUS the widened
secrecy-duty list (docs/m3/37 §2, docs/m3/33 §4 mechanism 1) — one
set of bounded, clause-aware additions to ``_SECRECY_DUTY_RE``:

(a) ``hold ... in confidence`` (window 80 — attested genuine gap
    27; 80 covers the synthetic ~80-char object with 0 DEV
    disturbance);
(b) ``treat ... as confidential`` window 40 -> 80 (attested gaps
    33-55) AND newline-tolerant tail (``as\\s+confidential``);
(c) ``(safeguard|protect) ... (confidential|confidentiality)``
    window 40 -> 120 (attested gap 55, gold-nda 2.2);
(d) ``not (pass|give|show|send|provide) ... to any person``
    within 40; ``disclose ... only the minimum`` within 40;
    ``use ... only for`` within 60; ``(return|destroy) ...
    confidential`` within 40.

The v4 indemnity subject test + position guards are intact (the
subject test's duty guard now reads the v5 regex). No keyword
changes: ``_KEYWORD_RULES_V5`` is the v4 rules object, and
``_KEYWORD_PATTERNS_V5`` is a fresh compilation of the same rules.

Deliberately NOT changed (docs/m3/37 §2.5/§8 — each with measured
evidence in the doc):
- the gate fallback (mechanism 2): a score-preserving fallback
  restores the gold-NDA 11th finding but loses 5 genuine DEV
  CS-01 findings (the survival clause gains a spurious
  confidentiality rival and CS-01's partner loop silently skips
  it) and flips R2 nda-01-c21 notices -> confidentiality. The
  tests in §4 pin the behaviours that forbid it (the remedies-only
  sentence stays ``other``; the survival clause carries no
  confidentiality rival; the notices clause mentioning Confidential
  Material stays notices);
- the minimum-evidence floor (mechanism 3): 220 DEV 1-0 wins, 214
  correct; the 6 wrong ones need keyword/subject-test fixes, not a
  floor;
- the footer/boilerplate strip (mechanism 4): extraction-level,
  out of scope; measured count-neutral under v5 (gold-nda 2.3
  inherits from the recovered 2.2 once the footer is gone);
- "confidentiality obligations/duties" as a duty signal
  (mechanism 5): topic mention, not a duty; no fresh-corpus
  attestation for an operative frame;
- the heading double-count removal (mechanism 6): would flip 7
  currently-correct DEV winners (docs/m3/35 §8);
- "held" as a hold verb form: no DEV attestation for a "held" duty
  in a confidentiality clause (the attested form is "shall hold");
  "held ... in confidence" inside an indemnity clause stays
  indemnity (tested in §4);
- "treats" as a treat verb form: unattested; ``\\btreat\\b`` only.

Red-green: these tests were written against ``m2c-rules-4`` first —
every ``v5`` assertion failed there (``ImportError`` for the v5
patterns / ``ValueError: unknown classifier version`` for the
version itself) before the v5 implementation landed. The
frozen-version tests in §7 pass under v4 and under v5 alike.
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
    KNOWN_CLASSIFIER_VERSIONS,
    _classify_v2,
    _subject_override,
    segment_document,
)

NEW = "m2c-rules-5"
V4 = "m2c-rules-4"
V3 = "m2c-rules-3"
V2 = "m2c-rules-2"
V1 = CLASSIFIER_VERSION_V1
OLD = CLASSIFIER_VERSION


def _v5_patterns():
    """The v5 keyword patterns (deferred import: they do not exist
    under v4, so importing them at module level would fail collection
    there — the red phase is per-test, not whole-file)."""
    from app.services.segmentation import _KEYWORD_PATTERNS_V5

    return _KEYWORD_PATTERNS_V5


def _v5_rules():
    from app.services.segmentation import _KEYWORD_RULES_V5

    return _KEYWORD_RULES_V5


def _v4_patterns():
    from app.services.segmentation import _KEYWORD_PATTERNS_V4

    return _KEYWORD_PATTERNS_V4


def _v4_rules():
    from app.services.segmentation import _KEYWORD_RULES_V4

    return _KEYWORD_RULES_V4


def _pages(*texts: str) -> list[ExtractedPage]:
    return [
        ExtractedPage(page_number=i + 1, text=t, quality="good", char_count=len(t))
        for i, t in enumerate(texts)
    ]


def _all(text: str, version: str):
    return segment_document(_pages(text), classifier_version=version)


def _classify5(heading, content):
    """_classify_v2 under the v5 patterns."""
    return _classify_v2(heading, content, _v5_patterns())


def _classify4(heading, content):
    """_classify_v2 under the v4 patterns."""
    return _classify_v2(heading, content, _v4_patterns())


def _gap(verb: str, target: str, text: str) -> int:
    """Characters between the end of ``verb`` and the start of ``target``.

    This is the distance the duty regex's ``[\\s\\S]{0,N}`` window
    measures, so a test can pin a phrase's gap numerically instead of
    relying on the label alone.
    """
    verb_at = text.lower().index(verb.lower())
    target_at = text.lower().index(target.lower(), verb_at + len(verb))
    return target_at - (verb_at + len(verb))


# ---------------------------------------------------------------------------
# §1. Version registration (all three places — docs/m2/01 §15.1a)
# ---------------------------------------------------------------------------


def test_version_constants_v5():
    # This test tracks the ACTIVE version (it is the v5 file's
    # version-constants test, not a historical-version exercise):
    # ACTIVE moved to v7 in M3-C-R3 workstream C2; v6 stays registered/frozen.
    from app.services.segmentation import (
        CLASSIFIER_VERSION_V4,
        CLASSIFIER_VERSION_V5,
        CLASSIFIER_VERSION_V6,
    )

    assert ACTIVE_CLASSIFIER_VERSION == "m2c-rules-7"
    assert CLASSIFIER_VERSION == "m2a-rules-2"  # frozen, never edited
    assert CLASSIFIER_VERSION_V1 == "m2c-rules-1"  # frozen
    assert CLASSIFIER_VERSION_V2 == "m2c-rules-2"  # frozen
    assert CLASSIFIER_VERSION_V3 == "m2c-rules-3"  # frozen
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


def test_risk_rules_registers_v5():
    from app.services import risk_rules, segmentation

    assert "m2c-rules-5" in risk_rules.KNOWN_CLASSIFIER_VERSIONS
    assert risk_rules.KNOWN_CLASSIFIER_VERSIONS == segmentation.KNOWN_CLASSIFIER_VERSIONS


def test_unknown_version_still_rejected():
    with pytest.raises(ValueError, match="unknown classifier version"):
        _all("1. Term\n1.1 This agreement lasts one year.", "m2c-rules-9")


def test_v5_rules_are_v4_rules():
    # No keyword changes in v5: the rules object is the v4 one, and
    # the patterns object is a fresh compilation of the same rules
    # (a DISTINCT object, so the identity gates select v5).
    assert _v5_rules() is _v4_rules()
    assert _v5_patterns() is not _v4_patterns()
    assert _v5_patterns() == _v4_patterns()


# ---------------------------------------------------------------------------
# §2. The targeted defect: the fresh-corpus duty phrasings (red-green core)
# ---------------------------------------------------------------------------

# c02 shape: "hold ... in confidence" (DEV gap 27). v4 has no hold
# alternative at all, so the gate strips the only confidentiality
# evidence and the clause falls to ``other``.
HOLD_SHORT = (
    "Wexford Components Ltd shall hold the supplier catalogues "
    "in confidence for 6 months after this Agreement ends."
)
# c03 shape: "treat [43-char noun phrase] as confidential" + the
# "shall not pass ... to any person" duty in the same clause.
TREAT_43 = (
    "Marlowe Distribution Ltd shall treat the licensee's fee "
    "schedules and client lists as confidential, and shall not pass "
    "them to any person outside its own staff."
)
# c03/c04 shape: "treat [~55-char noun phrase] as\nconfidential"
# — the window AND the newline in the tail both defeat v4.
TREAT_55_NEWLINE = (
    "Marlowe Distribution Ltd shall treat the licensor's price "
    "lists and customer lists as\nconfidential for three years after "
    "this Agreement ends. This duty shall run for the term of this "
    "Agreement."
)
# Gold-nda 2.2 shape: "use ... only for" + "protect ..." across a
# 55-char gap, with the stray word "event" deciding the clause
# under v4.
PROTECT_LONG_USE_ONLY = (
    "Wexford Components Ltd shall use the Confidential Information "
    "only for the Purpose and shall protect it with at least the "
    "same care as it uses for its own confidential information, and "
    "in any event with reasonable care."
)
# Gold-nda 3.2 shape: "disclose only the minimum required" + the
# stray word "notice" deciding the clause under v4.
DISCLOSE_MINIMUM = (
    "If Marlowe Distribution Ltd is required by law to disclose "
    "Confidential Information, it shall give the Discloser prompt "
    "notice where lawful and shall disclose only the minimum required."
)
# Gold-nda 4.1 shape: "return or destroy ... Confidential
# Information" — no other type scores, so v4 falls to ``other``.
RETURN_DESTROY = (
    "On written request, Marlowe Distribution Ltd shall promptly "
    "return or destroy all copies of the Confidential Information."
)


def test_hold_short_is_confidentiality_under_v5():
    (label, score, rival, _overridden) = _classify5("Confidentiality", HOLD_SHORT)
    # The body carries no "confidential" stem — "in confidence" is not
    # the stem — so the score is the heading point alone (1). The
    # duty is what keeps that point: without the hold alternative the
    # gate would strip it and the clause would label "definitions".
    assert label == "confidentiality"
    assert score == 1
    assert rival is None


def test_hold_short_is_other_under_v4():
    # Red phase: the v4 gate has no hold alternative, so the only
    # confidentiality evidence is stripped (score 0).
    (_label, score, rival, overridden) = _classify4("Confidentiality", HOLD_SHORT)
    assert score == 0
    assert rival is None
    assert overridden is False
    clauses = _all(f"2. Confidentiality\n2.1 {HOLD_SHORT}", V4)
    assert clauses[0].clause_type == "other"
    assert clauses[0].classification_confidence == "low"


def test_treat_43_is_confidentiality_under_v5():
    (label, _score, rival, _overridden) = _classify5(None, TREAT_43)
    assert label == "confidentiality"
    assert rival is None


def test_treat_43_is_other_under_v4():
    (_label, score, _rival, _overridden) = _classify4(None, TREAT_43)
    assert score == 0


def test_treat_55_newline_is_confidentiality_under_v5():
    # The 80-char window covers the ~55-char noun phrase AND the
    # tail tolerates the line break inside "as confidential".
    (label, _score, rival, _overridden) = _classify5(None, TREAT_55_NEWLINE)
    assert label == "confidentiality"
    assert rival == "term"  # the "term of this Agreement" tie, recorded


def test_treat_55_newline_is_term_under_v4():
    # v4 misses on BOTH counts (gap > 40, newline in the tail), so
    # the stray word "term" wins 1-0 at high confidence.
    (label, score, rival, _overridden) = _classify4(None, TREAT_55_NEWLINE)
    assert label == "term"
    assert score == 1
    assert rival is None


def test_protect_long_use_only_is_confidentiality_under_v5():
    (label, score, rival, _overridden) = _classify5(None, PROTECT_LONG_USE_ONLY)
    # No heading here: confidentiality 1 (body stem) ties force_majeure
    # 1 (stray "event"), so confidentiality wins by taxonomy order and
    # the rival is recorded. (The clean 2-1 win is the gold-NDA 2.2
    # shape, tested in §5 with a body-like heading.)
    assert label == "confidentiality"
    assert score == 1
    assert rival == "force_majeure"


def test_protect_long_use_only_is_force_majeure_under_v4():
    (label, score, rival, _overridden) = _classify4(None, PROTECT_LONG_USE_ONLY)
    assert label == "force_majeure"
    assert score == 1  # the bare word "event" in "in any event"
    assert rival is None


def test_disclose_minimum_is_confidentiality_under_v5():
    (label, _score, rival, _overridden) = _classify5(None, DISCLOSE_MINIMUM)
    assert label == "confidentiality"
    assert rival == "notices"  # the 1-1 tie, recorded, medium


def test_disclose_minimum_is_notices_under_v4():
    (label, score, rival, _overridden) = _classify4(None, DISCLOSE_MINIMUM)
    assert label == "notices"
    assert score == 1  # the bare word "notice"
    assert rival is None


def test_return_destroy_is_confidentiality_under_v5():
    (label, _score, rival, _overridden) = _classify5("Return and Destruction", RETURN_DESTROY)
    assert label == "confidentiality"
    assert rival is None


def test_return_destroy_is_other_under_v4():
    (_label, score, _rival, _overridden) = _classify4("Return and Destruction", RETURN_DESTROY)
    assert score == 0
    clauses = _all(f"4. Return and Destruction\n4.1 {RETURN_DESTROY}", V4)
    assert clauses[0].clause_type == "other"
    assert clauses[0].classification_confidence == "low"


def test_return_destroy_parent_recovers_confirm_destruction_child():
    # Gold-nda 4.2 shape: the child states no keyword at all under
    # either version; under v3 it inherited confidentiality from its
    # parent 4.1, under v4 the parent was ``other`` so there was
    # nothing to inherit, under v5 the parent is recovered and the
    # child inherits again — through legitimate classification, not
    # a hardcoded count.
    text = (
        "4. Return and Destruction\n"
        "4.1 On written request, Marlowe Distribution Ltd shall promptly "
        "return or destroy all copies of the Confidential Information.\n"
        "4.2 Marlowe Distribution Ltd shall confirm destruction in writing "
        "within 10 business days of the request."
    )
    clauses_v5 = _all(text, NEW)
    assert [c.clause_type for c in clauses_v5] == ["confidentiality", "confidentiality"]
    clauses_v4 = _all(text, V4)
    assert [c.clause_type for c in clauses_v4] == ["other", "other"]


def test_hold_long_object_within_80_is_confidentiality_under_v5():
    # The ~80-char hold object: missed at window 40 (B probe 6b
    # HN20), recovered at window 80 with 0 DEV disturbance. The
    # object is 76 chars (hold -> "in confidence"), inside the
    # widened 80-char window and beyond the old 40-char window.
    text = (
        "Wexford Components Ltd shall hold the pricing lists, customer "
        "lists and supplier terms of Ashfield Foods Ltd in confidence "
        "for two years."
    )
    assert _gap("hold", "in confidence", text) == 76
    (label, _score, _rival, _overridden) = _classify5("Confidentiality", text)
    assert label == "confidentiality"


def test_hold_long_object_is_other_under_v4():
    text = (
        "Wexford Components Ltd shall hold the pricing lists, customer "
        "lists and supplier terms of Ashfield Foods Ltd in confidence "
        "for two years."
    )
    (_label, score, _rival, _overridden) = _classify4("Confidentiality", text)
    assert score == 0


# ---------------------------------------------------------------------------
# §3. Each new phrase family (positives + drafting variants)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        # Modal variants on the hold verb.
        "Wexford Components Ltd must hold the supplier catalogues in confidence.",
        "Wexford Components Ltd will hold the supplier catalogues in confidence.",
        "Wexford Components Ltd holds the supplier catalogues in confidence.",
        # Short object, different confidential noun.
        "Wexford Components Ltd shall hold the pricing schedules in confidence.",
        # Punctuation inside the object.
        "Wexford Components Ltd shall hold the fee schedules, client lists, "
        "and supplier terms in confidence for two years.",
    ],
)
def test_hold_family_positives(body):
    (label, _score, _rival, _overridden) = _classify5("Confidentiality", body)
    assert label == "confidentiality", body


@pytest.mark.parametrize(
    "body",
    [
        # 43-char noun phrase.
        "Marlowe Distribution Ltd shall treat the licensee's fee schedules "
        "and client lists as confidential.",
        # 55-char noun phrase.
        "Marlowe Distribution Ltd shall treat the licensor's price lists "
        "and customer lists as confidential.",
        # ~60-char noun phrase (window 80 has margin).
        "Marlowe Distribution Ltd shall treat the licensor's price lists, "
        "customer lists and supplier terms as confidential.",
        # Line break inside the noun phrase itself.
        "Marlowe Distribution Ltd shall treat the licensor's price\nlists "
        "and customer lists as confidential.",
        # Line break inside the fixed tail.
        "Marlowe Distribution Ltd shall treat the methods and pricing as\n"
        "confidential for three years.",
        # Semicolon after the duty.
        "Marlowe Distribution Ltd shall treat the methods and pricing as "
        "confidential; this duty survives termination.",
    ],
)
def test_treat_family_positives(body):
    (label, _score, _rival, _overridden) = _classify5(None, body)
    assert label == "confidentiality", body


@pytest.mark.parametrize(
    "body",
    [
        # protect across a ~55-char gap; object "confidentiality".
        "Wexford Components Ltd shall protect the pricing schedules with "
        "the same care as its own confidential information.",
        # safeguard variant.
        "Wexford Components Ltd shall safeguard the fee schedules and "
        "client lists with reasonable care as confidential information.",
        # protect with a long object (~80 chars, window 120).
        "Wexford Components Ltd shall protect the pricing lists, customer "
        "lists and supplier terms of Marlowe Distribution Ltd with the "
        "same care as its own confidential information.",
    ],
)
def test_protect_family_positives(body):
    (label, _score, _rival, _overridden) = _classify5(None, body)
    assert label == "confidentiality", body


@pytest.mark.parametrize(
    "body",
    [
        # The (d) verbs, each with "to any person" + a confidential tail.
        "Marlowe Distribution Ltd shall not pass the pricing schedules to "
        "any person outside its own staff. The pricing schedules are confidential.",
        "Marlowe Distribution Ltd shall not give the pricing schedules to "
        "any person outside its own staff. The pricing schedules are confidential.",
        "Marlowe Distribution Ltd shall not show the pricing schedules to "
        "any person outside its own staff. The pricing schedules are confidential.",
        "Marlowe Distribution Ltd shall not send the pricing schedules to "
        "any person outside its own staff. The pricing schedules are confidential.",
        "Marlowe Distribution Ltd shall not provide the pricing schedules to "
        "any person outside its own staff. The pricing schedules are confidential.",
        # disclose only the minimum, with the "required by law" tail.
        "If Marlowe Distribution Ltd is required by law to disclose "
        "Confidential Information, it shall disclose only the minimum required by law.",
        # use ... only for, different objects.
        "Wexford Components Ltd shall use the Confidential Information only for the Services.",
        "Wexford Components Ltd shall use the supplier catalogues only for "
        "the Purpose. The supplier catalogues are confidential.",
        # return / destroy, each verb alone.
        "Marlowe Distribution Ltd shall return all copies of the Confidential "
        "Information on request.",
        "Marlowe Distribution Ltd shall destroy all copies of the Confidential "
        "Information on request.",
    ],
)
def test_remaining_duty_family_positives(body):
    (label, _score, _rival, _overridden) = _classify5(None, body)
    assert label == "confidentiality", body


# ---------------------------------------------------------------------------
# §4. Hard negatives — docs/m3/33 §2.7 + §3.5 shapes (each shape: the
#     confidentiality improvement must NOT restore the old
#     indemnity -> confidentiality confusion, and must NOT flip a
#     clause whose operative subject is something else)
# ---------------------------------------------------------------------------


def test_hn_indemnification_for_confidentiality_breach():
    (label, _s, rival, overridden) = _classify5(
        "Cover for Loss",
        "Wexford Components Ltd shall indemnify and hold harmless Marlowe "
        "Distribution Ltd for any losses arising from the disclosure of the "
        "Confidential Material by Wexford's staff.",
    )
    assert label == "indemnity"
    assert rival is None
    assert overridden is False


def test_hn_hold_harmless_involving_confidential_information():
    (label, _s, rival, _o) = _classify5(
        "Cover for Loss",
        "Marlowe Distribution Ltd shall hold harmless Wexford Components Ltd "
        "against any claim relating to the use of the Confidential Information.",
    )
    assert label == "indemnity"
    assert rival is None


def test_hn_losses_from_disclosure():
    (label, _s, rival, _o) = _classify5(
        "Cover for Loss",
        "Wexford Components Ltd shall indemnify Marlowe Distribution Ltd for "
        "all losses howsoever arising from the unauthorised disclosure of "
        "Confidential Information.",
    )
    assert label == "indemnity"
    assert rival is None


def test_hn_liability_cap_affecting_indemnification():
    (label, _s, rival, overridden) = _classify5(
        "Limitation of Liability",
        "The aggregate liability of Wexford Components Ltd under the "
        "indemnity in clause 7 shall not exceed 100,000 pounds.",
    )
    assert label == "liability_cap"
    assert rival is None
    assert overridden is False


def test_hn_confidentiality_clause_mentioning_damages():
    # A duty in the first sentence keeps the stem's credit; the
    # damages mention in the second sentence scores nothing.
    (label, _s, rival, _o) = _classify5(
        "Confidentiality",
        "Wexford Components Ltd shall keep the Confidential Information "
        "confidential. Any breach of this clause shall entitle Marlowe "
        "Distribution Ltd to damages.",
    )
    assert label == "confidentiality"
    assert rival is None


def test_hn_remedies_sentence_alone_stays_other():
    # The mechanism-2 decision (docs/m3/37 §2.5): a remedies sentence
    # with no secrecy duty states no duty, so the gate still strips
    # the stem — the fallback that would have restored it is NOT
    # shipped, because it loses genuine DEV findings (see
    # test_hn_survival_clause_carries_no_confidentiality_rival).
    text = (
        "If Wexford Components Ltd discloses the Confidential Information "
        "in breach of this clause, Marlowe Distribution Ltd may recover "
        "damages for the loss caused."
    )
    (label, score, rival, _overridden) = _classify5("Confidentiality", text)
    assert score == 0
    assert rival is None
    clauses = _all(text, NEW)
    assert clauses[0].clause_type == "other"
    assert clauses[0].classification_confidence == "low"


def test_hn_defined_term_in_definitions_clause():
    (label, _s, rival, _o) = _classify5(
        "Definitions",
        "'Confidential Material' means all technical data disclosed by "
        "Marlowe Distribution Ltd to Wexford Components Ltd.",
    )
    assert label == "definitions"
    assert rival is None


def test_hn_both_duties_secrecy_first_under_v5():
    # The v5 duty guard now reads the widened regex: the "keep ...
    # confidential" duty precedes the indemnify verb, so the subject
    # test stays blocked and the tie is recorded, not collapsed.
    (label, _s, rival, overridden) = _classify5(
        "Confidentiality and Indemnity",
        "Marlowe Distribution Ltd shall keep Wexford's pricing "
        "confidential and shall not disclose it. Wexford Components Ltd "
        "shall indemnify Marlowe Distribution Ltd for any losses arising "
        "from a breach of this clause.",
    )
    assert label == "confidentiality"
    assert rival == "indemnity"
    assert overridden is False


def test_hn_both_duties_indemnity_first_under_v5():
    (label, _s, rival, _o) = _classify5(
        "Indemnity and Confidentiality",
        "Wexford Components Ltd shall indemnify and hold harmless Marlowe "
        "Distribution Ltd for any and all losses arising from a breach of "
        "this Agreement. Marlowe Distribution Ltd shall keep Wexford's "
        "pricing confidential and shall not disclose it.",
    )
    assert label == "indemnity"
    assert rival == "confidentiality"


def test_hn_both_duties_hold_first_blocks_subject_test():
    # New in v5: the duty that blocks the subject test is a "hold ...
    # in confidence" duty — the v5 guard must see it (the v4 guard
    # does not). Confidentiality-first stays confidentiality: the body
    # carries a "Confidential Information" stem, so the scores tie
    # 2-2 (heading 1 + body 1 each) and confidentiality wins by
    # taxonomy order with the rival recorded.
    text = (
        "Wexford Components Ltd shall hold the Confidential Information "
        "in confidence. Wexford Components Ltd shall indemnify Marlowe "
        "Distribution Ltd for any losses arising from a breach of this clause."
    )
    (label, _s, rival, overridden) = _classify5("Confidentiality and Indemnity", text)
    assert label == "confidentiality"
    assert rival == "indemnity"
    assert overridden is False
    # Under v4 the same text is indemnity: the hold duty is not in
    # the v4 list, so the gate strips the stem and the subject test
    # is not needed — the keyword winner is already indemnity.
    (label4, _s4, rival4, _o4) = _classify4("Confidentiality and Indemnity", text)
    assert label4 == "indemnity"
    assert rival4 is None


def test_hn_indemnity_with_own_cap_stays_indemnity():
    (label, _s, rival, _o) = _classify5(
        "Cover for Loss",
        "Wexford Components Ltd shall indemnify Marlowe Distribution Ltd "
        "for all claims arising from the supply of the Goods, provided "
        "that Wexford's total liability under this indemnity shall not "
        "exceed 50,000 pounds.",
    )
    assert label == "indemnity"


def test_hn_cap_plus_treat_two_duty_clause_stays_liability_cap():
    # The cap statement precedes the duty; the subject test needs an
    # indemnify VERB, and "treat ... as confidential" is a duty, not
    # a cover-promise. Two operative subjects in one clause — the
    # label follows the first.
    (label, _s, rival, overridden) = _classify5(
        "Liability",
        "The cap in clause 6 does not apply to any claim under the "
        "indemnity. Wexford Components Ltd shall treat the pricing "
        "schedules as confidential.",
    )
    assert label == "liability_cap"
    assert overridden is False


def test_hn_exceptions_fragment_stays_other():
    text = (
        "This duty shall not apply to information that is already public "
        "or that Wexford must disclose because the law requires it."
    )
    (label, score, rival, _overridden) = _classify5(None, text)
    assert score == 0
    assert rival is None
    clauses = _all(text, NEW)
    assert clauses[0].clause_type == "other"
    assert clauses[0].classification_confidence == "low"


def test_hn_exceptions_fragment_with_fault_goes_delivery():
    # Gold-nda 3.1 residual (docs/m3/37 §7): the fragment states no
    # duty — its confidentiality lives only in a cross-reference to
    # clause 2, which no per-clause duty test can see — so the stray
    # word "fault" decides it. Documented, not fixed: a
    # cross-reference signal is out of scope for this round.
    (label, score, rival, _overridden) = _classify5(
        "Exclusions",
        "The obligations in clause 2 do not apply to information that "
        "is or becomes public through no fault of the Recipient, or is "
        "received from a third party who is not under a confidentiality "
        "obligation.",
    )
    assert label == "delivery"
    assert score == 1
    assert rival is None


def test_hn_good_faith_treat_fairly_stays_other():
    (label, score, rival, _overridden) = _classify5(
        None,
        "The parties shall treat one another fairly in all their dealings under this Agreement.",
    )
    assert score == 0
    assert rival is None


def test_hn_keep_records_stays_delivery():
    (label, _s, _r, _o) = _classify5(
        "Delivery",
        "Wexford Components Ltd shall keep accurate records of all "
        "deliveries made under this Agreement.",
    )
    assert label == "delivery"


def test_hn_protect_staff_stays_other():
    (label, score, _r, _o) = _classify5(
        None,
        "Wexford Components Ltd shall protect its own staff and "
        "equipment with reasonable care at all times.",
    )
    assert score == 0


def test_hn_use_vehicles_only_stays_delivery():
    # The use-only alternative matches, but the clause contains no
    # ``confidential`` stem — the gate only gates that stem, so the
    # match is inert.
    (label, _s, _r, _o) = _classify5(
        "Delivery",
        "Wexford Components Ltd shall use the delivery vehicles only for "
        "the transport of the Goods.",
    )
    assert label == "delivery"


def test_hn_indemnity_for_data_incident():
    (label, _s, rival, overridden) = _classify5(
        "Cover for Loss",
        "Wexford Components Ltd shall indemnify Marlowe Distribution Ltd "
        "for any losses arising from a breach of data protection law.",
    )
    assert label == "indemnity"
    assert rival == "data_protection"
    assert overridden is True


def test_hn_held_in_confidence_inside_indemnity_stays_indemnity():
    # "held" is deliberately NOT a hold verb form (docs/m3/37 §8):
    # no DEV attestation for a "held" duty in a confidentiality
    # clause. And even if it were, the indemnify verb precedes it,
    # so the position guard would keep the clause indemnity.
    (label, _s, rival, _o) = _classify5(
        "Cover for Loss",
        "Wexford Components Ltd shall indemnify Marlowe Distribution Ltd "
        "for losses arising because Marlowe held the pricing data in confidence.",
    )
    assert label == "indemnity"
    assert rival is None


def test_hn_survival_clause_carries_no_confidentiality_rival():
    # The mechanism-2 decision (docs/m3/37 §2.5): the survival clause
    # mentions "confidentiality duties" but states no secrecy duty of
    # its own, so the gate strips the stem and NO confidentiality
    # rival is recorded. A score-preserving fallback would record one
    # here — and CS-01's partner loop silently skips a survival
    # clause carrying a triangle rival, losing the genuine CS-01 pair
    # (5 DEV findings: m3c-r1 saas/franchise, m3c saas/franchise,
    # R2 saas). The rival must stay absent.
    (label, _s, rival, _overridden) = _classify5(
        "Survival and General",
        "The confidentiality duties set out above shall continue in "
        "force after this Agreement ends.",
    )
    assert label == "survival"
    assert rival is None


def test_hn_notices_clause_mentioning_confidential_material_stays_notices():
    # R2 nda-01-c21 shape: a notices clause that merely mentions the
    # defined term. A score-preserving fallback would keep the stem's
    # credit, tie 1-1, and let confidentiality win by taxonomy order
    # — a real DEV regression the fallback measurement found.
    (label, _s, rival, _overridden) = _classify5(
        None,
        "The Receiving Party must notify the Disclosing Party within 14 "
        "days of discovering a defect in the Confidential Material.",
    )
    assert label == "notices"
    assert rival is None


def test_hn_cross_sentence_treat_beyond_window_stays_other():
    # The windows are BOUNDED: a "treat" verb in one sentence and
    # "as confidential" in a later sentence, more than 80 chars
    # apart, do not match — the regex has no sentence guard, so the
    # bound is what stops cross-sentence capture.
    text = (
        "Marlowe Distribution Ltd shall treat all Goods with reasonable "
        "care during carriage, storage and handling at every stage of the "
        "journey. The price lists are as confidential as the customer lists."
    )
    (label, score, rival, _overridden) = _classify5(None, text)
    assert score == 0
    assert rival is None


def test_hn_cross_sentence_hold_beyond_window_stays_other():
    # Same bound for hold (80): the verb and "in confidence" are more
    # than 80 chars apart across the sentence boundary. ("duration"
    # is deliberately absent — it is a term keyword and would decide
    # the clause on its own.)
    text = (
        "Wexford Components Ltd shall hold all Goods, materials, tools "
        "and equipment of Marlowe Distribution Ltd at its own premises "
        "while the storage continues. The pricing schedules and the "
        "Confidential Information are held in confidence."
    )
    (label, score, rival, _overridden) = _classify5(None, text)
    assert score == 0
    assert rival is None


def test_hn_cross_sentence_protect_beyond_window_stays_other():
    # Same bound for protect (120): verb and object more than 120
    # chars apart across sentences. ("shall keep them insured" is
    # deliberately absent — the pre-existing keep-120 alternative
    # would match "keep" to "confidential" across the sentence
    # boundary and decide the clause on its own.)
    text = (
        "Wexford Components Ltd shall protect all Goods, materials, tools "
        "and equipment of Marlowe Distribution Ltd during carriage, storage "
        "and handling at every stage of the journey, and shall maintain "
        "cover for them. The pricing schedules are confidential."
    )
    (label, score, rival, _overridden) = _classify5(None, text)
    assert score == 0
    assert rival is None


# ---------------------------------------------------------------------------
# §5. Rival-generation change
# ---------------------------------------------------------------------------


def test_protect_long_clean_win_records_no_rival():
    # Gold-nda 2.2 shape, fresh parties: a body-like heading ("shall
    # use the Confidential Information only for the") scores
    # confidentiality 1 in the heading region and the body scores 1
    # more ("confidential"), against force_majeure 1 (stray "event")
    # — a clean 2-1 win, so no rival is recorded. Under v3 the same
    # clause also recorded no rival, but for the wrong reason (the
    # double-count made the margin 2-1); under v5 the margin is real
    # duty evidence.
    (label, score, rival, _overridden) = _classify5(
        "Wexford Components Ltd shall use the Confidential Information only for the",
        "Purpose and shall protect it with at least the same care as it "
        "uses for its own confidential information, and in any event with "
        "reasonable care.",
    )
    assert label == "confidentiality"
    assert score == 2
    assert rival is None


def test_subject_override_reads_v5_duty_regex():
    # Direct unit test of the guard: with the v5 regex the "hold ...
    # in confidence" duty precedes the indemnify verb, so the subject
    # test is blocked; with the v4 regex the same text shows no duty
    # at all, so the test would fire.
    from app.services.segmentation import (
        _SECRECY_DUTY_RE,
        _SECRECY_DUTY_RE_V5,
        _score_types,
    )

    text = (
        "the supplier shall hold the catalogues in confidence. "
        "the supplier shall indemnify the customer for any losses"
    )
    scored = _score_types(None, text, _v5_patterns(), _v5_rules())
    # The default duty regex is the frozen v4 one: it sees no duty
    # here, so the subject test fires and returns "indemnity".
    assert _subject_override(text, "confidentiality", scored, indemnity_test=True) == "indemnity"
    # With the v5 regex the "hold ... in confidence" duty precedes
    # the indemnify verb, so the subject test is blocked.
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
# §6. Boundary identity (v4 vs v5 spans)
# ---------------------------------------------------------------------------


def test_boundaries_identical_v4_vs_v5():
    text = (
        "1. Definitions\n"
        '1.1 "Confidential Material" means information shared under this Agreement.\n\n'
        "2. Confidentiality\n"
        "2.1 Wexford Components Ltd shall hold the supplier catalogues in "
        "confidence for 6 months after this Agreement ends.\n\n"
        "2.2 Marlowe Distribution Ltd shall treat the licensor's price lists "
        "and customer lists as confidential.\n\n"
        "3. Cover for Loss\n"
        "3.1 Wexford Components Ltd shall indemnify Marlowe Distribution Ltd "
        "for any losses from the disclosure of the Confidential Material.\n\n"
        "4. Payment\n"
        "4.1 Marlowe Distribution Ltd shall pay the fee within 30 days of invoice.\n\n"
        "5. Term\n"
        "5.1 This Agreement starts on the Effective Date and continues for 24 months.\n"
    )
    v4 = _all(text, V4)
    v5 = _all(text, NEW)
    assert [(c.start_char, c.end_char) for c in v4] == [(c.start_char, c.end_char) for c in v5]
    assert [c.clause_type for c in v4] == [
        "definitions",
        "other",
        "other",
        "indemnity",
        "payment",
        "term",
    ]
    assert [c.clause_type for c in v5] == [
        "definitions",
        "confidentiality",
        "confidentiality",
        "indemnity",
        "payment",
        "term",
    ]


# ---------------------------------------------------------------------------
# §7. Frozen-version reproduction (v1/v2/v3/v4 paths untouched)
# ---------------------------------------------------------------------------


def test_hold_short_under_v2_patterns_is_confidentiality():
    # No gate in v2/v3: the bare stem scores, so the clause was
    # confidentiality there too — v5 restores the v3 label through
    # the duty list, not through the gate's removal.
    (label, _score, _rival, _overridden) = _classify_v2(
        "Confidentiality", HOLD_SHORT, _KEYWORD_PATTERNS_V2
    )
    assert label == "confidentiality"


def test_treat_55_under_v2_patterns_is_confidentiality_by_tie_break():
    # Under v2 the treat clause ties confidentiality 1 vs term 1 and
    # confidentiality wins by taxonomy order — the v3 label was right
    # for the wrong reason (docs/m3/33 §2.3).
    (label, _score, rival, _overridden) = _classify_v2(None, TREAT_55_NEWLINE, _KEYWORD_PATTERNS_V2)
    assert label == "confidentiality"
    assert rival == "term"


def test_treat_55_under_v4_patterns_is_term():
    (label, _score, _rival, _overridden) = _classify_v2(
        None, TREAT_55_NEWLINE, _KEYWORD_PATTERNS_V4
    )
    assert label == "term"


def test_c19_shape_still_indemnity_under_v5():
    # The R1 fix is preserved: the indemnity cover-promise with a
    # Confidential Material trigger stays indemnity under v5.
    (label, _score, rival, _overridden) = _classify5(
        "Cover for Loss",
        "Wexford Components Ltd shall indemnify and hold harmless Marlowe "
        "Distribution Ltd for any and all losses howsoever arising from "
        "the use of the Confidential Material.",
    )
    assert label == "indemnity"
    assert rival is None
