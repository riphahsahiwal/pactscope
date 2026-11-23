"""Unit tests for risk-rule version dispatch (D-11, F-19 workstream A).

``backend/app/services/risk_rules.py`` dispatches frozen rule-set
versions: ``m3b-rules-4`` (active default) and ``m3b-rules-3``
(frozen pre-F-17 CS-01). Pure-function tests only: no database,
no network, no I/O. All fixture text is synthetic, invented for
these tests. Clauses are duck-typed ``SimpleNamespace`` fakes in
the same shape as ``backend/tests/unit/test_risk_rules.py``.

The discriminating fixtures reuse the P2/N1 case texts from
``test_risk_rules.py`` (docs/m3/43 §7.1/§7.2): a genuine survival
clause 13.1 and an entire-agreement decoy 13.2 that inherits the
``survival`` label. Under v3 the decoy wins by last-wins; under
v4 the genuine clause wins by content, and with no qualified
partner CS-01 abstains with ``A-08``.
"""

import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.services.risk_rules import (
    _RULE_FUNCTIONS,
    _RULE_FUNCTIONS_V3,
    ACTIVE_RULE_SET_VERSION,
    KNOWN_RULE_SET_VERSIONS,
    RULE_SET_VERSION,
    RULE_SET_VERSION_V3,
    _rule_confidentiality_survival_01,
    _rule_confidentiality_survival_01_v3,
    evaluate_rules,
)

DOC_VERSION = uuid.UUID("22222222-2222-4222-8222-222222222222")
CLASSIFIER = "m2c-rules-1"
CS01 = "m3b-confidentiality_survival-01"
V3 = "m3b-rules-3"
V4 = "m3b-rules-4"

_counter = [0]

_CONF_TEXT = "The Recipient shall keep the Discloser's confidential information secret."
_GENUINE_131 = (
    "The obligations in Clause 3.1 and Clause 3.4 shall remain in force "
    "after this Agreement ends, and shall bind the parties for the "
    "periods stated in those provisions."
)
_DECOY_132 = (
    "This Agreement is the entire agreement between the parties about "
    "its subject matter. It supersedes all prior talks and agreements "
    "on that subject."
)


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


def _pages() -> list[SimpleNamespace]:
    return [SimpleNamespace(page_number=1, extraction_quality="good")]


def _run(clauses: list[Any], *, rule_set_version: str | None = None) -> Any:
    kwargs: dict[str, Any] = {
        "document_version_id": DOC_VERSION,
        "classifier_version": CLASSIFIER,
    }
    if rule_set_version is not None:
        kwargs["rule_set_version"] = rule_set_version
    return evaluate_rules(clauses, _pages(), **kwargs)


def _conf(number: str = "2", ordinal: int = 1) -> Any:
    return _clause("confidentiality", _CONF_TEXT, number=number, ordinal=ordinal)


def _surv(text: str, number: str, ordinal: int) -> Any:
    return _clause("survival", text, number=number, ordinal=ordinal)


def _p2_clauses() -> tuple[list[Any], Any, Any]:
    """P2 case: genuine 13.1 + entire-agreement decoy 13.2 last."""
    genuine = _surv(_GENUINE_131, "13.1", 2)
    decoy = _surv(_DECOY_132, "13.2", 3)
    return [_conf(), genuine, decoy], genuine, decoy


def _n1_clauses() -> tuple[list[Any], Any]:
    """N1 case: the only survival-labelled clause is the decoy."""
    decoy = _surv(_DECOY_132, "13.2", 2)
    return [_conf(), decoy], decoy


def _cs01_candidates(result: Any) -> list[Any]:
    return [c for c in result.candidates if c.rule_id == CS01]


def _cs01_partner_ids(result: Any) -> list[Any]:
    out = []
    for cand in _cs01_candidates(result):
        if len(cand.evidence) == 2:
            out.append(cand.evidence[1].clause_id)
    return out


def _cs01_reasons(result: Any) -> set[str]:
    return {a.reason for a in result.abstentions if a.rule_id == CS01}


# ---------------------------------------------------------------------------
# Registry + default
# ---------------------------------------------------------------------------


