"""M3-A workstream A: corpus ``m2d-eval-1`` integrity + frozen baseline.

This file is owned by M3-A workstream A (evaluation controls). It does
two things:

(a) a dataset-integrity test (always runs, no segmenter needed) that
    checks the ``m2d-eval-1`` manifest and fixtures are internally
    consistent — version, per-file SHA-256, document-text SHA-256,
    spans that reconstruct exactly, spans in document order and
    non-overlapping, labels inside the 21-label taxonomy set, DEV/TEST
    disjoint at the contract level, and all 21 labels present in EACH
    split;
(b) a baseline evaluation test (gated on ``PACTSCOPE_RUN_M2D_EVAL=1``)
    that runs the FROZEN ``m2c-rules-1`` classifier ONCE over both
    splits of ``m2d-eval-1`` and prints the full per-split /
    per-contract / per-numbering-style report including the
    completeness metric (correctly segmented AND classified clauses /
    all expected clauses). The classifier is pinned LITERALLY to the
    frozen ``m2c-rules-1`` (M3-B-R2: the active version is now
    ``m2c-rules-2``, so this file no longer uses
    ``ACTIVE_CLASSIFIER_VERSION``): the module default of
    ``segment_document`` is still the frozen ``m2a-rules-2``, so a
    default call would measure the wrong rules.

The corpus ``m2d-eval-1`` (``backend/tests/fixtures/m2d-eval/``) is a
FOURTH authoring voice, separate from ``m2a-eval-1``,
``m2b-eval-1`` and ``m2c-eval-1`` — Canadian companies and people,
CAD amounts, 2028 dates, Ontario governing law; plain-language
"will" drafter's voice, amounts in figures only, lowercase
cross-references; new contract types (employment, construction,
publishing, escrow, transportation, loan, settlement, agency);
numbering schemes lettered-upper, title-case-unnumbered (with no
numbered closing section), section-numbered, bare-numbered,
clause-numbered-period, article-numbered, lettered-lower, and mixed
(docs/m3/01-fourth-corpus-evaluation.md §1.2).

The classifier under test is FROZEN (``m2c-rules-1``; hash verified
in docs/m3/01 §1.1): no classifier, label, threshold, or dataset
change was made in response to any number this file produces. The
baseline measures the active rules on independently authored
material; it does not contaminate the corpus.

Threshold policy (deliberate, M2-B precedent, docs/m2/03 §12.2):
the M2-A carryover bars (docs/m3/01 §1.4 — exact F1 >= 0.70,
accuracy >= 0.75, macro-F1 >= 0.60, abstention <= 0.25 on the
held-out TEST split) are the REFERENCE bar for this run, not a
suite gate. This test passes when the evaluation ran and its
numbers were recorded (counts match, metrics finite); the threshold
comparison is printed in the report and recorded in docs/m3/01
§1.3. A miss does NOT fail the suite and does NOT trigger any
classifier change: the rules are frozen for this workstream, no
rule fix is in scope, and a poor score is a valid finding to be
reported plainly. The DEV split is evaluated and reported in full
but its threshold comparison is NOT asserted either: the thresholds
are the held-out TEST-split gate (docs/m2/03 §6), and the M2-A DEV
smoke run likewise scored below the bars (exact F1 0.355,
docs/m2/03 §8) — "the gate working as designed".

Metric definitions are EXACTLY docs/m2/03 §5: the pure metric
functions (``exact_metrics``, ``lenient_metrics``,
``classification_metrics``) are imported from the M2-A harness
module (``tests.evaluation.test_segmentation_eval``) so the
definitions cannot drift; only the fixture loader and the split
driver are local, because they point at the ``m2d-eval`` fixtures
and the dev/test splits. The completeness metric is defined in
docs/m2/08 §1.4: correctly segmented AND classified clauses divided
by all expected clauses (a stricter end-to-end figure than accuracy
over matched pairs alone).

Run ONCE, explicitly, after the corpus is final:
``PACTSCOPE_RUN_M2D_EVAL=1 backend/.venv/bin/python -m pytest
backend/tests/evaluation/test_m2d_independent_eval.py -q -s``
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
from app.services.segmentation import CLASSIFIER_VERSION_V1
from tests.evaluation.test_segmentation_eval import (
    _CONFIDENCE_WORDS,
    LOW_CONFIDENCE,
    TAXONOMY_LABELS,
    _overlap,
    check_thresholds,
    classification_metrics,
    exact_metrics,
    lenient_metrics,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "m2d-eval"
MANIFEST_PATH = FIXTURES / "manifest.json"
DATASET_VERSION = "m2d-eval-1"

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

# Carryover thresholds (docs/m3/01 §1.4 — M2-A §6 thresholds, recorded
# BEFORE the run). They are the HELD-OUT TEST-split reference bar
# (docs/m2/03 §6); the DEV split is evaluated and reported in full
# but not gated — see the module docstring. Per the M2-B precedent
# (docs/m2/03 §12.2) a miss does NOT fail this test: the frozen rules
# are measured, not fixed, in this workstream.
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


def _versioned_segmenter(version: str):
    """Adapter over ``segment_document(pages, classifier_version=version)``.

    Mirrors the M2-A harness ``_real_segmenter`` (same dict protocol,
    same confidence-word mapping) but pins the rule version explicitly.
    The M3-A baseline MUST use this adapter with the frozen
    ``m2c-rules-1`` pinned literally (M3-B-R2: the active version is
    now ``m2c-rules-2``): the module default of ``segment_document``
    is still the frozen ``m2a-rules-2``, so a default call would
    measure the wrong rules.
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
        f"\n=== M3-A baseline evaluation [{result['split']} split] segmenter={segmenter_name} ==="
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
    print("Threshold comparison (carryover bars, docs/m3/01 §1.4):")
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


