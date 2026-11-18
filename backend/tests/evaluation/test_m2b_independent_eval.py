"""M2-B independent evaluation: frozen ``m2a-rules-2`` vs corpus ``m2b-eval-1``.

This is the untouched external check (founder authorization 2026-11-19
02:35 PKT, §1; docs/m2/03 §12). The corpus ``m2b-eval-1``
(``backend/tests/fixtures/m2b-eval/``) was authored by a SEPARATE
generator from ``m2a-eval-1`` — different parties, terms, amounts,
dates, governing law, clause text, and numbering schemes (Article,
lettered ``A.``/``B.``, ``Clause N:``, bare-numbered, title-case
unnumbered headings). The classifier under test is FROZEN
(``m2a-rules-2``, commit ``e84a360``; hashes in docs/m2/03 §12.1):
no classifier, label, threshold, or dataset change was made in
response to any number this file produces.

Metric definitions are EXACTLY docs/m2/03 §5: the pure metric
functions (``exact_metrics``, ``lenient_metrics``,
``classification_metrics``) and the real-segmenter adapter
(``_real_segmenter``) are imported from the M2-A harness module
(``tests.evaluation.test_segmentation_eval``) so the definitions
cannot drift; only the fixture loader and the split driver are
local, because they point at the ``m2b-eval`` fixtures and the
single ``eval`` split.

The evaluation is an external CHECK, not a gate on the rules: the
M2-A thresholds (§6 — exact F1 >= 0.70, accuracy >= 0.75, macro-F1
>= 0.60, abstention <= 0.25) are the reference bar, recorded in
docs/m2/03 §12.2 BEFORE the run. The test PASSES if the evaluation
ran and its numbers were recorded (it asserts the run completed and
the metrics are finite); a missed threshold is reported in the
printed report and in docs/m2/03 §13, and NEVER triggers a
classifier change, a re-run with tweaks, or a suite failure.

Run ONCE, explicitly, after the corpus is final:
``PACTSCOPE_RUN_M2B_EVAL=1 backend/.venv/bin/python -m pytest
backend/tests/evaluation/test_m2b_independent_eval.py -q -s``
from the repository root. Without the variable the evaluation test
skips; the dataset-integrity test below always runs (it needs no
segmenter) and mirrors ``test_dataset_integrity`` in the M2-A
harness.

No claim of real-world generalization is made from synthetic data,
from either corpus (docs/m2/03 §12.4).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path

import pytest

from app.services.extraction import parse_document
from tests.evaluation.test_segmentation_eval import (
    LOW_CONFIDENCE,
    TAXONOMY_LABELS,
    _overlap,
    check_thresholds,
    classification_metrics,
    exact_metrics,
    lenient_metrics,
    load_segmenter,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "m2b-eval"
MANIFEST_PATH = FIXTURES / "manifest.json"
DATASET_VERSION = "m2b-eval-1"

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

# Reference bar (docs/m2/03 §12.2 — M2-A §6 thresholds, recorded BEFORE
# the run). Used for the printed comparison only; a miss never fails
# this test (see the module docstring).
SEG_F1_MIN = 0.70
CLS_ACC_MIN = 0.75
CLS_MACRO_F1_MIN = 0.60
ABSTENTION_MAX = 0.25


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


def evaluate_eval_split(manifest: dict, segmenter) -> dict:
    """Run the segmenter over every contract in the ``eval`` split.

    Same metric definitions as the M2-A harness ``evaluate_split``
    (docs/m2/03 §5): exact-boundary segmentation P/R/F1 (headline),
    lenient character-overlap (diagnostic), classification over
    exactly-matched pairs only, abstentions (label ``other`` or
    confidence < 0.5) over all predictions.
    """
    expected_all: list[dict] = []
    predicted_all: list[dict] = []
    matched_pairs: list[tuple[dict, dict]] = []
    abstentions = 0
    invalid_predictions = 0
    errors: list[dict] = []
    extra_predictions: list[dict] = []
    per_contract: dict[str, dict] = {}
    for contract_id in manifest["splits"]["eval"]:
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
    return {
        "split": "eval",
        "contracts": len(manifest["splits"]["eval"]),
        "expected_clauses": len(expected_all),
        "predicted_segments": len(predicted_all),
        "invalid_predictions": invalid_predictions,
        "segmentation": seg,
        "lenient": lenient,
        "classification": cls,
        "abstentions": abstentions,
        "abstention_rate": abstention_rate,
        "errors": errors,
        "extra_predictions": extra_predictions,
        "per_contract": per_contract,
    }


def print_report(result: dict, segmenter_name: str) -> None:
    seg, lenient, cls = (
        result["segmentation"],
        result["lenient"],
        result["classification"],
    )
    print(f"\n=== M2-B independent evaluation [eval split] segmenter={segmenter_name} ===")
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
    print(f"ABSTENTIONS: {result['abstentions']} ({result['abstention_rate']:.1%} of predictions)")
    print("Per-contract exact segmentation P/R/F1:")
    for contract_id, vals in sorted(result["per_contract"].items()):
        print(
            f"  {contract_id:20s} P={vals['precision']:.2f} "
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
    print("Threshold comparison (reference bar, docs/m2/03 §12.2 — NOT a gate):")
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
        print("  Reference-bar misses (reported, not failing): " + "; ".join(failures))
    else:
        print("  All reference-bar metrics pass.")


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_m2b_dataset_integrity() -> None:
    """Manifest + fixtures are internally consistent (no segmenter needed)."""
    manifest = load_manifest()
    assert set(manifest["splits"]) == {"eval"}
    assert len(manifest["splits"]["eval"]) == 7
    total = 0
    labels_seen: set[str] = set()
    for contract_id, contract in manifest["contracts"].items():
        assert contract["split"] == "eval"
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
            assert 0 <= clause["start_char"] < clause["end_char"] <= len(text)
            assert clause["start_char"] >= prev_end, "spans out of order"
            assert text[clause["start_char"] : clause["end_char"]] == (clause["expected_text"]), (
                clause["id"]
            )
            assert clause["start_page"] <= clause["end_page"]
            prev_end = clause["end_char"]
            total += 1
    assert total == 115, total
    assert labels_seen == TAXONOMY_LABELS, (
        f"all 21 taxonomy labels must be present; missing: {sorted(TAXONOMY_LABELS - labels_seen)}"
    )


@pytest.mark.skipif(
    os.environ.get("PACTSCOPE_RUN_M2B_EVAL") != "1",
    reason=(
        "M2-B independent evaluation runs ONCE, explicitly, after the "
        "corpus is final, on the coordinator's go-ahead. "
        "Set PACTSCOPE_RUN_M2B_EVAL=1 to run it."
    ),
)
def test_m2b_independent_evaluation() -> None:
    """Independent evaluation of the FROZEN ``m2a-rules-2`` on ``m2b-eval-1``.

    External CHECK, not a gate: this test PASSES if the evaluation ran
    and its numbers were recorded (asserts the run completed and the
    metrics are finite). A missed reference-bar threshold is reported
    in the printed report and in docs/m2/03 §13, and NEVER triggers a
    classifier change, a dataset change, or a re-run with tweaks.
    Requires the real segmenter.
    """
    manifest = load_manifest()
    segmenter, mode = load_segmenter()
    assert mode == "real", (
        "independent evaluation needs the frozen real segmenter; only the test stub is available"
    )
    result = evaluate_eval_split(manifest, segmenter)
    print_report(result, "real (frozen m2a-rules-2, independent eval)")
    # The run completed and the metrics are finite — that is the pass
    # condition. Threshold comparison is printed above, not asserted.
    assert result["expected_clauses"] == 115
    assert len(result["errors"]) == 115
    assert result["segmentation"]["expected"] == 115
    assert result["predicted_segments"] > 0
    for value in (
        result["segmentation"]["f1"],
        result["segmentation"]["precision"],
        result["segmentation"]["recall"],
        result["lenient"]["f1"],
        result["classification"]["accuracy"],
        result["classification"]["macro_f1"],
        result["abstention_rate"],
    ):
        assert math.isfinite(value)
