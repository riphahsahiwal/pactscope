"""M2-B comparison: frozen ``m2a-rules-2`` vs TF-IDF ``m2a-tfidf-1``.

Workstream C (founder authorization 2026-11-19 02:35 PKT, §3; design,
thresholds, and verdict rule in docs/m2/06 §1–§2, written BEFORE this
run). Both classifiers classify the FROZEN segmenter's spans on exactly
the same frozen test material — (i) the ``m2a-eval-1`` TEST split
(4 contracts / 58 clauses) and (ii) the ``m2b-eval-1`` eval split
(7 contracts / 115 clauses) — reported SEPARATELY, never blended.

Protocol (docs/m2/06 §1.2):

- The segmenter (``segment_document``) runs ONCE per contract. Its
  spans are the input to both classifiers, so segmentation is
  identical by construction; the test asserts TF-IDF echoes every
  span unchanged and that the exact-segmentation metrics are equal
  for both classifiers.
- Rules: the segmenter's own label per span (confidence word mapped
  low 0.3 / medium 0.7 / high 0.9, docs/m2/03 §5.4).
- TF-IDF: the spans sliced from the extracted joined text, classified
  by ``classify_segments`` with a model RETRAINED inside this test
  from DEV only (57 clauses, seed 42, saved config). The committed
  inspection artifact (``model.joblib``) is NEVER loaded here. Nothing
  is fit on TEST or on ``m2b-eval-1``.
- Metrics are EXACTLY docs/m2/03 §5: the pure functions
  (``exact_metrics``, ``classification_metrics``) are imported from
  the M2-A harness (``test_segmentation_eval``), never copied.
- Abstention is reported TWICE for TF-IDF: (a) the §5.4 harness rule
  (``other`` or confidence < 0.5) and (b) its own 0.15 rule (the
  model's ``abstained`` flag). Confidences are NOT rescaled.

This is a measurement with a verdict, NOT a pass/fail gate: the test
PASSES if the comparison ran to completion and the harness invariants
hold. It must NOT fail the suite on a "TF-IDF is weaker" outcome —
the verdict (BETTER / WORSE / INCONCLUSIVE, docs/m2/06 §2.2) is
printed in the report and recorded in docs/m2/06 §9.

Latency: rules classification time is the keyword scorer ``_classify``
per clause; TF-IDF time is ``classify_segments`` per contract INCLUDING
vectorization. Full ``segment_document`` time is reported separately as
context (segmentation + classification together). All timings are local
measurements on this VM — not production latency guarantees, not SLAs.

Gated on ``PACTSCOPE_RUN_M2B_EVAL=1`` (same variable as workstream A's
independent-eval gate); skipped without it. No database is needed (pure
classification on fixture text). Run serially, from ``backend/``:
``PACTSCOPE_RUN_M2B_EVAL=1 python -m pytest
tests/evaluation/test_m2b_comparison.py -q -s``.
"""

from __future__ import annotations

import json
import math
import os
import time
from pathlib import Path

import pytest

from app.ml.tfidf_classifier import (
    CLASSIFIER_VERSION,
    DEFAULT_CONFIG,
    classify_segments,
    fit_tfidf,
)
from app.services.segmentation import _classify, segment_document
from tests.evaluation.comparison_helpers import (
    abstention_count,
    latency_stats,
    support_by_label,
    verdict_for,
)
from tests.evaluation.test_m2b_independent_eval import (
    document_text_and_boundaries as m2b_document_text_and_boundaries,
)
from tests.evaluation.test_m2b_independent_eval import (
    load_manifest as load_m2b_manifest,
)
from tests.evaluation.test_segmentation_eval import (
    _CONFIDENCE_WORDS,
    classification_metrics,
    exact_metrics,
)
from tests.evaluation.test_segmentation_eval import (
    document_text_and_boundaries as m2a_document_text_and_boundaries,
)
from tests.evaluation.test_segmentation_eval import (
    load_manifest as load_m2a_manifest,
)
from tests.evaluation.test_tfidf_training import (
    EXPECTED_DEV_SUPPORT,
    load_dev_rows,
    load_eval_only_texts,
)

