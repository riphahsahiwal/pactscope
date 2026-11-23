"""Unit tests for the deterministic risk-rules engine (M3-C-R3,
``m3b-rules-4``, ``backend/app/services/risk_rules.py``).

Pure-function tests only: no database, no network, no I/O. All
fixture text is synthetic, invented for these tests. Clauses are
duck-typed ``SimpleNamespace`` fakes carrying exactly the
attributes the engine reads (``id``, ``clause_type``,
``classification_confidence``, ``secondary_candidate``,
``text_content``, ``start_char``, ``end_char``, ``start_page``,
``end_page``, ``parent_clause_id``, ``ordinal``, ``clause_number``,
``heading``) — never ORM rows.
"""

import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.services.risk_rules import (
    _RULE_FUNCTIONS,
    FORBIDDEN_PHRASES,
    OPT_OUT_DAYS,
    RULE_REGISTRY,
    RULE_SET_VERSION,
    SURVIVAL_MONTHS,
    _dedup_evidence,
    _find_amounts,
    _make_candidate,
    contains_forbidden_phrase,
    evaluate_rules,
)

DOC_VERSION = uuid.UUID("11111111-1111-4111-8111-111111111111")
CLASSIFIER = "m2c-rules-1"

_counter = [0]


def _clause(
    clause_type: str,
    text: str,
    *,
    confidence: str = "high",
    secondary: str | None = None,
    parent_id: uuid.UUID | None = None,
    number: str | None = None,
    heading: str | None = None,
    ordinal: int | None = None,
    start_page: int = 1,
    end_page: int = 1,
) -> SimpleNamespace:
    """One fake clause row. Offsets are distinct per clause; the
    engine never verifies them against joined text (that is the
    gate's §4.3 check)."""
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
        start_page=start_page,
        end_page=end_page,
        parent_clause_id=parent_id,
        ordinal=index,
        clause_number=number,
        heading=heading,
    )


def _pages(*qualities: str) -> list[SimpleNamespace]:
    if not qualities:
        qualities = ("good",)
    return [
        SimpleNamespace(page_number=i + 1, extraction_quality=q) for i, q in enumerate(qualities)
    ]


def _run(clauses: list[Any], pages: list[Any] | None = None) -> Any:
    return evaluate_rules(
        clauses,
        _pages() if pages is None else pages,
        document_version_id=DOC_VERSION,
        classifier_version=CLASSIFIER,
    )


def _rule_ids(result: Any) -> set[str]:
    return {c.rule_id for c in result.candidates}


def _candidates(result: Any, rule_id: str) -> list[Any]:
    return [c for c in result.candidates if c.rule_id == rule_id]


def _abstentions(result: Any, rule_id: str) -> list[Any]:
    return [a for a in result.abstentions if a.rule_id == rule_id]


def _abstention_reasons(result: Any, rule_id: str) -> set[str]:
    return {a.reason for a in _abstentions(result, rule_id)}


# ---------------------------------------------------------------------------
# Positive fixtures: one firing input per active rule (used by the
# registry reachability test and the per-rule tests below).
# ---------------------------------------------------------------------------

POSITIVE_FIXTURES: dict[str, list[Any]] = {
    "m3b-liability_cap-01": [
        _clause("liability_cap", "The Supplier's liability under this agreement is limited."),
    ],
    "m3b-liability_cap-02": [
        _clause(
            "liability_cap",
            "The aggregate liability shall not exceed USD 10,000, except for losses "
            "arising from the colour of the packaging.",
        ),
    ],
    "m3b-liability_cap-03": [
        _clause("liability_cap", "The aggregate liability shall not exceed USD 10,000."),
        _clause(
            "indemnity",
            "The Supplier shall indemnify the Customer against all claims "
            "arising from the Services.",
        ),
    ],
    "m3b-liability_cap-04": [
        _clause("liability_cap", "The aggregate liability shall not exceed USD 10,000."),
        _clause(
            "indemnity",
            "The Supplier shall indemnify the Customer against all claims "
            "arising from the Services.",
        ),
        _clause("payment", "The fee for the Services is USD 50,000."),
    ],
    "m3b-indemnity_scope-01": [
        _clause(
            "indemnity",
            "The Supplier shall indemnify the Customer against any and all losses, "
            "howsoever arising.",
        ),
    ],
    "m3b-indemnity_scope-02": [
        _clause(
            "indemnity",
            "The Supplier shall indemnify the Customer against claims arising from the Services.",
        ),
    ],
    "m3b-indemnity_scope-03": [
        _clause(
            "indemnity",
            "The Supplier shall indemnify the Customer against claims arising from the Services.",
        ),
    ],
    "m3b-termination_rights-01": [
        _clause(
            "termination",
            "The Supplier may terminate this agreement at any time by giving notice.",
        ),
    ],
    "m3b-termination_rights-02": [
        _clause(
            "termination",
            "Either party may terminate this agreement at any time.",
        ),
    ],
    "m3b-termination_rights-03": [
        _clause(
            "termination",
            "The Supplier may terminate this agreement. On termination the Customer "
            "must pay the fee for work completed.",
        ),
    ],
    "m3b-termination_rights-04": [
        _clause(
            "termination",
            "Either party may terminate this agreement if the other party commits "
            "a material breach of its obligations.",
        ),
    ],
    "m3b-auto_renewal-01": [
        _clause(
            "renewal",
            "This agreement renews automatically for a further period of one year.",
        ),
    ],
    "m3b-auto_renewal-02": [
        _clause(
            "renewal",
            "This agreement renews automatically for a further year. Either party may "
            "opt out by giving 29 days written notice that it does not wish to renew.",
        ),
    ],
    "m3b-auto_renewal-03": [
        _clause(
            "renewal",
            "This agreement renews automatically for a further year. Either party may "
            "opt out by giving 60 days notice that it does not wish to renew.",
        ),
    ],
    "m3b-payment_terms-01": [
        _clause("payment", "The fee for the Services is USD 1,000."),
    ],
    "m3b-payment_terms-02": [
        _clause(
            "payment",
            "If the Customer is late in paying any amount, the Supplier may take "
            "further steps as it sees fit.",
        ),
    ],
    "m3b-payment_terms-03": [
        _clause(
            "payment",
            "The Customer may set off any amount it claims is owed against the fees.",
        ),
    ],
    "m3b-payment_terms-04": [
        # M3-B-R2: the two clauses carry clause numbers in the
        # same payment section (5.1/5.2) — the positive evidence
        # PT-04 now requires (docs/m3/21). The clause texts and
        # the assertion are unchanged.
        _clause(
            "payment",
            "The fee is USD 1,000, payable within 30 days of receiving the invoice.",
            number="5.1",
        ),
        _clause(
            "payment",
            "The additional charge is GBP 500, payable within 14 days of receiving the invoice.",
            number="5.2",
        ),
    ],
    "m3b-confidentiality_survival-01": [
        _clause(
            "confidentiality",
            "Each party shall keep the other party's confidential information secret.",
        ),
    ],
    "m3b-confidentiality_survival-02": [
        _clause(
            "confidentiality",
            "Confidential information shall be kept secret for 11 months after "
            "this agreement ends.",
        ),
    ],
    "m3b-confidentiality_survival-03": [
        _clause(
            "confidentiality",
            "Each party shall keep the other party's confidential information secret "
            "for 2 years after this agreement ends.",
        ),
    ],
    "m3b-ip_ownership-01": [
        _clause("ip", "All Project Results belong to the Customer."),
    ],
    "m3b-ip_ownership-02": [
        _clause("ip", "The Supplier grants a licence to use the Project Results."),
    ],
    "m3b-ip_ownership-03": [
        _clause("ip", "All Project Results belong to the Customer."),
        _clause("ip", "All Project Results belong to the Supplier."),
    ],
    "m3b-governing_law-02": [
        _clause(
            "governing_law",
            "This agreement is governed by the laws of England.",
        ),
    ],
    "m3b-governing_law-03": [
        _clause(
            "governing_law",
            "This agreement is governed by the laws of England. The courts of "
            "London shall have exclusive jurisdiction.",
        ),
        _clause(
            "dispute_resolution",
            "Any dispute shall be referred to arbitration in Paris.",
        ),
    ],
    "m3b-limitation_period-01": [
        _clause(
            "payment",
            "The Customer must notify the Supplier within 14 days of any defect.",
        ),
        _clause(
            "termination",
            "The Supplier must notify the Customer within 30 days of any delay.",
        ),
    ],
    "m3b-limitation_period-02": [
        _clause(
            "termination",
            "Either party may terminate this agreement by giving 30 days written notice.",
        ),
        _clause(
            "notices",
            "A notice is deemed received 45 days after sending.",
        ),
    ],
    "m3b-limitation_period-03": [
        _clause(
            "notices",
            "Notices under this agreement must be given in a form the other party "
            "can be expected to see.",
        ),
    ],
    "m3b-change_of_control-01": [
        _clause(
            "assignment",
            "The Supplier may assign this agreement to any person.",
        ),
    ],
    "m3b-change_of_control-02": [
        _clause(
            "assignment",
            "If there is a change of control of the Supplier, the agreement shall "
            "continue and the Customer has no right to end it early.",
        ),
        _clause(
            "termination",
            "This agreement ends on the date stated in clause 1.",
        ),
    ],
    "m3b-change_of_control-03": [
        _clause(
            "assignment",
            "The Supplier may assign this agreement to a group company, except "
            "where the buyer is outside the group.",
        ),
    ],
}


# ---------------------------------------------------------------------------
# Registry / interface
# ---------------------------------------------------------------------------


def test_registry_counts_and_dormant_rules() -> None:
    """32 active + 2 dormant = 34 registry entries (design §2.2–
    §2.11 lists 33 rules; governing_law-01 is dormant, so 32 are
    active — the brief's "33 active" over-counts by one; see
    docs/m3/11 §1)."""
    assert RULE_SET_VERSION == "m3b-rules-4"  # amended 2026-11-23
    # (workstream C3, F-17): CS-01 partner selection only; registry
    # counts unchanged.
    active = [d for d in RULE_REGISTRY if d.status == "active"]
    dormant = [d for d in RULE_REGISTRY if d.status == "dormant"]
    assert len(active) == 32
    assert len(dormant) == 2
    assert len(RULE_REGISTRY) == 34
    assert {d.rule_id for d in dormant} == {
        "m3b-governing_law-01",
        "m3b-missing_provision-01",
    }
    assert all(d.dormant_reason for d in dormant)
    assert all(d.status == "active" for d in active)
    assert len({d.rule_id for d in RULE_REGISTRY}) == len(RULE_REGISTRY)


def test_registry_implementation_correspondence() -> None:
    """Every active rule id has exactly one implementation; no
    implementation exists for a dormant rule."""
    active_ids = {d.rule_id for d in RULE_REGISTRY if d.status == "active"}
    dormant_ids = {d.rule_id for d in RULE_REGISTRY if d.status == "dormant"}
    assert set(_RULE_FUNCTIONS) == active_ids
    assert not (set(_RULE_FUNCTIONS) & dormant_ids)


def test_every_active_rule_is_reachable_by_a_positive_fixture() -> None:
    """Each active rule fires at least once on its positive
    fixture (registry ↔ implementation ↔ test correspondence)."""
    assert set(POSITIVE_FIXTURES) == {d.rule_id for d in RULE_REGISTRY if d.status == "active"}
    for rule_id, clauses in POSITIVE_FIXTURES.items():
        result = _run(clauses)
        assert rule_id in _rule_ids(result), f"{rule_id} did not fire on its fixture"


def test_dormant_rules_never_fire() -> None:
    """Inputs that would trigger the dormant rules if they
    existed produce no candidate with those rule ids."""
    # No governing_law clause at all (would trigger -01) and a
    # version with no delivery clause at all (would trigger
    # missing_provision-01 under any playbook).
    clauses = [
        _clause("payment", "The fee is USD 100, payable within 30 days of receiving the invoice."),
        _clause("termination", "Either party may terminate by giving 30 days written notice."),
    ]
    result = _run(clauses)
    assert "m3b-governing_law-01" not in _rule_ids(result)
    assert "m3b-missing_provision-01" not in _rule_ids(result)


def test_thresholds_recorded_in_registry() -> None:
    assert OPT_OUT_DAYS == 30
    assert SURVIVAL_MONTHS == 12
    auto_02 = next(d for d in RULE_REGISTRY if d.rule_id == "m3b-auto_renewal-02")
    assert dict(auto_02.thresholds) == {"opt_out_days": 30}
    conf_02 = next(d for d in RULE_REGISTRY if d.rule_id == "m3b-confidentiality_survival-02")
    assert dict(conf_02.thresholds) == {"survival_months": 12}


# ---------------------------------------------------------------------------
# Validation / fail-closed behaviour
# ---------------------------------------------------------------------------


def test_empty_pages_raises_value_error() -> None:
    with pytest.raises(ValueError):
        evaluate_rules(
            [_clause("payment", "The fee is USD 100.")],
            [],
            document_version_id=DOC_VERSION,
            classifier_version=CLASSIFIER,
        )


def test_empty_classifier_version_raises_value_error() -> None:
    with pytest.raises(ValueError):
        evaluate_rules(
            [],
            _pages(),
            document_version_id=DOC_VERSION,
            classifier_version="",
        )