def test_registry_lists_v3_and_v4_with_v4_active() -> None:
    assert RULE_SET_VERSION == V4
    assert RULE_SET_VERSION_V3 == V3
    assert ACTIVE_RULE_SET_VERSION == V4
    assert KNOWN_RULE_SET_VERSIONS == (V3, V4)


def test_default_is_v4() -> None:
    """(8) No version given → the active v4 executes, and the
    result says so."""
    clauses, _, _ = _p2_clauses()
    default = _run(clauses)
    explicit = _run(clauses, rule_set_version=V4)
    assert default.rule_set_version == V4
    assert explicit.rule_set_version == V4
    assert repr(default.candidates) == repr(explicit.candidates)
    assert repr(default.abstentions) == repr(explicit.abstentions)


def test_dispatch_maps_differ_in_exactly_cs01() -> None:
    """The frozen v3 map differs from the v4 map in one entry."""
    assert _RULE_FUNCTIONS_V3["m3b-confidentiality_survival-01"] is (
        _rule_confidentiality_survival_01_v3
    )
    assert _RULE_FUNCTIONS["m3b-confidentiality_survival-01"] is (_rule_confidentiality_survival_01)
    assert _rule_confidentiality_survival_01_v3 is not _rule_confidentiality_survival_01
    differing = [
        rule_id
        for rule_id in _RULE_FUNCTIONS
        if _RULE_FUNCTIONS_V3[rule_id] is not _RULE_FUNCTIONS[rule_id]
    ]
    assert differing == ["m3b-confidentiality_survival-01"]
    assert set(_RULE_FUNCTIONS_V3) == set(_RULE_FUNCTIONS)


# ---------------------------------------------------------------------------
# Independent executability + differential behaviour
# ---------------------------------------------------------------------------


def test_v3_independently_executable() -> None:
    """(1) v3 runs end to end through the dispatch entry point."""
    clauses, _, _ = _p2_clauses()
    result = _run(clauses, rule_set_version=V3)
    assert result.rule_set_version == V3
    assert len(_cs01_candidates(result)) == 1


def test_v4_independently_executable() -> None:
    """(2) v4 runs end to end through the dispatch entry point."""
    clauses, _, _ = _p2_clauses()
    result = _run(clauses, rule_set_version=V4)
    assert result.rule_set_version == V4
    assert len(_cs01_candidates(result)) == 1


def test_v3_reproduces_wrong_partner_on_p2() -> None:
    """(3)(4) v3 pairs the 13.2 entire-agreement decoy — the
    documented historical wrong-partner behaviour."""
    clauses, _, decoy = _p2_clauses()
    result = _run(clauses, rule_set_version=V3)
    assert _cs01_partner_ids(result) == [decoy.id]


def test_v4_selects_supported_partner_on_p2() -> None:
    """(3)(5) v4 pairs the genuine 13.1 survival clause."""
    clauses, genuine, _ = _p2_clauses()
    result = _run(clauses, rule_set_version=V4)
    assert _cs01_partner_ids(result) == [genuine.id]


def test_v3_emits_decoy_partner_when_none_qualifies() -> None:
    """(4) N1 under v3: the decoy is emitted as the partner and
    there is no A-08 abstention."""
    clauses, decoy = _n1_clauses()
    result = _run(clauses, rule_set_version=V3)
    assert _cs01_partner_ids(result) == [decoy.id]
    assert "A-08" not in _cs01_reasons(result)


def test_v4_abstains_a08_when_none_qualifies() -> None:
    """(5) N1 under v4: no candidate, A-08 abstention."""
    clauses, _ = _n1_clauses()
    result = _run(clauses, rule_set_version=V4)
    assert _cs01_candidates(result) == []
    assert _cs01_reasons(result) == {"A-08"}


