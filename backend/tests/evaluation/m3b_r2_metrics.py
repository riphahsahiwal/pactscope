"""Pure metrics helpers for the M3-B-R2 evaluation (workstream B).

No I/O, no database, no rule code: given emitted candidates and gold
annotations (both as ``(category, frozenset(clause keys))`` pairs) this
module computes the founder's §5 metrics exactly as specified in
``docs/m3/07`` §9 and ``docs/m3/14-m3b-evaluation.md`` — the same
definitions as the M3-B module (``m3b_metrics.py``) and the M3-B-R1
module (``m3b_r1_metrics.py``), reused unchanged for
``m3b-r2-eval-1``:

- Precision = TP / (TP + FP); recall = TP / all gold annotations.
- FDP is defined EXPLICITLY as FP / (TP + FP) among emitted
  candidates — NOT the conventional FPR FP / (FP + TN). Precision
  and overall FDP are mathematically equivalent limits
  (FDP = 1 - precision); both are retained and reported, never
  presented as two separate passes.
- Matching is mechanical (design §9.2): same category AND same
  clause-id SET. Severity is NOT part of the match; severity
  agreement is reported separately.
- One gold annotation exists per (category, clause-set) per
  contract (dataset doc §3), so emitted candidates are deduplicated
  to distinct (category, clause-set) keys before matching: two
  rules firing on the same fact (e.g. the G-01 double-fire
  ``m3b-liability_cap-03`` + ``m3b-liability_cap-04`` on one
  uncapped-indemnity + low-cap pair) count as ONE emitted key, not
  two true positives. The raw candidate count and the double-fire
  cases are reported alongside, never hidden.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class EmittedKey:
    """One distinct emitted (category, clause-set) key."""

    category: str
    clause_ids: frozenset
    rule_ids: tuple[str, ...] = ()
    severities: tuple[str, ...] = ()


@dataclass(frozen=True)
class GoldKey:
    """One gold annotation, keyed the same way."""

    category: str
    clause_ids: frozenset
    severity: str
    annotation_id: str


@dataclass
class MatchResult:
    """One-to-one matching of distinct emitted keys to gold keys."""

    tp_keys: set[EmittedKey] = field(default_factory=set)
    fp_keys: set[EmittedKey] = field(default_factory=set)
    fn_keys: set[GoldKey] = field(default_factory=set)
    severity_agreements: int = 0
    severity_disagreements: list[tuple[GoldKey, tuple[str, ...]]] = field(default_factory=list)


def _clause_sort_key(clause_id: str | None) -> tuple[int, str]:
    """Sort key for clause ids that may include ``None``.

    A live segment whose ``(start_char, end_char)`` matches no manifest
    clause maps to ``None`` (an upstream-boundary miss, not a rule
    match), so a clause-id set can contain ``None`` alongside real ids
    and plain ``sorted`` raises ``TypeError`` comparing ``str`` with
    ``NoneType``. ``None`` sorts first, deterministically; it is never
    dropped or reclassified — it stays in the frozenset, so the key
    can never match gold.
    """
    return (0, "") if clause_id is None else (1, clause_id)


def dedup_emitted(
    candidates: list[tuple[str, frozenset, str, str]],
) -> list[EmittedKey]:
    """Deduplicate raw candidates to distinct (category, clause-set) keys.

    Each input tuple is ``(category, clause_id_set, rule_id, severity)``.
    Rule ids and severities of all candidates sharing a key are kept,
    so the double-fire and severity-disagreement analyses can use them.
    """
    grouped: dict[tuple[str, frozenset], dict[str, list[str]]] = {}
    for category, clause_ids, rule_id, severity in candidates:
        slot = grouped.setdefault((category, clause_ids), {"rules": [], "sevs": []})
        slot["rules"].append(rule_id)
        slot["sevs"].append(severity)
    return [
        EmittedKey(
            category=category,
            clause_ids=clause_ids,
            rule_ids=tuple(sorted(set(info["rules"]))),
            severities=tuple(sorted(set(info["sevs"]))),
        )
        for (category, clause_ids), info in sorted(
            grouped.items(),
            # Sort on the (int, str) sort keys, not the raw ids: the
            # sorted ids themselves still contain None, which cannot
            # be compared with str when two keys share a category.
            key=lambda kv: (
                kv[0][0],
                tuple(sorted(_clause_sort_key(c) for c in kv[0][1])),
            ),
        )
    ]


def match_emitted_to_gold(emitted: list[EmittedKey], gold: list[GoldKey]) -> MatchResult:
    """Mechanical adjudication (design §9.2): category + clause-set equal.

    Severity is NOT part of the match. A true positive whose emitted
    severities do not include the gold severity is a severity
    disagreement, recorded separately — never a false positive.
    """
    gold_by_key: dict[tuple[str, frozenset], GoldKey] = {
        (g.category, g.clause_ids): g for g in gold
    }
    result = MatchResult()
    for key in emitted:
        gold_match = gold_by_key.get((key.category, key.clause_ids))
        if gold_match is None:
            result.fp_keys.add(key)
        else:
            result.tp_keys.add(key)
            if gold_match.severity in key.severities:
                result.severity_agreements += 1
            else:
                result.severity_disagreements.append((gold_match, key.severities))
    matched_gold = {(k.category, k.clause_ids) for k in result.tp_keys}
    result.fn_keys = {g for g in gold if (g.category, g.clause_ids) not in matched_gold}
    return result


def safe_div(numerator: float, denominator: float) -> float | None:
    """Divide, returning None (not 0, not 1) when the denominator is 0."""
    if denominator == 0:
        return None
    return numerator / denominator


def precision(tp: int, fp: int) -> float | None:
    return safe_div(tp, tp + fp)


def recall(tp: int, fn: int) -> float | None:
    return safe_div(tp, tp + fn)


def f1_score(prec: float | None, rec: float | None) -> float | None:
    if prec is None or rec is None or (prec + rec) == 0:
        return None
    return 2 * prec * rec / (prec + rec)


def fdp(tp: int, fp: int) -> float | None:
    """False-discovery proportion, founder §5: FP / (TP + FP).

    This is NOT the conventional false-positive rate FP / (FP + TN).
    FDP = 1 - precision by construction.
    """
    return safe_div(fp, tp + fp)


@dataclass
class CategoryMetrics:
    """Per-category metrics for one split at one level."""

    category: str
    tp: int
    fp: int
    fn: int
    support: int  # gold annotations in this category
    hard_negatives_total: int
    hard_negatives_emitted: int
    raw_candidates: int  # engine candidates before dedup (gold level) / outcome rows (e2e)
    abstentions: int
    rejected: int  # verification-rejected candidates (e2e only; 0 at gold level)
    attempted: int  # candidates attempted at the gate (e2e only; 0 at gold level)

    @property
    def precision(self) -> float | None:
        return precision(self.tp, self.fp)

    @property
    def recall(self) -> float | None:
        return recall(self.tp, self.fn)

    @property
    def f1(self) -> float | None:
        return f1_score(self.precision, self.recall)

    @property
    def fdp(self) -> float | None:
        return fdp(self.tp, self.fp)

    @property
    def abstention_rate(self) -> float | None:
        """Abstentions / all rule outcomes (design §5.3)."""
        return safe_div(self.abstentions, self.raw_candidates + self.abstentions)

    @property
    def rejection_rate(self) -> float | None:
        """Rejected / attempted candidates (founder §5; e2e only)."""
        if self.attempted == 0:
            return None
        return safe_div(self.rejected, self.attempted)

    @property
    def coverage(self) -> float | None:
        """Effective coverage: distinct emitted keys / (keys + abstentions)."""
        emitted_keys = self.tp + self.fp
        return safe_div(emitted_keys, emitted_keys + self.abstentions)

    @property
    def hard_negative_emission_rate(self) -> float | None:
        return safe_div(self.hard_negatives_emitted, self.hard_negatives_total)


def fmt(value: float | None) -> str:
    """Format a metric for the tables: 3 decimals, or '—' when undefined."""
    if value is None:
        return "—"
    return f"{value:.3f}"


def table_lines(
    rows: list[CategoryMetrics], title: str, *, overall: CategoryMetrics | None = None
) -> list[str]:
    """Render the per-category metric table as plain-text lines."""
    lines = [
        title,
        "category               P       R       F1      support  FDP     rej     "
        "abst    cover   HN-emit",
    ]
    for row in rows:
        lines.append(
            f"{row.category:<22} {fmt(row.precision):>6} {fmt(row.recall):>6} "
            f"{fmt(row.f1):>6} {row.support:>7} {fmt(row.fdp):>6} "
            f"{fmt(row.rejection_rate):>6} {fmt(row.abstention_rate):>6} "
            f"{fmt(row.coverage):>6} "
            f"{row.hard_negatives_emitted:>2}/{row.hard_negatives_total:<5}"
        )
    if overall is not None:
        lines.append(
            f"{'OVERALL':<22} {fmt(overall.precision):>6} {fmt(overall.recall):>6} "
            f"{fmt(overall.f1):>6} {overall.support:>7} {fmt(overall.fdp):>6} "
            f"{fmt(overall.rejection_rate):>6} {fmt(overall.abstention_rate):>6} "
            f"{fmt(overall.coverage):>6} "
            f"{overall.hard_negatives_emitted:>2}/{overall.hard_negatives_total:<5}"
        )
    return lines