def test_unknown_classifier_version_raises_value_error() -> None:
    with pytest.raises(ValueError):
        evaluate_rules(
            [],
            _pages(),
            document_version_id=DOC_VERSION,
            classifier_version="m9-rules-9",
        )


def test_taxonomy_and_rubric_mismatch_raise_value_error() -> None:
    with pytest.raises(ValueError):
        evaluate_rules(
            [],
            _pages(),
            document_version_id=DOC_VERSION,
            classifier_version=CLASSIFIER,
            taxonomy_version="0.3",
        )
    with pytest.raises(ValueError):
        evaluate_rules(
            [],
            _pages(),
            document_version_id=DOC_VERSION,
            classifier_version=CLASSIFIER,
            rubric_version="0.2",
        )


def test_empty_clauses_yields_empty_evaluation() -> None:
    result = _run([])
    assert result.candidates == ()
    assert result.abstentions == ()


# ---------------------------------------------------------------------------
# Per-rule positive / negative tests
# ---------------------------------------------------------------------------


def test_liability_cap_01_fires_and_negative() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-liability_cap-01"])
    found = _candidates(result, "m3b-liability_cap-01")
    assert len(found) == 1
    assert found[0].severity == "medium"
    assert len(found[0].evidence) == 1
    assert found[0].evidence[0].quoted_text.startswith("The Supplier's liability")
    assert found[0].source_confidence == "high"
    # Negative: a cap amount is stated.
    result = _run(
        [_clause("liability_cap", "The aggregate liability shall not exceed USD 10,000.")]
    )
    assert "m3b-liability_cap-01" not in _rule_ids(result)


def test_liability_cap_02_fires_and_negative() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-liability_cap-02"])
    found = _candidates(result, "m3b-liability_cap-02")
    assert len(found) == 1
    assert found[0].severity == "low"
    # Negative: the exclusion names a recognised category (fees).
    result = _run(
        [
            _clause(
                "liability_cap",
                "The aggregate liability shall not exceed USD 10,000, except for fees "
                "and wilful misconduct.",
            )
        ]
    )
    assert "m3b-liability_cap-02" not in _rule_ids(result)


def test_liability_cap_03_fires_and_negative_with_cross_reference() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-liability_cap-03"])
    found = _candidates(result, "m3b-liability_cap-03")
    assert len(found) == 1
    assert found[0].severity == "high"
    assert len(found[0].evidence) == 2
    # Negative: the cap clause cites the indemnity clause number.
    result = _run(
        [
            _clause(
                "liability_cap",
                "The aggregate liability shall not exceed USD 10,000, including any "
                "liability under clause 5 for indemnity.",
            ),
            _clause(
                "indemnity",
                "The Supplier shall indemnify the Customer against all claims.",
                number="5",
            ),
        ]
    )
    assert "m3b-liability_cap-03" not in _rule_ids(result)
    # Negative: no indemnity clause exists at all -> A-02 abstention.
    result = _run([_clause("liability_cap", "The aggregate liability shall not exceed USD 1.")])
    assert "m3b-liability_cap-03" not in _rule_ids(result)
    assert "A-02" in _abstention_reasons(result, "m3b-liability_cap-03")


def test_liability_cap_04_critical_three_spans() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-liability_cap-04"])
    found = _candidates(result, "m3b-liability_cap-04")
    assert len(found) == 1
    assert found[0].severity == "critical"
    assert len(found[0].evidence) == 3
    roles = [span.role for span in found[0].evidence]
    assert roles[0] == "supporting_span"
    assert roles[1:] == ["combination_span", "combination_span"]
    # Negative: cap above the fees figure.
    result = _run(
        [
            _clause("liability_cap", "The aggregate liability shall not exceed USD 90,000."),
            _clause("indemnity", "The Supplier shall indemnify the Customer against claims."),
            _clause("payment", "The fee for the Services is USD 50,000."),
        ]
    )
    assert "m3b-liability_cap-04" not in _rule_ids(result)


def test_liability_cap_04_mixed_currency_abstains_a06() -> None:
    result = _run(
        [
            _clause("liability_cap", "The aggregate liability shall not exceed USD 10,000."),
            _clause("indemnity", "The Supplier shall indemnify the Customer against claims."),
            _clause("payment", "The fee for the Services is GBP 50,000."),
        ]
    )
    assert "m3b-liability_cap-04" not in _rule_ids(result)
    assert "A-06" in _abstention_reasons(result, "m3b-liability_cap-04")


def test_indemnity_scope_01_fires_and_negative_with_limit() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-indemnity_scope-01"])
    found = _candidates(result, "m3b-indemnity_scope-01")
    assert len(found) == 1 and found[0].severity == "high"
    result = _run(
        [
            _clause(
                "indemnity",
                "The Supplier shall indemnify the Customer against any and all losses, "
                "howsoever arising, subject to a cap of USD 10,000.",
            )
        ]
    )
    assert "m3b-indemnity_scope-01" not in _rule_ids(result)


def test_indemnity_scope_02_fires_with_one_span_and_no_cap_clause() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-indemnity_scope-02"])
    found = _candidates(result, "m3b-indemnity_scope-02")
    assert len(found) == 1
    assert len(found[0].evidence) == 1  # no cap clause exists
    assert "No liability cap clause exists" in found[0].explanation
    # With a cap clause present and checked, the evidence is 2 spans.
    result = _run(
        [
            _clause("indemnity", "The Supplier shall indemnify the Customer against claims."),
            _clause("liability_cap", "The aggregate liability shall not exceed USD 10,000."),
        ]
    )
    found = _candidates(result, "m3b-indemnity_scope-02")
    assert len(found) == 1 and len(found[0].evidence) == 2


def test_indemnity_scope_03_fires_and_negative_reciprocal() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-indemnity_scope-03"])
    found = _candidates(result, "m3b-indemnity_scope-03")
    assert len(found) == 1 and found[0].severity == "medium"
    result = _run(
        [
            _clause(
                "indemnity",
                "The Supplier shall indemnify the Customer against claims.",
            ),
            _clause(
                "indemnity",
                "The Customer shall indemnify the Supplier against claims.",
            ),
        ]
    )
    assert "m3b-indemnity_scope-03" not in _rule_ids(result)


def test_termination_rights_01_fires_and_negative_both_parties() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-termination_rights-01"])
    found = _candidates(result, "m3b-termination_rights-01")
    assert len(found) == 1 and found[0].severity == "high"
    result = _run(
        [
            _clause(
                "termination",
                "Either party may terminate this agreement at any time by giving notice.",
            )
        ]
    )
    assert "m3b-termination_rights-01" not in _rule_ids(result)


def test_termination_rights_02_fires_and_negative_with_notice() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-termination_rights-02"])
    found = _candidates(result, "m3b-termination_rights-02")
    assert len(found) == 1 and found[0].severity == "medium"
    result = _run(
        [
            _clause(
                "termination",
                "Either party may terminate this agreement by giving 30 days written notice.",
            )
        ]
    )
    assert "m3b-termination_rights-02" not in _rule_ids(result)


def test_termination_rights_03_fires_and_negative() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-termination_rights-03"])
    found = _candidates(result, "m3b-termination_rights-03")
    assert len(found) == 1 and found[0].severity == "medium"
    result = _run(
        [
            _clause(
                "termination",
                "Either party may terminate this agreement. On termination each party "
                "must pay the other what is owed.",
            )
        ]
    )
    assert "m3b-termination_rights-03" not in _rule_ids(result)


def test_termination_rights_04_fires_and_negative_with_cure_period() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-termination_rights-04"])
    found = _candidates(result, "m3b-termination_rights-04")
    assert len(found) == 1 and found[0].severity == "medium"
    result = _run(
        [
            _clause(
                "termination",
                "Either party may terminate if the other party commits a material breach "
                "and fails to remedy it within 14 days.",
            )
        ]
    )
    assert "m3b-termination_rights-04" not in _rule_ids(result)


def test_auto_renewal_01_fires_and_negative_with_opt_out() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-auto_renewal-01"])
    found = _candidates(result, "m3b-auto_renewal-01")
    assert len(found) == 1 and found[0].severity == "high"
    result = _run(POSITIVE_FIXTURES["m3b-auto_renewal-02"])
    assert "m3b-auto_renewal-01" not in _rule_ids(result)


def test_auto_renewal_02_threshold_boundary() -> None:
    # 29 days fires; 30 days does not (boundary asserted exactly).
    result = _run(POSITIVE_FIXTURES["m3b-auto_renewal-02"])
    found = _candidates(result, "m3b-auto_renewal-02")
    assert len(found) == 1 and found[0].severity == "high"
    assert "29" in found[0].explanation and "30" in found[0].explanation
    result = _run(
        [
            _clause(
                "renewal",
                "This agreement renews automatically for a further year. Either party may "
                "opt out by giving 30 days written notice that it does not wish to renew.",
            )
        ]
    )
    assert "m3b-auto_renewal-02" not in _rule_ids(result)
    # The other word order also parses: number + notice before the phrase.
    result = _run(
        [
            _clause(
                "renewal",
                "This agreement renews automatically. A party may give 14 days notice "
                "if it does not wish to renew.",
            )
        ]
    )
    assert len(_candidates(result, "m3b-auto_renewal-02")) == 1


def test_auto_renewal_03_fires_and_negative_written_notice() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-auto_renewal-03"])
    found = _candidates(result, "m3b-auto_renewal-03")
    assert len(found) == 1 and found[0].severity == "low"
    result = _run(POSITIVE_FIXTURES["m3b-auto_renewal-02"])  # 29 days written notice
    assert "m3b-auto_renewal-03" not in _rule_ids(result)


def test_payment_terms_01_fires_and_negative_with_timing() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-payment_terms-01"])
    found = _candidates(result, "m3b-payment_terms-01")
    assert len(found) == 1 and found[0].severity == "medium"
    result = _run(
        [
            _clause(
                "payment", "The fee is USD 1,000, payable within 30 days of receiving the invoice."
            )
        ]
    )
    assert "m3b-payment_terms-01" not in _rule_ids(result)


def test_payment_terms_02_fires_and_negative_with_interest() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-payment_terms-02"])
    found = _candidates(result, "m3b-payment_terms-02")
    assert len(found) == 1 and found[0].severity == "medium"
    result = _run(
        [
            _clause(
                "payment",
                "If the Customer is late in paying any amount, interest shall be charged.",
            )
        ]
    )
    assert "m3b-payment_terms-02" not in _rule_ids(result)


def test_payment_terms_03_fires_and_negative_with_limit() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-payment_terms-03"])
    found = _candidates(result, "m3b-payment_terms-03")
    assert len(found) == 1 and found[0].severity == "low"
    result = _run(
        [
            _clause(
                "payment",
                "The Customer may set off any amount it claims is owed, up to the amount "
                "of the fees, provided that it gives notice.",
            )
        ]
    )
    assert "m3b-payment_terms-03" not in _rule_ids(result)


def test_payment_terms_04_two_clauses_and_same_clause() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-payment_terms-04"])
    found = _candidates(result, "m3b-payment_terms-04")
    assert len(found) == 1 and found[0].severity == "medium"
    assert len(found[0].evidence) == 2
    # Same clause stating two currencies: one span (deduped).
    result = _run(
        [
            _clause(
                "payment",
                "The fee is USD 1,000 and the additional charge is GBP 500, both payable "
                "within 30 days of receiving the invoice.",
            )
        ]
    )
    found = _candidates(result, "m3b-payment_terms-04")
    assert len(found) == 1 and len(found[0].evidence) == 1
    # Negative: a conversion pattern is stated.
    result = _run(
        [
            _clause(
                "payment", "The fee is USD 1,000, payable within 30 days of receiving the invoice."
            ),
            _clause(
                "payment",
                "The additional charge is GBP 500, converted at the exchange rate on the "
                "invoice date.",
            ),
        ]
    )
    assert "m3b-payment_terms-04" not in _rule_ids(result)


def test_confidentiality_survival_01_fires_and_negative_with_survival_clause() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-confidentiality_survival-01"])
    found = _candidates(result, "m3b-confidentiality_survival-01")
    assert len(found) == 1 and found[0].severity == "medium"
    result = _run(
        [
            _clause(
                "confidentiality",
                "Each party shall keep the other party's confidential information secret.",
                number="4",
            ),
            _clause(
                "survival",
                "The duties in clause 4 survive termination of this agreement.",
            ),
        ]
    )
    assert "m3b-confidentiality_survival-01" not in _rule_ids(result)


def test_confidentiality_survival_02_threshold_boundary() -> None:
    # 11 months fires; 12 months does not (boundary asserted exactly).
    result = _run(POSITIVE_FIXTURES["m3b-confidentiality_survival-02"])
    found = _candidates(result, "m3b-confidentiality_survival-02")
    assert len(found) == 1 and found[0].severity == "low"
    result = _run(
        [
            _clause(
                "confidentiality",
                "Confidential information shall be kept secret for 12 months after "
                "this agreement ends.",
            )
        ]
    )
    assert "m3b-confidentiality_survival-02" not in _rule_ids(result)
    result = _run(
        [
            _clause(
                "confidentiality",
                "Confidential information shall be kept secret for 2 years after "
                "this agreement ends.",
            )
        ]
    )
    assert "m3b-confidentiality_survival-02" not in _rule_ids(result)


