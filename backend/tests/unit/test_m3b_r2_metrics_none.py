"""Unit tests: ``dedup_emitted`` tolerates ``None`` clause ids (M3-B-R2).

A live segment whose ``(start_char, end_char)`` matches no manifest
clause maps to ``None`` via ``_manifest_id_for_span`` in
``test_m3b_r2_eval.py`` — deliberately, so the emitted key can never
match gold and is attributed as an upstream-boundary error, not a rule
match. ``dedup_emitted`` sorted clause-id sets with plain ``sorted``,
which raises ``TypeError: '<' not supported between instances of 'str'
and 'NoneType'`` on such a set and broke the R2 DEV end-to-end test.

These tests pin the fix: ``None`` ids sort deterministically (``None``
first), are preserved in the emitted key (never dropped), and a
``None``-bearing key still counts as a false positive against gold —
never a match. Pure-function tests only: no database, no I/O.
"""

from tests.evaluation.m3b_r2_metrics import (
    GoldKey,
    dedup_emitted,
    match_emitted_to_gold,
)


def test_dedup_emitted_tolerates_none_clause_id() -> None:
    """A ``None``-bearing clause set dedups instead of raising TypeError."""
    keys = dedup_emitted(
        [
            ("payment_terms", frozenset({"c-1", None}), "m3b-payment_terms-01", "high"),
        ]
    )
    assert len(keys) == 1
    assert keys[0].category == "payment_terms"
    # The None is preserved: it must stay in the key so the key can
    # never match gold and is attributed as an upstream-boundary miss.
    assert keys[0].clause_ids == frozenset({"c-1", None})
    assert keys[0].rule_ids == ("m3b-payment_terms-01",)
    assert keys[0].severities == ("high",)


def test_dedup_emitted_none_sorts_first_deterministically() -> None:
    """Ordering is deterministic with None ids: None first, then ids."""
    keys = dedup_emitted(
        [
            ("payment_terms", frozenset({"c-2"}), "m3b-payment_terms-01", "high"),
            ("payment_terms", frozenset({"c-1", None}), "m3b-payment_terms-01", "high"),
            ("payment_terms", frozenset({None}), "m3b-payment_terms-02", "medium"),
            ("liability_cap", frozenset({"c-9"}), "m3b-liability_cap-01", "low"),
        ]
    )
    assert [(k.category, k.clause_ids) for k in keys] == [
        ("liability_cap", frozenset({"c-9"})),
        ("payment_terms", frozenset({None})),
        ("payment_terms", frozenset({"c-1", None})),
        ("payment_terms", frozenset({"c-2"})),
    ]
    # Same input in a different order gives the same output.
    shuffled = dedup_emitted(
        [
            ("payment_terms", frozenset({"c-2"}), "m3b-payment_terms-01", "high"),
            ("liability_cap", frozenset({"c-9"}), "m3b-liability_cap-01", "low"),
            ("payment_terms", frozenset({None}), "m3b-payment_terms-02", "medium"),
            ("payment_terms", frozenset({"c-1", None}), "m3b-payment_terms-01", "high"),
        ]
    )
    assert shuffled == keys


def test_dedup_emitted_none_only_set() -> None:
    """A clause set of only None dedups to a single key."""
    keys = dedup_emitted(
        [
            ("termination", frozenset({None}), "m3b-termination-01", "high"),
            ("termination", frozenset({None}), "m3b-termination-02", "medium"),
        ]
    )
    assert len(keys) == 1
    assert keys[0].clause_ids == frozenset({None})
    assert keys[0].rule_ids == ("m3b-termination-01", "m3b-termination-02")
    assert keys[0].severities == ("high", "medium")


def test_none_bearing_key_never_matches_gold() -> None:
    """A None-bearing emitted key is a false positive, not a match."""
    emitted = dedup_emitted(
        [
            ("payment_terms", frozenset({"c-1", None}), "m3b-payment_terms-01", "high"),
            ("payment_terms", frozenset({"c-1"}), "m3b-payment_terms-01", "high"),
        ]
    )
    gold = [
        GoldKey(
            category="payment_terms",
            clause_ids=frozenset({"c-1"}),
            severity="high",
            annotation_id="a-1",
        )
    ]
    match = match_emitted_to_gold(emitted, gold)
    assert len(match.tp_keys) == 1
    assert len(match.fp_keys) == 1
    assert next(iter(match.fp_keys)).clause_ids == frozenset({"c-1", None})
    assert match.fn_keys == set()