def test_versions_agree_where_identical() -> None:
    """(6) Where the versions were originally identical, outputs
    agree exactly: a CS-01 case both versions resolve the same
    way (two genuine survivals, last wins), and a clause set
    with no CS-01 involvement at all."""
    first = _surv(
        "The duties in Clause 3.1 shall survive termination of this Agreement.",
        "13.1",
        2,
    )
    second = _surv(
        "The duties in Clause 5.2 shall stay in force after this Agreement ends.",
        "13.2",
        3,
    )
    clauses = [_conf(), first, second]
    v3 = _run(clauses, rule_set_version=V3)
    v4 = _run(clauses, rule_set_version=V4)
    assert _cs01_partner_ids(v3) == [second.id]
    assert _cs01_partner_ids(v4) == [second.id]
    assert repr(v3.candidates) == repr(v4.candidates)
    assert repr(v3.abstentions) == repr(v4.abstentions)

    other = [
        _clause(
            "liability_cap",
            "The Supplier's liability under this agreement is limited.",
            ordinal=1,
        ),
        _clause(
            "payment",
            "The Buyer shall pay USD 10,000 within 30 days of invoice.",
            ordinal=2,
        ),
    ]
    v3_other = _run(other, rule_set_version=V3)
    v4_other = _run(other, rule_set_version=V4)
    assert repr(v3_other.candidates) == repr(v4_other.candidates)
    assert repr(v3_other.abstentions) == repr(v4_other.abstentions)


def test_versions_differ_only_on_cs01_for_p2() -> None:
    """(3)(6) On the discriminating P2 case, every non-CS-01
    candidate and abstention is identical between versions."""
    clauses, _, _ = _p2_clauses()
    v3 = _run(clauses, rule_set_version=V3)
    v4 = _run(clauses, rule_set_version=V4)

    def _non_cs01(result: Any) -> tuple[list[Any], list[Any]]:
        return (
            [c for c in result.candidates if c.rule_id != CS01],
            [a for a in result.abstentions if a.rule_id != CS01],
        )

    assert repr(_non_cs01(v3)) == repr(_non_cs01(v4))
    assert repr(_cs01_candidates(v3)) != repr(_cs01_candidates(v4))


# ---------------------------------------------------------------------------
# Fail-closed + provenance + shared-state safety
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_version", ["m3b-rules-99", "m3b-rules-2", "m3b-rules-5", "", "M3B-RULES-4"]
)
def test_unknown_version_fails_closed(bad_version: str) -> None:
    """(7) Unknown versions raise an explicit error — never a
    silent run of another version's rules."""
    clauses, _, _ = _p2_clauses()
    with pytest.raises(ValueError, match="unknown rule set version"):
        _run(clauses, rule_set_version=bad_version)


def test_none_version_fails_closed() -> None:
    clauses, _, _ = _p2_clauses()
    with pytest.raises(ValueError, match="unknown rule set version"):
        evaluate_rules(
            clauses,
            _pages(),
            document_version_id=DOC_VERSION,
            classifier_version=CLASSIFIER,
            rule_set_version=None,  # type: ignore[arg-type]
        )


def test_provenance_records_dispatched_version() -> None:
    """(9) The result records the version that actually ran."""
    clauses, _, _ = _p2_clauses()
    assert _run(clauses, rule_set_version=V3).rule_set_version == V3
    assert _run(clauses, rule_set_version=V4).rule_set_version == V4
    assert _run(clauses).rule_set_version == V4


def test_repeated_runs_do_not_modify_shared_state() -> None:
    """(10) v3/v4/v3/v4 in sequence: identical outputs per
    version, and neither dispatch map nor registry is mutated."""
    clauses, genuine, decoy = _p2_clauses()
    v4_before = dict(_RULE_FUNCTIONS)
    v3_before = dict(_RULE_FUNCTIONS_V3)
    first_v3 = _run(clauses, rule_set_version=V3)
    first_v4 = _run(clauses, rule_set_version=V4)
    second_v3 = _run(clauses, rule_set_version=V3)
    second_v4 = _run(clauses, rule_set_version=V4)
    assert repr(first_v3.candidates) == repr(second_v3.candidates)
    assert repr(first_v3.abstentions) == repr(second_v3.abstentions)
    assert repr(first_v4.candidates) == repr(second_v4.candidates)
    assert repr(first_v4.abstentions) == repr(second_v4.abstentions)
    assert _cs01_partner_ids(first_v3) == [decoy.id]
    assert _cs01_partner_ids(first_v4) == [genuine.id]
    assert _RULE_FUNCTIONS == v4_before
    assert _RULE_FUNCTIONS_V3 == v3_before
    assert _RULE_FUNCTIONS["m3b-confidentiality_survival-01"] is (_rule_confidentiality_survival_01)