def test_confidentiality_survival_03_fires_and_negative_with_exceptions() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-confidentiality_survival-03"])
    found = _candidates(result, "m3b-confidentiality_survival-03")
    assert len(found) == 1 and found[0].severity == "low"
    result = _run(
        [
            _clause(
                "confidentiality",
                "Each party shall keep confidential information secret, except for "
                "information that is already public.",
            )
        ]
    )
    assert "m3b-confidentiality_survival-03" not in _rule_ids(result)


def test_ip_ownership_01_fires_and_negative_with_pre_existing() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-ip_ownership-01"])
    found = _candidates(result, "m3b-ip_ownership-01")
    assert len(found) == 1 and found[0].severity == "medium"
    result = _run(
        [
            _clause(
                "ip",
                "All Project Results belong to the Customer. Each party retains ownership "
                "of its pre-existing material.",
            )
        ]
    )
    assert "m3b-ip_ownership-01" not in _rule_ids(result)


def test_ip_ownership_02_fires_and_negative_with_scope() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-ip_ownership-02"])
    found = _candidates(result, "m3b-ip_ownership-02")
    assert len(found) == 1 and found[0].severity == "medium"
    result = _run(
        [
            _clause(
                "ip",
                "The Supplier grants a licence to use the Project Results solely for "
                "the Customer's own business.",
            )
        ]
    )
    assert "m3b-ip_ownership-02" not in _rule_ids(result)


def test_ip_ownership_03_fires_two_spans_and_same_clause() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-ip_ownership-03"])
    found = _candidates(result, "m3b-ip_ownership-03")
    assert len(found) == 1 and found[0].severity == "high"
    assert len(found[0].evidence) == 2
    result = _run(
        [
            _clause(
                "ip",
                "All Project Results belong to the Customer and belong to the Supplier.",
            )
        ]
    )
    found = _candidates(result, "m3b-ip_ownership-03")
    assert len(found) == 1 and len(found[0].evidence) == 1


def test_governing_law_02_fires_and_negative_with_forum() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-governing_law-02"])
    found = _candidates(result, "m3b-governing_law-02")
    assert len(found) == 1 and found[0].severity == "low"
    result = _run(
        [
            _clause(
                "governing_law",
                "This agreement is governed by the laws of England. The courts of "
                "London shall have exclusive jurisdiction.",
            )
        ]
    )
    assert "m3b-governing_law-02" not in _rule_ids(result)


def test_governing_law_03_fires_and_negative_same_forum() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-governing_law-03"])
    found = _candidates(result, "m3b-governing_law-03")
    assert len(found) == 1 and found[0].severity == "high"
    assert len(found[0].evidence) == 2
    result = _run(
        [
            _clause(
                "governing_law",
                "This agreement is governed by the laws of England. The courts of "
                "London shall have exclusive jurisdiction.",
            ),
            _clause(
                "dispute_resolution",
                "Any dispute shall be decided by the courts of London.",
            ),
        ]
    )
    assert "m3b-governing_law-03" not in _rule_ids(result)


def test_limitation_period_01_fires_on_inconsistent_deadlines() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-limitation_period-01"])
    found = _candidates(result, "m3b-limitation_period-01")
    assert len(found) == 1 and found[0].severity == "high"
    assert len(found[0].evidence) == 2
    # Same number twice: consistent, no candidate.
    result = _run(
        [
            _clause(
                "payment", "The Customer must notify the Supplier within 14 days of any defect."
            ),
            _clause(
                "termination", "The Supplier must notify the Customer within 14 days of any delay."
            ),
        ]
    )
    assert "m3b-limitation_period-01" not in _rule_ids(result)


def test_limitation_period_02_fires_and_negative() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-limitation_period-02"])
    found = _candidates(result, "m3b-limitation_period-02")
    assert len(found) == 1 and found[0].severity == "medium"
    assert len(found[0].evidence) == 2
    result = _run(
        [
            _clause(
                "termination",
                "Either party may terminate this agreement by giving 30 days written notice.",
            ),
            _clause("notices", "A notice is deemed received 5 days after sending."),
        ]
    )
    assert "m3b-limitation_period-02" not in _rule_ids(result)


def test_limitation_period_03_fires_and_negative_with_email() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-limitation_period-03"])
    found = _candidates(result, "m3b-limitation_period-03")
    assert len(found) == 1 and found[0].severity == "low"
    result = _run(
        [
            _clause(
                "notices",
                "Notices must be sent by email to the address stated in clause 2.",
            )
        ]
    )
    assert "m3b-limitation_period-03" not in _rule_ids(result)


def test_change_of_control_01_fires_and_negative_with_consent() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-change_of_control-01"])
    found = _candidates(result, "m3b-change_of_control-01")
    assert len(found) == 1 and found[0].severity == "high"
    result = _run(
        [
            _clause(
                "assignment",
                "The Supplier may not assign this agreement without consent.",
            )
        ]
    )
    assert "m3b-change_of_control-01" not in _rule_ids(result)


def test_change_of_control_02_fires_and_negative_with_exit_right() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-change_of_control-02"])
    found = _candidates(result, "m3b-change_of_control-02")
    assert len(found) == 1 and found[0].severity == "medium"
    result = _run(
        [
            _clause(
                "assignment",
                "If there is a change of control of the Supplier, the Customer may "
                "terminate this agreement by giving 30 days notice.",
            ),
            _clause(
                "termination",
                "The Customer may terminate this agreement by giving 30 days notice.",
            ),
        ]
    )
    assert "m3b-change_of_control-02" not in _rule_ids(result)


def test_change_of_control_03_fires_and_negative_with_notice_duty() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-change_of_control-03"])
    found = _candidates(result, "m3b-change_of_control-03")
    assert len(found) == 1 and found[0].severity == "low"
    result = _run(
        [
            _clause(
                "assignment",
                "The Supplier may assign this agreement to a group company, except "
                "where the buyer is outside the group, and it must notify the "
                "Customer before doing so.",
            )
        ]
    )
    assert "m3b-change_of_control-03" not in _rule_ids(result)


# ---------------------------------------------------------------------------
# Exclusions X-01–X-10 (design §3.2)
# ---------------------------------------------------------------------------


def test_x01_other_clause_abstains() -> None:
    """X-01 is observable through the label-agnostic
    limitation-01 rule: an `other` clause carrying a deadline
    pattern is read by that rule and excluded. Type-filtered
    rules never read an `other` clause at all, so they produce
    no outcome for it (documented in docs/m3/11 §5)."""
    other_clause = _clause(
        "other",
        "The Customer must notify the Supplier within 14 days of any defect.",
    )
    payment_clause = _clause(
        "payment",
        "The Supplier must notify the Customer within 30 days of any delay.",
    )
    result = _run([other_clause, payment_clause])
    assert "m3b-limitation_period-01" not in _rule_ids(result)
    x01 = [
        a
        for a in _abstentions(result, "m3b-limitation_period-01")
        if a.clause_id == other_clause.id
    ]
    assert [a.reason for a in x01] == ["A-01/X-01"]
    # The same text on a readable clause is not excluded.
    clause = _clause(
        "liability_cap",
        "The Supplier's liability under this agreement is limited.",
    )
    result = _run([clause])
    assert len(_candidates(result, "m3b-liability_cap-01")) == 1


def test_x02_low_confidence_abstains() -> None:
    clause = _clause(
        "liability_cap",
        "The Supplier's liability under this agreement is limited.",
        confidence="low",
    )
    result = _run([clause])
    assert "m3b-liability_cap-01" not in _rule_ids(result)
    assert "A-01/X-02" in _abstention_reasons(result, "m3b-liability_cap-01")


def test_x03_medium_with_rival_abstains_and_medium_without_rival_fires() -> None:
    clause = _clause(
        "liability_cap",
        "The Supplier's liability under this agreement is limited.",
        confidence="medium",
        secondary="indemnity",
    )
    result = _run([clause])
    assert "m3b-liability_cap-01" not in _rule_ids(result)
    assert "A-01/X-03" in _abstention_reasons(result, "m3b-liability_cap-01")
    # Medium with no rival may fire (design §3.3).
    clause = _clause(
        "liability_cap",
        "The Supplier's liability under this agreement is limited.",
        confidence="medium",
    )
    result = _run([clause])
    found = _candidates(result, "m3b-liability_cap-01")
    assert len(found) == 1 and found[0].source_confidence == "medium"


def test_x03_medium_with_non_rival_secondary_fires() -> None:
    # A secondary_candidate naming a label outside the contested
    # triangle (indemnity / confidentiality / liability_cap,
    # M3-C-R1, docs/m3/36) is readable: the rival is a routine
    # runner-up, not a contested triangle label.
    clause = _clause(
        "liability_cap",
        "The Supplier's liability under this agreement is limited.",
        confidence="medium",
        secondary="warranties",
    )
    result = _run([clause])
    assert len(_candidates(result, "m3b-liability_cap-01")) == 1


def test_x06_second_clause_excluded_abstains_combination() -> None:
    result = _run(
        [
            _clause("liability_cap", "The aggregate liability shall not exceed USD 10,000."),
            _clause(
                "indemnity",
                "The Supplier shall indemnify the Customer against claims.",
                confidence="low",
            ),
        ]
    )
    assert "m3b-liability_cap-03" not in _rule_ids(result)
    assert "A-01/X-02" in _abstention_reasons(result, "m3b-liability_cap-03")


def test_x07_parent_listing_abstains_and_subclause_reads() -> None:
    parent = _clause(
        "liability_cap",
        "The Supplier's liability is limited as follows: (a) for direct losses; "
        "(b) for indirect losses.",
    )
    child = _clause(
        "liability_cap",
        "The aggregate liability shall not exceed USD 10,000.",
        parent_id=parent.id,
    )
    result = _run([parent, child])
    # The parent abstains on X-07; the sub-clause row is read (it
    # has a cap amount, so -01 does not fire on it either — the
    # point is the parent produced an X-07 abstention, not a
    # candidate).
    parent_abstentions = [
        a for a in _abstentions(result, "m3b-liability_cap-01") if a.clause_id == parent.id
    ]
    assert {a.reason for a in parent_abstentions} == {"A-01/X-07"}
    assert not [
        c
        for c in _candidates(result, "m3b-liability_cap-01")
        if c.evidence[0].clause_id == parent.id
    ]


def test_x08_unparseable_number_abstains() -> None:
    result = _run(
        [
            _clause(
                "liability_cap",
                "The aggregate liability shall not exceed an amount stated in words only.",
            ),
            _clause("indemnity", "The Supplier shall indemnify the Customer against claims."),
            _clause("payment", "The fee for the Services is USD 50,000."),
        ]
    )
    assert "m3b-liability_cap-04" not in _rule_ids(result)
    assert "A-01/X-08" in _abstention_reasons(result, "m3b-liability_cap-04")


def test_x09_failed_page_abstains() -> None:
    clause = _clause(
        "liability_cap",
        "The Supplier's liability under this agreement is limited.",
    )
    result = _run([clause], pages=_pages("failed"))
    assert "m3b-liability_cap-01" not in _rule_ids(result)
    assert "A-01/X-09" in _abstention_reasons(result, "m3b-liability_cap-01")
    # A needs_ocr page abstains the same way.
    result = _run([clause], pages=_pages("needs_ocr"))
    assert "A-01/X-09" in _abstention_reasons(result, "m3b-liability_cap-01")
    # A good page does not abstain.
    result = _run([clause], pages=_pages("good"))
    assert len(_candidates(result, "m3b-liability_cap-01")) == 1


# ---------------------------------------------------------------------------
# Critical / dedup invariants, determinism, cautious language
# ---------------------------------------------------------------------------


def test_critical_never_single_span_via_make_candidate() -> None:
    """A-05: a critical assignment on one span is malformed and
    must abstain — enforced in candidate construction."""
    clause = _clause("liability_cap", "The aggregate liability shall not exceed USD 10,000.")
    from app.services.risk_rules import _Ctx

    ctx = _Ctx([clause], _pages())
    single = _make_candidate(
        "m3b-liability_cap-04",
        "liability_cap",
        "critical",
        "liability cap appears low",
        "state a cap below the fees figure",
        "The cap is below the fees figure.",
        "cap below fees",
        [ctx.evidence(clause)],
        clause,
    )
    assert single is None
    two = _make_candidate(
        "m3b-liability_cap-04",
        "liability_cap",
        "critical",
        "liability cap appears low",
        "state a cap below the fees figure",
        "The cap is below the fees figure.",
        "cap below fees",
        [ctx.evidence(clause), ctx.evidence(clause)],
        clause,
    )
    assert two is None  # same span twice still counts as ONE


def test_evidence_dedup_by_span() -> None:
    from app.services.risk_rules import _Ctx

    clause = _clause("payment", "The fee is USD 1,000.")
    ctx = _Ctx([clause], _pages())
    span = ctx.evidence(clause)
    assert len(_dedup_evidence([span, span])) == 1


def test_critical_candidates_always_have_two_or_more_spans() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-liability_cap-04"])
    for candidate in result.candidates:
        if candidate.severity == "critical":
            assert len(candidate.evidence) >= 2


def test_determinism_byte_identical_output() -> None:
    clauses: list[Any] = []
    for _rule_id, fixture in POSITIVE_FIXTURES.items():
        clauses.extend(fixture)
    first = _run(clauses)
    second = _run(clauses)
    assert repr(first) == repr(second)
    # Input order must not matter: shuffled (by ordinal) input
    # gives the same sorted output.
    reversed_result = _run(list(reversed(clauses)))
    assert repr(reversed_result) == repr(first)


