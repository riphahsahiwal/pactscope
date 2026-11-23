"""Unit tests: ``dedup_emitted`` tolerates ``None`` clause ids (M3C-07).

The original M3-B helper (``tests.evaluation.m3b_metrics``) and the R1
copy (``tests.evaluation.m3b_r1_metrics``) both sorted clause-id sets
with plain ``sorted``, which raises ``TypeError: '<' not supported
between instances of 'str' and 'NoneType'`` on a mixed ``None``/string
set. Both harnesses feed such sets: a live segment whose
``(start_char, end_char)`` matches no manifest clause maps to ``None``
via ``_manifest_id_for_span`` in ``test_m3b_evaluation.py`` /
``test_m3b_r1_evaluation.py`` — deliberately, so the emitted key can
never match gold and is attributed as an upstream-boundary error, not
a rule match. The R2 helper (``m3b_r2_metrics``) and all four M3-C
inline copies were already None-safe; this file pins the same fix for
the two helpers that were not (see ``docs/m3/36`` §2/§6, which records
the probe hitting the crash on DEV corpora).

These tests pin the fix: ``None`` ids sort deterministically (``None``
first), are preserved in the emitted key (never dropped), and a
``None``-bearing key still counts as a false positive against gold —
never a match. Pure-function tests only: no database, no I/O.
"""

from collections.abc import Callable
from typing import Any

from tests.evaluation import m3b_metrics, m3b_r1_metrics

# (dedup, match, gold class) triples: the same assertions run against
# the M3-B helper and the R1 copy.
HELPERS: list[
    tuple[
        Callable[..., list],
        Callable[..., Any],
        type,
    ]
] = [
    (m3b_metrics.dedup_emitted, m3b_metrics.match_emitted_to_gold, m3b_metrics.GoldKey),
    (m3b_r1_metrics.dedup_emitted, m3b_r1_metrics.match_emitted_to_gold, m3b_r1_metrics.GoldKey),
]


def test_dedup_emitted_tolerates_none_clause_id() -> None:
    """A ``None``-bearing clause set dedups instead of raising TypeError."""
    for dedup, _, _ in HELPERS:
        keys = dedup(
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
    for dedup, _, _ in HELPERS:
        keys = dedup(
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
        shuffled = dedup(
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
    for dedup, _, _ in HELPERS:
        keys = dedup(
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
    """A None-bearing emitted key is an FP against gold, never a TP."""
    for dedup, match, gold_cls in HELPERS:
        emitted = dedup(
            [
                ("payment_terms", frozenset({"c-1", None}), "m3b-payment_terms-01", "high"),
            ]
        )
        gold = [
            gold_cls(
                category="payment_terms",
                clause_ids=frozenset({"c-1"}),
                severity="high",
                annotation_id="gold-1",
            )
        ]
        result = match(emitted, gold)
        assert len(result.tp_keys) == 0
        assert len(result.fp_keys) == 1
        assert len(result.fn_keys) == 1
