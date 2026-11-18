"""Small pure helpers for the M2-B rules-vs-TF-IDF comparison.

These are deliberately tiny and side-effect free so they can be unit-tested
in isolation: latency statistics, per-label support counts, abstention
counting, and the verdict rule from docs/m2/06 §2.2 (written BEFORE the
comparison run — the rule lives here as code so the gate test applies
exactly the rule the document states).

Nothing here imports application code, reads fixtures, or fits a model.
"""

from __future__ import annotations

import statistics

# docs/m2/06 §2.2: a 0.03 margin is ~2 clauses on TEST (n=58 matched
# pairs) / ~3 clauses on m2b-eval-1 (n=86) — a minimal "more than
# one-clause noise" bar. The abstention bar is the M2-A reference bar
# (docs/m2/03 §6): a classifier that declines on more than a quarter
# of its inputs is not a stronger usable classifier, whatever its
# accuracy on the pairs it did label.
VERDICT_MARGIN = 0.03
ABSTENTION_MAX = 0.25


def latency_stats(times_ms: list[float]) -> dict[str, float]:
    """Mean / p50 / p95 / min / max / n for per-clause times (ms)."""
    if not times_ms:
        raise ValueError("no latency samples")
    ordered = sorted(times_ms)
    n = len(ordered)
    p50 = statistics.median(ordered)
    # Nearest-rank p95 (no interpolation): the value 95% of samples
    # are at or below.
    p95_index = min(n - 1, max(0, int(-(-95 * n // 100)) - 1))
    return {
        "n": float(n),
        "mean": sum(ordered) / n,
        "p50": p50,
        "p95": ordered[p95_index],
        "min": ordered[0],
        "max": ordered[-1],
    }


def support_by_label(manifest: dict, contract_ids: list[str]) -> dict[str, int]:
    """Gold-clause counts per label over the given contracts."""
    support: dict[str, int] = {}
    for contract_id in contract_ids:
        for clause in manifest["contracts"][contract_id]["clauses"]:
            label = clause["label"]
            support[label] = support.get(label, 0) + 1
    return support


def abstention_count(predictions: list[dict], threshold: float = 0.5) -> int:
    """Count predictions that abstain under a confidence rule.

    A prediction abstains when its label is ``other`` OR its
    confidence is below ``threshold`` (docs/m2/03 §5.4 uses 0.5;
    TF-IDF's own rule uses 0.15 — pass the threshold explicitly).
    """
    count = 0
    for prediction in predictions:
        if prediction["clause_type"] == "other" or prediction["confidence"] < threshold:
            count += 1
    return count


def verdict_for(materials: dict[str, dict[str, float]]) -> dict[str, str]:
    """Apply the docs/m2/06 §2.2 verdict rule to per-material numbers.

    ``materials`` maps a material name (``"test"``, ``"m2b"``) to its
    numbers: ``rules_accuracy``, ``rules_macro_f1``, ``tfidf_accuracy``,
    ``tfidf_macro_f1``, ``tfidf_abstention_own`` (TF-IDF abstention
    under its own 0.15 rule). Returns ``{"verdict", "reason"}`` with
    the verdict one of ``BETTER`` / ``WORSE`` / ``INCONCLUSIVE``.
    """
    if not materials:
        raise ValueError("no materials to judge")
    better = True
    worse = True
    better_blocked_by_abstention = False
    for _name, values in materials.items():
        acc_gap = values["tfidf_accuracy"] - values["rules_accuracy"]
        f1_gap = values["tfidf_macro_f1"] - values["rules_macro_f1"]
        if not (acc_gap >= VERDICT_MARGIN and f1_gap >= VERDICT_MARGIN):
            better = False
        if not (acc_gap <= -VERDICT_MARGIN and f1_gap <= -VERDICT_MARGIN):
            worse = False
        if values["tfidf_abstention_own"] > ABSTENTION_MAX:
            better_blocked_by_abstention = True
    if better and not better_blocked_by_abstention:
        return {
            "verdict": "BETTER",
            "reason": (
                "TF-IDF beats the rules classifier by >= 0.03 on accuracy "
                "AND macro-F1 on every material, with own-rule abstention "
                "<= 0.25 on every material."
            ),
        }
    if better and better_blocked_by_abstention:
        return {
            "verdict": "INCONCLUSIVE",
            "reason": (
                "TF-IDF beats the rules classifier by >= 0.03 on accuracy "
                "AND macro-F1 on every material, but its own-rule abstention "
                "exceeds 0.25 on at least one material, so it is not a "
                "stronger usable classifier as-is."
            ),
        }
    if worse:
        return {
            "verdict": "WORSE",
            "reason": (
                "TF-IDF trails the rules classifier by >= 0.03 on accuracy "
                "AND macro-F1 on every material."
            ),
        }
    return {
        "verdict": "INCONCLUSIVE",
        "reason": (
            "Mixed results across materials or metrics (or a gap smaller "
            "than the 0.03 noise margin): neither BETTER nor WORSE holds "
            "on every material."
        ),
    }