def test_no_candidate_string_contains_forbidden_phrase() -> None:
    clauses: list[Any] = []
    for fixture in POSITIVE_FIXTURES.values():
        clauses.extend(fixture)
    result = _run(clauses)
    assert result.candidates, "fixture set must produce candidates"
    for candidate in result.candidates:
        assert candidate.title.startswith("Potential issue: "), candidate.title
        assert "Review priority: " in candidate.explanation, candidate.explanation
        assert not contains_forbidden_phrase(candidate.title), candidate.title
        assert not contains_forbidden_phrase(candidate.explanation), candidate.explanation
        assert not contains_forbidden_phrase(candidate.severity_rationale)
        assert candidate.detection_basis == "pattern"
        assert candidate.interpretation_status == "provisional"
        assert "No risks found" not in candidate.title + candidate.explanation
    # The forbidden list itself is non-empty and covers the §10.5 list.
    for phrase in (
        "illegal",
        "unlawful",
        "void",
        "unenforceable",
        "non-compliant",
        "compliant",
        "legally safe",
        "breach of the law",
    ):
        assert phrase in FORBIDDEN_PHRASES


def test_evidence_is_the_whole_clause_span_never_trimmed() -> None:
    text = "  The fee for the Services is USD 1,000.  "
    clause = _clause("payment", text)
    result = _run([clause])
    found = _candidates(result, "m3b-payment_terms-01")
    assert len(found) == 1
    assert found[0].evidence[0].quoted_text == text
    assert found[0].evidence[0].start_char == clause.start_char
    assert found[0].evidence[0].end_char == clause.end_char


def test_heading_alone_never_fires() -> None:
    """Heading is a hint, body is the evidence: a clause whose
    heading names termination but whose body states no exit right
    fires no termination rule."""
    clause = _clause(
        "termination",
        "Termination\nThis clause records the date the agreement was signed.",
        heading="Termination",
    )
    result = _run([clause])
    assert not [c for c in result.candidates if c.category == "termination_rights"]


# ---------------------------------------------------------------------------
# Keyword-trap discipline (design §2.1)
# ---------------------------------------------------------------------------


def test_trap_term_inside_termination_does_not_fire_term_rules() -> None:
    # "termination"/"terminate" contain "term" — no term-primary
    # rule exists, and the word must not create a renewal/term
    # signal on its own.
    clause = _clause(
        "term",
        "The term of this agreement is one year. Termination requires notice.",
    )
    result = _run([clause])
    assert result.candidates == ()


def test_trap_event_as_defined_term_does_not_fire() -> None:
    clause = _clause(
        "delivery",
        "The Supplier shall deliver the Event materials on the date stated.",
    )
    result = _run([clause])
    assert result.candidates == ()


def test_trap_provider_as_party_name_does_not_fire_by_itself() -> None:
    clause = _clause(
        "payment",
        "The Provider shall send an invoice to the Customer. The fee is USD 100, "
        "payable within 30 days of receiving the invoice.",
    )
    result = _run([clause])
    assert result.candidates == ()


def test_trap_continues_for_is_not_a_term_signal() -> None:
    clause = _clause(
        "term",
        "The Event continues for more than 60 days after the start date.",
    )
    result = _run([clause])
    assert result.candidates == ()


def test_trap_licensed_software_does_not_fire_ip_rules() -> None:
    clause = _clause(
        "ip",
        "The Licensed Software is made available under this agreement.",
    )
    result = _run([clause])
    assert "m3b-ip_ownership-02" not in _rule_ids(result)


# ---------------------------------------------------------------------------
# Overlap (design §1.5 G-01): both rules fire, double-fire measurable
# ---------------------------------------------------------------------------


def test_overlap_g01_both_rules_fire_on_uncapped_indemnity() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-liability_cap-03"])
    assert "m3b-liability_cap-03" in _rule_ids(result)
    assert "m3b-indemnity_scope-02" in _rule_ids(result)


def test_overlap_g03_deadline_feeds_both_categories() -> None:
    result = _run(POSITIVE_FIXTURES["m3b-limitation_period-01"])
    assert "m3b-limitation_period-01" in _rule_ids(result)
    # The same spans are deadline-bearing payment/termination
    # text; the double-feed is measurable, not hidden.
    assert result.candidates


def test_abstention_reasons_are_known_codes() -> None:
    clauses: list[Any] = []
    for fixture in POSITIVE_FIXTURES.values():
        clauses.extend(fixture)
    result = _run(clauses)
    known = {
        "A-01/X-01",
        "A-01/X-02",
        "A-01/X-03",
        "A-01/X-07",
        "A-01/X-08",
        "A-01/X-09",
        "A-02",
        "A-03",
        "A-04",
        "A-05",
        "A-06",
        "A-07",
        # M3-C-R3 workstream C3 (``m3b-rules-4``, 2026-11-23): no
        # survival-labelled clause states a survival obligation.
        "A-08",
    }
    for abstention in result.abstentions:
        assert abstention.reason in known, abstention.reason
    for candidate in result.candidates:
        assert candidate.severity in (
            "critical",
            "high",
            "medium",
            "low",
            "informational",
            "unrated",
        )
        assert candidate.category in {
            "liability_cap",
            "indemnity_scope",
            "termination_rights",
            "auto_renewal",
            "payment_terms",
            "confidentiality_survival",
            "ip_ownership",
            "governing_law",
            "limitation_period",
            "change_of_control",
        }


# ---------------------------------------------------------------------------
# M3-B-R1 workstream C — pattern-gap fixes (``m3b-rules-2``).
# Each test names the docs/m3/14 case it covers. Red-green: every test
# below failed on the pre-fix code and passes after its fix group.
# ---------------------------------------------------------------------------


def test_r1_currency_sgd_cap_recognised_lc01() -> None:
    """docs/m3/14 §6.1.3 — m3b-service-01-c08 (and TEST
    m3b-supply-02-c05): a stated SGD cap must count as a cap amount,
    so liability_cap-01 does not fire on it."""
    result = _run(
        [
            _clause(
                "liability_cap",
                "Neither Party's total liability under this Agreement shall not "
                "exceed SGD 200,000.",
            )
        ]
    )
    assert "m3b-liability_cap-01" not in _rule_ids(result)
    assert _find_amounts("cap SGD 200,000") == [("SGD", 200000.0)]


def test_r1_currency_nzd_aud_recognised() -> None:
    """Fresh corpus (m3b-r1-eval-1) currencies: NZD amounts and AUD
    bare mentions must be visible to the amount parser — the m3b
    corpus used SGD, the fresh corpus uses NZD + USD/AUD."""
    assert _find_amounts("no more than NZD 60,000") == [("NZD", 60000.0)]
    assert _find_amounts("fees of AUD 3,000") == [("AUD", 3000.0)]
    assert _find_amounts("Singapore dollars 5,000") == [("SGD", 5000.0)]
    assert _find_amounts("5,000 New Zealand dollars") == [("NZD", 5000.0)]
    # Word-collision guard: codes that are ordinary English words
    # (ALL, TRY, MAD, ...) are NOT in the currency set, so a bare
    # word + number is never read as an amount.
    assert _find_amounts("The Customer shall pay all 500 invoices.") == []
    assert _find_amounts("The Supplier shall try 500 samples.") == []


def test_r1_cap_fallback_neither_shall_exceed() -> None:
    """docs/m3/14 §6.1.3 — the fallback cap pattern needs "shall not
    exceed" while the text says "shall exceed" with "Neither"
    carrying the negation. A bare-number cap of that shape must
    still count as a cap amount."""
    result = _run(
        [
            _clause(
                "liability_cap",
                "Neither Party's total liability shall exceed 150,000.",
            )
        ]
    )
    assert "m3b-liability_cap-01" not in _rule_ids(result)


def test_r1_lc04_critical_triple_fires_on_sgd() -> None:
    """docs/m3/14 §6.2.3 — m3b-supply-01-r04: cap SGD 50,000 +
    uncapped indemnity + fees SGD 240,000/year. The critical triple
    abstained A-01/X-08 because SGD was invisible; it must fire."""
    result = _run(
        [
            _clause(
                "liability_cap",
                "The Supplier's total liability under this Agreement shall not exceed SGD 50,000.",
            ),
            _clause(
                "indemnity",
                "The Supplier shall indemnify the Customer against any and all "
                "losses, costs and legal fees, howsoever arising.",
            ),
            _clause(
                "payment",
                "The Customer shall pay the Supplier fees of SGD 240,000 per year.",
            ),
        ]
    )
    found = _candidates(result, "m3b-liability_cap-04")
    assert len(found) == 1 and found[0].severity == "critical"
    assert len(found[0].evidence) == 3


def test_r1_days_possessive_tr02_notice_recognised() -> None:
    """docs/m3/14 §6.1.2 — m3b-service-01-c04 / m3b-supply-01-c09 /
    m3b-franchise-01-c08 / m3b-distribution-01-c08 (and TEST
    m3b-franchise-02-c08): "90 days' written notice" must count as
    a notice period, so termination_rights-02 does not fire."""
    result = _run(
        [
            _clause(
                "termination",
                "Either Party may end this Agreement by giving the other Party "
                "90 days' written notice.",
            )
        ]
    )
    assert "m3b-termination_rights-02" not in _rule_ids(result)
    # Control: an exit right with genuinely no notice still fires.
    result = _run([_clause("termination", "Either Party may end this Agreement at any time.")])
    assert "m3b-termination_rights-02" in _rule_ids(result)


def test_r1_days_possessive_ar01_opt_out_recognised() -> None:
    """docs/m3/14 §6.2.1 — m3b-service-01-c03: "gives at least 60
    days' written notice ... that it does not wish to renew" is a
    real opt-out, so auto_renewal-01 (no opt-out) and -02 (short
    opt-out) do not fire."""
    result = _run(
        [
            _clause(
                "renewal",
                "This agreement shall renew automatically for further periods "
                "of 12 months each, unless either Party gives at least 60 "
                "days' written notice before the renewal date that it does "
                "not wish to renew.",
            )
        ]
    )
    assert "m3b-auto_renewal-01" not in _rule_ids(result)
    assert "m3b-auto_renewal-02" not in _rule_ids(result)


def test_r1_tr_negation_denied_exit_is_no_exit() -> None:
    """docs/m3/16 §4 case 4 — m3b-service-01-c15: "the Service
    Provider shall have no right to end this Agreement because of
    the change" is an explicit DENIAL of an exit right. TR-01 and
    TR-02 must not read it as an exit right."""
    result = _run(
        [
            _clause(
                "termination",
                "If the Customer's ownership changes, the Service Provider "
                "shall be told at once, but the Service Provider shall have "
                "no right to end this Agreement because of the change.",
            )
        ]
    )
    assert "m3b-termination_rights-01" not in _rule_ids(result)
    assert "m3b-termination_rights-02" not in _rule_ids(result)
    # Control: an un-negated exit right with no notice still fires TR-02.
    result = _run([_clause("termination", "The Supplier may end this Agreement at any time.")])
    assert "m3b-termination_rights-02" in _rule_ids(result)


def test_r1_tr01_one_sided_with_denial_and_recipient() -> None:
    """docs/m3/14 §6.2 — m3b-supply-01-r07 / m3b-distribution-01-r06:
    "The Supplier may end ... by giving 30 days' written notice.
    The Customer shall have no right to end ..." — only the
    Supplier holds an exit right (the Customer's is denied, and
    the Customer is only the notice recipient). TR-01 must fire."""
    result = _run(
        [
            _clause(
                "termination",
                "The Supplier may end this Agreement at any time by giving "
                "30 days' written notice to the Customer. The Customer shall "
                "have no right to end this Agreement under this clause.",
            )
        ]
    )
    found = _candidates(result, "m3b-termination_rights-01")
    assert len(found) == 1 and found[0].severity == "high"
    # Negative: both parties hold an exit right — no candidate.
    result = _run(
        [
            _clause(
                "termination",
                "The Supplier may end this Agreement at any time. The Customer "
                "may end this Agreement at any time.",
            )
        ]
    )
    assert "m3b-termination_rights-01" not in _rule_ids(result)


def test_r1_tr01_nda_role_names_are_parties() -> None:
    """docs/m3/14 §6.2 — m3b-nda-01-r04 (and fresh m3b-r1-nda-01-r04):
    "Only the Disclosing Party may end the Agreement; no exit right
    for the Receiving Party." The NDA role names are party names for
    one-sidedness checks."""
    result = _run(
        [
            _clause(
                "termination",
                "The Disclosing Party may end this Agreement at any time by "
                "giving 30 days' written notice to the Receiving Party.",
            )
        ]
    )
    found = _candidates(result, "m3b-termination_rights-01")
    assert len(found) == 1


def test_r1_tr03_shall_pay_consequence_and_negated_duty() -> None:
    """docs/m3/14 §6.2 — m3b-saas-01-r04: consequences name only the
    Customer's payment duty ("shall pay all subscription fees ..."),
    while the Provider's mention is a negated duty ("shall have no
    duty to refund"). TR-03 must fire on "shall pay" and must not
    count the negated duty as the Provider's."""
    result = _run(
        [
            _clause(
                "termination",
                "If this Agreement is ended, the Customer shall pay all "
                "subscription fees for the remainder of the then-current "
                "Subscription Period, and the Provider shall have no duty to "
                "refund any fees already paid. If the Customer's ownership "
                "changes, the Provider may end this Agreement by giving 30 "
                "days' notice.",
            )
        ]
    )
    found = _candidates(result, "m3b-termination_rights-03")
    assert len(found) == 1 and found[0].severity == "medium"


