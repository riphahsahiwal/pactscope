"""Unit tests for the F-19 workstream B abstention-reporting helpers
(``tests.evaluation.m3b_metrics``): deterministic ordering of the
false-negative / false-positive lists and structured per-reason
abstention reporting.

Pure functions, no DB, no rule code, no fixtures: the helpers take
gold/emitted keys and abstention rows as plain data. The counting
semantics asserted here are the ones documented on
``tally_abstentions`` / ``build_abstention_report`` (design §5.1/§5.2):
each breakdown is a partition of the same ROW total, and a by-reason
count is a row count, not a distinct-clause count.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import pytest

from tests.evaluation.m3b_metrics import (
    EmittedKey,
    GoldKey,
    build_abstention_report,
    sorted_emitted_keys,
    sorted_gold_keys,
    tally_abstentions,
)


@dataclass(frozen=True)
class _Abstention:
    """Minimal ``RuleAbstention``-shaped row (reason + category)."""

    rule_id: str
    category: str
    reason: str


def _gold(category: str, clause_ids: Iterable[str], annotation: str) -> GoldKey:
    return GoldKey(
        category=category,
        clause_ids=frozenset(clause_ids),
        severity="medium",
        annotation_id=annotation,
    )


def test_sorted_gold_keys_is_order_independent() -> None:
    """Same FN keys in different set orders sort identically."""
    keys = {
        _gold("payment_terms", {"c9"}, "ann-9"),
        _gold("liability_cap", {"c2", "c1"}, "ann-1"),
        _gold("liability_cap", {"c1"}, "ann-2"),
    }
    first = sorted_gold_keys(keys)
    # Rebuild the same set in reverse insertion order.
    keys_reversed = {
        _gold("liability_cap", {"c1"}, "ann-2"),
        _gold("liability_cap", {"c2", "c1"}, "ann-1"),
        _gold("payment_terms", {"c9"}, "ann-9"),
    }
    assert sorted_gold_keys(keys_reversed) == first
    assert [(k.category, sorted(k.clause_ids), k.annotation_id) for k in first] == [
        ("liability_cap", ["c1"], "ann-2"),
        ("liability_cap", ["c1", "c2"], "ann-1"),
        ("payment_terms", ["c9"], "ann-9"),
    ]


def test_sorted_gold_keys_sorts_by_annotation_on_ties() -> None:
    """Two gold keys differing only by annotation id order by it."""
    keys = {
        _gold("indemnity_scope", {"c1"}, "ann-b"),
        _gold("indemnity_scope", {"c1"}, "ann-a"),
    }
    ordered = sorted_gold_keys(keys)
    assert [k.annotation_id for k in ordered] == ["ann-a", "ann-b"]


def test_sorted_emitted_keys_is_order_independent() -> None:
    """Same FP keys in different set orders sort identically."""
    keys = {
        EmittedKey("payment_terms", frozenset({"c9"}), ("m3b-payment_terms-01",), ("low",)),
        EmittedKey("liability_cap", frozenset({"c1"}), ("m3b-liability_cap-01",), ("medium",)),
    }
    assert sorted_emitted_keys(set(reversed(list(keys)))) == sorted_emitted_keys(keys)
    assert [k.category for k in sorted_emitted_keys(keys)] == [
        "liability_cap",
        "payment_terms",
    ]


def test_tally_abstentions_partitions_the_same_row_total() -> None:
    """by_reason and by_category each sum to the total row count."""
    records = [
        _Abstention("m3b-payment_terms-01", "payment_terms", "A-02"),
        _Abstention("m3b-payment_terms-02", "payment_terms", "A-02"),
        _Abstention("m3b-liability_cap-01", "liability_cap", "A-01/X-02"),
        _Abstention("m3b-liability_cap-04", "liability_cap", "A-01/X-08"),
        _Abstention("m3b-liability_cap-04", "liability_cap", "A-06"),
    ]
    tally = tally_abstentions(records)
    assert tally == {
        "by_reason": {"A-01/X-02": 1, "A-01/X-08": 1, "A-02": 2, "A-06": 1},
        "by_category": {"liability_cap": 3, "payment_terms": 2},
    }
    assert sum(tally["by_reason"].values()) == 5
    assert sum(tally["by_category"].values()) == 5


def test_tally_abstentions_accepts_tuples_and_counts_rows_not_clauses() -> None:
    """Tuple rows work; two rows for one clause count twice by reason."""
    # One (rule, clause) pair abstaining twice under two reasons is
    # two ROWS — the by-reason total is 2, not 1 distinct clause.
    records = [
        ("A-01/X-08", "liability_cap"),
        ("A-06", "liability_cap"),
    ]
    tally = tally_abstentions(records)
    assert tally["by_reason"] == {"A-01/X-08": 1, "A-06": 1}
    assert tally["by_category"] == {"liability_cap": 2}


def test_tally_abstentions_never_invents_absent_reasons() -> None:
    """Reasons with no rows (A-03/A-04/A-07) do not appear."""
    tally = tally_abstentions([("A-02", "payment_terms")])
    assert "A-03" not in tally["by_reason"]
    assert "A-04" not in tally["by_reason"]
    assert "A-07" not in tally["by_reason"]


def test_build_abstention_report_fields_and_reconciliation() -> None:
    """Report carries the grounded fields; totals must reconcile."""
    report = build_abstention_report(
        raw_candidates=12,
        emitted_findings=7,
        rejected_verification=1,
        abstention_records=[
            _Abstention("m3b-payment_terms-01", "payment_terms", "A-02"),
            _Abstention("m3b-liability_cap-01", "liability_cap", "A-01/X-02"),
        ],
        rule_version="m3b-rules-4",
        classifier_version="m2c-rules-7",
        analysis_run_ids=["run-b", "run-a"],
        source="persisted_outcomes",
        total_abstentions=2,
        attempted_candidates=13,
    )
    assert report == {
        "source": "persisted_outcomes",
        "raw_candidates": 12,
        "emitted_findings": 7,
        "abstentions": 2,
        "rejected_verification": 1,
        "abstentions_by_reason": {"A-01/X-02": 1, "A-02": 1},
        "abstentions_by_category": {"liability_cap": 1, "payment_terms": 1},
        "versions": {"rule_version": "m3b-rules-4", "classifier_version": "m2c-rules-7"},
        "analysis_run_ids": ["run-a", "run-b"],
        "attempted_candidates": 13,
    }


def test_build_abstention_report_rejects_mismatched_total() -> None:
    """A tally that disagrees with overall.abstentions fails loudly."""
    with pytest.raises(ValueError, match="reconciliation failed"):
        build_abstention_report(
            raw_candidates=3,
            emitted_findings=1,
            rejected_verification=0,
            abstention_records=[("A-02", "payment_terms")],
            rule_version="m3b-rules-4",
            classifier_version="m2c-rules-7",
            source="engine",
            total_abstentions=99,
        )


def test_build_abstention_report_gold_level_has_no_run_ids() -> None:
    """Gold level: engine source, empty run identity, no attempted field."""
    report = build_abstention_report(
        raw_candidates=5,
        emitted_findings=4,
        rejected_verification=0,
        abstention_records=[],
        rule_version="m3b-rules-4",
        classifier_version="m2c-rules-7",
        source="engine",
        total_abstentions=0,
    )
    assert report["analysis_run_ids"] == []
    assert report["abstentions"] == 0
    assert report["abstentions_by_reason"] == {}
    assert report["abstentions_by_category"] == {}
    assert "attempted_candidates" not in report
