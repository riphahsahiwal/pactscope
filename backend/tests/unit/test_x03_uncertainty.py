"""M3-C-R1 workstream E: X-03 uncertainty behavior (docs/m3/36).

X-03 redefined (M3-C-R1): a medium-confidence clause whose rival
``secondary_candidate`` names one of the contested triangle labels
(indemnity / confidentiality / liability_cap) abstains with reason
``A-01/X-03``; a rival naming any other label is a routine runner-up
and the clause stays readable. The old any-primary-type trigger
suppressed 38 genuine findings across the three DEV corpora while
preventing no false positive on them (probe evidence in docs/m3/36
§3); the triangle trigger fires on DEV exactly four times, all on
the one genuinely mislabelled clause.

These tests pin the trigger definition (every triangle pair fires,
every representative non-triangle rival reads), the medium gate,
the X-02 priority, the X-06 second-clause path, the critical-span
interaction, the version-agnostic reading, and the DEV end-to-end
trade-off (in-memory: real extraction + real segmentation + real
engine, matched with the harness conventions). DEV material only —
no TEST split is touched here.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.extraction import parse_document
from app.services.risk_rules import evaluate_rules
from app.services.segmentation import segment_document
from tests.evaluation.m3b_metrics import (
    EmittedKey,
    GoldKey,
    match_emitted_to_gold,
)

TRIANGLE = ("indemnity", "confidentiality", "liability_cap")
EVAL_NS = uuid.UUID("6ba7b810-9dad-11d1-80b4-00c04fd430c8")
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

LC_TEXT = "The Supplier's liability under this agreement is limited."
CS_TEXT = "The Supplier must keep the Customer's information confidential."
PT_TEXT = "The Customer shall pay USD 5,000 in fees within 30 days of invoice."
IS_TEXT = "The Supplier shall indemnify the Customer for any and all losses howsoever arising."
TR_TEXT = "The Customer may terminate this agreement on 30 days' written notice."
CAP_TEXT = "The Supplier's total liability shall not exceed USD 100."

_counter = [0]


def _clause(
    clause_type: str,
    text: str,
    *,
    confidence: str = "medium",
    secondary: str | None = None,
    parent_id: uuid.UUID | None = None,
    number: str | None = None,
    heading: str | None = None,
) -> SimpleNamespace:
    _counter[0] += 1
    index = _counter[0]
    return SimpleNamespace(
        id=uuid.uuid4(),
        clause_type=clause_type,
        classification_confidence=confidence,
        secondary_candidate=secondary,
        text_content=text,
        start_char=index * 1000,
        end_char=index * 1000 + len(text),
        start_page=1,
        end_page=1,
        parent_clause_id=parent_id,
        ordinal=index,
        clause_number=number,
        heading=heading,
    )


def _pages() -> list[SimpleNamespace]:
    return [SimpleNamespace(page_number=1, extraction_quality="good")]


def _run(clauses, *, classifier_version: str = "m2c-rules-4"):  # type: ignore[no-untyped-def]
    return evaluate_rules(
        clauses,
        _pages(),
        document_version_id=uuid.uuid4(),
        classifier_version=classifier_version,
    )


def _rule_ids(result) -> set[str]:  # type: ignore[no-untyped-def]
    return {c.rule_id for c in result.candidates}


def _abstention_reasons(result, rule_id: str) -> set[str]:  # type: ignore[no-untyped-def]
    return {a.reason for a in result.abstentions if a.rule_id == rule_id}


# (primary type, firing text, rule, rival, X-03 abstains?)
TRIGGER_CASES = [
    # Every ordered triangle pair abstains.
    ("liability_cap", LC_TEXT, "m3b-liability_cap-01", "indemnity", True),
    ("liability_cap", LC_TEXT, "m3b-liability_cap-01", "confidentiality", True),
    ("confidentiality", CS_TEXT, "m3b-confidentiality_survival-01", "indemnity", True),
    ("confidentiality", CS_TEXT, "m3b-confidentiality_survival-01", "liability_cap", True),
    ("indemnity", IS_TEXT, "m3b-indemnity_scope-01", "confidentiality", True),
    ("indemnity", IS_TEXT, "m3b-indemnity_scope-01", "liability_cap", True),
    ("termination", TR_TEXT, "m3b-termination_rights-01", "indemnity", True),
    ("termination", TR_TEXT, "m3b-termination_rights-01", "confidentiality", True),
    ("termination", TR_TEXT, "m3b-termination_rights-01", "liability_cap", True),
    ("payment", PT_TEXT, "m3b-payment_terms-01", "indemnity", True),
    ("payment", PT_TEXT, "m3b-payment_terms-01", "confidentiality", True),
    ("payment", PT_TEXT, "m3b-payment_terms-01", "liability_cap", True),
    # Non-triangle rivals read: routine runner-ups, not contests.
    ("liability_cap", LC_TEXT, "m3b-liability_cap-01", "payment", False),
    ("liability_cap", LC_TEXT, "m3b-liability_cap-01", "notices", False),
    ("liability_cap", LC_TEXT, "m3b-liability_cap-01", "warranties", False),
    ("liability_cap", LC_TEXT, "m3b-liability_cap-01", "term", False),
    ("confidentiality", CS_TEXT, "m3b-confidentiality_survival-01", "term", False),
    ("confidentiality", CS_TEXT, "m3b-confidentiality_survival-01", "notices", False),
    ("indemnity", IS_TEXT, "m3b-indemnity_scope-01", "ip", False),
    ("indemnity", IS_TEXT, "m3b-indemnity_scope-01", "delivery", False),
    ("termination", TR_TEXT, "m3b-termination_rights-01", "notices", False),
    ("termination", TR_TEXT, "m3b-termination_rights-01", "payment", False),
    ("payment", PT_TEXT, "m3b-payment_terms-01", "delivery", False),
    ("payment", PT_TEXT, "m3b-payment_terms-01", "notices", False),
    # No rival reads (medium alone is not an exclusion).
    ("liability_cap", LC_TEXT, "m3b-liability_cap-01", None, False),
    ("confidentiality", CS_TEXT, "m3b-confidentiality_survival-01", None, False),
    ("indemnity", IS_TEXT, "m3b-indemnity_scope-01", None, False),
]


@pytest.mark.parametrize(
    "clause_type,text,rule_id,rival,abstains",
    TRIGGER_CASES,
    ids=[f"{c[0]}-{c[3]}" for c in TRIGGER_CASES],
)
def test_x03_trigger_is_the_triangle(clause_type, text, rule_id, rival, abstains):  # type: ignore[no-untyped-def]
    result = _run([_clause(clause_type, text, secondary=rival)])
    if abstains:
        assert rule_id not in _rule_ids(result)
        assert "A-01/X-03" in _abstention_reasons(result, rule_id)
    else:
        assert rule_id in _rule_ids(result)
        assert "A-01/X-03" not in _abstention_reasons(result, rule_id)


def test_x03_rival_equal_to_primary_is_no_contest() -> None:
    # The classifier never produces rival == primary (docs/m3/34 §2);
    # a corrupt or legacy row that did must not exclude on it.
    result = _run([_clause("liability_cap", LC_TEXT, secondary="liability_cap")])
    assert "m3b-liability_cap-01" in _rule_ids(result)
    assert "A-01/X-03" not in _abstention_reasons(result, "m3b-liability_cap-01")


def test_x03_high_confidence_with_triangle_rival_reads() -> None:
    # The medium gate: contested clauses are never high-confidence
    # (taxonomy v0.2 §5.3), so a high-confidence clause with a rival
    # is not a contest the engine recognises. The classifier owns
    # that invariant; the engine does not re-derive it.
    result = _run([_clause("liability_cap", LC_TEXT, confidence="high", secondary="indemnity")])
    assert "m3b-liability_cap-01" in _rule_ids(result)
    assert "A-01/X-03" not in _abstention_reasons(result, "m3b-liability_cap-01")


def test_x03_low_confidence_with_triangle_rival_is_x02_not_x03() -> None:
    # Priority order (design §5.1): X-02 fires before X-03.
    result = _run([_clause("liability_cap", LC_TEXT, confidence="low", secondary="indemnity")])
    assert "m3b-liability_cap-01" not in _rule_ids(result)
    assert _abstention_reasons(result, "m3b-liability_cap-01") == {"A-01/X-02"}


def test_x03_abstention_records_rule_category_clause_and_reason() -> None:
    clause = _clause("confidentiality", CS_TEXT, secondary="indemnity")
    result = _run([clause])
    matches = [
        a
        for a in result.abstentions
        if a.rule_id == "m3b-confidentiality_survival-01" and a.reason == "A-01/X-03"
    ]
    assert len(matches) == 1
    assert matches[0].category == "confidentiality_survival"
    assert matches[0].clause_id == clause.id


def test_x03_second_clause_triangle_rival_abstains_pair_on_first_id() -> None:
    # X-06: the LC-03 pair (cap + indemnity) abstains with the second
    # clause's reason, carried on the FIRST clause's id.
    cap = _clause("liability_cap", CAP_TEXT)
    ind = _clause("indemnity", IS_TEXT, secondary="liability_cap")
    result = _run([cap, ind])
    assert "m3b-liability_cap-03" not in _rule_ids(result)
    assert any(
        a.rule_id == "m3b-liability_cap-03" and a.reason == "A-01/X-03" and a.clause_id == cap.id
        for a in result.abstentions
    ), [(a.rule_id, a.reason) for a in result.abstentions]


def test_x03_second_clause_non_triangle_rival_fires_pair() -> None:
    # The redirect fix (docs/m3/36 §3): a payment-rivalled indemnity
    # half no longer excludes the pair, so LC-03 fires on the pair
    # instead of re-pairing the cap with a wrong partner.
    cap = _clause("liability_cap", CAP_TEXT)
    ind = _clause("indemnity", IS_TEXT, secondary="payment")
    result = _run([cap, ind])
    assert "m3b-liability_cap-03" in _rule_ids(result)
    assert "A-01/X-03" not in _abstention_reasons(result, "m3b-liability_cap-03")


def test_x03_critical_candidate_abstains_before_span_check() -> None:
    # LC-04 is critical (needs >= 2 spans). A contested cap clause
    # abstains with A-01/X-03 before _make_candidate's span check,
    # so no malformed critical candidate and no A-05 is recorded.
    cap = _clause("liability_cap", CAP_TEXT, secondary="indemnity")
    ind = _clause("indemnity", IS_TEXT)
    pay = _clause("payment", PT_TEXT)
    baseline = _run(
        [
            _clause("liability_cap", CAP_TEXT),
            _clause("indemnity", IS_TEXT),
            _clause("payment", PT_TEXT),
        ]
    )
    assert "m3b-liability_cap-04" in _rule_ids(baseline)
    result = _run([cap, ind, pay])
    assert "m3b-liability_cap-04" not in _rule_ids(result)
    assert "A-01/X-03" in _abstention_reasons(result, "m3b-liability_cap-04")
    assert "A-05" not in _abstention_reasons(result, "m3b-liability_cap-04")


def test_x03_reads_the_row_rival_whatever_version_recorded_it() -> None:
    # Version binding is a convention (docs/m3/34 §8): the check
    # reads the row's rival as recorded under its own version and
    # does not reinterpret it by the run's version. A v3-recorded
    # triangle rival abstains exactly like a v4-recorded one.
    clause = _clause("liability_cap", LC_TEXT, secondary="indemnity")
    for version in ("m2c-rules-3", "m2c-rules-4"):
        result = _run([clause], classifier_version=version)
        assert "m3b-liability_cap-01" not in _rule_ids(result)
        assert "A-01/X-03" in _abstention_reasons(result, "m3b-liability_cap-01")


# ---------------------------------------------------------------------------
# DEV end-to-end trade-off pins (in-memory; DEV material only)
# ---------------------------------------------------------------------------


def _dedup(candidates):  # type: ignore[no-untyped-def]
    """Local copy of m3b_metrics.dedup_emitted with a str-safe sort:
    an emitted key may mix None (unmapped span) with str ids, which
    the harness's ``sorted(set)`` cannot order. Grouping semantics
    are identical; only the output order differs (matching is
    order-independent)."""
    grouped: dict = {}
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
            grouped.items(), key=lambda kv: (kv[0][0], sorted(str(v) for v in kv[0][1]))
        )
    ]


def _dev_counts(fixture_dir: Path) -> tuple[int, int, int]:  # type: ignore[no-untyped-def]
    """In-memory end-to-end counts for one corpus's DEV split: real
    parse_document + real segment_document (m2c-rules-4) + real
    evaluate_rules (m3b-rules-3), matched with the harness
    conventions (same category + same clause-id set; an unmapped
    span stays None in the key and can never match gold)."""
    manifest = json.loads((fixture_dir / "manifest.json").read_text())
    recomputed = hashlib.sha256(
        json.dumps(manifest["contracts"], sort_keys=True).encode("utf-8")
    ).hexdigest()
    assert manifest["dataset_hash"] == recomputed, f"{fixture_dir}: manifest hash mismatch"
    tp = fp = fn = 0
    for contract_id in manifest["splits"]["dev"]:
        contract = manifest["contracts"][contract_id]
        data = (fixture_dir / contract["filename"]).read_bytes()
        mime = PDF_MIME if contract["filename"].endswith(".pdf") else DOCX_MIME
        parsed = parse_document(data, mime)
        segmented = segment_document(parsed.pages, classifier_version="m2c-rules-4")
        ids = {c.ordinal: uuid.uuid5(EVAL_NS, f"{contract_id}:{c.ordinal}") for c in segmented}
        clauses = [
            SimpleNamespace(
                id=ids[c.ordinal],
                ordinal=c.ordinal,
                clause_number=c.clause_number,
                heading=c.heading,
                clause_type=c.clause_type,
                text_content=c.text_content,
                start_char=c.start_char,
                end_char=c.end_char,
                start_page=c.start_page,
                end_page=c.end_page,
                classification_confidence=c.classification_confidence,
                classifier_version=c.classifier_version,
                secondary_candidate=c.secondary_candidate,
                parent_clause_id=ids[c.parent_ordinal] if c.parent_ordinal is not None else None,
            )
            for c in segmented
        ]
        pages = [
            SimpleNamespace(page_number=p.page_number, extraction_quality=p.quality)
            for p in parsed.pages
        ]
        result = evaluate_rules(
            clauses,
            pages,
            document_version_id=uuid.uuid5(EVAL_NS, contract_id),
            classifier_version="m2c-rules-4",
        )
        offset_map = {(c["start_char"], c["end_char"]): c for c in contract["clauses"]}
        span_to_manifest = {
            ids[c.ordinal]: (
                offset_map[(c.start_char, c.end_char)]["id"]
                if (c.start_char, c.end_char) in offset_map
                else None
            )
            for c in segmented
        }
        raw = [
            (
                cand.category,
                frozenset(span_to_manifest[ev.clause_id] for ev in cand.evidence),
                cand.rule_id,
                cand.severity,
            )
            for cand in result.candidates
        ]
        emitted = _dedup(raw)
        gold = [
            GoldKey(
                category=a["category"],
                clause_ids=frozenset(a["clause_ids"]),
                severity=a["severity"],
                annotation_id=a["id"],
            )
            for a in contract["risk_annotations"]
        ]
        match = match_emitted_to_gold(emitted, gold)
        tp += len(match.tp_keys)
        fp += len(match.fp_keys)
        fn += len(match.fn_keys)
    return tp, fp, fn


@pytest.mark.parametrize(
    "fixture_dir,expected",
    [
        ("m3c-eval", (182, 1, 12)),
        # Amended 2026-11-23 (workstream C3, F-17 Option A,
        # docs/m3/43 §9/probe4): the CS-01 positive
        # survival-evidence qualification (``m3b-rules-4``) fixes
        # the second instance of the pairing defect on m3b-r2 DEV
        # — CS 14/2/2 -> 16/0/0 — so the measured counts move
        # (141, 10, 9) -> (143, 8, 7): +2 TP, -2 FP (both
        # upstream-error wrong-partner emissions), -2 FN (both
        # rule-error missed gold pairs). Recorded measurement
        # only; no threshold, denominator, or gold mapping
        # changes, and the X-03 trade-off narrative below is
        # untouched. The other two corpora are byte-identical
        # under v4 (confirmed by the real harness).
        ("m3b-r2-eval", (143, 8, 7)),
        ("m3b-r1-eval", (78, 0, 0)),
    ],
)
def test_x03_dev_tradeoff(fixture_dir, expected) -> None:  # type: ignore[no-untyped-def]
    """The redefinition's measured trade-off (docs/m3/36 §3): the
    blunt any-primary-type trigger gave (172, 2, 22), (120, 7, 30),
    (71, 0, 7) on the same DEV splits — 38 genuine findings lost,
    all on correctly labelled clauses. The triangle trigger recovers
    them all (including the 7 R1 rule-error FNs, which were X-03
    abstentions) for +2 net false positives overall."""
    assert _dev_counts(FIXTURES / fixture_dir) == expected