def test_r1_lp01_hours_pair_fires() -> None:
    """docs/m3/14 §6.2 — m3b-nda-01-r14 (and fresh m3b-r1-nda-01-r14,
    m3b-r1-saas-01-r08, m3b-r1-franchise-01-r14): the same notify
    duty stated as 72 hours in one clause and 48 hours in another
    is an LP-01 inconsistency (72h = 3 days, 48h = 2 days)."""
    result = _run(
        [
            _clause(
                "confidentiality",
                "The Receiving Party shall notify the Disclosing Party within "
                "72 hours after discovering any unauthorised disclosure.",
            ),
            _clause(
                "data_protection",
                "The Receiving Party shall notify the Disclosing Party within "
                "48 hours after discovering a personal data breach.",
            ),
        ]
    )
    found = _candidates(result, "m3b-limitation_period-01")
    assert len(found) == 1 and found[0].severity == "high"


def test_r1_lp01_notice_period_vs_effectiveness_fires() -> None:
    """docs/m3/14 §6.2 — m3b-nda-01-r13 / m3b-supply-01-r12 (and
    fresh m3b-r1-nda-01-r13): the termination notice period stated
    as "giving 30 days' written notice" in one clause and as
    "effective/takes effect 14 days after it is sent" in the
    notices clause is the same give-notice duty with two numbers."""
    result = _run(
        [
            _clause(
                "termination",
                "The Supplier may end this Agreement at any time by giving "
                "30 days' written notice to the Customer.",
            ),
            _clause(
                "notices",
                "Any notice of termination under this Agreement shall be "
                "given in writing and shall be effective 14 days after it "
                "is sent.",
            ),
        ]
    )
    found = _candidates(result, "m3b-limitation_period-01")
    assert len(found) == 1 and found[0].severity == "high"
    # "takes effect" is the same shape (fresh m3b-r1-nda-01-c16).
    result = _run(
        [
            _clause(
                "termination",
                "The Disclosing Party may end this agreement at any time by "
                "giving 30 days' written notice to the Receiving Party.",
            ),
            _clause(
                "notices",
                "Any notice to end this agreement must be given in writing "
                "and takes effect 14 days after it is sent.",
            ),
        ]
    )
    assert len(_candidates(result, "m3b-limitation_period-01")) == 1


def test_r1_lp01_notice_within_form_fires() -> None:
    """docs/m3/14 §6.2 — m3b-franchise-01-r13: "shall notify the
    Party in breach within 14 days" vs "A notice of breach ...
    shall be given in writing within 30 days after the breach is
    discovered" — the notice-within form is the same notify duty."""
    result = _run(
        [
            _clause(
                "termination",
                "If either Party fails to carry out a material duty, the "
                "other Party shall notify the Party in breach within 14 "
                "days after discovering the failure.",
            ),
            _clause(
                "notices",
                "A notice of breach under this Agreement shall be given in "
                "writing within 30 days after the breach is discovered.",
            ),
        ]
    )
    found = _candidates(result, "m3b-limitation_period-01")
    assert len(found) == 1 and found[0].severity == "high"


def test_r1_lp01_distinct_duties_do_not_pair() -> None:
    """docs/m3/11 §6 — verb keys stay distinct: a notify deadline
    (breach, 14 days) and a give-notice deadline (termination, 90
    days) are different duties, so LP-01 must not pair them
    (m3b-franchise-01-c07 notify vs c08 give-notice shape)."""
    result = _run(
        [
            _clause(
                "termination",
                "If either Party fails to carry out a material duty, the "
                "other Party shall notify the Party in breach within 14 "
                "days after discovering the failure.",
            ),
            _clause(
                "termination",
                "The Franchisor may end this agreement at any time by giving "
                "90 days' written notice to the Franchisee.",
            ),
        ]
    )
    assert "m3b-limitation_period-01" not in _rule_ids(result)


def test_r1_lp01_opt_out_deadline_excluded() -> None:
    """docs/m3/14 §6.2 — a renewal opt-out notice deadline is a
    different duty from a termination notice deadline: "must give
    written notice of non-renewal at least 14 days before the end
    of the Term" (m3b-service-01-c02 shape) must not pair with
    "giving 30 days' written notice" to fire LP-01."""
    result = _run(
        [
            _clause(
                "termination",
                "The Supplier may end this Agreement at any time by giving "
                "30 days' written notice to the Customer.",
            ),
            _clause(
                "term",
                "If a party does not wish to renew this Agreement, it must "
                "give 14 days' written notice before the renewal date.",
            ),
        ]
    )
    assert "m3b-limitation_period-01" not in _rule_ids(result)


def test_r1_lp02_after_posting_deemed_fires() -> None:
    """docs/m3/14 §6.2 — fresh m3b-r1-supply-01-r13: termination
    notice of 7 days against a notices clause that counts a notice
    as received "30 days after posting" — LP-02 must recognise
    the after-posting deemed-receipt shape."""
    result = _run(
        [
            _clause(
                "termination",
                "If the Supplier fails to deliver on time, the Customer may "
                "end this agreement by giving 7 days' written notice.",
            ),
            _clause(
                "notices",
                "Any notice under this agreement must be in writing and sent "
                "by post to the address in schedule 2. A notice sent by post "
                "counts as received 30 days after posting.",
            ),
        ]
    )
    found = _candidates(result, "m3b-limitation_period-02")
    assert len(found) == 1 and found[0].severity == "medium"


def test_r1_lp01_two_notice_periods_do_not_pair() -> None:
    """docs/m3/14 §6.2 — fresh m3b-r1-franchise-01-c08/c10: two
    notice-period forms ("giving 90 days' written notice" at any
    time vs "giving 30 days' written notice" for late delivery)
    are different duties with different triggers, so LP-01 must
    not pair them — only a period form against an effectiveness
    form is the same notice measured two ways."""
    result = _run(
        [
            _clause(
                "termination",
                "The Franchisor may end this agreement at any time by giving "
                "90 days' written notice to the Franchisee.",
            ),
            _clause(
                "termination",
                "The Franchisor may end this agreement by giving 30 days' "
                "written notice to the Franchisee.",
            ),
        ]
    )
    assert "m3b-limitation_period-01" not in _rule_ids(result)


def test_r1_lp01_effective_explained_by_a_period_does_not_pair() -> None:
    """docs/m3/14 §6.2 — fresh m3b-r1-franchise-01-c08/c10/c23: an
    effectiveness period that agrees with a stated notice period
    (takes effect 30 days; giving 30 days' written notice) is
    explained by that route, so it must not pair with the other
    route's 90-day notice period to fire LP-01."""
    result = _run(
        [
            _clause(
                "termination",
                "The Franchisor may end this agreement at any time by giving "
                "90 days' written notice to the Franchisee.",
            ),
            _clause(
                "termination",
                "The Franchisor may end this agreement by giving 30 days' "
                "written notice to the Franchisee.",
            ),
            _clause(
                "notices",
                "A notice to end this agreement takes effect 30 days after it is sent.",
            ),
        ]
    )
    assert "m3b-limitation_period-01" not in _rule_ids(result)


def test_r1_pt01_month_end_timing_recognised() -> None:
    """docs/m3/14 §6.1 — m3b-franchise-01-c03 (and fresh
    m3b-r1-saas-01-c06): "shall be paid within 14 days after the
    end of each month" IS a stated payment timing, so PT-01 must
    not fire on it."""
    result = _run(
        [
            _clause(
                "payment",
                "The Franchisee shall pay the Franchisor a royalty of 5% of "
                "gross sales each month. The royalty shall be paid within 14 "
                "days after the end of each month. The royalty payable in any "
                "month shall not exceed SGD 15,000.",
            )
        ]
    )
    assert "m3b-payment_terms-01" not in _rule_ids(result)


def test_r1_pt01_remainder_of_period_timing_recognised() -> None:
    """docs/m3/16 §4 case 8 — m3b-saas-01-c08 (e2e): "shall pay all
    subscription fees for the remainder of the then-current
    Subscription Period" states the fees' period, so PT-01 must
    not fire on it."""
    result = _run(
        [
            _clause(
                "payment",
                "If this Agreement is ended, the Customer shall pay all "
                "subscription fees for the remainder of the then-current "
                "Subscription Period, and the Provider shall have no duty to "
                "refund any fees already paid.",
            )
        ]
    )
    assert "m3b-payment_terms-01" not in _rule_ids(result)


def test_r1_pt01_levy_is_a_fee() -> None:
    """docs/m3/14 §6.2 — m3b-franchise-01-r01 (and fresh
    m3b-r1-supply-01-r02, m3b-r1-franchise-01-r01): an advertising
    levy stated with no timing pattern is a PT-01 positive; "levy"
    is a fee word."""
    result = _run(
        [
            _clause(
                "payment",
                "The Franchisee shall pay an advertising levy of SGD 3,000 per "
                "quarter into the Franchisor's advertising fund. The levy shall "
                "be paid by bank transfer to the Franchisor's account in "
                "Singapore.",
            )
        ]
    )
    found = _candidates(result, "m3b-payment_terms-01")
    assert len(found) == 1 and found[0].severity == "medium"
    # Negative: a levy WITH a stated timing must not fire.
    result = _run(
        [
            _clause(
                "payment",
                "The Franchisee shall pay an advertising levy of NZD 3,000 "
                "each quarter. The levy shall be paid within 14 days after "
                "the end of each month.",
            )
        ]
    )
    assert "m3b-payment_terms-01" not in _rule_ids(result)


def test_r1_pt04_bare_currency_mention_fires() -> None:
    """docs/m3/14 §6.2 — m3b-service-01-r04 (and fresh
    m3b-r1-service-01-r04): fees stated as an SGD/NZD amount in
    one clause and expenses "invoiced in USD" / "billed in USD"
    with no USD figure in the next — the bare currency mention is
    the second currency token, so PT-04 must fire. M3-B-R2: the
    pair carries the DEV gold numbering (6.1/6.2, one payment
    section) — the positive evidence PT-04 now requires
    (docs/m3/21). The clause texts and the assertion are
    unchanged."""
    result = _run(
        [
            _clause(
                "payment",
                "The Customer shall pay the Service Provider a monthly fee "
                "of SGD 18,000 for the Services.",
                number="6.1",
            ),
            _clause(
                "payment",
                "The Customer shall reimburse the Service Provider for spare "
                "parts and consumables used in the Services. Such costs shall "
                "be invoiced in USD and the Customer shall pay each such "
                "invoice in full.",
                number="6.2",
            ),
        ]
    )
    found = _candidates(result, "m3b-payment_terms-04")
    assert len(found) == 1 and found[0].severity == "medium"
    assert len(found[0].evidence) == 2
    # Negative: two bare currency mentions with NO amount anywhere
    # state no amount at all, so PT-04 must not fire (the design's
    # trigger needs an amount in a currency token).
    result = _run(
        [
            _clause(
                "payment",
                "Such costs shall be invoiced in USD and the Customer shall "
                "pay each such invoice in full.",
            ),
            _clause(
                "payment",
                "Other costs are billed in AUD and are payable on demand.",
            ),
        ]
    )
    assert "m3b-payment_terms-04" not in _rule_ids(result)


def test_r1_ar02_notice_of_non_renewal_fires() -> None:
    """docs/m3/14 §6.2 — m3b-service-01-r01 (and fresh
    m3b-r1-service-01-r01): "written notice of non-renewal at
    least 14 days before the end of the Term" is an opt-out with
    a 14-day window, below the 30-day threshold — AR-02 must fire
    and AR-01 must not."""
    result = _run(
        [
            _clause(
                "renewal",
                "Upon expiry of the Term, this Agreement shall continue for "
                "successive periods of one year each unless either Party gives "
                "the other Party written notice of non-renewal at least 14 "
                "days before the end of the Term.",
            )
        ]
    )
    found = _candidates(result, "m3b-auto_renewal-02")
    assert len(found) == 1 and found[0].severity == "high"
    assert "m3b-auto_renewal-01" not in _rule_ids(result)
    # Symmetric shape: the number comes first.
    result = _run(
        [
            _clause(
                "renewal",
                "This Agreement shall renew automatically for successive "
                "periods of one year each unless either Party gives 14 days' "
                "written notice of non-renewal before the end of the Term.",
            )
        ]
    )
    assert len(_candidates(result, "m3b-auto_renewal-02")) == 1
    # Negative: a 60-day non-renewal notice clears the threshold.
    result = _run(
        [
            _clause(
                "renewal",
                "This Agreement shall renew automatically for successive "
                "periods of one year each unless either Party gives the other "
                "Party written notice of non-renewal at least 60 days before "
                "the end of the Term.",
            )
        ]
    )
    assert "m3b-auto_renewal-02" not in _rule_ids(result)
    assert "m3b-auto_renewal-01" not in _rule_ids(result)