CONFIG_PATH = Path(__file__).resolve().parent / "m2b-tfidf-config.json"

# docs/m2/07 §3.1: only 10 of 21 labels reach support >= 3 in DEV; these
# two have ZERO training support and are automatic TF-IDF misses.
ZERO_SUPPORT_LABELS = ("assignment", "renewal")

# B's recorded full-DEV fit (docs/m2/07 §4 / §6): vocabulary 1,485
# features, 19 classes learned. The gate-test retrain must match.
EXPECTED_VOCABULARY_SIZE = 1485
EXPECTED_CLASSES_LEARNED = 19

HARNESS_CONFIDENCE = 0.5  # docs/m2/03 §5.4 abstention rule
TFIDF_OWN_THRESHOLD = 0.15  # docs/m2/07 §5 abstention rule


# ---------------------------------------------------------------------------
# Unit tests for the comparison helpers (run ungated).
# ---------------------------------------------------------------------------


def test_latency_stats_hand_computed() -> None:
    stats = latency_stats([1.0, 2.0, 3.0, 4.0, 5.0])
    assert stats["n"] == 5.0
    assert stats["mean"] == pytest.approx(3.0)
    assert stats["p50"] == pytest.approx(3.0)
    assert stats["p95"] == pytest.approx(5.0)
    assert stats["min"] == pytest.approx(1.0)
    assert stats["max"] == pytest.approx(5.0)
    with pytest.raises(ValueError):
        latency_stats([])


def test_support_by_label_hand_computed() -> None:
    manifest = {
        "contracts": {
            "c1": {"clauses": [{"label": "term"}, {"label": "term"}, {"label": "other"}]},
            "c2": {"clauses": [{"label": "term"}]},
        }
    }
    assert support_by_label(manifest, ["c1", "c2"]) == {"term": 3, "other": 1}
    assert support_by_label(manifest, ["c2"]) == {"term": 1}


def test_abstention_count_hand_computed() -> None:
    predictions = [
        {"clause_type": "term", "confidence": 0.9},
        {"clause_type": "other", "confidence": 0.9},
        {"clause_type": "term", "confidence": 0.4},
        {"clause_type": "term", "confidence": 0.5},
    ]
    assert abstention_count(predictions, 0.5) == 2  # other + 0.4
    assert abstention_count(predictions, 0.15) == 1  # other only
    assert abstention_count([], 0.5) == 0


