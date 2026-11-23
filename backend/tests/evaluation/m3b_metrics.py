"""Pure metrics helpers for the M3-B evaluation (workstream F).

No I/O, no database, no rule code: given emitted candidates and gold
annotations (both as ``(category, frozenset(clause keys))`` pairs) this
module computes the founder's §5 metrics exactly as specified in
``docs/m3/07`` §9 and ``docs/m3/14-m3b-evaluation.md``:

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

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any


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


def _clause_id_sort_value(clause_ids: Iterable[Any]) -> tuple[str, ...]:
    """Sortable form of a clause-id set (ids may be ``None`` for
    unmapped end-to-end spans — sort by string form, never fail)."""
    return tuple(sorted(str(c) for c in clause_ids))


def sorted_gold_keys(keys: Iterable[Any]) -> list[Any]:
    """Deterministically order gold keys (the false-negative list).

    ``MatchResult.fn_keys`` is a ``set``; iterating it yields
    hash order, which varies between interpreter runs
    (``PYTHONHASHSEED``). Sort on stable identification fields
    only — category, clause ids, annotation id — so the same
    logical inputs always produce the same ordered records.
    Works on any gold-key-like object with ``category``,
    ``clause_ids`` and ``annotation_id`` attributes (the
    ``m3b_metrics`` / ``m3b_r1_metrics`` / ``m3b_r2_metrics``
    classes and the inline copies in the m3c harnesses share
    those fields). No diagnostic information is dropped: this
    only orders, it never filters.
    """
    return sorted(
        keys,
        key=lambda k: (
            k.category,
            _clause_id_sort_value(k.clause_ids),
            k.annotation_id,
        ),
    )


def sorted_emitted_keys(keys: Iterable[Any]) -> list[Any]:
    """Deterministically order emitted keys (the false-positive list).

    Same set-iteration defect as :func:`sorted_gold_keys`, same
    fix: sort on category, clause ids, then rule ids.
    """
    return sorted(
        keys,
        key=lambda k: (
            k.category,
            _clause_id_sort_value(k.clause_ids),
            tuple(sorted(k.rule_ids)),
        ),
    )


def tally_abstentions(records: Iterable[Any]) -> dict[str, dict[str, int]]:
    """Count abstention rows by reason and by risk category.

    ``records`` is an iterable of abstention rows, each either a
    ``(reason, category)`` tuple or an object with ``.reason`` /
    ``.category`` attributes (``RuleAbstention`` or a persisted
    ``RiskRuleOutcome`` row). Returns
    ``{"by_reason": {...}, "by_category": {...}}`` with keys
    sorted, so the output is deterministic.

    Counting semantics (design §5.1/§5.2, F-19 workstream B):

    - The unit counted is one abstention ROW (one rule outcome
      with ``outcome = 'abstained'``). Every row carries exactly
      one reason string and exactly one category, so
      ``by_reason`` and ``by_category`` are two alternative
      partitions of the SAME row total: each sums to the total
      abstention count. They must never be added together.
    - The two partitions are exclusive per row but NOT per
      (rule, clause): one rule may record two rows for the same
      clause under different reasons (e.g. ``A-01/X-08`` and
      ``A-06`` on one unparseable number), so a by-reason count
      is a ROW count, not a distinct-clause count. Do not sum
      across reasons to claim distinct abstained clauses.
    - Reasons a rule never emits (``A-03``, ``A-04`` — defined
      in the taxonomy but with no emitting rule; ``A-07`` —
      raised as a fail-closed ``ValueError``, never recorded as
      a row) simply do not appear. Absent reasons are never
      invented: only reasons present in the records are listed.
    """
    by_reason: dict[str, int] = {}
    by_category: dict[str, int] = {}
    for record in records:
        if isinstance(record, tuple):
            reason, category = record
        else:
            reason, category = record.reason, record.category
        by_reason[reason] = by_reason.get(reason, 0) + 1
        by_category[category] = by_category.get(category, 0) + 1
    return {
        "by_reason": dict(sorted(by_reason.items())),
        "by_category": dict(sorted(by_category.items())),
    }


def build_abstention_report(
    *,
    raw_candidates: int,
    emitted_findings: int,
    rejected_verification: int,
    abstention_records: Iterable[Any],
    rule_version: str,
    classifier_version: str,
    analysis_run_ids: Iterable[Any] = (),
    source: str,
    total_abstentions: int | None = None,
    attempted_candidates: int | None = None,
) -> dict[str, Any]:
    """Structured per-run abstention report (F-19 workstream B).

    Grounded fields for one analyzed run: raw candidate count,
    emitted finding count, abstention count, verification-
    rejection count, abstentions by reason
    (``abstentions_by_reason``), abstentions by category
    (``abstentions_by_category``), version provenance, and
    analysis-run identity.

    - ``raw_candidates``: engine candidates before dedup at the
      gold level; at the end-to-end level the harness's
      ``overall.raw_candidates`` (persisted ``candidate`` outcome
      rows — post-gate). ``attempted_candidates`` (end-to-end
      only) is the engine count reaching the gate
      (candidates + rejected); pass it when known so the two
      definitions are never confused.
    - ``emitted_findings``: distinct emitted keys (TP + FP) at
      the gold level; findings persisted at the end-to-end level.
    - ``abstention_records``: the abstention rows themselves
      (engine ``RuleAbstention`` objects at the gold level;
      persisted ``abstained`` outcome rows at the end-to-end
      level). The abstention count is ``len`` of these rows.
    - ``source``: ``"engine"`` (in-memory engine abstentions,
      not persisted — gold level) or ``"persisted_outcomes"``
      (reconciled against persisted outcome rows — end-to-end).
    - ``total_abstentions``: when given, the report is
      reconciled against it (the harness's
      ``overall.abstentions``) and a mismatch raises
      ``ValueError`` instead of silently reporting two totals.
    - ``analysis_run_ids``: sorted run ids (empty at the gold
      level — no analysis run exists there).

    No score semantics change: this only reports what the run
    already produced.
    """
    records = list(abstention_records)
    tally = tally_abstentions(records)
    abstentions = len(records)
    if total_abstentions is not None and total_abstentions != abstentions:
        raise ValueError(
            f"abstention reconciliation failed: {abstentions} abstention "
            f"rows but overall.abstentions={total_abstentions}"
        )
    report: dict[str, Any] = {
        "source": source,
        "raw_candidates": raw_candidates,
        "emitted_findings": emitted_findings,
        "abstentions": abstentions,
        "rejected_verification": rejected_verification,
        "abstentions_by_reason": tally["by_reason"],
        "abstentions_by_category": tally["by_category"],
        "versions": {
            "rule_version": rule_version,
            "classifier_version": classifier_version,
        },
        "analysis_run_ids": sorted({str(r) for r in analysis_run_ids}),
    }
    if attempted_candidates is not None:
        report["attempted_candidates"] = attempted_candidates
    return report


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
