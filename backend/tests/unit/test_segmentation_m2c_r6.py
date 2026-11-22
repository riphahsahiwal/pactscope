"""Unit tests for deterministic clause segmentation, m2c-rules-6
(docs/m3/40-m3c-r3-classifier-changes.md).

Pure-function tests only: no database, no network, no I/O. All clause
wording is fresh synthetic text written for these tests, with invented
parties (Caldwell Engineering Ltd / Fernleigh Retail Ltd / Dunmore
Supplies Ltd) — never copied from any corpus. The shapes are the
design doc's §4 list (docs/m3/38): the token-less prohibition shape
(direct prohibition + enforcement duty, no confidentiality stem) and
its hard negatives.

What v6 is: the ``m2c-rules-5`` rules unchanged, PLUS the
prohibition-duty conjunction credit (docs/m3/38 §3.2, mechanism M1)
— one bounded, clause-aware credit step in ``_classify_v2`` after
the v6 gate (a copy of the v5 gate with the same frozen duty regex)
and before winner selection:

- Half-A — direct prohibition, v5 duty alternative 2 VERBATIM:
  ``(must|shall|will|should) not (disclose|reveal|use|share|
  publish|divulge|communicate)``.
- Half-B — enforcement duty, NEW, one regex: ``(prohibit|prevent|
  forbid)`` within 40 chars of "unauthorised/unauthorized (use or
  disclosure|disclosure or use)" (either order, either spelling).
- Credit condition (ALL must hold): both halves match AND the
  confidentiality row's ``matched`` list is empty after the gate
  (stem-less only) AND the data_protection row's ``matched`` list
  is empty (the DP guard — load-bearing, see §5). +2 (body-phrase
  weight), NOT +1: the prohibited-verb side effects (``publish``
  → ip 1, ``employees`` → the ``employ`` stem → non_solicitation
  1) mean +1 would tie and win only by taxonomy order.
- Confidence treatment (a requirement): a label resting SOLELY on
  the credit is capped at medium and records the runner-up as
  rival (``overridden=True`` in the ``_classify_v2`` return drives
  the cap in ``segment_document``).
- Indemnity: there is NO blanket indemnity-verb block on the
  credit. Design §3.2 condition 4 as literally worded
  (``_INDEMNITY_VERB_RE`` does not match) contradicts the
  design's own §4 cases H6/H7 — see docs/m3/40 §9 defect D-1.
  Combined clauses are decided by the indemnity subject test's
  ordering (test 4), exactly as in v5 (docs/m3/37 §3(h)
  both-orders precedent): indemnity-first → indemnity with a
  confidentiality rival; confidentiality-first → confidentiality
  with an indemnity rival.

Deliberately NOT changed (docs/m3/38 §2.3–§2.9, docs/m3/40 §8 —
each with measured evidence in the doc):
- the gate fallback (mechanism 2 / M3): STAYS REJECTED — it is
  gated on the ``confidential`` stem and therefore cannot see a
  stem-less clause at all, and the R2 measured regression stands
  (5 genuine DEV CS-01 findings lost + 1 mislabel). Pinned by
  the §4 tests inherited from v5 (remedies-only sentence stays
  ``other``; survival clause carries no confidentiality rival;
  notices clause mentioning Confidential Material stays
  notices);
- half-A alone (M1a) / half-B alone (M1b) as credit: rejected —
  pattern-unsound (IP licence, DP clause, premises restriction
  all match one half). Pinned by H1/H4/H8/H9;
- "unauthorised use or disclosure" as a bare keyword phrase (M5):
  not added — it fires on mention, not on duty (definitions and
  exceptions fragments would score confidentiality 2). Pinned by
  H10/H15;
- duration-language demotion (M2): not shipped — it relabels the
  miss as ``other``/low without recovering recall;
- the minimum-evidence floor (M4): not shipped — 220 DEV 1–0
  wins, 214 correct;
- heading double-count removal (M6): not revived — would flip 7
  currently-correct DEV winners. Its interaction with the +2
  credit IS measured here (§6, defect D-2): a side-effect keyword
  in the first sentence scores twice (heading + body) and wins
  the 2–2 tie on heading_hit, so the design's P1/P3
  expectations hold only at ``_classify_v2`` level
  (heading=None), not through ``segment_document``;
- "ensure"/"require … not to" enforcement forms, "without
  consent/authority" variants, alt-9 verbs ("show") as half-A:
  no attestation — v7 questions. Pinned by H17.

Known measured outcomes asserted here (NOT hidden, NOT reworded
away — docs/m3/40 §9):
- H2 (IP licence with the FULL conjunction): the mechanism
  labels it ``confidentiality`` — a measured FP against the
  taxonomy §4.1 ``ip`` reading (open risk R2; coordinator
  decision owed);
- H13 (cross-sentence split, different objects): the
  same-clause conjunction credits it — the known hole (open
  risk R1); the scoping decision (same-clause vs same-sentence)
  awaits the fresh-DEV extract (workstream B, pending);
- P1/P3 as designed through ``segment_document``: the heading
  double-count (D-2) flips them to non_solicitation/ip — the
  design's simulation modelled ``_classify_v2`` only.

Red-green: these tests were written against ``m2c-rules-5`` first —
every ``v6`` assertion failed there (``ImportError`` for the v6
patterns / ``ValueError: unknown classifier version`` for the
version itself, or the v5 label where the behaviour differs)
before the v6 implementation landed. The frozen-version tests in
§8 pass under v5 and under v6 alike.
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

NEW = "m2c-rules-6"
V5 = "m2c-rules-5"
V4 = "m2c-rules-4"
V3 = "m2c-rules-3"
V2 = "m2c-rules-2"
V1 = CLASSIFIER_VERSION_V1
OLD = CLASSIFIER_VERSION


def _v6_patterns():
    """The v6 keyword patterns (deferred import: they do not exist
    under v5, so importing them at module level would fail collection
    there — the red phase is per-test, not whole-file)."""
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


def _v4_patterns():
    from app.services.segmentation import _KEYWORD_PATTERNS_V4

    return _KEYWORD_PATTERNS_V4


def _pages(*texts: str) -> list[ExtractedPage]:
    return [
        ExtractedPage(page_number=i + 1, text=t, quality="good", char_count=len(t))
        for i, t in enumerate(texts)
    ]


def _all(text: str, version: str):
    return segment_document(_pages(text), classifier_version=version)


def _classify6(heading, content):
    """_classify_v2 under the v6 patterns."""
    return _classify_v2(heading, content, _v6_patterns())


def _classify5(heading, content):
    """_classify_v2 under the v5 patterns."""
    return _classify_v2(heading, content, _v5_patterns())


def _classify4(heading, content):
    """_classify_v2 under the v4 patterns."""
    return _classify_v2(heading, content, _v4_patterns())


def _gap(verb: str, target: str, text: str) -> int:
    """Characters between the end of ``verb`` and the start of ``target``.

    This is the distance the half-B regex's ``[\\s\\S]{0,40}``
    window measures, so a test can pin a phrase's gap numerically
    instead of relying on the label alone.
    """
    verb_at = text.lower().index(verb.lower())
    target_at = text.lower().index(target.lower(), verb_at + len(verb))
    return target_at - (verb_at + len(verb))


# ---------------------------------------------------------------------------
# §1. Version registration (all three places — docs/m2/01 §15.1a)
# ---------------------------------------------------------------------------


def test_version_constants_v6():
    # Test name kept: this is the v6 file's version-constants test, but it
    # tracks the ACTIVE version, which moved to v7 in M3-C-R3 workstream C2;
    # v6 stays registered/frozen via CLASSIFIER_VERSION_V6.
    from app.services.segmentation import CLASSIFIER_VERSION_V5, CLASSIFIER_VERSION_V6

    assert ACTIVE_CLASSIFIER_VERSION == "m2c-rules-7"
    assert CLASSIFIER_VERSION == "m2a-rules-2"  # frozen, never edited
    assert CLASSIFIER_VERSION_V1 == "m2c-rules-1"  # frozen
    assert CLASSIFIER_VERSION_V2 == "m2c-rules-2"  # frozen
    assert CLASSIFIER_VERSION_V3 == "m2c-rules-3"  # frozen
    assert CLASSIFIER_VERSION_V4 == "m2c-rules-4"  # frozen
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


def test_risk_rules_registers_v6():
    from app.services import risk_rules, segmentation

    assert "m2c-rules-6" in risk_rules.KNOWN_CLASSIFIER_VERSIONS
    assert risk_rules.KNOWN_CLASSIFIER_VERSIONS == segmentation.KNOWN_CLASSIFIER_VERSIONS


def test_segmentation_quality_registers_v6():
    from app.services.segmentation_quality import FLAG_VERSIONS, SAME_LABEL_GUARD_VERSIONS

    assert "m2c-rules-6" in SAME_LABEL_GUARD_VERSIONS
    assert "m2c-rules-6" in FLAG_VERSIONS


def test_unknown_version_still_rejected():
    with pytest.raises(ValueError, match="unknown classifier version"):
        _all("1. Term\n1.1 This agreement lasts one year.", "m2c-rules-9")


def test_v6_rules_are_v5_rules():
    # No keyword changes in v6: the rules object is the v5 one, and
    # the patterns object is a fresh compilation of the same rules
    # (a DISTINCT object, so the identity gates select v6).
    assert _v6_rules() is _v5_rules()
    assert _v6_patterns() is not _v5_patterns()
    assert _v6_patterns() == _v5_patterns()


def test_half_a_is_v5_duty_alternative_2_verbatim():
    # Half-A reuses v5 duty alternative 2 verbatim (docs/m3/38
    # §3.2): the compiled half-A pattern must appear literally
    # inside the frozen v5 duty regex — a hand-copied verb list
    # that drifted would fail this test.
    from app.services.segmentation import (
        _PROHIBITION_DUTY_RE_V6,
        _SECRECY_DUTY_RE_V5,
    )

    assert _PROHIBITION_DUTY_RE_V6.pattern in _SECRECY_DUTY_RE_V5.pattern


def test_v6_gate_is_v5_gate_on_stem_bearing_clauses():
    # The v6 gate uses the same frozen v5 regex: on a clause whose
    # confidentiality evidence is a stem, v6 and v5 agree exactly
    # (the credit never fires — the matched list is non-empty).
    text = (
        "Caldwell Engineering Ltd shall treat the licensor's price lists "
        "and customer lists as confidential."
    )
    assert _classify6(None, text) == _classify5(None, text)
    assert _classify6(None, text)[0] == "confidentiality"


# ---------------------------------------------------------------------------
# §2. The targeted defect: token-less prohibition clauses (red-green core)
#     Design doc §4.1 P1–P8. All §2 cases are _classify_v2-level
#     (heading=None), exactly as the design's simulation measured
#     them; §6 covers what changes through segment_document.
# ---------------------------------------------------------------------------

# P1 — shall-form + prohibit + duration sentence. Exercises the
# `employ` → non_solicitation 1 side effect; +2 must still win
# clean (at _classify_v2 level — see §6/D-2 for the pipeline).
P1 = (
    "The Vendor shall not use or disclose the Purchaser's recipes and client "
    "rosters, and shall prohibit any unauthorised use or disclosure of them "
    "by its employees. The duty shall run for the term of this Agreement."
)
# P2 — must-form + forbid + "personnel" (the probe paraphrase).
P2 = (
    "The Contractor must not use or reveal the Client's technical know-how "
    "and fee schedules, and must forbid any unauthorised use or disclosure "
    "of them by its personnel. This obligation shall apply for the term of "
    "this Agreement."
)
# P3 — no duration sentence; "share or publish" verbs; reversed pair.
# Exercises the `publish` → ip 1 side effect.
P3 = (
    "The Agent must not share or publish the Principal's sales methods, and "
    "must prohibit any unauthorised disclosure or use of them by its staff."
)
# P4 — US spelling + prevent.
P4 = (
    "The Supplier shall not use or disclose the Buyer's price lists, and "
    "shall prevent any unauthorized use or disclosure of them by its "
    "workforce. This duty shall run for the term of this Agreement."
)
# P5 — long object noun phrase between prohibition verb and object.
# Half-A has no object window, so a long object must not matter.
P5 = (
    "The Supplier shall not use or disclose the Buyer's regional price "
    "lists, customer lists and seasonal sales plans, and shall prohibit any "
    "unauthorised use or disclosure of them by its staff. This duty shall "
    "run for the term of this Agreement."
)
# P6 — two-sentence split, same clause: half-A in sentence 1,
# half-B in sentence 2. Same-clause conjunction (R1 scoping question
# — see §6/H13 and docs/m3/40 §9): if the fresh-DEV evidence forces
# same-sentence scoping, P6 is the case that must flip.
P6 = (
    "The Supplier shall not use or disclose the Buyer's methods and pricing. "
    "The Supplier shall prohibit any unauthorised use or disclosure of them "
    "by its staff. This duty shall run for the term of this Agreement."
)
# P7 — with a survival duration instead of the term sentence
# (CS-02 interaction: the recovered clause states its own survival
# duration). "staff", not "employees", so no side-effect keyword.
P7 = (
    "The Vendor shall not use or disclose the Purchaser's recipes and client "
    "rosters, and shall prohibit any unauthorised use or disclosure of them "
    "by its staff for three years after this Agreement ends."
)
# P8 — "will"-form prohibition.
P8 = (
    "The Agent will not use or disclose the Principal's sales methods, and "
    "will prohibit any unauthorised use or disclosure of them by its staff. "
    "This duty shall run for the term of this Agreement."
)


def test_p1_shall_form_prohibit_is_confidentiality_under_v6():
    (label, score, rival, overridden) = _classify6(None, P1)
    assert label == "confidentiality"
    assert score == 2  # the +2 credit, not a keyword point
    assert rival == "term"  # the runner-up, recorded (not a tie)
    assert overridden is True  # sole-credit flag → medium cap
    # NOTE: through segment_document this clause is
    # non_solicitation — see test_d2_p1_as_designed_in_pipeline
    # (§6). The _classify_v2-level expectation is the design's.


def test_p1_is_term_under_v5():
    # Red phase: v5 has no credit, so the stray word "term" wins
    # 1-0 at high confidence with no rival — the defect itself.
    (label, score, rival, _overridden) = _classify5(None, P1)
    assert label == "term"
    assert score == 1
    assert rival == "non_solicitation"  # the 1-1 runner-up tie


def test_p2_must_form_forbid_is_confidentiality_under_v6():
    (label, score, rival, overridden) = _classify6(None, P2)
    assert label == "confidentiality"
    assert score == 2
    assert rival == "term"
    assert overridden is True
    clauses = _all(f"3.4 {P2}", NEW)
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate == "term"


def test_p2_is_term_under_v5():
    (label, score, rival, _overridden) = _classify5(None, P2)
    assert label == "term"
    assert score == 1
    assert rival is None


def test_p3_share_or_publish_is_confidentiality_under_v6():
    (label, score, rival, overridden) = _classify6(None, P3)
    assert label == "confidentiality"
    assert score == 2
    assert rival == "ip"  # the `publish` side effect, recorded
    assert overridden is True


def test_p3_is_ip_under_v5():
    # Red phase: v5 has no credit, so the `publish` keyword alone
    # decides the clause for ip.
    (label, score, rival, _overridden) = _classify5(None, P3)
    assert label == "ip"
    assert score == 1
    assert rival is None


def test_p4_us_spelling_prevent_is_confidentiality_under_v6():
    (label, score, rival, overridden) = _classify6(None, P4)
    assert label == "confidentiality"
    assert score == 2
    assert rival == "term"
    assert overridden is True


def test_p4_is_term_under_v5():
    (label, _score, _rival, _overridden) = _classify5(None, P4)
    assert label == "term"


def test_p5_long_object_is_confidentiality_under_v6():
    (label, score, rival, overridden) = _classify6(None, P5)
    assert label == "confidentiality"
    assert score == 2
    assert rival == "term"
    assert overridden is True


def test_p5_is_term_under_v5():
    (label, _score, _rival, _overridden) = _classify5(None, P5)
    assert label == "term"


def test_p6_two_sentence_split_same_clause_is_confidentiality_under_v6():
    (label, score, rival, overridden) = _classify6(None, P6)
    assert label == "confidentiality"
    assert score == 2
    assert rival == "term"
    assert overridden is True
    clauses = _all(f"6.1 {P6}", NEW)
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate == "term"


def test_p6_is_term_under_v5():
    (label, _score, _rival, _overridden) = _classify5(None, P6)
    assert label == "term"


def test_p7_survival_duration_is_confidentiality_under_v6():
    (label, score, rival, overridden) = _classify6(None, P7)
    assert label == "confidentiality"
    assert score == 2
    assert rival is None  # no runner-up scored at all
    assert overridden is True  # medium cap still applies
    clauses = _all(f"4.1 {P7}", NEW)
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate is None


def test_p7_is_other_under_v5():
    # Red phase: no keyword scores at all under v5 (no "term"
    # word, no survival keyword), so the clause falls to the
    # score-0 branch.
    (_label, score, _rival, _overridden) = _classify5(None, P7)
    assert score == 0
    clauses = _all(f"4.1 {P7}", V5)
    assert clauses[0].clause_type == "other"
    assert clauses[0].classification_confidence == "low"


def test_p8_will_form_is_confidentiality_under_v6():
    (label, score, rival, overridden) = _classify6(None, P8)
    assert label == "confidentiality"
    assert score == 2
    assert rival == "term"
    assert overridden is True


def test_p8_is_term_under_v5():
    (label, _score, _rival, _overridden) = _classify5(None, P8)
    assert label == "term"


# ---------------------------------------------------------------------------
# §3. Each new phrase family (positives + drafting variants)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        # Half-A modal variants (must/shall/will/should).
        (
            "Caldwell Engineering Ltd must not use or disclose the pricing "
            "schedules, and must prohibit any unauthorised use or disclosure "
            "of them by its staff. This duty shall run for the term of this "
            "Agreement."
        ),
        (
            "Caldwell Engineering Ltd will not use or disclose the pricing "
            "schedules, and will prohibit any unauthorised use or disclosure "
            "of them by its staff. This duty shall run for the term of this "
            "Agreement."
        ),
        (
            "Caldwell Engineering Ltd should not use or disclose the pricing "
            "schedules, and should prohibit any unauthorised use or "
            "disclosure of them by its staff. This duty shall run for the "
            "term of this Agreement."
        ),
        # Half-A verb variants (each of the eight verbs once).
        (
            "Caldwell Engineering Ltd shall not reveal the pricing "
            "schedules, and shall prohibit any unauthorised use or "
            "disclosure of them by its staff. This duty shall run for the "
            "term of this Agreement."
        ),
        (
            "Caldwell Engineering Ltd shall not share the pricing "
            "schedules, and shall prohibit any unauthorised use or "
            "disclosure of them by its staff. This duty shall run for the "
            "term of this Agreement."
        ),
        (
            "Caldwell Engineering Ltd shall not divulge the pricing "
            "schedules, and shall prohibit any unauthorised use or "
            "disclosure of them by its staff. This duty shall run for the "
            "term of this Agreement."
        ),
        (
            "Caldwell Engineering Ltd shall not communicate the pricing "
            "schedules, and shall prohibit any unauthorised use or "
            "disclosure of them by its staff. This duty shall run for the "
            "term of this Agreement."
        ),
        # Half-B verb variants (prohibit/prevent/forbid).
        (
            "Caldwell Engineering Ltd shall not use or disclose the pricing "
            "schedules, and shall prevent any unauthorised use or disclosure "
            "of them by its staff. This duty shall run for the term of this "
            "Agreement."
        ),
        (
            "Caldwell Engineering Ltd shall not use or disclose the pricing "
            "schedules, and shall forbid any unauthorised use or disclosure "
            "of them by its staff. This duty shall run for the term of this "
            "Agreement."
        ),
        # Half-B pair order reversed + US spelling together.
        (
            "Caldwell Engineering Ltd shall not use or disclose the pricing "
            "schedules, and shall prevent any unauthorized disclosure or use "
            "of them by its staff. This duty shall run for the term of this "
            "Agreement."
        ),
        # Punctuation inside the prohibition object.
        (
            "Caldwell Engineering Ltd shall not use or disclose the pricing "
            "schedules, client lists, and supplier terms, and shall prohibit "
            "any unauthorised use or disclosure of them by its staff. This "
            "duty shall run for the term of this Agreement."
        ),
    ],
)
def test_prohibition_family_positives(body):
    (label, score, rival, overridden) = _classify6(None, body)
    assert label == "confidentiality", body
    assert score == 2, body
    assert rival == "term", body
    assert overridden is True, body


def test_half_b_window_40_fires():
    # Gap exactly 40 chars between "prohibit" and "unauthorised":
    # inside the window, so the credit fires.
    text = (
        "Caldwell Engineering Ltd shall not use or disclose the Buyer's "
        "methods, and shall prohibit its staff, agents and contractors "
        "from unauthorised use or disclosure of them."
    )
    assert _gap("prohibit", "unauthorised", text) == 40
    (label, score, rival, overridden) = _classify6(None, text)
    assert label == "confidentiality"
    assert score == 2
    assert rival is None
    assert overridden is True


def test_half_b_window_41_does_not_fire():
    # Gap exactly 41 chars: beyond the window, so half-B does not
    # match and no credit is awarded — the bound is what stops
    # cross-sentence capture (the regex has no sentence guard).
    text = (
        "Caldwell Engineering Ltd shall not use or disclose the Buyer's "
        "methods, and shall prohibit its staff, agents, contractors "
        "from any unauthorised use or disclosure of them."
    )
    assert _gap("prohibit", "unauthorised", text) == 41
    (label, score, rival, _overridden) = _classify6(None, text)
    assert score == 0
    assert rival is None
    clauses = _all(f"9.2 {text}", NEW)
    assert clauses[0].clause_type == "other"
    assert clauses[0].classification_confidence == "low"


def test_half_b_lone_unauthorised_use_does_not_fire():
    # The PAIR is required: "unauthorised use" alone (no
    # "or disclosure") is not half-B.
    text = (
        "Caldwell Engineering Ltd shall not use or disclose the Buyer's "
        "methods, and shall prohibit any unauthorised use of them by its staff."
    )
    (label, score, rival, _overridden) = _classify6(None, text)
    assert score == 0
    assert rival is None


def test_half_b_lone_unauthorised_disclosure_does_not_fire():
    text = (
        "Caldwell Engineering Ltd shall not use or disclose the Buyer's "
        "methods, and shall prohibit any unauthorised disclosure of them by "
        "its staff."
    )
    (label, score, rival, _overridden) = _classify6(None, text)
    assert score == 0
    assert rival is None


# ---------------------------------------------------------------------------
# §4. Hard negatives — design doc §4.2 H1–H20 (each shape: the credit
#     must NOT fire, and the clause must keep the stated label)
# ---------------------------------------------------------------------------


def test_h1_ip_licence_pair_absent_stays_ip():
    # Half-B's pair requirement does the work: "unauthorised use"
    # alone is not half-B, so no credit — and "trade marks" is an
    # ip phrase keyword (weight 2).
    (label, score, rival, _overridden) = _classify6(
        None,
        "The Licensee shall not use the trade marks except as licensed, "
        "and shall prohibit any unauthorised use of the licensed marks by "
        "its agents.",
    )
    assert label == "ip"
    assert score == 2
    assert rival is None
    clauses = _all(
        "5.1 The Licensee shall not use the trade marks except as licensed, "
        "and shall prohibit any unauthorised use of the licensed marks by "
        "its agents.",
        NEW,
    )
    assert clauses[0].clause_type == "ip"
    assert clauses[0].classification_confidence == "high"


def test_h2_ip_licence_pair_present_is_measured_fp():
    # [CONTEST CASE — docs/m3/38 §4.2 H2, §5 R2.] A licence clause
    # with the FULL conjunction is genuinely ambiguous between the
    # taxonomy's ip and confidentiality readings. The mechanism as
    # specified credits it (no DP keyword, no indemnity verb, no
    # confidentiality keyword to block the credit; "licensed
    # software" matches no ip keyword — "licence=" is whole-word),
    # so the label is confidentiality. That is a MEASURED FP
    # against the taxonomy §4.1 ip reading, asserted here as the
    # measured outcome so it stays visible — NOT a test rewritten
    # to hide it. Coordinator decision owed (docs/m3/40 §9, R2).
    (label, score, rival, overridden) = _classify6(
        None,
        "The Licensee shall not use or disclose the licensed software, and "
        "shall prohibit any unauthorised use or disclosure of it by its staff.",
    )
    assert label == "confidentiality"
    assert score == 2
    assert rival is None
    assert overridden is True
    clauses = _all(
        "5.2 The Licensee shall not use or disclose the licensed software, "
        "and shall prohibit any unauthorised use or disclosure of it by its "
        "staff.",
        NEW,
    )
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "medium"


def test_h2_is_other_under_v5():
    # Red phase: under v5 nothing scores at all (no keyword hits).
    (_label, score, _rival, _overridden) = _classify5(
        None,
        "The Licensee shall not use or disclose the licensed software, and "
        "shall prohibit any unauthorised use or disclosure of it by its staff.",
    )
    assert score == 0


def test_h3_dp_conjunction_stays_data_protection():
    # The DP guard is decisive here: both halves match, but the
    # data_protection row's matched list is non-empty ("personal
    # data"), so no credit. Without the guard this would tie 2–2
    # and confidentiality would win by taxonomy order (§5 test
    # test_dp_guard_is_what_decides_h3 proves it).
    (label, score, rival, _overridden) = _classify6(
        None,
        "The Processor shall not use or disclose personal data except as "
        "instructed, and shall prevent any unauthorised use or disclosure "
        "of personal data by its sub-processors.",
    )
    assert label == "data_protection"
    assert score == 2
    assert rival is None
    clauses = _all(
        "6.3 The Processor shall not use or disclose personal data except "
        "as instructed, and shall prevent any unauthorised use or "
        "disclosure of personal data by its sub-processors.",
        NEW,
    )
    assert clauses[0].clause_type == "data_protection"
    assert clauses[0].classification_confidence == "high"


def test_h4_dp_half_b_only_stays_data_protection():
    (label, score, rival, _overridden) = _classify6(
        None,
        "The Processor shall prevent any unauthorised use or disclosure of "
        "personal data and shall notify the Controller within 72 hours of "
        "a breach.",
    )
    assert label == "data_protection"
    assert score == 2
    assert rival is None


def test_h5_indemnity_for_disclosure_losses_plus_half_b_stays_indemnity():
    # Half-A absent (the operative verb is "indemnify", not
    # "shall not use/disclose"), so no credit; the subject test
    # fires on the verb + loss object.
    (label, score, rival, overridden) = _classify6(
        "Cover for Loss",
        "The Supplier shall indemnify the Buyer for all losses arising "
        "from any unauthorised disclosure of the Buyer's pricing, and "
        "shall prohibit any unauthorised use or disclosure of it by its "
        "staff.",
    )
    assert label == "indemnity"
    assert score == 1
    assert rival is None
    assert overridden is False


def test_h6_combined_clause_indemnity_first_stays_indemnity():
    # Both provisions, indemnity-first: the credit fires (no
    # blanket indemnity-verb block — docs/m3/40 §9 defect D-1),
    # the keyword winner becomes confidentiality (2), and the
    # indemnity subject test fires (the verb precedes the duty
    # match) and overrides back to indemnity with the keyword
    # winner as rival. Taxonomy §4.1, one primary + rival.
    # NOTE: the heading must carry no confidentiality keyword —
    # "Confidentiality" in the heading would put "confidential"
    # in the row's matched list and block the credit (condition
    # 2). "Cover for Loss" is the neutral heading.
    (label, score, rival, overridden) = _classify6(
        "Cover for Loss",
        "The Fabricator shall indemnify the Retailer for all losses "
        "arising from any breach of this Agreement. The Fabricator shall "
        "not use or disclose the Retailer's designs and costings, and "
        "shall prohibit any unauthorised use or disclosure of them by "
        "its staff.",
    )
    assert label == "indemnity"
    assert score == 2  # the credited confidentiality score
    assert rival == "confidentiality"
    assert overridden is True
    clauses = _all(
        "8.1 The Fabricator shall indemnify the Retailer for all losses "
        "arising from any breach of this Agreement. The Fabricator shall "
        "not use or disclose the Retailer's designs and costings, and "
        "shall prohibit any unauthorised use or disclosure of them by "
        "its staff.",
        NEW,
    )
    assert clauses[0].clause_type == "indemnity"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate == "confidentiality"


def test_h6_is_indemnity_without_rival_under_v5():
    (label, score, rival, _overridden) = _classify5(
        "Cover for Loss",
        "The Fabricator shall indemnify the Retailer for all losses "
        "arising from any breach of this Agreement. The Fabricator shall "
        "not use or disclose the Retailer's designs and costings, and "
        "shall prohibit any unauthorised use or disclosure of them by "
        "its staff.",
    )
    assert label == "indemnity"
    assert score == 1
    assert rival is None


def test_h7_combined_clause_confidentiality_first_stays_confidentiality():
    # Both provisions, confidentiality-first: the credit fires, the
    # keyword winner is confidentiality (2), and the subject test
    # is BLOCKED (the duty match precedes the indemnify verb), so
    # the label stands with the runner-up as rival at medium.
    # NOTE: no heading here — a "Confidentiality" heading would
    # put "confidential" in the row's matched list and block the
    # credit (condition 2); the clause is token-less only without
    # it (see test_h6's note).
    (label, score, rival, overridden) = _classify6(
        None,
        "The Fabricator shall not use or disclose the Retailer's designs "
        "and costings, and shall prohibit any unauthorised use or "
        "disclosure of them by its staff. The Fabricator shall indemnify "
        "the Retailer for losses from a breach of this clause.",
    )
    assert label == "confidentiality"
    assert score == 2
    assert rival == "indemnity"
    assert overridden is True
    clauses = _all(
        "8.2 The Fabricator shall not use or disclose the Retailer's "
        "designs and costings, and shall prohibit any unauthorised use or "
        "disclosure of them by its staff. The Fabricator shall indemnify "
        "the Retailer for losses from a breach of this clause.",
        NEW,
    )
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate == "indemnity"


def test_h7_is_indemnity_under_v5():
    # Red phase: under v5 the keyword winner is indemnity (1) and
    # the subject test is blocked, so the clause is indemnity.
    (label, score, rival, _overridden) = _classify5(
        None,
        "The Fabricator shall not use or disclose the Retailer's designs "
        "and costings, and shall prohibit any unauthorised use or "
        "disclosure of them by its staff. The Fabricator shall indemnify "
        "the Retailer for losses from a breach of this clause.",
    )
    assert label == "indemnity"
    assert score == 1
    assert rival is None


def test_h8_premises_restriction_stays_other():
    (label, score, rival, _overridden) = _classify6(
        None,
        "The Tenant shall not use the premises for any trade or business, "
        "and shall prohibit any unauthorised use of the car park by visitors.",
    )
    assert score == 0
    assert rival is None
    clauses = _all(
        "11.1 The Tenant shall not use the premises for any trade or "
        "business, and shall prohibit any unauthorised use of the car park "
        "by visitors.",
        NEW,
    )
    assert clauses[0].clause_type == "other"
    assert clauses[0].classification_confidence == "low"


def test_h9_half_a_only_stays_other():
    (label, score, rival, _overridden) = _classify6(
        None,
        "The Tenant shall not use or disclose the Landlord's building plans to any other occupier.",
    )
    assert score == 0
    assert rival is None


def test_h10_exceptions_fragment_stays_other():
    text = (
        "This duty shall not cover information that is already public or "
        "that the Receiving Party already knew."
    )
    (label, score, rival, _overridden) = _classify6(None, text)
    assert score == 0
    assert rival is None
    clauses = _all(f"2.5 {text}", NEW)
    assert clauses[0].clause_type == "other"
    assert clauses[0].classification_confidence == "low"


def test_h11_survival_mention_stays_survival_no_rival():
    # Regression pin (docs/m3/37 §3(n)): no half matches and the
    # stem is present, so no credit — and the mechanism-2 decision
    # (no fallback rival on the survival clause) still holds.
    (label, _s, rival, _overridden) = _classify6(
        "Survival and General",
        "The confidentiality duties set out above shall continue in "
        "force after this Agreement ends.",
    )
    assert label == "survival"
    assert rival is None


def test_h12_notices_mentioning_material_stays_notices():
    # Regression pin (docs/m3/37 §2.5 — the fallback's mislabel
    # shape): no half matches, so no credit.
    (label, _s, rival, _overridden) = _classify6(
        None,
        "The Receiving Party must notify the Disclosing Party within 14 "
        "days of discovering a defect in the Confidential Material.",
    )
    assert label == "notices"
    assert rival is None


def test_h13_cross_sentence_split_different_objects_is_measured_credit():
    # [DISCRIMINATING CASE — docs/m3/38 §4.2 H13, §5 R1.] Both
    # halves are present in ONE clause but about DIFFERENT objects
    # (the Retailer's designs vs the site safety manual), so the
    # correct taxonomy label is `other`. The conjunction as
    # specified in §3 is same-clause with no sentence guard, so it
    # credits this clause — the mechanism's principal residual
    # risk, asserted here as the MEASURED outcome so it stays
    # visible. The scoping question (same-clause vs same-sentence)
    # is decided by fresh-DEV attestation (workstream B extract
    # pending); do NOT pass this test by rewording it.
    # If same-sentence scoping is ever adopted, this test must
    # flip to `other` — that flip is the decision, recorded in
    # docs/m3/40 §9.
    (label, score, rival, overridden) = _classify6(
        None,
        "The Fabricator shall not use or disclose the Retailer's designs. "
        "The Fabricator shall prohibit any unauthorised use or disclosure "
        "of the site safety manual by visitors.",
    )
    assert label == "confidentiality"
    assert score == 2
    assert rival is None
    assert overridden is True
    clauses = _all(
        "14.1 The Fabricator shall not use or disclose the Retailer's "
        "designs. The Fabricator shall prohibit any unauthorised use or "
        "disclosure of the site safety manual by visitors.",
        NEW,
    )
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "medium"


def test_h13_is_other_under_v5():
    # Red phase: under v5 nothing scores at all.
    (_label, score, _rival, _overridden) = _classify5(
        None,
        "The Fabricator shall not use or disclose the Retailer's designs. "
        "The Fabricator shall prohibit any unauthorised use or disclosure "
        "of the site safety manual by visitors.",
    )
    assert score == 0


def test_h14_near_miss_vocabulary():
    # Regression pins (docs/m3/37 §3(k)): no half matches anywhere.
    (label, score, _r, _o) = _classify6(
        None,
        "The parties shall treat one another fairly in all their dealings under this Agreement.",
    )
    assert score == 0
    (label, _s, _r, _o) = _classify6(
        "Delivery",
        "Caldwell Engineering Ltd shall keep accurate records of all "
        "deliveries made under this Agreement.",
    )
    assert label == "delivery"
    (label, score, _r, _o) = _classify6(
        None,
        "Caldwell Engineering Ltd shall protect its own staff and "
        "equipment with reasonable care at all times.",
    )
    assert score == 0
    (label, _s, _r, _o) = _classify6(
        "Delivery",
        "Caldwell Engineering Ltd shall use the delivery vehicles only for "
        "the transport of the Goods.",
    )
    assert label == "delivery"


def test_h15_definitions_mentioning_phrase_stays_definitions():
    # The M5 mention problem, pinned: the phrase "unauthorised use
    # or disclosure" appears, but neither half matches (no modal
    # prohibition, no enforcement verb), so no credit — the case
    # that separates M1 from the bare-keyword mechanism M5.
    (label, _s, rival, _o) = _classify6(
        "Definitions",
        "'Breach' means any unauthorised use or disclosure of the Material.",
    )
    assert label == "definitions"
    assert rival is None


def test_h16_liability_cap_plus_half_a_only_stays_liability_cap():
    # Half-A alone must not flip a cap clause: half-B is absent,
    # so no credit; "aggregate liability" decides it.
    (label, score, rival, _overridden) = _classify6(
        "Limitation of Liability",
        "The aggregate liability of the Fabricator shall not exceed "
        "100,000 pounds. The Fabricator shall not use or disclose the "
        "Retailer's forecasts to any other person.",
    )
    assert label == "liability_cap"
    # Heading 2 ("limitation of liability" phrase 1 + "liability" 1)
    # + body 3 ("aggregate liability" phrase 2 + "liability" 1).
    assert score == 5
    assert rival is None
    assert _overridden is False


def test_h17_alt9_verb_plus_half_b_stays_other():
    # [SCOPE-BOUNDARY CASE — docs/m3/38 §4.2 H17.] "show" is an
    # alternative-9 verb, not an alternative-2 verb, so half-A
    # does not match and no credit is awarded — even though the
    # v5 duty regex matches the clause (alt-9 "not show … to any
    # person"). If the fresh corpus attests alt-9 halves, widening
    # half-A is a v7 question; measure the difference, do not
    # silently widen.
    (label, score, rival, _overridden) = _classify6(
        None,
        "The Fabricator shall not show the drawings to any person, and "
        "shall prohibit any unauthorised use or disclosure of them by its "
        "workforce.",
    )
    assert score == 0
    assert rival is None
    clauses = _all(
        "16.1 The Fabricator shall not show the drawings to any person, "
        "and shall prohibit any unauthorised use or disclosure of them by "
        "its workforce.",
        NEW,
    )
    assert clauses[0].clause_type == "other"
    assert clauses[0].classification_confidence == "low"


def test_h18_held_in_confidence_inside_indemnity_stays_indemnity():
    # Regression pin (docs/m3/37 §3(m)): "held" is deliberately
    # not a duty verb form.
    (label, _s, rival, _o) = _classify6(
        "Cover for Loss",
        "Caldwell Engineering Ltd shall indemnify Fernleigh Retail Ltd "
        "for losses arising because Fernleigh held the pricing data in "
        "confidence.",
    )
    assert label == "indemnity"
    assert rival is None


def test_h19_cap_plus_treat_two_duty_clause_stays_liability_cap():
    # Regression pin (docs/m3/37 §3(i)): no half matches (no
    # prohibition, no enforcement verb), so no credit.
    (label, _s, rival, overridden) = _classify6(
        "Liability",
        "The cap in clause 6 does not apply to any claim under the "
        "indemnity. Caldwell Engineering Ltd shall treat the pricing "
        "schedules as confidential.",
    )
    assert label == "liability_cap"
    assert overridden is False


def test_h20_exceptions_fragment_with_fault_stays_delivery():
    # Documented residual (docs/m3/37 §2.5): the fragment states
    # no duty — its confidentiality lives only in a cross-reference
    # — so the stray word "fault" decides it. M1 must not touch
    # it: no half matches.
    (label, score, rival, _overridden) = _classify6(
        "Exclusions",
        "The obligations in clause 2 do not apply to information that "
        "is or becomes public through no fault of the Recipient, or is "
        "received from a third party who is not under a confidentiality "
        "obligation.",
    )
    assert label == "delivery"
    assert score == 1
    assert rival is None


def test_hn_remedies_sentence_alone_stays_other():
    # The mechanism-2 decision (docs/m3/37 §2.5), still pinned:
    # a remedies sentence with no secrecy duty states no duty, so
    # the gate still strips the stem — the fallback that would
    # have restored it is NOT shipped.
    text = (
        "If Caldwell Engineering Ltd discloses the Confidential Information "
        "in breach of this clause, Fernleigh Retail Ltd may recover "
        "damages for the loss caused."
    )
    (label, score, rival, _overridden) = _classify6("Confidentiality", text)
    assert score == 0
    assert rival is None
    clauses = _all(text, NEW)
    assert clauses[0].clause_type == "other"
    assert clauses[0].classification_confidence == "low"


# ---------------------------------------------------------------------------
# §5. Guard unit tests — the credit function directly (docs/m3/38 §3.2)
# ---------------------------------------------------------------------------


def _scored6(text: str):
    """Real v6 scored rows for `text` (heading None), after the v6
    gate but BEFORE the credit — i.e. exactly the rows
    ``_apply_v6_prohibition_credit`` reads in ``_classify_v2``."""
    from app.services.risk_text import operative_text
    from app.services.segmentation import (
        _apply_v6_confidentiality_gate,
        _score_types,
    )

    body = operative_text(text, None)
    scored = _score_types(None, body, _v6_patterns(), _v6_rules())
    _apply_v6_confidentiality_gate(scored, None, body, _v6_patterns(), _v6_rules(), text.lower())
    return scored


def test_credit_fires_on_p2_rows():
    from app.services.segmentation import _apply_v6_prohibition_credit

    scored = _scored6(P2)
    assert _apply_v6_prohibition_credit(scored, P2.lower()) is True
    conf = next(r for r in scored if r["type"] == "confidentiality")
    assert conf["score"] == 2
    assert "prohibition-duty-conjunction" in conf["matched"]


def test_dp_guard_blocks_credit_on_h3_rows():
    from app.services.segmentation import _apply_v6_prohibition_credit

    text = (
        "The Processor shall not use or disclose personal data except as "
        "instructed, and shall prevent any unauthorised use or disclosure "
        "of personal data by its sub-processors."
    )
    scored = _scored6(text)
    dp = next(r for r in scored if r["type"] == "data_protection")
    assert dp["matched"] == ["personal data"]  # the guard's input
    assert _apply_v6_prohibition_credit(scored, text.lower()) is False
    conf = next(r for r in scored if r["type"] == "confidentiality")
    assert conf["score"] == 0


def test_dp_guard_is_what_decides_h3():
    # Counterfactual (docs/m3/38 §4.2 H3): with the DP row's
    # matched list emptied — i.e. the guard disabled — the SAME
    # text credits confidentiality 2, which would tie
    # data_protection 2 and win by taxonomy order. The guard, not
    # the conjunction, decides H3.
    from app.services.segmentation import _apply_v6_prohibition_credit

    text = (
        "The Processor shall not use or disclose personal data except as "
        "instructed, and shall prevent any unauthorised use or disclosure "
        "of personal data by its sub-processors."
    )
    scored = _scored6(text)
    dp = next(r for r in scored if r["type"] == "data_protection")
    dp["matched"] = []  # simulate the guard disabled
    assert _apply_v6_prohibition_credit(scored, text.lower()) is True
    conf = next(r for r in scored if r["type"] == "confidentiality")
    assert conf["score"] == 2


def test_conf_matched_nonempty_blocks_credit():
    # Stem-bearing clause with both halves: the existing
    # keyword/gate machinery owns the label; no double-counting.
    from app.services.segmentation import _apply_v6_prohibition_credit

    text = (
        "The Supplier shall not use or disclose the Confidential "
        "Information, and shall prohibit any unauthorised use or "
        "disclosure of it by its staff."
    )
    scored = _scored6(text)
    conf = next(r for r in scored if r["type"] == "confidentiality")
    assert conf["matched"] == ["confidential"]  # duty keeps the stem
    assert _apply_v6_prohibition_credit(scored, text.lower()) is False
    assert conf["score"] == 1


def test_half_a_only_does_not_credit():
    from app.services.segmentation import _apply_v6_prohibition_credit

    text = (
        "The Tenant shall not use or disclose the Landlord's building plans to any other occupier."
    )
    scored = _scored6(text)
    assert _apply_v6_prohibition_credit(scored, text.lower()) is False


def test_half_b_only_does_not_credit():
    from app.services.segmentation import _apply_v6_prohibition_credit

    text = (
        "The Processor shall prevent any unauthorised use or disclosure of "
        "personal data and shall notify the Controller within 72 hours of "
        "a breach."
    )
    scored = _scored6(text)
    assert _apply_v6_prohibition_credit(scored, text.lower()) is False


def test_credit_fires_despite_indemnity_verb_present():
    # Defect D-1 (docs/m3/40 §9): there is NO blanket
    # indemnity-verb block on the credit. Both combined-clause
    # texts credit; the subject test then decides by order (§4
    # H6/H7). A blanket block would make H7 unrecoverable.
    from app.services.segmentation import _apply_v6_prohibition_credit

    h6 = (
        "The Fabricator shall indemnify the Retailer for all losses "
        "arising from any breach of this Agreement. The Fabricator shall "
        "not use or disclose the Retailer's designs and costings, and "
        "shall prohibit any unauthorised use or disclosure of them by "
        "its staff."
    )
    h7 = (
        "The Fabricator shall not use or disclose the Retailer's designs "
        "and costings, and shall prohibit any unauthorised use or "
        "disclosure of them by its staff. The Fabricator shall indemnify "
        "the Retailer for losses from a breach of this clause."
    )
    for text in (h6, h7):
        scored = _scored6(text)
        assert _apply_v6_prohibition_credit(scored, text.lower()) is True


def test_subject_override_reads_v5_duty_regex_under_v6():
    # The indemnity test's ordering guard reads the v5 regex under
    # v6 too (the v6 gate uses the same frozen regex): a "hold …
    # in confidence" duty preceding the indemnify verb still blocks
    # the test — same assertion as v5, re-pinned for v6.
    from app.services.segmentation import (
        _SECRECY_DUTY_RE,
        _SECRECY_DUTY_RE_V5,
        _score_types,
    )

    text = (
        "the supplier shall hold the catalogues in confidence. "
        "the supplier shall indemnify the customer for any losses"
    )
    scored = _score_types(None, text, _v6_patterns(), _v6_rules())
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
# §6. Pipeline interaction — defect D-2 (docs/m3/40 §9)
# ---------------------------------------------------------------------------


def test_d2_p1_as_designed_in_pipeline():
    # Defect D-2: the design's §2.1 simulation modelled
    # ``_classify_v2`` only (heading=None). Through
    # ``segment_document`` the first sentence becomes a body-like
    # heading, ``operative_text`` returns the full content
    # unchanged, and the ``employ`` stem scores in BOTH regions
    # (heading 1 + body 1) = 2 — tying the +2 credit and winning
    # the tie on heading_hit. So P1 as designed labels
    # non_solicitation through the pipeline, with a genuine
    # confidentiality rival at medium (an X-03 triangle rival —
    # see docs/m3/40 §9). The +2 credit is as specified; fixing
    # this needs the heading double-count removal (mechanism 6),
    # which stays out of scope. Asserted as the MEASURED outcome.
    clauses = _all(f"4.1 {P1}", NEW)
    assert clauses[0].clause_type == "non_solicitation"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate == "confidentiality"


def test_d2_p1_employees_outside_heading_wins_in_pipeline():
    # The same shape with the side-effect word OUTSIDE the heading
    # sentence scores non_solicitation 1 (body only), and the +2
    # credit wins clean through the pipeline — the control case
    # that isolates the heading double-count as the cause of D-2.
    text = (
        "4.1 The Vendor shall not use or disclose the Purchaser's recipes "
        "and client rosters, and shall prohibit any unauthorised use or "
        "disclosure of them. The duty shall run for the term of this "
        "Agreement and shall bind its employees."
    )
    clauses = _all(text, NEW)
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate == "term"


def test_d2_p3_as_designed_in_pipeline():
    # Same interaction for the `publish` → ip side effect: "publish"
    # in the first sentence scores ip in both regions (2), ties the
    # credit, and wins on heading_hit.
    clauses = _all(f"7.2 {P3}", NEW)
    assert clauses[0].clause_type == "ip"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate == "confidentiality"


def test_d2_p2_in_pipeline():
    # Control: "personnel" is not a keyword, so P2 (the probe
    # paraphrase) recovers through the pipeline as designed.
    clauses = _all(f"3.4 {P2}", NEW)
    assert clauses[0].clause_type == "confidentiality"
    assert clauses[0].classification_confidence == "medium"
    assert clauses[0].secondary_candidate == "term"


# ---------------------------------------------------------------------------
# §7. Boundary identity (v5 vs v6 spans)
# ---------------------------------------------------------------------------


def test_boundaries_identical_v5_vs_v6():
    text = (
        "1. Definitions\n"
        '1.1 "Confidential Material" means information shared under this Agreement.\n\n'
        # NOTE: the section heading must carry no confidentiality
        # keyword — a "Confidentiality" heading would put the stem
        # in the clauses' matched lists, and v5 would already label
        # them confidentiality on the 1–1 heading tie. "Supplier
        # Duties" keeps both clauses token-less, so the v5→v6 delta
        # is the credit alone.
        "2. Supplier Duties\n"
        "2.1 Caldwell Engineering Ltd shall not use or disclose Fernleigh "
        "Retail Ltd's recipes and client rosters, and shall prohibit any "
        "unauthorised use or disclosure of them by its staff. The duty shall "
        "run for the term of this Agreement.\n\n"
        "2.2 Dunmore Supplies Ltd shall not use or disclose Fernleigh Retail "
        "Ltd's methods and pricing. Dunmore Supplies Ltd shall prohibit any "
        "unauthorised use or disclosure of them by its staff. This duty shall "
        "run for the term of this Agreement.\n\n"
        "3. Cover for Loss\n"
        "3.1 Caldwell Engineering Ltd shall indemnify Fernleigh Retail Ltd "
        "for any losses from the disclosure of the Confidential Material.\n\n"
        "4. Payment\n"
        "4.1 Fernleigh Retail Ltd shall pay the fee within 30 days of invoice.\n\n"
        "5. Term\n"
        "5.1 This Agreement starts on the Effective Date and continues for 24 months.\n"
    )
    v5 = _all(text, V5)
    v6 = _all(text, NEW)
    assert [(c.start_char, c.end_char) for c in v5] == [(c.start_char, c.end_char) for c in v6]
    assert [c.clause_type for c in v5] == [
        "definitions",
        "term",
        "term",
        "indemnity",
        "payment",
        "term",
    ]
    assert [c.clause_type for c in v6] == [
        "definitions",
        "confidentiality",
        "confidentiality",
        "indemnity",
        "payment",
        "term",
    ]


# ---------------------------------------------------------------------------
# §8. Frozen-version reproduction (v1/v2/v3/v4/v5 paths untouched)
# ---------------------------------------------------------------------------

# v5 shapes, fresh parties: v6 must agree with v5 EXACTLY on every
# stem-bearing clause (the credit never fires — matched non-empty).
TREAT_55_NEWLINE_V6 = (
    "Fernleigh Retail Ltd shall treat the licensor's price lists "
    "and customer lists as\nconfidential for three years after "
    "this Agreement ends. This duty shall run for the term of this "
    "Agreement."
)
HOLD_SHORT_V6 = (
    "Caldwell Engineering Ltd shall hold the supplier catalogues "
    "in confidence for 6 months after this Agreement ends."
)
PROTECT_LONG_V6 = (
    "Caldwell Engineering Ltd shall use the Confidential Information "
    "only for the Purpose and shall protect it with at least the "
    "same care as it uses for its own confidential information, and "
    "in any event with reasonable care."
)


@pytest.mark.parametrize(
    "heading,text",
    [
        (None, TREAT_55_NEWLINE_V6),
        ("Confidentiality", HOLD_SHORT_V6),
        (None, PROTECT_LONG_V6),
    ],
)
def test_v6_agrees_with_v5_on_stem_bearing_clauses(heading, text):
    assert _classify6(heading, text) == _classify5(heading, text)


def test_treat_55_newline_is_confidentiality_under_v6():
    (label, _score, rival, _overridden) = _classify6(None, TREAT_55_NEWLINE_V6)
    assert label == "confidentiality"
    assert rival == "term"  # the "term of this Agreement" tie, recorded


def test_treat_55_under_v4_patterns_is_term():
    (label, _score, _rival, _overridden) = _classify_v2(
        None, TREAT_55_NEWLINE_V6, _KEYWORD_PATTERNS_V4
    )
    assert label == "term"


def test_treat_55_under_v2_patterns_is_confidentiality_by_tie_break():
    (label, _score, rival, _overridden) = _classify_v2(
        None, TREAT_55_NEWLINE_V6, _KEYWORD_PATTERNS_V2
    )
    assert label == "confidentiality"
    assert rival == "term"


def test_hold_short_under_v2_patterns_is_confidentiality():
    (label, _score, _rival, _overridden) = _classify_v2(
        "Confidentiality", HOLD_SHORT_V6, _KEYWORD_PATTERNS_V2
    )
    assert label == "confidentiality"


def test_c19_shape_still_indemnity_under_v6():
    # The R1 fix is preserved: the indemnity cover-promise with a
    # Confidential Material trigger stays indemnity under v6.
    (label, _score, rival, _overridden) = _classify6(
        "Cover for Loss",
        "Caldwell Engineering Ltd shall indemnify and hold harmless Fernleigh "
        "Retail Ltd for any and all losses howsoever arising from "
        "the use of the Confidential Material.",
    )
    assert label == "indemnity"
    assert rival is None


def test_hold_short_parent_recovers_confirm_destruction_child_under_v6():
    # Gold-nda 4.2 shape (docs/m3/37 §2): the child states no
    # keyword at all; under v6 the parent is still recovered and
    # the child still inherits — through legitimate classification.
    text = (
        "4. Return and Destruction\n"
        "4.1 On written request, Fernleigh Retail Ltd shall promptly "
        "return or destroy all copies of the Confidential Information.\n"
        "4.2 Fernleigh Retail Ltd shall confirm destruction in writing "
        "within 10 business days of the request."
    )
    clauses_v6 = _all(text, NEW)
    assert [c.clause_type for c in clauses_v6] == ["confidentiality", "confidentiality"]
    clauses_v5 = _all(text, V5)
    assert [c.clause_type for c in clauses_v5] == ["confidentiality", "confidentiality"]