def test_r1_coc01_non_adjacent_consent_restriction() -> None:
    """docs/m3/14 §6.1 — m3b-service-01-c14 (and fresh
    m3b-r1-service-01-c14, m3b-r1-distribution-01-c18): "Neither
    Party may assign ... without the other Party's written
    consent" states a restriction even though "without" and
    "consent" are not adjacent — the prohibition ("Neither")
    gates the consent mention. CoC-01 must abstain."""
    result = _run(
        [
            _clause(
                "assignment",
                "Neither Party may assign its rights or duties under this "
                "Agreement to any other person without the other Party's "
                "written consent.",
            )
        ]
    )
    assert "m3b-change_of_control-01" not in _rule_ids(result)
    # Guard: permission to assign "without the consent" with NO
    # prohibition marker is still unrestricted — CoC-01 must fire
    # (m3b-nda-01-c14, fresh m3b-r1-nda-01-c14).
    result = _run(
        [
            _clause(
                "assignment",
                "Either Party may assign its rights and duties under this "
                "Agreement to any other person, and may do so without the "
                "consent of the other Party.",
            )
        ]
    )
    found = _candidates(result, "m3b-change_of_control-01")
    assert len(found) == 1 and found[0].severity == "high"
    # Guard: "without asking ... for consent" is permission, not
    # a restriction (m3b-saas-01-c15).
    result = _run(
        [
            _clause(
                "assignment",
                "Each Party may assign its rights and duties under this "
                "Agreement to any person without asking the other Party for "
                "consent.",
            )
        ]
    )
    assert len(_candidates(result, "m3b-change_of_control-01")) == 1


def test_r1_coc01_group_only_assignment_is_restricted() -> None:
    """docs/m3/14 §6.1 — m3b-franchise-01-c17: assignment permitted
    only to a company in the same group is a restricted assignment
    — CoC-01 must abstain."""
    result = _run(
        [
            _clause(
                "assignment",
                "The Franchisee may assign its rights under this Agreement "
                "to a company in the same group, provided it tells the "
                "Franchisor at least 30 days before the assignment takes "
                "effect.",
            )
        ]
    )
    assert "m3b-change_of_control-01" not in _rule_ids(result)


def test_r1_coc03_group_exception_notice_duty() -> None:
    """docs/m3/14 §6.1 — m3b-supply-01-c15 (and fresh
    m3b-r1-supply-01-c13, m3b-r1-distribution-01-c17): a group-
    company exception with NO notice duty is a CoC-03 positive
    ("company in the same group" is group vocabulary; "need not
    tell" is a negated duty, not a duty)."""
    result = _run(
        [
            _clause(
                "assignment",
                "Neither Party may assign its rights or duties under this "
                "Agreement without the other Party's written consent, except "
                "that the Supplier may assign to a company in the same group.",
            )
        ]
    )
    found = _candidates(result, "m3b-change_of_control-03")
    assert len(found) == 1 and found[0].severity == "low"
    assert "m3b-change_of_control-01" not in _rule_ids(result)
    result = _run(
        [
            _clause(
                "assignment",
                "Neither party may assign its rights under this agreement "
                "without the other party's written consent, except that the "
                "Customer may assign its rights to a company in the same "
                "group, and need not tell the Supplier.",
            )
        ]
    )
    assert len(_candidates(result, "m3b-change_of_control-03")) == 1
    # Negatives: a stated notice duty defeats CoC-03 — "tells"
    # (fresh m3b-r1-saas-01-c18, m3b-r1-franchise-01-c22) and
    # "gives ... written notice" (m3b-supply-01-c21) both count.
    result = _run(
        [
            _clause(
                "assignment",
                "Neither party may assign its rights under this agreement "
                "without the other party's written consent, except that the "
                "Customer may assign its rights to a company in the same "
                "group if it tells the Provider at least 30 days before.",
            )
        ]
    )
    assert "m3b-change_of_control-03" not in _rule_ids(result)
    result = _run(
        [
            _clause(
                "assignment",
                "Neither Party may assign its rights or duties under this "
                "Agreement without the other Party's written consent, except "
                "that the Supplier may assign to a company in the same group, "
                "provided it gives the Customer 30 days' written notice "
                "before the assignment.",
            )
        ]
    )
    assert "m3b-change_of_control-03" not in _rule_ids(result)


def test_r1_is02_cross_ref_in_cap_clause_abstains() -> None:
    """docs/m3/14 §6.1 — m3b-saas-01-c05/c06: the liability-cap
    clause itself states the link ("The cap in this Clause 4.1
    applies to the indemnity in Clause 5.1"), so the indemnity
    IS capped by cross-reference and IS-02 must abstain — the
    link may be stated in either clause."""
    result = _run(
        [
            _clause(
                "liability_cap",
                "Neither Party's total liability under this Agreement shall "
                "exceed SGD 120,000. The cap in this Clause 4.1 applies to "
                "the indemnity in Clause 5.1.",
                number="4.1",
            ),
            _clause(
                "indemnity",
                "The Provider shall indemnify the Customer against all "
                "losses arising from a third-party claim that the Software "
                "infringes that party's rights, provided the Customer tells "
                "the Provider promptly and lets the Provider control the "
                "defence.",
                number="5.1",
            ),
        ]
    )
    assert "m3b-indemnity_scope-02" not in _rule_ids(result)
    # Negative: no cross-reference in either direction — IS-02
    # still fires (fresh m3b-r1-nda-01-r09 / m3b-r1-supply-01-r06
    # shape: indemnity with no cap pattern and no link).
    result = _run(
        [
            _clause(
                "liability_cap",
                "Neither party is liable for any loss under this agreement, "
                "and neither party is liable for any loss of profits.",
            ),
            _clause(
                "indemnity",
                "The Supplier shall indemnify the Customer against any and "
                "all losses, howsoever arising, from the Customer's use of "
                "the Products.",
            ),
        ]
    )
    found = _candidates(result, "m3b-indemnity_scope-02")
    assert len(found) == 1 and found[0].severity == "high"


def test_r1_ip03_statements_not_party_count() -> None:
    """docs/m3/14 §6.2 — fresh m3b-r1-supply-01-c08: one ownership
    statement ("packing designs ... belong to the Customer") plus
    a different work ("keeps ownership of its earlier templates")
    is NOT a conflict — IP-03 compares the WORK owned, not the
    parties named. The same-clause branch is strict: no
    party-count fallback."""
    result = _run(
        [
            _clause(
                "ip",
                "All packing designs made under this agreement belong to "
                "the Customer once paid for. The Supplier keeps ownership "
                "of its earlier templates and gives the Customer a licence "
                "to use them for the Customer's own business.",
            )
        ]
    )
    assert "m3b-ip_ownership-03" not in _rule_ids(result)
    # A denial is not a second ownership statement (fresh
    # m3b-r1-supply-01-c10 as a single clause: "belong to the
    # Customer, and the Supplier has no right in them").
    result = _run(
        [
            _clause(
                "ip",
                "All delivery dockets made under this agreement belong to "
                "the Customer, and the Supplier has no right in them.",
            )
        ]
    )
    assert "m3b-ip_ownership-03" not in _rule_ids(result)
    # Genuine same-clause conflict still fires (m3b-supply-01-c13):
    # the same work ("packaging designs") belongs to the Customer
    # and is retained by the Supplier.
    result = _run(
        [
            _clause(
                "ip",
                "All packaging designs created under this Agreement shall "
                "belong to the Customer. The Supplier shall retain ownership "
                "of all packaging designs created under this Agreement, and "
                "the Customer shall have no right in them.",
            )
        ]
    )
    found = _candidates(result, "m3b-ip_ownership-03")
    assert len(found) == 1 and found[0].severity == "high"
    assert len(found[0].evidence) == 1


def test_r1_ip03_cross_clause_head_noun_conflict() -> None:
    """docs/m3/14 §6.2 — fresh m3b-r1-supply-01-r08: two clauses
    giving the SAME work ("delivery dockets") to different parties
    conflict; two clauses giving DIFFERENT works ("packing
    designs" vs "earlier templates") do not."""
    result = _run(
        [
            _clause(
                "ip",
                "All delivery dockets made under this agreement belong to "
                "the Supplier as soon as they are made.",
            ),
            _clause(
                "ip",
                "All delivery dockets made under this agreement belong to "
                "the Customer, and the Supplier has no right in them.",
            ),
        ]
    )
    found = _candidates(result, "m3b-ip_ownership-03")
    assert len(found) == 1 and found[0].severity == "high"
    assert len(found[0].evidence) == 2
    result = _run(
        [
            _clause(
                "ip",
                "All packing designs made under this agreement belong to "
                "the Customer once paid for.",
            ),
            _clause(
                "ip",
                "The Supplier keeps ownership of its earlier templates and "
                "gives the Customer a licence to use them for the "
                "Customer's own business.",
            ),
        ]
    )
    assert "m3b-ip_ownership-03" not in _rule_ids(result)
    # Grant/retain conflict across clauses (docs/m3/14 §6.2.10,
    # m3b-service-02-r11 shape): "grants the Customer ownership
    # of the maintenance reports" vs "retain ownership of the
    # same reports".
    result = _run(
        [
            _clause(
                "ip",
                "The Supplier grants the Customer ownership of the maintenance reports.",
            ),
            _clause(
                "ip",
                "The Supplier shall retain ownership of the same reports.",
            ),
        ]
    )
    found = _candidates(result, "m3b-ip_ownership-03")
    assert len(found) == 1 and found[0].severity == "high"


def test_r1_ip01_keeps_ownership_is_pre_existing() -> None:
    """docs/m3/14 §6.2 — fresh m3b-r1-supply-01-c08: "keeps
    ownership of its earlier templates" states the
    pre-existing-material pattern (as "retains ownership"
    already does), so IP-01 must not fire on the clause."""
    result = _run(
        [
            _clause(
                "ip",
                "All packing designs made under this agreement belong to "
                "the Customer once paid for. The Supplier keeps ownership "
                "of its earlier templates and gives the Customer a licence "
                "to use them for the Customer's own business.",
            )
        ]
    )
    assert "m3b-ip_ownership-01" not in _rule_ids(result)


def test_r1_is01_quoted_broad_trigger_fires() -> None:
    """docs/m3/14 §6.2 (P2-12, documented limitation, no code
    change): the quoted wording "any and all losses, howsoever
    arising" ALREADY matches the broad-trigger vocabulary ("any
    and all losses" and "howsoever arising" are both listed), so
    IS-01 fires on it. DEV has no IS-01 false negative, so no
    vocabulary change is safely derivable — see docs/m3/17."""
    result = _run(
        [
            _clause(
                "indemnity",
                "The Supplier shall indemnify the Customer against any and "
                "all losses, howsoever arising, from the Customer's use of "
                "the Products.",
            )
        ]
    )
    found = _candidates(result, "m3b-indemnity_scope-01")
    assert len(found) == 1 and found[0].severity == "high"


# ---------------------------------------------------------------------------
# M3-C-R3 workstream C3 — CS-01 positive survival-evidence qualification
# (``m3b-rules-4``, founder decision F-17 Option A, docs/m3/43 §6.3/§10.5).
# A survival-labelled clause is a CS-01 partner candidate only when its
# own operative text states a survival obligation through one of three
# bounded per-sentence frames; when no candidate qualifies, CS-01
# abstains with the NEW reason ``A-08`` instead of emitting a finding
# with a wrong partner. All fixture text is invented for these tests
# (invented parties, no corpus clause text copied).
#
# Confirmation point 2 (decided from evidence, see the C3 report):
# the MINIMAL reading is implemented — the conf-only emission is
# PRESERVED when zero survival-labelled clauses exist (pinned by the
# pre-existing
# ``test_confidentiality_survival_01_fires_and_negative_with_survival_clause``
# positive fixture, which fires CS-01 with a confidentiality clause
# alone). ``A-08`` fires only when >= 1 survival-labelled clause
# exists and none qualifies. The uniform rule (abstain whenever no
# qualified partner exists) would break that pinned fixture and
# change behaviour beyond the defect, which is only about choosing
# among existing survival-labelled candidates. DEV numbers are
# identical either way (every DEV contract has a survival clause,
# and the single-clause key is independently emitted by CS-03).
#
# Red-green: the helper battery and the discriminating partner
# tests (decoy-last, decoy-only families, excluded/stale partner,
# heading-only) fail under ``m3b-rules-3`` code and pass under
# ``m3b-rules-4``. The preservation tests (single genuine partner,
# two genuine partners, wrong-type clauses, listing, cross-document
# / cross-tenant confinement) pin behaviour that is identical under
# both versions and pass under both; they are marked as such.
# ---------------------------------------------------------------------------

#: The new abstention reason (``m3b-rules-4``, 2026-11-23): no
#: survival-labelled clause states a survival obligation, so CS-01
#: has no defensible partner and abstains instead of emitting an
#: unsupported finding. Distinct from ``A-02`` (pattern-based
#: abstention on the primary clause) and ``A-07`` (version-mismatch
#: fail-closed check). Recorded in the abstention vocabulary test
#: below; docs/m3/07 §5.1 still lists A-01–A-07 and needs an A-08
#: row (coordinator follow-up, not a code change).
CS01_NO_QUALIFIED_PARTNER = "A-08"

_CS01 = "m3b-confidentiality_survival-01"