def test_m2d_dataset_integrity() -> None:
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
    os.environ.get("PACTSCOPE_RUN_M2D_EVAL") != "1",
    reason=(
        "M3-A baseline evaluation runs ONCE, explicitly, after the "
        "corpus is final, on the coordinator's go-ahead. "
        "Set PACTSCOPE_RUN_M2D_EVAL=1 to run it."
    ),
)
def test_m2d_baseline_evaluation() -> None:
    """Baseline of the FROZEN ``m2c-rules-1`` on ``m2d-eval-1`` (DEV + TEST).

    Runs the frozen active rules once over both splits through the
    explicit ``classifier_version=ACTIVE_CLASSIFIER_VERSION`` adapter
    (the ``segment_document`` default is still ``m2a-rules-2`` and
    must NOT be used here) and prints the full report. The carryover
    bars (docs/m3/01 §1.4) are the held-out TEST-split reference bar
    (docs/m2/03 §6); per the M2-B precedent (docs/m2/03 §12.2) a
    missed bar does NOT fail this test — the frozen rules are
    measured, not fixed, in this workstream, and a poor score is a
    valid finding recorded in docs/m3/01 §1.3. The test asserts the
    evaluation ran correctly: clause counts match, predictions were
    produced, and every metric is finite. Requires the real segmenter.
    """
    manifest = load_manifest()
    # M3-B-R2: pinned to the FROZEN ``m2c-rules-1`` by literal — the
    # active version has moved to ``m2c-rules-2`` (docs/m3/20), and
    # this test measures the frozen v1 baseline, not the live rules.
    segmenter = _versioned_segmenter("m2c-rules-1")
    assert CLASSIFIER_VERSION_V1 == "m2c-rules-1", CLASSIFIER_VERSION_V1
    results = {}
    for split, expected_clauses in (
        ("dev", EXPECTED_DEV_CLAUSES),
        ("test", EXPECTED_TEST_CLAUSES),
    ):
        result = evaluate_split(manifest, split, segmenter)
        print_report(result, "real (frozen m2c-rules-1, m2d baseline)")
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
        results[split] = result
    assert results["dev"]["expected_clauses"] + results["test"]["expected_clauses"] == (
        EXPECTED_CLAUSES
    )