def test_verdict_for_cases() -> None:
    both_better = {
        "test": {
            "rules_accuracy": 0.90,
            "rules_macro_f1": 0.90,
            "tfidf_accuracy": 0.95,
            "tfidf_macro_f1": 0.95,
            "tfidf_abstention_own": 0.10,
        },
        "m2b": {
            "rules_accuracy": 0.85,
            "rules_macro_f1": 0.85,
            "tfidf_accuracy": 0.90,
            "tfidf_macro_f1": 0.90,
            "tfidf_abstention_own": 0.20,
        },
    }
    assert verdict_for(both_better)["verdict"] == "BETTER"
    both_worse = {
        name: {
            "rules_accuracy": 0.90,
            "rules_macro_f1": 0.90,
            "tfidf_accuracy": 0.80,
            "tfidf_macro_f1": 0.80,
            "tfidf_abstention_own": 0.60,
        }
        for name in ("test", "m2b")
    }
    assert verdict_for(both_worse)["verdict"] == "WORSE"
    # Core-metric win undermined by abstention > 0.25: INCONCLUSIVE.
    blocked = {
        name: {
            "rules_accuracy": 0.90,
            "rules_macro_f1": 0.90,
            "tfidf_accuracy": 0.95,
            "tfidf_macro_f1": 0.95,
            "tfidf_abstention_own": 0.30,
        }
        for name in ("test", "m2b")
    }
    assert verdict_for(blocked)["verdict"] == "INCONCLUSIVE"
    # Mixed materials: better on one, worse on the other.
    mixed = {
        "test": {
            "rules_accuracy": 0.90,
            "rules_macro_f1": 0.90,
            "tfidf_accuracy": 0.95,
            "tfidf_macro_f1": 0.95,
            "tfidf_abstention_own": 0.10,
        },
        "m2b": {
            "rules_accuracy": 0.90,
            "rules_macro_f1": 0.90,
            "tfidf_accuracy": 0.80,
            "tfidf_macro_f1": 0.80,
            "tfidf_abstention_own": 0.10,
        },
    }
    assert verdict_for(mixed)["verdict"] == "INCONCLUSIVE"
    # Inside the 0.03 noise margin on one metric: INCONCLUSIVE.
    within_margin = {
        name: {
            "rules_accuracy": 0.90,
            "rules_macro_f1": 0.90,
            "tfidf_accuracy": 0.92,
            "tfidf_macro_f1": 0.95,
            "tfidf_abstention_own": 0.10,
        }
        for name in ("test", "m2b")
    }
    assert verdict_for(within_margin)["verdict"] == "INCONCLUSIVE"
    with pytest.raises(ValueError):
        verdict_for({})


# ---------------------------------------------------------------------------
# Comparison driver
# ---------------------------------------------------------------------------


