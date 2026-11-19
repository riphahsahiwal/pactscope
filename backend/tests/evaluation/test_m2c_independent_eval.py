"""M2-C evaluation controls: corpus ``m2c-eval-1`` integrity + frozen baseline.

This file is owned by M2-C workstream A (evaluation controls). It does
two things:

(a) a dataset-integrity test (always runs, no segmenter needed) that
    checks the ``m2c-eval-1`` manifest and fixtures are internally
    consistent — version, per-file SHA-256, document-text SHA-256,
    spans that reconstruct exactly, spans in document order and
    non-overlapping, labels inside the 21-label taxonomy set, DEV/TEST
    disjoint at the contract level, and all 21 labels present in EACH
    split;
(b) a baseline evaluation test (gated on ``PACTSCOPE_RUN_M2C_EVAL=1``)
    that runs the FROZEN ``m2a-rules-2`` classifier ONCE over both
    splits of ``m2c-eval-1`` and asserts the carryover thresholds on
    the TEST split (docs/m2/08 §1.4 — exact F1 >= 0.70, accuracy >=
    0.75, macro-F1 >= 0.60, abstention <= 0.25), printing the full
    per-split / per-contract / per-numbering-style report including
    the NEW completeness metric (correctly segmented AND classified
    clauses / all expected clauses). The DEV split is evaluated and
    reported in full but its threshold comparison is NOT asserted:
    the thresholds are the held-out TEST-split gate (docs/m2/03 §6),
    and the M2-A DEV smoke run likewise scored below the bars
    (exact F1 0.355, docs/m2/03 §8) — "the gate working as designed".
    The baseline DEV miss (exact F1 0.660, accuracy 0.710) is
    recorded in docs/m2/08 §1.3, not hidden; it is the finding
    workstream B works from.

The corpus ``m2c-eval-1`` (``backend/tests/fixtures/m2c-eval/``) is a
THIRD authoring voice, separate from ``m2a-eval-1`` and ``m2b-eval-1``
— Australian companies, AUD amounts, 2028 dates, New South Wales
governing law; new contract types (franchise, joint venture, SaaS
subscription, lease, manufacturing, research collaboration,
sponsorship, warehousing); numbering schemes lettered-upper,
section-numbered, title-case-unnumbered (mixed with a numbered
closing section), clause-numbered-period, bare-numbered,
article-numbered, lettered-lower, and mixed (docs/m2/08 §1.2).

The classifier under test is FROZEN (``m2a-rules-2``; hash verified
in docs/m2/08 §1.1): no classifier, label, threshold, or dataset
change was made in response to any number this file produces. The
baseline measures the old rules; it does not contaminate the corpus.

Metric definitions are EXACTLY docs/m2/03 §5: the pure metric
functions (``exact_metrics``, ``lenient_metrics``,
``classification_metrics``) and the real-segmenter adapter
(``load_segmenter``) are imported from the M2-A harness module
(``tests.evaluation.test_segmentation_eval``) so the definitions
cannot drift; only the fixture loader and the split driver are
local, because they point at the ``m2c-eval`` fixtures and the
dev/test splits. The completeness metric is defined in docs/m2/08
§1.4: correctly segmented AND classified clauses divided by all
expected clauses (a stricter end-to-end figure than accuracy over
matched pairs alone).

Run ONCE, explicitly, after the corpus is final:
``PACTSCOPE_RUN_M2C_EVAL=1 backend/.venv/bin/python -m pytest
backend/tests/evaluation/test_m2c_independent_eval.py -q -s``
from the repository root (pytest itself runs with cwd ``backend/``,
as CI does). Without the variable the evaluation test skips; the
dataset-integrity test below always runs (it needs no segmenter).

No claim of real-world generalization is made from synthetic data,
from any corpus (docs/m2/03 §12.4).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path

import pytest

from app.services.extraction import parse_document
from app.services.segmentation import (
    ACTIVE_CLASSIFIER_VERSION,
    CLASSIFIER_VERSION,
)
from tests.evaluation.test_segmentation_eval import (
    _CONFIDENCE_WORDS,
    LOW_CONFIDENCE,
    TAXONOMY_LABELS,
    _overlap,
    check_thresholds,
    classification_metrics,
    exact_metrics,
    lenient_metrics,
    load_segmenter,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "m2c-eval"
MANIFEST_PATH = FIXTURES / "manifest.json"
DATASET_VERSION = "m2c-eval-1"

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

# Carryover thresholds (docs/m2/08 §1.4 — M2-A §6 thresholds, recorded
# BEFORE the run). They are the HELD-OUT TEST-split gate (docs/m2/03 §6);
# the DEV split is evaluated and reported in full but not gated — see the
# module docstring. The M2-A DEV smoke run likewise missed the bars
# (exact F1 0.355, docs/m2/03 §8) and that was the gate working as
# designed, not a suite failure.
SEG_F1_MIN = 0.70
CLS_ACC_MIN = 0.75
CLS_MACRO_F1_MIN = 0.60
ABSTENTION_MAX = 0.25

EXPECTED_CONTRACTS = 8
EXPECTED_CLAUSES = 118
EXPECTED_DEV_CLAUSES = 60
EXPECTED_TEST_CLAUSES = 58


def load_manifest() -> dict:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["dataset_version"] == DATASET_VERSION, manifest.get("dataset_version")
    return manifest


def document_text_and_boundaries(filename: str) -> tuple[str, list[int], list]:
    """Extract a fixture with the real M1 pipeline.

    Returns (joined text, page-start offsets, extracted pages). The
    joined text uses the dataset coordinate system: page texts joined
    with a single ``"\\n"`` separator (docs/m2/03 §3). A DOCX is one
    page, so its text is unchanged.
    """
    data = (FIXTURES / filename).read_bytes()
    mime = PDF_MIME if filename.endswith(".pdf") else DOCX_MIME
    result = parse_document(data, mime)
    text = "\n".join(p.text for p in result.pages)
    boundaries = []
    offset = 0
    for i, p in enumerate(result.pages):
        boundaries.append(offset)
        offset += len(p.text) + (1 if i + 1 < len(result.pages) else 0)
    return text, boundaries, result.pages


def evaluate_split(manifest: dict, split: str, segmenter) -> dict:
    """Run the segmenter over every contract in one split.

    Same metric definitions as the M2-A harness ``evaluate_split``
    (docs/m2/03 §5): exact-boundary segmentation P/R/F1 (headline),
    lenient character-overlap (diagnostic), classification over
    exactly-matched pairs only, abstentions (label ``other`` or
    confidence < 0.5) over all valid predicted segments (the M2-B
    corrected denominator, docs/m2/03 §12.6). Additionally: the
    completeness metric (correctly segmented AND classified clauses /
    all expected clauses) and an exact-segmentation breakdown per
    numbering scheme (from the manifest's ``numbering_scheme`` field).
    """
    expected_all: list[dict] = []
    predicted_all: list[dict] = []
    matched_pairs: list[tuple[dict, dict]] = []
    abstentions = 0
    invalid_predictions = 0
    errors: list[dict] = []
    extra_predictions: list[dict] = []
    per_contract: dict[str, dict] = {}
    per_style_expected: dict[str, list[dict]] = {}
    per_style_predicted: dict[str, list[dict]] = {}
    for contract_id in manifest["splits"][split]:
        contract = manifest["contracts"][contract_id]
        text, boundaries, pages = document_text_and_boundaries(contract["filename"])
        expected = contract["clauses"]
        predicted_raw = segmenter(pages, text)
        predicted: list[dict] = []
        for p in predicted_raw:
            start, end = p["start_char"], p["end_char"]
            if not (0 <= start < end <= len(text)):
                invalid_predictions += 1
                continue
            confidence = p.get("confidence", 1.0)
            if isinstance(confidence, str):
                # M2-A segmenter confidence words (docs/m2/03 §4).
                confidence = {"low": 0.3, "medium": 0.7, "high": 0.9}[confidence]
            predicted.append(
                {
                    "start_char": start,
                    "end_char": end,
                    "clause_type": p.get("clause_type", "other"),
                    "confidence": float(confidence),
                }
            )
        expected_all.extend(expected)
        predicted_all.extend(predicted)
        style = contract["numbering_scheme"]
        per_style_expected.setdefault(style, []).extend(expected)
        per_style_predicted.setdefault(style, []).extend(predicted)
        expected_spans = {(e["start_char"], e["end_char"]) for e in expected}
        for p in predicted:
            if (p["start_char"], p["end_char"]) not in expected_spans:
                extra_predictions.append(
                    {
                        "contract": contract_id,
                        "clause_type": p["clause_type"],
                        "confidence": p["confidence"],
                        "span": (p["start_char"], p["end_char"]),
                        "text_preview": text[p["start_char"] : p["start_char"] + 80].replace(
                            "\n", " "
                        ),
                    }
                )
        for p in predicted:
            if p["clause_type"] == "other" or p["confidence"] < LOW_CONFIDENCE:
                abstentions += 1
        for e in expected:
            span = (e["start_char"], e["end_char"])
            match = next(
                (p for p in predicted if (p["start_char"], p["end_char"]) == span),
                None,
            )
            if match is not None:
                matched_pairs.append((e, match))
                best_overlap = 1.0
            else:
                best = max(
                    (
                        _overlap(
                            e["start_char"],
                            e["end_char"],
                            p["start_char"],
                            p["end_char"],
                        )
                        / max(1, e["end_char"] - e["start_char"])
                        for p in predicted
                    ),
                    default=0.0,
                )
                best_overlap = best
            errors.append(
                {
                    "contract": contract_id,
                    "clause": e["id"],
                    "label": e["label"],
                    "ambiguous": e["ambiguous"],
                    "matched_exact": match is not None,
                    "best_overlap": round(best_overlap, 3),
                    "predicted_label": match["clause_type"] if match else None,
                }
            )
        per_contract[contract_id] = exact_metrics(expected, predicted)
    seg = exact_metrics(expected_all, predicted_all)
    lenient = lenient_metrics(expected_all, predicted_all)
    cls = classification_metrics(matched_pairs)
    abstention_rate = abstentions / len(predicted_all) if predicted_all else 0.0
    # Completeness (docs/m2/08 §1.4): correctly segmented AND classified
    # clauses / all expected clauses. Stricter than accuracy over matched
    # pairs alone: a clause lost to a boundary miss counts here, not just
    # against segmentation recall.
    correctly_segmented_and_classified = sum(
        1 for e, p in matched_pairs if e["label"] == p["clause_type"]
    )
    completeness = correctly_segmented_and_classified / len(expected_all) if expected_all else 0.0
    per_style = {
        style: exact_metrics(per_style_expected[style], per_style_predicted[style])
        for style in sorted(per_style_expected)
    }
    return {
        "split": split,
        "contracts": len(manifest["splits"][split]),
        "expected_clauses": len(expected_all),
        "predicted_segments": len(predicted_all),
        "invalid_predictions": invalid_predictions,
        "segmentation": seg,
        "lenient": lenient,
        "classification": cls,
        "abstentions": abstentions,
        "abstention_rate": abstention_rate,
        "completeness": completeness,
        "correctly_segmented_and_classified": correctly_segmented_and_classified,
        "errors": errors,
        "extra_predictions": extra_predictions,
        "per_contract": per_contract,
        "per_style": per_style,
    }


def print_report(result: dict, segmenter_name: str) -> None:
    seg, lenient, cls = (
        result["segmentation"],
        result["lenient"],
        result["classification"],
    )
    print(
        f"\n=== M2-C baseline evaluation [{result['split']} split] segmenter={segmenter_name} ==="
    )
    print(
        f"contracts={result['contracts']} "
        f"expected_clauses={result['expected_clauses']} "
        f"predicted_segments={result['predicted_segments']} "
        f"invalid_predictions={result['invalid_predictions']}"
    )
    print(
        f"SEGMENTATION exact: P={seg['precision']:.3f} "
        f"R={seg['recall']:.3f} F1={seg['f1']:.3f} "
        f"(TP={seg['true_positives']}/{seg['expected']})"
    )
    print(
        f"SEGMENTATION lenient (diagnostic): P={lenient['precision']:.3f} "
        f"R={lenient['recall']:.3f} F1={lenient['f1']:.3f}"
    )
    print(
        f"CLASSIFICATION on {cls['matched']} exact matches: "
        f"accuracy={cls['accuracy']:.3f} macro-F1={cls['macro_f1']:.3f} "
        f"correct={cls['correct']}"
    )
    print(
        f"COMPLETENESS (segmented AND classified correctly / all expected): "
        f"{result['completeness']:.3f} "
        f"({result['correctly_segmented_and_classified']}/{result['expected_clauses']})"
    )
    print(f"ABSTENTIONS: {result['abstentions']} ({result['abstention_rate']:.1%} of predictions)")
    print("Per-contract exact segmentation P/R/F1:")
    for contract_id, vals in sorted(result["per_contract"].items()):
        print(
            f"  {contract_id:24s} P={vals['precision']:.2f} "
            f"R={vals['recall']:.2f} F1={vals['f1']:.2f} "
            f"TP={vals['true_positives']}/{vals['expected']}"
        )
    print("Per-numbering-style exact segmentation P/R/F1:")
    for style, vals in sorted(result["per_style"].items()):
        print(
            f"  {style:24s} P={vals['precision']:.2f} "
            f"R={vals['recall']:.2f} F1={vals['f1']:.2f} "
            f"TP={vals['true_positives']}/{vals['expected']}"
        )
    print("Per-class P/R/F1 (exact matches only):")
    for label, vals in sorted(cls["per_class"].items()):
        print(
            f"  {label:20s} P={vals['precision']:.2f} "
            f"R={vals['recall']:.2f} F1={vals['f1']:.2f} "
            f"n={vals['support']}"
        )
    print("Confusion (expected -> predicted counts):")
    for true_label, row in sorted(cls["confusion"].items()):
        print(f"  {true_label:20s} {dict(sorted(row.items()))}")
    print("Per-case errors (unmatched expected clauses first):")
    for err in result["errors"]:
        if not err["matched_exact"]:
            print(
                f"  MISS {err['contract']} {err['clause']} "
                f"label={err['label']} ambiguous={err['ambiguous']} "
                f"best_overlap={err['best_overlap']}"
            )
    for err in result["errors"]:
        if err["matched_exact"] and err["predicted_label"] != err["label"]:
            print(
                f"  WRONG-LABEL {err['contract']} {err['clause']} "
                f"expected={err['label']} "
                f"predicted={err['predicted_label']}"
            )
    if result["extra_predictions"]:
        print("Extra predicted segments (no exact expected match):")
        for extra in result["extra_predictions"]:
            print(
                f"  EXTRA {extra['contract']} span={extra['span']} "
                f"label={extra['clause_type']} "
                f"conf={extra['confidence']:.1f} "
                f"text={extra['text_preview']!r}"
            )
    print("Threshold comparison (carryover bars, docs/m2/08 §1.4):")
    checks = [
        ("segmentation exact F1", seg["f1"], SEG_F1_MIN, ">="),
        ("classification accuracy", cls["accuracy"], CLS_ACC_MIN, ">="),
        ("classification macro-F1", cls["macro_f1"], CLS_MACRO_F1_MIN, ">="),
        ("abstention rate", result["abstention_rate"], ABSTENTION_MAX, "<="),
    ]
    for name, value, threshold, op in checks:
        passed = value >= threshold if op == ">=" else value <= threshold
        print(f"  {name}: {value:.3f} {op} {threshold} -> {'PASS' if passed else 'MISS'}")
    failures = check_thresholds(result)
    if failures:
        print("  Carryover-bar misses: " + "; ".join(failures))
    else:
        print("  All carryover-bar metrics pass.")


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_m2c_dataset_integrity() -> None:
    """Manifest + fixtures are internally consistent (no segmenter needed)."""
    manifest = load_manifest()
    assert set(manifest["splits"]) == {"dev", "test"}
    dev = manifest["splits"]["dev"]
    test = manifest["splits"]["test"]
    assert len(dev) == 4 and len(test) == 4
    assert not (set(dev) & set(test)), "DEV/TEST must be disjoint at contract level"
    assert len(manifest["contracts"]) == EXPECTED_CONTRACTS
    total = 0
    labels_seen: set[str] = set()
    labels_per_split: dict[str, set[str]] = {"dev": set(), "test": set()}
    for contract_id, contract in manifest["contracts"].items():
        assert contract["split"] in ("dev", "test")
        assert contract_id in manifest["splits"][contract["split"]]
        assert contract["numbering_scheme"], contract_id
        path = FIXTURES / contract["filename"]
        assert path.exists(), path
        assert hashlib.sha256(path.read_bytes()).hexdigest() == contract["sha256"], contract_id
        text, _, _ = document_text_and_boundaries(contract["filename"])
        assert (
            hashlib.sha256(text.encode("utf-8")).hexdigest() == contract["document_text_sha256"]
        ), contract_id
        prev_end = -1
        for clause in contract["clauses"]:
            assert clause["label"] in TAXONOMY_LABELS, clause
            labels_seen.add(clause["label"])
            labels_per_split[contract["split"]].add(clause["label"])
            assert 0 <= clause["start_char"] < clause["end_char"] <= len(text)
            assert clause["start_char"] >= prev_end, "spans out of order"
            assert text[clause["start_char"] : clause["end_char"]] == (clause["expected_text"]), (
                clause["id"]
            )
            assert clause["start_page"] <= clause["end_page"]
            prev_end = clause["end_char"]
            total += 1
    assert total == EXPECTED_CLAUSES, total
    assert labels_seen == TAXONOMY_LABELS, (
        f"all 21 taxonomy labels must be present; missing: {sorted(TAXONOMY_LABELS - labels_seen)}"
    )
    for split, seen in labels_per_split.items():
        assert seen == TAXONOMY_LABELS, (
            f"split {split} must cover all 21 labels; missing: {sorted(TAXONOMY_LABELS - seen)}"
        )


@pytest.mark.skipif(
    os.environ.get("PACTSCOPE_RUN_M2C_EVAL") != "1",
    reason=(
        "M2-C baseline evaluation runs ONCE, explicitly, after the "
        "corpus is final, on the coordinator's go-ahead. "
        "Set PACTSCOPE_RUN_M2C_EVAL=1 to run it."
    ),
)
def test_m2c_baseline_evaluation() -> None:
    """Baseline of the FROZEN ``m2a-rules-2`` on ``m2c-eval-1`` (DEV + TEST).

    Runs the frozen rules once over both splits and asserts the
    carryover thresholds on the TEST split only (docs/m2/08 §1.4;
    thresholds are the held-out TEST-split gate, docs/m2/03 §6).
    The DEV split is evaluated and reported in full — its threshold
    comparison is printed, not asserted — because DEV is the
    development split workstream B tunes against, and the M2-A DEV
    smoke run likewise missed the bars (exact F1 0.355, docs/m2/03
    §8). The baseline DEV numbers are recorded in docs/m2/08 §1.3;
    no rule, label, threshold, or dataset change is made in response
    to them. Requires the real segmenter.
    """
    manifest = load_manifest()
    segmenter, mode = load_segmenter()
    assert mode == "real", (
        "baseline evaluation needs the frozen real segmenter; only the test stub is available"
    )
    results = {}
    for split, expected_clauses in (
        ("dev", EXPECTED_DEV_CLAUSES),
        ("test", EXPECTED_TEST_CLAUSES),
    ):
        result = evaluate_split(manifest, split, segmenter)
        print_report(result, "real (frozen m2a-rules-2, m2c baseline)")
        assert result["expected_clauses"] == expected_clauses
        assert len(result["errors"]) == expected_clauses
        assert result["predicted_segments"] > 0
        for value in (
            result["segmentation"]["f1"],
            result["segmentation"]["precision"],
            result["segmentation"]["recall"],
            result["lenient"]["f1"],
            result["classification"]["accuracy"],
            result["classification"]["macro_f1"],
            result["abstention_rate"],
            result["completeness"],
        ):
            assert math.isfinite(value)
        if split == "test":
            # The carryover bars are the TEST-split gate (docs/m2/03 §6).
            failures = check_thresholds(result)
            assert not failures, f"{split} split misses carryover bars: {failures}"
        results[split] = result
    assert results["dev"]["expected_clauses"] + results["test"]["expected_clauses"] == (
        EXPECTED_CLAUSES
    )


# ---------------------------------------------------------------------------
# Workstream B: new-rules gate (m2c-rules-1) — appended at A's hook.
#
# The gate runs BOTH rule versions over the same DEV + TEST splits via
# the same harness adapter, so the before/after comparison is
# like-for-like:
#   (a) frozen ``m2a-rules-2`` run explicitly through a versioned
#       adapter, asserting exact reproduction of A's baseline numbers
#       (docs/m2/08 §1.3): DEV TP 31, exact F1 0.660, completeness
#       22/60; TEST TP 36, exact F1 0.706, completeness 30/58. This
#       proves the old code path is untouched by B's changes — the
#       default ``segment_document(pages)`` call in A's baseline test
#       above must keep reproducing the same numbers with no version
#       argument at all.
#   (b) ``m2c-rules-1`` (the active version, docs/m2/01 §14) over the
#       same splits, printing the same per-split / per-style report.
#       The TEST split asserts the carryover thresholds (docs/m2/08
#       §1.4 — exact F1 >= 0.70, accuracy >= 0.75, macro-F1 >= 0.60,
#       abstention <= 0.25) AND the completeness floor (TEST >= 0.517,
#       DEV >= 0.367 — the ``m2a-rules-2`` baseline on the same
#       material), with zero invalid predictions. DEV thresholds are
#       printed, not asserted, exactly as in A's baseline test.
# The gate test FAILS on any missed threshold; no test label,
# threshold, or expected boundary was changed to pass it.
# ---------------------------------------------------------------------------

# Baseline numbers (docs/m2/08 §1.3) the frozen path must reproduce.
BASELINE_DEV_TP = 31
BASELINE_DEV_F1 = 0.660
BASELINE_DEV_COMPLETENESS = 22 / 60
BASELINE_TEST_TP = 36
BASELINE_TEST_F1 = 0.706
BASELINE_TEST_COMPLETENESS = 30 / 58

# Completeness floors (docs/m2/08 §1.4): the new rules must meet or
# beat the frozen baseline's completeness on the same material.
COMPLETENESS_DEV_MIN = BASELINE_DEV_COMPLETENESS
COMPLETENESS_TEST_MIN = BASELINE_TEST_COMPLETENESS


def _versioned_segmenter(version: str):
    """Adapter over ``segment_document(pages, classifier_version=version)``.

    Mirrors the M2-A harness ``_real_segmenter`` (same dict protocol,
    same confidence-word mapping) but pins the rule version explicitly,
    so the frozen and the new rule sets can be run side by side over
    the same corpus without touching the module default.
    """

    from app.services.segmentation import segment_document

    def run(pages: list, text: str) -> list[dict]:
        return [
            {
                "start_char": c.start_char,
                "end_char": c.end_char,
                "clause_type": c.clause_type,
                "confidence": _CONFIDENCE_WORDS.get(c.classification_confidence, 0.9),
            }
            for c in segment_document(pages, classifier_version=version)
        ]

    return run


@pytest.mark.skipif(
    os.environ.get("PACTSCOPE_RUN_M2C_EVAL") != "1",
    reason=(
        "M2-C new-rules gate runs ONCE, explicitly, with the baseline "
        "evaluation above. Set PACTSCOPE_RUN_M2C_EVAL=1 to run it."
    ),
)
def test_m2c_new_rules_gate() -> None:
    """New-rules gate: frozen baseline reproduction + ``m2c-rules-1``.

    (a) proves the frozen ``m2a-rules-2`` path is untouched by
    reproducing A's baseline numbers exactly through an explicit
    version argument; (b) runs ``m2c-rules-1`` and asserts the TEST
    carryover thresholds plus the completeness floors on both splits.
    """
    manifest = load_manifest()
    # (a) Frozen baseline reproduction, version pinned explicitly.
    for split, expected_tp, expected_f1, expected_completeness in (
        ("dev", BASELINE_DEV_TP, BASELINE_DEV_F1, BASELINE_DEV_COMPLETENESS),
        ("test", BASELINE_TEST_TP, BASELINE_TEST_F1, BASELINE_TEST_COMPLETENESS),
    ):
        result = evaluate_split(manifest, split, _versioned_segmenter(CLASSIFIER_VERSION))
        print_report(result, f"real (frozen {CLASSIFIER_VERSION}, baseline reproduction)")
        assert result["segmentation"]["true_positives"] == expected_tp, (
            f"{split}: frozen baseline TP changed "
            f"({result['segmentation']['true_positives']} != {expected_tp}) — "
            "the frozen path was altered"
        )
        assert result["segmentation"]["f1"] == pytest.approx(expected_f1, abs=0.001), (
            f"{split}: frozen baseline F1 changed"
        )
        assert result["completeness"] == pytest.approx(expected_completeness), (
            f"{split}: frozen baseline completeness changed"
        )
    # (b) New rules.
    for split in ("dev", "test"):
        result = evaluate_split(manifest, split, _versioned_segmenter(ACTIVE_CLASSIFIER_VERSION))
        print(
            f"\n=== M2-C new-rules gate [{split} split] "
            f"segmenter=real ({ACTIVE_CLASSIFIER_VERSION}) ==="
        )
        print_report(result, f"real ({ACTIVE_CLASSIFIER_VERSION}, new-rules gate)")
        assert result["invalid_predictions"] == 0, (
            f"{split}: {result['invalid_predictions']} invalid predicted segments"
        )
        if split == "test":
            failures = check_thresholds(result)
            assert not failures, f"{split} split misses carryover bars: {failures}"
            assert result["completeness"] >= COMPLETENESS_TEST_MIN, (
                f"test completeness {result['completeness']:.3f} "
                f"< baseline floor {COMPLETENESS_TEST_MIN:.3f}"
            )
        else:
            # DEV thresholds are printed, not asserted (same scope as
            # A's baseline test); the completeness floor IS asserted —
            # the new rules must not lose completeness on DEV either.
            assert result["completeness"] >= COMPLETENESS_DEV_MIN, (
                f"dev completeness {result['completeness']:.3f} "
                f"< baseline floor {COMPLETENESS_DEV_MIN:.3f}"
            )