def _cs01_partner_ids(result: Any) -> list:
    """Clause ids cited as the second (partner) evidence span of
    each CS-01 candidate, in candidate order. A conf-only
    candidate has exactly one span, so it contributes nothing."""
    out = []
    for cand in _candidates(result, _CS01):
        if len(cand.evidence) == 2:
            out.append(cand.evidence[1].clause_id)
    return out


def _cs01_conf_only(result: Any) -> list:
    """CS-01 candidates with a single (confidentiality-only) span."""
    return [c for c in _candidates(result, _CS01) if len(c.evidence) == 1]


# --- Helper battery: one case per docs/m3/43 §6.4 battery case (27). ---
# (case id, operative text, expected). The import is deferred so the
# red phase reports per-case errors (helper absent under v3) instead
# of a collection error for the whole file.

_CS01_HELPER_BATTERY: list[tuple[str, str, bool]] = [
    # Genuine survival obligations (7).
    (
        "G1-survive-termination",
        "The duties in Clause 3.1 shall survive termination of this Agreement.",
        True,
    ),
    (
        "G2-survive-plus-duration",
        "The duties in Clause 3.1 shall survive termination of this Agreement for three years.",
        True,
    ),
    (
        "G3-stay-in-force",
        "The duties in Clause 3.1 shall stay in force after this Agreement ends.",
        True,
    ),
    (
        "G4-continues-after",
        "The duty of confidence continues after termination of this Agreement.",
        True,
    ),
    (
        "G5-remain-in-effect",
        "The obligations in Clause 3.2 shall remain in effect after this Agreement expires.",
        True,
    ),
    (
        "G6-survive-plus-3-years",
        "The duties in Clause 3.1 shall survive for 3 years after this Agreement ends.",
        True,
    ),
    (
        "G7-remain-binding",
        "The duties in Clause 3.1 shall remain binding after the expiry of this Agreement.",
        True,
    ),
    # Duration wording only (3) — a duration states how long
    # something lasts, not that an obligation survives.
    (
        "D1-duration-only",
        "The Recipient shall keep the price lists to itself for 6 months "
        "after this Agreement ends.",
        False,
    ),
    (
        "D2-definition-duration",
        "'Survival Period' means the period of 2 years after this Agreement ends.",
        False,
    ),
    (
        "D3-duration-only-payment",
        "The payment duties apply for 12 months after this Agreement terminates.",
        False,
    ),
    # Entire-agreement language (3).
    (
        "E1-entire-agreement",
        "This Agreement is the entire agreement between the parties about its subject matter.",
        False,
    ),
    (
        "E2-supersedes-prior",
        "This Agreement supersedes all prior talks and agreements on that subject.",
        False,
    ),
    (
        "E3-whole-bargain",
        "The parties agree that this document alone records their bargain on its subject matter, "
        "and that no earlier understanding has effect.",
        False,
    ),
    # Mere mentions of survival (3). S-M3 is the known residual
    # (docs/m3/43 §6.4/§11 R1): the continues-after arm fires on a
    # listing sentence. Pinned as measured behaviour — the test
    # documents it, it does not assert it correct.
    (
        "M1-mention-survival-section",
        "Clause 13 (Survival) sets out the duties that apply after termination.",
        False,
    ),
    (
        "M2-mention-see-survival",
        "See the Survival section for the duties that apply after this Agreement ends.",
        False,
    ),
    (
        "M3-listing-sentence-RESIDUAL",
        "The Survival section lists the clauses that continue after the end of the term.",
        True,
    ),
    # Definitions (2). S-F2: the defined-term guard.
    (
        "F1-definition-surviving-obligations",
        "'Surviving Obligations' means Clauses 2, 5 and 9.",
        False,
    ),
    (
        "F2-definition-survival-period",
        "'Survival Period' means the period of 2 years after this Agreement ends.",
        False,
    ),
    # Exceptions / non-survival (4). S-X2: negation 31 chars
    # before the frame (the 40-char window, widened from 20).
    ("X1-do-not-survive", "Clauses 5 and 7 do not survive termination of this Agreement.", False),
    (
        "X2-no-duty-shall-survive",
        "No duty under this clause shall survive the expiry of this Agreement.",
        False,
    ),
    ("X3-does-not-apply", "This clause does not apply after termination of this Agreement.", False),
    (
        "X4-does-not-continue",
        "This duty does not continue after termination of this Agreement.",
        False,
    ),
    # Cross-references (2).
    (
        "C1-as-stated-in-clause",
        "As stated in Clause 13, the duties in Clause 3.1 apply after this Agreement ends.",
        False,
    ),
    (
        "C2-subject-to-clause",
        "Subject to Clause 13, the parties' duties are as stated there.",
        False,
    ),
    # Term clauses, data protection (3).
    (
        "T1-term-end-date",
        "This Agreement ends on 31 December 2027, unless ended earlier by notice.",
        False,
    ),
    (
        "T2-data-protection",
        "The Supplier shall protect personal data under the data-protection laws.",
        False,
    ),
    (
        "T3-termination-notice",
        "Either party may end this Agreement by giving 30 days' written notice.",
        False,
    ),
]


@pytest.mark.parametrize(
    "case_id,text,expected",
    _CS01_HELPER_BATTERY,
    ids=[case_id for case_id, _, _ in _CS01_HELPER_BATTERY],
)
def test_cs01_positive_survival_evidence_battery(case_id: str, text: str, expected: bool) -> None:
    """docs/m3/43 §6.4: the 27-case qualification battery, one
    case per parametrize id. ``M3-listing-sentence-RESIDUAL`` is
    the known S-M3 residual (expected True = measured behaviour,
    not asserted correct)."""
    from app.services.risk_rules import _has_positive_survival_evidence

    assert _has_positive_survival_evidence(text) is expected, case_id


# --- CS-01 partner tests: invented parties/documents. ---
# Confidentiality clause (no survival pattern in its own text, so
# CS-01 reaches partner selection): the Recipient keeps the
# Discloser's confidential information secret.

_CONF_TEXT = "The Recipient shall keep the Discloser's confidential information secret."


def _conf(number: str | None = None, ordinal: int = 1) -> Any:
    return _clause("confidentiality", _CONF_TEXT, number=number, ordinal=ordinal)


def _surv(text: str, **kwargs: Any) -> Any:
    return _clause("survival", text, **kwargs)


def test_cs01_p1_one_conf_one_genuine_survival() -> None:
    """§7.1 family 1 (preservation: passes under v3 and v4) — one
    confidentiality clause + one genuine survival clause: the
    partner is that clause, severity medium, two spans."""
    genuine = _surv(
        "The obligations in Clause 3.1 and Clause 3.4 shall remain in force "
        "after this Agreement ends, and shall bind the parties for the "
        "periods stated in those provisions.",
        number="13.1",
        ordinal=2,
    )
    result = _run([_conf(number="2"), genuine])
    found = _candidates(result, _CS01)
    assert len(found) == 1 and found[0].severity == "medium"
    assert _cs01_partner_ids(result) == [genuine.id]
    assert len(found[0].evidence) == 2


def test_cs01_p2_numbered_true_survival_plus_inherited_decoy_last() -> None:
    """§7.1 family 2 (DISCRIMINATING: fails under v3 — partner is
    the decoy 13.2 — passes under v4) — numbered contract: the
    genuine survival clause comes first, the entire-agreement
    decoy (inherited ``survival`` label, no survival frame) comes
    last. The fix is by content, not position: partner is 13.1."""
    genuine = _surv(
        "The obligations in Clause 3.1 and Clause 3.4 shall remain in force "
        "after this Agreement ends, and shall bind the parties for the "
        "periods stated in those provisions.",
        number="13.1",
        ordinal=2,
    )
    decoy = _surv(
        "This Agreement is the entire agreement between the parties about "
        "its subject matter. It supersedes all prior talks and agreements "
        "on that subject.",
        number="13.2",
        ordinal=3,
    )
    result = _run([_conf(number="2"), genuine, decoy])
    found = _candidates(result, _CS01)
    assert len(found) == 1
    assert _cs01_partner_ids(result) == [genuine.id]


def test_cs01_p2b_decoy_first_proves_fix_is_not_positional() -> None:
    """§7.1 family 2, decoy-first variant (preservation under v3
    — it passes there by last-wins luck — and a guard against
    approach (A): a first-wins implementation, rejected in
    docs/m3/43 §4, would pair with the decoy here. Under v4 the
    content test decides) — the decoy precedes the genuine
    survival clause: partner is still the genuine clause."""
    decoy = _surv(
        "This Agreement is the entire agreement between the parties about "
        "its subject matter. It supersedes all prior talks and agreements "
        "on that subject.",
        number="13.1",
        ordinal=2,
    )
    genuine = _surv(
        "The obligations in Clause 3.1 shall stay in force after this Agreement ends.",
        number="13.2",
        ordinal=3,
    )
    result = _run([_conf(number="2"), decoy, genuine])
    found = _candidates(result, _CS01)
    assert len(found) == 1
    assert _cs01_partner_ids(result) == [genuine.id]


def test_cs01_p3_two_genuine_survival_clauses_last_wins() -> None:
    """§7.1 family 3 (preservation: passes under v3 and v4) — two
    genuine survival clauses with distinguishable scope: last
    among qualified wins, preserving CS-01's ordering convention."""
    first = _surv(
        "The duties in Clause 3.1 shall survive termination of this Agreement.",
        number="13.1",
        ordinal=2,
    )
    second = _surv(
        "The duties in Clause 5.2 shall stay in force after this Agreement ends.",
        number="13.2",
        ordinal=3,
    )
    result = _run([_conf(number="2"), first, second])
    found = _candidates(result, _CS01)
    assert len(found) == 1
    assert _cs01_partner_ids(result) == [second.id]


def test_cs01_p4_survival_in_alternative_drafting_language() -> None:
    """§7.1 family 4 (preservation: passes under v3 and v4) —
    survival stated in the continues-after drafting, not the
    stay-in-force drafting: the clause qualifies (F2 arm)."""
    genuine = _surv(
        "The duty of confidence continues after termination of this Agreement.",
        ordinal=2,
    )
    result = _run([_conf(), genuine])
    found = _candidates(result, _CS01)
    assert len(found) == 1
    assert _cs01_partner_ids(result) == [genuine.id]


def test_cs01_p5_surviving_duty_split_across_sentences() -> None:
    """§7.1 family 5 (preservation: passes under v3 and v4) — the
    surviving duty is named in one sentence and the survival
    frame sits in the next sentence of the same clause: the
    per-sentence test qualifies the clause."""
    genuine = _surv(
        "The duties in Clause 3.1 are the surviving duties. They shall stay "
        "in force after this Agreement ends.",
        ordinal=2,
    )
    result = _run([_conf(), genuine])
    found = _candidates(result, _CS01)
    assert len(found) == 1
    assert _cs01_partner_ids(result) == [genuine.id]


def test_cs01_p6_survival_referring_to_termination_or_expiry() -> None:
    """§7.1 family 6 (preservation: passes under v3 and v4) —
    survival referring to expiry: the remain-binding frame (F3)
    qualifies."""
    genuine = _surv(
        "The duties in Clause 3.1 shall remain binding after the expiry of this Agreement.",
        ordinal=2,
    )
    result = _run([_conf(), genuine])
    found = _candidates(result, _CS01)
    assert len(found) == 1
    assert _cs01_partner_ids(result) == [genuine.id]


def test_cs01_p7_unnumbered_document_single_partner() -> None:
    """§7.1 family 7 (preservation: passes under v3 and v4) —
    unnumbered document: one genuine survival clause, no clause
    numbers anywhere; partner is that clause."""
    genuine = _surv(
        "The confidentiality duties set out above shall stay in force after "
        "this Agreement ends, and shall bind the parties for the periods "
        "stated in those provisions.",
        heading="SURVIVAL AND GENERAL",
        ordinal=2,
    )
    result = _run([_conf(ordinal=1), genuine])
    found = _candidates(result, _CS01)
    assert len(found) == 1
    assert _cs01_partner_ids(result) == [genuine.id]


def test_cs01_p8_multiple_sections_unrelated_survival_provisions() -> None:
    """§7.1 family 8 (preservation: passes under v3 and v4) —
    multiple sections carry unrelated survival provisions (a
    confidentiality survival and an indemnity survival): both
    qualify, last among qualified wins."""
    conf_survival = _surv(
        "The duties in Clause 3.1 shall survive termination of this Agreement.",
        number="2.1",
        ordinal=2,
    )
    indemnity_survival = _surv(
        "The indemnity duties in Clause 9.2 shall stay in force after this Agreement ends.",
        number="9.1",
        ordinal=3,
    )
    result = _run([_conf(number="2"), conf_survival, indemnity_survival])
    found = _candidates(result, _CS01)
    assert len(found) == 1
    assert _cs01_partner_ids(result) == [indemnity_survival.id]


def test_cs01_n1_entire_agreement_inheriting_survival_abstains() -> None:
    """§7.2 family 1 (DISCRIMINATING: fails under v3 — emits with
    the decoy as partner — passes under v4) — the only
    survival-labelled clause is an entire-agreement clause: no
    qualified partner, so CS-01 abstains ``A-08`` and emits
    nothing."""
    decoy = _surv(
        "This Agreement is the entire agreement between the parties about "
        "its subject matter. It supersedes all prior talks and agreements "
        "on that subject.",
        number="13.2",
        ordinal=2,
    )
    result = _run([_conf(number="2"), decoy])
    assert _candidates(result, _CS01) == []
    assert _abstention_reasons(result, _CS01) == {CS01_NO_QUALIFIED_PARTNER}