def _run_material(
    name: str,
    manifest: dict,
    contract_ids: list[str],
    document_loader,
    model,
) -> dict:
    """Classify one material's contracts with both classifiers.

    The segmenter runs once per contract; both classifiers label the
    SAME spans. Returns per-classifier classification metrics, both
    abstention counts for TF-IDF, latency samples, and the rare-class
    detail rows. Raises if the harness invariant (identical spans)
    breaks.
    """
    expected_all: list[dict] = []
    rules_preds_all: list[dict] = []
    tfidf_preds_all: list[dict] = []
    matched_rules: list[tuple[dict, dict]] = []
    matched_tfidf: list[tuple[dict, dict]] = []
    invalid_predictions = 0
    rules_latency_ms: list[float] = []
    tfidf_latency_ms: list[float] = []
    segment_latency_ms: list[float] = []
    rare_rows: list[dict] = []
    support = support_by_label(manifest, contract_ids)
    for contract_id in contract_ids:
        contract = manifest["contracts"][contract_id]
        text, _boundaries, pages = document_loader(contract["filename"])
        expected = contract["clauses"]
        seg_start = time.perf_counter_ns()
        segmented = segment_document(pages)
        seg_ms = (time.perf_counter_ns() - seg_start) / 1e6
        segment_latency_ms.append(seg_ms / max(1, len(segmented)))
        rules_preds: list[dict] = []
        tfidf_segments: list[dict] = []
        for clause in segmented:
            # Rules classification time: the keyword scorer proper.
            t0 = time.perf_counter_ns()
            label, _score = _classify(clause.heading, clause.text_content)
            rules_latency_ms.append((time.perf_counter_ns() - t0) / 1e6)
            # The segmenter's stored label is the rules prediction
            # (it already includes ambiguity / inheritance handling);
            # the scorer call above is timed, not re-decided.
            assert label == clause.clause_type or clause.ambiguous or _score == 0, (
                f"{contract_id} clause {clause.ordinal}: scorer {label} "
                f"!= stored {clause.clause_type} outside ambiguity/inheritance"
            )
            confidence = _CONFIDENCE_WORDS[clause.classification_confidence]
            rules_preds.append(
                {
                    "start_char": clause.start_char,
                    "end_char": clause.end_char,
                    "clause_type": clause.clause_type,
                    "confidence": confidence,
                }
            )
            tfidf_segments.append(
                {
                    "start_char": clause.start_char,
                    "end_char": clause.end_char,
                    "text": text[clause.start_char : clause.end_char],
                }
            )
        # TF-IDF predict time INCLUDING vectorization, per contract.
        t0 = time.perf_counter_ns()
        tfidf_results = classify_segments(tfidf_segments, model)
        tfidf_ms = (time.perf_counter_ns() - t0) / 1e6
        tfidf_latency_ms.extend([tfidf_ms / max(1, len(tfidf_results))] * len(tfidf_results))
        # Harness invariant: TF-IDF echoes every span unchanged.
        assert len(tfidf_results) == len(tfidf_segments)
        for segment, result in zip(tfidf_segments, tfidf_results, strict=True):
            assert result["start_char"] == segment["start_char"]
            assert result["end_char"] == segment["end_char"]
            assert result["classifier_version"] == CLASSIFIER_VERSION
            if not (0 <= result["start_char"] < result["end_char"] <= len(text)):
                invalid_predictions += 1
        tfidf_preds: list[dict] = [
            {
                "start_char": r["start_char"],
                "end_char": r["end_char"],
                "clause_type": r["clause_type"],
                "confidence": r["confidence"],
                "abstained": r["abstained"],
            }
            for r in tfidf_results
        ]
        expected_all.extend(expected)
        rules_preds_all.extend(rules_preds)
        tfidf_preds_all.extend(tfidf_preds)
        # Matched pairs (identical span set for both classifiers).
        expected_by_span = {(e["start_char"], e["end_char"]): e for e in expected}
        rules_by_span = {(p["start_char"], p["end_char"]): p for p in rules_preds}
        tfidf_by_span = {(p["start_char"], p["end_char"]): p for p in tfidf_preds}
        for span, exp in expected_by_span.items():
            matched = span in rules_by_span
            rules_pred = rules_by_span.get(span)
            tfidf_pred = tfidf_by_span.get(span)
            if exp["label"] in ZERO_SUPPORT_LABELS or support[exp["label"]] <= 2:
                rare_rows.append(
                    {
                        "clause": exp["id"],
                        "label": exp["label"],
                        "secondary_candidate": exp.get("secondary_candidate"),
                        "training_support": EXPECTED_DEV_SUPPORT.get(exp["label"], 0),
                        "matched": matched,
                        "rules_pred": rules_pred["clause_type"] if rules_pred else None,
                        "tfidf_pred": tfidf_pred["clause_type"] if tfidf_pred else None,
                        "tfidf_confidence": tfidf_pred["confidence"] if tfidf_pred else None,
                        "tfidf_abstained_own": tfidf_pred["abstained"] if tfidf_pred else None,
                    }
                )
        # Keep the per-material matched pairs for the metrics below.
        matched_rules.extend(
            (exp, rules_by_span[span])
            for span, exp in expected_by_span.items()
            if span in rules_by_span
        )
        matched_tfidf.extend(
            (exp, tfidf_by_span[span])
            for span, exp in expected_by_span.items()
            if span in tfidf_by_span
        )
    seg_rules = exact_metrics(expected_all, rules_preds_all)
    seg_tfidf = exact_metrics(expected_all, tfidf_preds_all)
    assert seg_rules == seg_tfidf, (
        "segmentation differs between classifiers — harness broken: "
        f"rules={seg_rules} tfidf={seg_tfidf}"
    )
    cls_rules = classification_metrics(matched_rules)
    cls_tfidf = classification_metrics(matched_tfidf)
    return {
        "material": name,
        "contracts": len(contract_ids),
        "expected_clauses": len(expected_all),
        "predicted_segments": len(rules_preds_all),
        "invalid_predictions": invalid_predictions,
        "segmentation": seg_rules,
        "classification_rules": cls_rules,
        "classification_tfidf": cls_tfidf,
        "abstentions_rules": abstention_count(rules_preds_all, HARNESS_CONFIDENCE),
        "abstentions_tfidf_harness": abstention_count(tfidf_preds_all, HARNESS_CONFIDENCE),
        "abstentions_tfidf_own": sum(1 for p in tfidf_preds_all if p["abstained"]),
        "abstention_rate_rules": abstention_count(rules_preds_all, HARNESS_CONFIDENCE)
        / len(rules_preds_all)
        if rules_preds_all
        else 0.0,
        "abstention_rate_tfidf_harness": abstention_count(tfidf_preds_all, HARNESS_CONFIDENCE)
        / len(tfidf_preds_all)
        if tfidf_preds_all
        else 0.0,
        "abstention_rate_tfidf_own": sum(1 for p in tfidf_preds_all if p["abstained"])
        / len(tfidf_preds_all)
        if tfidf_preds_all
        else 0.0,
        "rules_latency_ms": rules_latency_ms,
        "tfidf_latency_ms": tfidf_latency_ms,
        "segment_latency_ms": segment_latency_ms,
        "support": support,
        "rare_rows": rare_rows,
    }


def _print_material(result: dict) -> None:
    rules, tfidf = result["classification_rules"], result["classification_tfidf"]
    seg = result["segmentation"]
    print(f"\n=== M2-B comparison [{result['material']}] ===")
    print(
        f"contracts={result['contracts']} "
        f"expected_clauses={result['expected_clauses']} "
        f"predicted_segments={result['predicted_segments']} "
        f"invalid_predictions={result['invalid_predictions']}"
    )
    print(
        f"SEGMENTATION exact (identical for both classifiers, asserted): "
        f"P={seg['precision']:.3f} R={seg['recall']:.3f} F1={seg['f1']:.3f} "
        f"(TP={seg['true_positives']}/{seg['expected']})"
    )
    print(
        f"RULES   classification on {rules['matched']} exact matches: "
        f"accuracy={rules['accuracy']:.3f} macro-F1={rules['macro_f1']:.3f} "
        f"correct={rules['correct']}"
    )
    print(
        f"TF-IDF  classification on {tfidf['matched']} exact matches: "
        f"accuracy={tfidf['accuracy']:.3f} macro-F1={tfidf['macro_f1']:.3f} "
        f"correct={tfidf['correct']}"
    )
    print(
        f"ABSTENTIONS rules (§5.4): {result['abstentions_rules']} "
        f"({result['abstention_rate_rules']:.1%} of predictions)"
    )
    print(
        f"ABSTENTIONS TF-IDF under §5.4 harness rule (other or conf < 0.5): "
        f"{result['abstentions_tfidf_harness']} "
        f"({result['abstention_rate_tfidf_harness']:.1%} of predictions)"
    )
    print(
        f"ABSTENTIONS TF-IDF under own 0.15 rule: "
        f"{result['abstentions_tfidf_own']} "
        f"({result['abstention_rate_tfidf_own']:.1%} of predictions)"
    )
    print("Per-class P/R/F1 (exact matches only) — rules vs TF-IDF:")
    labels = sorted(set(rules["per_class"]) | set(tfidf["per_class"]))
    for label in labels:
        r = rules["per_class"].get(label, {})
        t = tfidf["per_class"].get(label, {})
        print(
            f"  {label:20s} "
            f"rules P={r.get('precision', float('nan')):.2f} "
            f"R={r.get('recall', float('nan')):.2f} "
            f"F1={r.get('f1', float('nan')):.2f} n={r.get('support', 0)} | "
            f"tfidf P={t.get('precision', float('nan')):.2f} "
            f"R={t.get('recall', float('nan')):.2f} "
            f"F1={t.get('f1', float('nan')):.2f} n={t.get('support', 0)}"
        )
    print("Confusion RULES (expected -> predicted counts):")
    for true_label, row in sorted(rules["confusion"].items()):
        print(f"  {true_label:20s} {dict(sorted(row.items()))}")
    print("Confusion TF-IDF (expected -> predicted counts):")
    for true_label, row in sorted(tfidf["confusion"].items()):
        print(f"  {true_label:20s} {dict(sorted(row.items()))}")
    print("Rare-class detail (renewal / assignment / support <= 2 in this material):")
    for row in result["rare_rows"]:
        print(
            f"  {row['clause']:24s} gold={row['label']:20s} "
            f"rival={row['secondary_candidate']} "
            f"train_support={row['training_support']} "
            f"matched={row['matched']} rules={row['rules_pred']} "
            f"tfidf={row['tfidf_pred']} "
            f"tfidf_conf={row['tfidf_confidence']} "
            f"tfidf_abstained_own={row['tfidf_abstained_own']}"
        )