def test_cs01_n2_definition_with_survival_vocabulary_abstains() -> None:
    """§7.2 family 2 (DISCRIMINATING) — the only survival-labelled
    clause is a definition using survival vocabulary: the
    defined-term guard rejects it; ``A-08``, no candidate."""
    definition = _surv(
        "'Surviving Obligations' means Clauses 2, 5 and 9.",
        ordinal=2,
    )
    result = _run([_conf(), definition])
    assert _candidates(result, _CS01) == []
    assert _abstention_reasons(result, _CS01) == {CS01_NO_QUALIFIED_PARTNER}


def test_cs01_n3_termination_clause_mentioning_duration_abstains() -> None:
    """§7.2 family 3 (DISCRIMINATING) — the only survival-labelled
    clause is a termination clause mentioning a duration: duration
    wording alone is not qualifying evidence; ``A-08``."""
    termination = _surv(
        "Either party may end this Agreement by giving 30 days' written "
        "notice. The notice period runs for 30 days after notice is given.",
        ordinal=2,
    )
    result = _run([_conf(), termination])
    assert _candidates(result, _CS01) == []
    assert _abstention_reasons(result, _CS01) == {CS01_NO_QUALIFIED_PARTNER}


def test_cs01_n4_notice_clause_with_time_period_abstains() -> None:
    """§7.2 family 4 (DISCRIMINATING) — the only survival-labelled
    clause is a notice clause carrying a time period: no survival
    frame; ``A-08``."""
    notice = _surv(
        "A notice is deemed received 45 days after sending. Notices must be given in writing.",
        ordinal=2,
    )
    result = _run([_conf(), notice])
    assert _candidates(result, _CS01) == []
    assert _abstention_reasons(result, _CS01) == {CS01_NO_QUALIFIED_PARTNER}


def test_cs01_n5_liability_clause_with_survival_reference_not_a_partner() -> None:
    """§7.2 family 5 (preservation: passes under v3 and v4) — a
    liability clause mentions survival (noun only) but is labelled
    ``liability``, not ``survival``: it never enters partner
    selection. With zero survival-labelled clauses the conf-only
    emission is preserved (confirmation point 2, minimal reading);
    the liability clause is cited nowhere."""
    liability = _clause(
        "liability",
        "Any claim under this clause is subject to the Survival section of this Agreement.",
        ordinal=2,
    )
    result = _run([_conf(), liability])
    conf_only = _cs01_conf_only(result)
    assert len(conf_only) == 1
    assert _cs01_partner_ids(result) == []
    assert all(ev.clause_id != liability.id for cand in result.candidates for ev in cand.evidence)


def test_cs01_n6_indemnity_clause_stating_liabilities_survive_not_a_partner() -> None:
    """§7.2 family 6 (preservation: passes under v3 and v4) — an
    indemnity clause states that its liabilities survive, but it
    is labelled ``indemnity``, not ``survival``: it never enters
    partner selection. Conf-only emission preserved; the indemnity
    clause is cited nowhere as a CS-01 partner."""
    indemnity = _clause(
        "indemnity",
        "The Supplier's liabilities under this clause shall survive termination of this Agreement.",
        ordinal=2,
    )
    result = _run([_conf(), indemnity])
    conf_only = _cs01_conf_only(result)
    assert len(conf_only) == 1
    assert _cs01_partner_ids(result) == []
    assert all(
        ev.clause_id != indemnity.id for cand in _candidates(result, _CS01) for ev in cand.evidence
    )


def test_cs01_n7_clause_with_no_operative_survival_duty_abstains() -> None:
    """§7.2 family 7 (DISCRIMINATING) — a survival-labelled clause
    with no operative survival duty: ``A-08``, no candidate."""
    empty = _surv(
        "This clause records the parties' general duties under this Agreement.",
        ordinal=2,
    )
    result = _run([_conf(), empty])
    assert _candidates(result, _CS01) == []
    assert _abstention_reasons(result, _CS01) == {CS01_NO_QUALIFIED_PARTNER}


def test_cs01_n8_exception_without_affirmative_duty_abstains() -> None:
    """§7.2 family 8 (DISCRIMINATING) — a survival-labelled clause
    stating an exception, not an affirmative duty: the negation
    guard rejects it; ``A-08``."""
    exception = _surv(
        "Clauses 5 and 7 do not survive termination of this Agreement.",
        ordinal=2,
    )
    result = _run([_conf(), exception])
    assert _candidates(result, _CS01) == []
    assert _abstention_reasons(result, _CS01) == {CS01_NO_QUALIFIED_PARTNER}


def test_cs01_n9_unsupported_cross_reference_abstains() -> None:
    """§7.2 family 9 (DISCRIMINATING) — a survival-labelled clause
    that only cross-refers, with no survival frame of its own:
    ``A-08``."""
    xref = _surv(
        "As stated in Clause 13, the duties in Clause 3.1 apply after this Agreement ends.",
        ordinal=2,
    )
    result = _run([_conf(), xref])
    assert _candidates(result, _CS01) == []
    assert _abstention_reasons(result, _CS01) == {CS01_NO_QUALIFIED_PARTNER}


def test_cs01_n10_identical_text_different_offsets_last_wins() -> None:
    """§7.2 family 10 (preservation: passes under v3 and v4) —
    two survival-labelled clauses with IDENTICAL qualifying text
    but different source offsets: selection is deterministic and
    by identity, not by text — last wins, and the partner is the
    later clause exactly."""
    text = "The duties in Clause 3.1 shall survive termination of this Agreement."
    first = _surv(text, ordinal=2)
    second = _surv(text, ordinal=3)
    assert first.id != second.id
    assert first.start_char != second.start_char
    result = _run([_conf(), first, second])
    found = _candidates(result, _CS01)
    assert len(found) == 1
    assert _cs01_partner_ids(result) == [second.id]


def test_cs01_n11_stale_source_clause_never_cited_as_partner() -> None:
    """§7.2 family 11 (DISCRIMINATING: fails under v3 — emits a
    conf-only candidate — passes under v4) — the only
    survival-labelled clause states survival but is excluded
    (low confidence, X-02): the engine-level analogue of a stale
    / superseded row is an excluded row, and an excluded row can
    never be cited as the partner. ``A-08``, no candidate."""
    stale = _surv(
        "The duties in Clause 3.1 shall survive termination of this Agreement.",
        confidence="low",
        ordinal=2,
    )
    result = _run([_conf(), stale])
    assert _candidates(result, _CS01) == []
    assert _abstention_reasons(result, _CS01) == {CS01_NO_QUALIFIED_PARTNER}
    assert all(ev.clause_id != stale.id for cand in result.candidates for ev in cand.evidence)


def test_cs01_n12_cross_document_clause_never_cited_as_partner() -> None:
    """§7.2 family 12 (preservation: passes under v3 and v4) —
    partner selection is confined to the clause list passed for
    this document version: a genuine survival clause belonging
    to another document is never an input, so it can never be
    cited. Each run cites only its own document's partner (and
    no global state leaks between runs)."""
    doc_a_conf = _conf(ordinal=1)
    doc_a_surv = _surv(
        "The duties in Clause 3.1 shall stay in force after this Agreement ends.",
        ordinal=2,
    )
    doc_b_surv = _surv(
        "The duties in Clause 7.2 shall survive termination of this Agreement.",
        ordinal=2,
    )
    result_a = _run([doc_a_conf, doc_a_surv])
    assert _cs01_partner_ids(result_a) == [doc_a_surv.id]
    result_b = _run([_conf(ordinal=1), doc_b_surv])
    assert _cs01_partner_ids(result_b) == [doc_b_surv.id]
    assert doc_a_surv.id not in _cs01_partner_ids(result_b)
    assert doc_b_surv.id not in _cs01_partner_ids(result_a)


def test_cs01_n13_cross_tenant_clause_never_cited_as_partner() -> None:
    """§7.2 family 13 (preservation: passes under v3 and v4) —
    same input confinement as family 12, tenant-flavoured: two
    separate evaluations (one per tenant's clause set) each cite
    only their own survival clause. DB-level tenant isolation is
    covered by the gate's ``test_m3c_r3_cross_tenant_isolated``
    scenario; this pins the engine-level boundary."""
    tenant_a_conf = _conf(ordinal=1)
    tenant_a_surv = _surv(
        "The duties in Clause 3.1 shall survive termination of this Agreement.",
        ordinal=2,
    )
    tenant_b_surv = _surv(
        "The duties in Clause 4.4 shall stay in force after this Agreement ends.",
        ordinal=2,
    )
    result_a = _run([tenant_a_conf, tenant_a_surv])
    assert _cs01_partner_ids(result_a) == [tenant_a_surv.id]
    result_b = _run([_conf(ordinal=1), tenant_b_surv])
    assert _cs01_partner_ids(result_b) == [tenant_b_surv.id]
    assert tenant_a_surv.id not in _cs01_partner_ids(result_b)
    assert tenant_b_surv.id not in _cs01_partner_ids(result_a)


def test_cs01_heading_only_survival_signal_does_not_qualify() -> None:
    """docs/m3/43 §10.5.1 (DISCRIMINATING: fails under v3 — emits
    with the heading-only clause as partner — passes under v4) —
    a clause whose ONLY survival signal is its heading
    (``Survival``, a genuine title, stripped by ``_operative_text``)
    does not qualify: ``A-08``, no candidate."""
    heading_only = _surv(
        "This clause records the parties' general duties under this Agreement.",
        heading="Survival",
        ordinal=2,
    )
    result = _run([_conf(), heading_only])
    assert _candidates(result, _CS01) == []
    assert _abstention_reasons(result, _CS01) == {CS01_NO_QUALIFIED_PARTNER}


def test_cs01_listing_survival_clause_still_abstains_a02() -> None:
    """docs/m3/43 §10.5.2 (preservation: passes under v3 and v4) —
    the cross-reference listing loop is unchanged: a genuine
    survival clause that lists the confidentiality clause still
    abstains ``A-02`` (listing takes precedence over
    qualification)."""
    listing = _surv(
        "The duties in Clause 2 shall survive termination of this agreement.",
        ordinal=2,
    )
    result = _run([_conf(number="2"), listing])
    assert _candidates(result, _CS01) == []
    assert _abstention_reasons(result, _CS01) == {"A-02"}


def test_cs01_genuine_inherited_partner_qualifies() -> None:
    """docs/m3/43 §10.5.2 (preservation: passes under v3 and v4) —
    the case approach (B) would get wrong: a survival sub-clause
    whose label comes from inheritance (medium confidence, child
    of a section clause) but whose own text states survival
    qualifies on its text and is selected as the partner."""
    parent = _clause(
        "other",
        "General provisions.",
        number="13",
        ordinal=2,
    )
    inherited = _surv(
        "The duties in Clause 3.1 shall survive termination of this Agreement.",
        confidence="medium",
        parent_id=parent.id,
        number="13.1",
        ordinal=3,
    )
    result = _run([_conf(number="2"), parent, inherited])
    found = _candidates(result, _CS01)
    assert len(found) == 1
    assert _cs01_partner_ids(result) == [inherited.id]


def test_cs01_cp2_no_survival_clause_preserves_conf_only_emission() -> None:
    """Confirmation point 2, minimal reading (preservation: passes
    under v3 and v4) — with ZERO survival-labelled clauses, CS-01
    still emits the conf-only candidate and records NO ``A-08``
    abstention. ``A-08`` fires only when >= 1 survival-labelled
    clause exists and none qualifies (see N1–N4, N7–N9, N11).
    This is the existing pinned behaviour of
    ``test_confidentiality_survival_01_fires_and_negative_with_survival_clause``,
    restated here so the CP2 decision is itself tested."""
    result = _run([_conf()])
    conf_only = _cs01_conf_only(result)
    assert len(conf_only) == 1 and conf_only[0].severity == "medium"
    assert CS01_NO_QUALIFIED_PARTNER not in _abstention_reasons(result, _CS01)


def test_cs01_abstention_reason_a08_is_a_known_code() -> None:
    """The new ``A-08`` reason must be admitted by the abstention
    vocabulary: run the positive fixtures plus a decoy-only CS-01
    document and assert every recorded reason is known."""
    clauses: list[Any] = []
    for fixture in POSITIVE_FIXTURES.values():
        clauses.extend(fixture)
    clauses.append(_conf(number="2", ordinal=500))
    clauses.append(
        _surv(
            "This Agreement is the entire agreement between the parties about its subject matter.",
            number="13.2",
            ordinal=501,
        )
    )
    result = _run(clauses)
    known = {
        "A-01/X-01",
        "A-01/X-02",
        "A-01/X-03",
        "A-01/X-07",
        "A-01/X-08",
        "A-01/X-09",
        "A-02",
        "A-03",
        "A-04",
        "A-05",
        "A-06",
        "A-07",
        # M3-C-R3 workstream C3 (``m3b-rules-4``, 2026-11-23): no
        # survival-labelled clause states a survival obligation.
        "A-08",
    }
    for abstention in result.abstentions:
        assert abstention.reason in known, abstention.reason
    assert CS01_NO_QUALIFIED_PARTNER in {a.reason for a in result.abstentions if a.rule_id == _CS01}