@pytest.mark.skipif(
    os.environ.get("PACTSCOPE_RUN_M2B_EVAL") != "1",
    reason=(
        "M2-B comparison runs ONCE, explicitly, after workstreams A "
        "(independent evaluation) and B (TF-IDF) are complete. "
        "Set PACTSCOPE_RUN_M2B_EVAL=1 to run it."
    ),
)
def test_m2b_comparison() -> None:
    """Rules vs TF-IDF on the same frozen test material (both splits).

    Measurement with a verdict, NOT a gate: passes when the comparison
    ran to completion and the harness invariants hold. A "TF-IDF is
    weaker" outcome is reported, never a suite failure.
    """
    load_before = os.getloadavg()
    # --- Retrain check (§3 of docs/m2/06): DEV only, config match. ---
    raw_config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    assert raw_config["classifier_version"] == CLASSIFIER_VERSION
    assert raw_config["training_data_version"] == "m2a-eval-1"
    assert raw_config["training_split"] == "dev"
    assert raw_config["training_clauses"] == 57
    assert raw_config["training_support"] == EXPECTED_DEV_SUPPORT
    assert raw_config["abstention_threshold"] == DEFAULT_CONFIG.abstention_threshold
    assert raw_config["min_support"] == DEFAULT_CONFIG.min_support
    assert raw_config["vectorizer"]["ngram_range"] == list(DEFAULT_CONFIG.ngram_range)
    assert raw_config["classifier"]["C"] == DEFAULT_CONFIG.classifier_c
    assert raw_config["classifier"]["solver"] == DEFAULT_CONFIG.solver
    assert raw_config["classifier"]["random_state"] == DEFAULT_CONFIG.random_state

    rows = load_dev_rows()
    assert len(rows) == 57
    texts = [row["text"] for row in rows]
    labels = [row["label"] for row in rows]
    t0 = time.perf_counter_ns()
    model = fit_tfidf(texts, labels, DEFAULT_CONFIG)
    retrain_ms = (time.perf_counter_ns() - t0) / 1e6
    assert model.training_support == EXPECTED_DEV_SUPPORT
    assert model.vocabulary_size == EXPECTED_VOCABULARY_SIZE
    assert len(model.classes) == EXPECTED_CLASSES_LEARNED
    assert "assignment" not in model.classes
    assert "renewal" not in model.classes
    # Determinism: a second fit agrees exactly on DEV (labels,
    # confidences, abstention flags — same check as B's training test).
    second = fit_tfidf(texts, labels, DEFAULT_CONFIG)
    assert second.vocabulary_size == model.vocabulary_size
    dev_segments = [{"text": t} for t in texts]
    first_preds = classify_segments(dev_segments, model)
    second_preds = classify_segments(dev_segments, second)
    assert [p["clause_type"] for p in second_preds] == [p["clause_type"] for p in first_preds]
    assert [p["confidence"] for p in second_preds] == [p["confidence"] for p in first_preds]
    assert [p["abstained"] for p in second_preds] == [p["abstained"] for p in first_preds]
    # Leakage re-check (same property as B's training test): the
    # retrained vocabulary holds NO token appearing only in TEST /
    # m2b-eval-1.
    analyzer = model.vectorizer.build_analyzer()
    dev_tokens = {token for row in rows for token in analyzer(row["text"])}
    eval_tokens = {token for text in load_eval_only_texts() for token in analyzer(text)}
    only_in_eval = eval_tokens - dev_tokens
    leaked = sorted(set(model.vectorizer.vocabulary_) & only_in_eval)
    assert leaked == [], f"retrained vocabulary leaked eval-only tokens: {leaked[:10]}"

    # --- Run both materials on the same frozen spans. ---
    m2a_manifest = load_m2a_manifest()
    test_result = _run_material(
        "m2a-eval-1 TEST",
        m2a_manifest,
        m2a_manifest["splits"]["test"],
        m2a_document_text_and_boundaries,
        model,
    )
    m2b_manifest = load_m2b_manifest()
    m2b_result = _run_material(
        "m2b-eval-1",
        m2b_manifest,
        m2b_manifest["splits"]["eval"],
        m2b_document_text_and_boundaries,
        model,
    )
    load_after = os.getloadavg()

    # --- Report. ---
    print("\n=== M2-B comparison: rules (m2a-rules-2) vs TF-IDF (m2a-tfidf-1) ===")
    print(
        f"TF-IDF retrained in-test from DEV only: {len(rows)} clauses, "
        f"vocabulary={model.vocabulary_size}, classes_learned={len(model.classes)}, "
        f"retrain_time={retrain_ms:.1f} ms (NOT part of inference latency)"
    )
    print(f"Load average before={load_before} after={load_after}")
    _print_material(test_result)
    _print_material(m2b_result)

    # Latency (local VM measurements — not production guarantees / SLAs).
    rules_lat = test_result["rules_latency_ms"] + m2b_result["rules_latency_ms"]
    tfidf_lat = test_result["tfidf_latency_ms"] + m2b_result["tfidf_latency_ms"]
    seg_lat = test_result["segment_latency_ms"] + m2b_result["segment_latency_ms"]
    rules_stats = latency_stats(rules_lat)
    tfidf_stats = latency_stats(tfidf_lat)
    seg_stats = latency_stats(seg_lat)
    print("\nLATENCY per clause (ms, local VM only — not an SLA):")
    print(
        f"  rules _classify:            n={rules_stats['n']:.0f} "
        f"mean={rules_stats['mean']:.3f} p50={rules_stats['p50']:.3f} "
        f"p95={rules_stats['p95']:.3f} min={rules_stats['min']:.3f} "
        f"max={rules_stats['max']:.3f}"
    )
    print(
        f"  TF-IDF classify_segments (incl. vectorization): "
        f"n={tfidf_stats['n']:.0f} "
        f"mean={tfidf_stats['mean']:.3f} p50={tfidf_stats['p50']:.3f} "
        f"p95={tfidf_stats['p95']:.3f} min={tfidf_stats['min']:.3f} "
        f"max={tfidf_stats['max']:.3f}"
    )
    print(
        f"  segment_document end-to-end per clause (context only): "
        f"n={seg_stats['n']:.0f} "
        f"mean={seg_stats['mean']:.3f} p50={seg_stats['p50']:.3f} "
        f"p95={seg_stats['p95']:.3f}"
    )

    # Training vs test support table (all 21 labels).
    print("\nSUPPORT TABLE (training DEV vs TEST gold vs m2b gold):")
    all_labels = sorted(
        set(EXPECTED_DEV_SUPPORT)
        | set(test_result["support"])
        | set(m2b_result["support"])
        | set(ZERO_SUPPORT_LABELS)
    )
    for label in all_labels:
        r_test = test_result["classification_rules"]["per_class"].get(label, {})
        t_test = test_result["classification_tfidf"]["per_class"].get(label, {})
        r_m2b = m2b_result["classification_rules"]["per_class"].get(label, {})
        t_m2b = m2b_result["classification_tfidf"]["per_class"].get(label, {})
        print(
            f"  {label:20s} train={EXPECTED_DEV_SUPPORT.get(label, 0):2d} "
            f"TEST={test_result['support'].get(label, 0):2d} "
            f"m2b={m2b_result['support'].get(label, 0):2d} "
            f"rules_F1_TEST={r_test.get('f1', float('nan')):.2f} "
            f"tfidf_F1_TEST={t_test.get('f1', float('nan')):.2f} "
            f"rules_F1_m2b={r_m2b.get('f1', float('nan')):.2f} "
            f"tfidf_F1_m2b={t_m2b.get('f1', float('nan')):.2f}"
        )

    # Verdict (docs/m2/06 §2.2 rule, applied by code, not by hand).
    verdict = verdict_for(
        {
            "test": {
                "rules_accuracy": test_result["classification_rules"]["accuracy"],
                "rules_macro_f1": test_result["classification_rules"]["macro_f1"],
                "tfidf_accuracy": test_result["classification_tfidf"]["accuracy"],
                "tfidf_macro_f1": test_result["classification_tfidf"]["macro_f1"],
                "tfidf_abstention_own": test_result["abstention_rate_tfidf_own"],
            },
            "m2b": {
                "rules_accuracy": m2b_result["classification_rules"]["accuracy"],
                "rules_macro_f1": m2b_result["classification_rules"]["macro_f1"],
                "tfidf_accuracy": m2b_result["classification_tfidf"]["accuracy"],
                "tfidf_macro_f1": m2b_result["classification_tfidf"]["macro_f1"],
                "tfidf_abstention_own": m2b_result["abstention_rate_tfidf_own"],
            },
        }
    )
    print(f"\nVERDICT: {verdict['verdict']} — {verdict['reason']}")
    print(
        "Activation recommendation follows docs/m2/06 §2.3 and is recorded "
        "in docs/m2/06 §9 (this test proposes nothing by itself)."
    )

    # --- Completion + harness-invariant assertions (NOT the verdict). ---
    assert test_result["expected_clauses"] == 58
    assert m2b_result["expected_clauses"] == 115
    assert test_result["predicted_segments"] > 0
    assert m2b_result["predicted_segments"] > 0
    assert test_result["invalid_predictions"] == 0
    assert m2b_result["invalid_predictions"] == 0
    # Matched pairs == segmentation true positives (same spans).
    assert (
        test_result["classification_rules"]["matched"]
        == test_result["segmentation"]["true_positives"]
    )
    assert (
        test_result["classification_tfidf"]["matched"]
        == test_result["segmentation"]["true_positives"]
    )
    assert (
        m2b_result["classification_rules"]["matched"]
        == m2b_result["segmentation"]["true_positives"]
    )
    assert (
        m2b_result["classification_tfidf"]["matched"]
        == m2b_result["segmentation"]["true_positives"]
    )
    for value in (
        test_result["segmentation"]["f1"],
        test_result["classification_rules"]["accuracy"],
        test_result["classification_rules"]["macro_f1"],
        test_result["classification_tfidf"]["accuracy"],
        test_result["classification_tfidf"]["macro_f1"],
        test_result["abstention_rate_rules"],
        test_result["abstention_rate_tfidf_harness"],
        test_result["abstention_rate_tfidf_own"],
        m2b_result["segmentation"]["f1"],
        m2b_result["classification_rules"]["accuracy"],
        m2b_result["classification_rules"]["macro_f1"],
        m2b_result["classification_tfidf"]["accuracy"],
        m2b_result["classification_tfidf"]["macro_f1"],
        m2b_result["abstention_rate_rules"],
        m2b_result["abstention_rate_tfidf_harness"],
        m2b_result["abstention_rate_tfidf_own"],
    ):
        assert math.isfinite(value)
    assert rules_lat and tfidf_lat
    assert all(math.isfinite(v) and v >= 0 for v in rules_lat)
    assert all(math.isfinite(v) and v >= 0 for v in tfidf_lat)
