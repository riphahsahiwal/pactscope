"""M2-A evaluation harness: segmentation + classification metrics.

Evaluates a clause segmenter against the synthetic gold dataset
``m2a-eval-1`` (``backend/tests/fixtures/m2-eval/``). The expected
boundaries in the manifest were authored in the dataset generator and
located in the real M1 extracted text — this harness never computes
expectations from the code under test.

Segmenter protocol (workstream C implements this; see docs/m2/03 §6):
the harness calls ``segmenter(pages, text)`` where ``pages`` is the
list of M1 ``ExtractedPage`` objects and ``text`` is the joined
document text (pages joined with a single ``"\\n"`` separator — the
dataset's coordinate system, docs/m2/03 §3). A segmenter may use
either argument. It returns a list of dicts with ``start_char``,
``end_char``, ``clause_type`` (taxonomy v0.1 label) and optional
``confidence`` (a float in [0, 1], or one of the strings ``"low"`` /
``"medium"`` / ``"high"`` as produced by the M2-A segmenter, mapped
to 0.3 / 0.7 / 0.9 by the adapter below).

Metrics (definitions in docs/m2/03 §4):
- Segmentation headline: EXACT-boundary match (start_char AND end_char
  both exact) — precision / recall / F1.
- Secondary, never mixed into the headline: lenient character-overlap
  score (mean best-overlap per expected clause and per predicted
  segment, combined as F1).
- Classification: accuracy + per-class P/R/F1 + confusion matrix,
  computed over exactly-matched segment pairs only; plus abstention
  counts (predicted ``other`` or confidence < 0.5).

Pass thresholds (docs/m2/03 §5, written BEFORE the final run):
segmentation exact F1 >= 0.70, classification accuracy >= 0.75,
classification macro-F1 >= 0.60, abstention rate <= 0.25 — all on the
held-out TEST split. The DEV split is for rule development; its test
gates on the same thresholds only when the real segmenter is present.

Phase 1 status: workstream C's segmentation code HAS landed in the
working tree (``backend/app/services/segmentation.py``,
``segment_document(pages)``), so the dev-split smoke run below uses the
REAL segmenter. The test-only stub (``_stub_segmenter``) remains as a
fallback if the real module is absent, and is clearly marked, defined
in THIS TEST FILE ONLY, and never shipped. In stub mode the dev test
verifies harness mechanics only and does NOT gate on thresholds. The
held-out test is skipped unless ``PACTSCOPE_RUN_HELDOUT_EVAL=1``
(Phase 2, coordinator go-ahead only); when that variable is set, the
real segmenter MUST be importable and the thresholds MUST pass, or the
test fails.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

from app.services.extraction import parse_document

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "m2-eval"
MANIFEST_PATH = FIXTURES / "manifest.json"
DATASET_VERSION = "m2a-eval-1"

# --- Pass thresholds (must match docs/m2/03-evaluation.md §5) -------------
SEG_F1_MIN = 0.70
CLS_ACC_MIN = 0.75
CLS_MACRO_F1_MIN = 0.60
ABSTENTION_MAX = 0.25
LOW_CONFIDENCE = 0.5

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

TAXONOMY_LABELS = {
    "definitions",
    "confidentiality",
    "term",
    "termination",
    "renewal",
    "payment",
    "delivery",
    "warranties",
    "liability_cap",
    "indemnity",
    "ip",
    "governing_law",
    "dispute_resolution",
    "assignment",
    "force_majeure",
    "data_protection",
    "non_solicitation",
    "notices",
    "entire_agreement",
    "survival",
    "other",
}


# ---------------------------------------------------------------------------
# Pure metric functions (no I/O, no segmenter) — unit-tested below.
# ---------------------------------------------------------------------------


def exact_metrics(expected: list[dict], predicted: list[dict]) -> dict:
    """Exact-boundary segmentation P/R/F1.

    A predicted segment is a true positive only when (start_char,
    end_char) equals an expected clause's span exactly. Each expected
    span matches at most one prediction.
    """
    expected_spans = {(e["start_char"], e["end_char"]) for e in expected}
    predicted_spans = [(p["start_char"], p["end_char"]) for p in predicted]
    tp = len(expected_spans & set(predicted_spans))
    precision = tp / len(predicted_spans) if predicted_spans else 0.0
    recall = tp / len(expected_spans) if expected_spans else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall > 0 else 0.0
    return {
        "true_positives": tp,
        "predicted": len(predicted_spans),
        "expected": len(expected_spans),
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def _overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> int:
    return max(0, min(a_end, b_end) - max(a_start, b_start))


def lenient_metrics(expected: list[dict], predicted: list[dict]) -> dict:
    """Lenient character-overlap score (diagnostic only, never the headline).

    For each expected clause, the best overlap with any predicted segment
    divided by the clause length (recall-like); for each predicted
    segment, the best overlap with any expected clause divided by its
    length (precision-like). Combined as an F1 over the two means.
    """
    if not expected or not predicted:
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0}
    recalls = []
    for e in expected:
        best = max(
            _overlap(e["start_char"], e["end_char"], p["start_char"], p["end_char"])
            for p in predicted
        )
        recalls.append(best / max(1, e["end_char"] - e["start_char"]))
    precisions = []
    for p in predicted:
        best = max(
            _overlap(p["start_char"], p["end_char"], e["start_char"], e["end_char"])
            for e in expected
        )
        precisions.append(best / max(1, p["end_char"] - p["start_char"]))
    recall = sum(recalls) / len(recalls)
    precision = sum(precisions) / len(precisions)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall > 0 else 0.0
    return {"precision": precision, "recall": recall, "f1": f1}


def classification_metrics(
    matched_pairs: list[tuple[dict, dict]],
) -> dict:
    """Accuracy + per-class P/R/F1 + confusion over exact-matched pairs.

    Each pair is (expected clause, predicted segment) with identical
    spans. ``other`` predicted with low confidence still counts by its
    label; abstentions are counted separately by the caller.
    """
    labels = sorted({e["label"] for e, _ in matched_pairs})
    per_class: dict[str, dict] = {}
    confusion: dict[str, dict[str, int]] = {}
    correct = 0
    for e, p in matched_pairs:
        true, pred = e["label"], p["clause_type"]
        confusion.setdefault(true, {})
        confusion[true][pred] = confusion[true].get(pred, 0) + 1
        if true == pred:
            correct += 1
    for label in labels:
        tp = confusion.get(label, {}).get(label, 0)
        predicted_total = sum(row.get(label, 0) for row in confusion.values())
        actual_total = sum(confusion.get(label, {}).values())
        precision = tp / predicted_total if predicted_total else 0.0
        recall = tp / actual_total if actual_total else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall > 0 else 0.0
        per_class[label] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "support": actual_total,
        }
    accuracy = correct / len(matched_pairs) if matched_pairs else 0.0
    macro_f1 = sum(v["f1"] for v in per_class.values()) / len(per_class) if per_class else 0.0
    return {
        "accuracy": accuracy,
        "macro_f1": macro_f1,
        "matched": len(matched_pairs),
        "correct": correct,
        "per_class": per_class,
        "confusion": confusion,
    }


# ---------------------------------------------------------------------------
# Dataset loading + evaluation driver
# ---------------------------------------------------------------------------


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
    """Run the segmenter over every contract in a split; return metrics."""
    expected_all: list[dict] = []
    predicted_all: list[dict] = []
    matched_pairs: list[tuple[dict, dict]] = []
    abstentions = 0
    invalid_predictions = 0
    errors: list[dict] = []
    extra_predictions: list[dict] = []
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
    seg = exact_metrics(expected_all, predicted_all)
    lenient = lenient_metrics(expected_all, predicted_all)
    cls = classification_metrics(matched_pairs)
    abstention_rate = abstentions / len(predicted_all) if predicted_all else 0.0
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
        "errors": errors,
        "extra_predictions": extra_predictions,
    }


def print_report(result: dict, segmenter_name: str) -> None:
    seg, lenient, cls = (
        result["segmentation"],
        result["lenient"],
        result["classification"],
    )
    print(f"\n=== M2-A evaluation [{result['split']} split] segmenter={segmenter_name} ===")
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
    print("Per-class P/R/F1 (exact matches only):")
    for label, vals in sorted(cls["per_class"].items()):
        print(
            f"  {label:20s} P={vals['precision']:.2f} "
            f"R={vals['recall']:.2f} F1={vals['f1']:.2f} "
            f"n={vals['support']}"
        )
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


def check_thresholds(result: dict) -> list[str]:
    """Return a list of threshold failures (empty = pass)."""
    failures = []
    seg, cls = result["segmentation"], result["classification"]
    if seg["f1"] < SEG_F1_MIN:
        failures.append(f"segmentation exact F1 {seg['f1']:.3f} < {SEG_F1_MIN}")
    if cls["accuracy"] < CLS_ACC_MIN:
        failures.append(f"classification accuracy {cls['accuracy']:.3f} < {CLS_ACC_MIN}")
    if cls["macro_f1"] < CLS_MACRO_F1_MIN:
        failures.append(f"classification macro-F1 {cls['macro_f1']:.3f} < {CLS_MACRO_F1_MIN}")
    if result["abstention_rate"] > ABSTENTION_MAX:
        failures.append(f"abstention rate {result['abstention_rate']:.3f} > {ABSTENTION_MAX}")
    return failures


# ---------------------------------------------------------------------------
# Segmenter loading. Real code first; test-only stub fallback (Phase 1).
# ---------------------------------------------------------------------------

_HEADING_RE = re.compile(r"^(?:\d+\.\d+(?:\([a-z]\))?|\d+\.|[A-Z][A-Z &/'-]{4,})\b.*$")
_KEYWORDS = [
    ("definition", "definitions"),
    ("confidential", "confidentiality"),
    ("term", "term"),
    ("terminat", "termination"),
    ("renew", "renewal"),
    ("fee", "payment"),
    ("pay", "payment"),
    ("deliver", "delivery"),
    ("service", "delivery"),
    ("warrant", "warranties"),
    ("liabilit", "liability_cap"),
    ("indemnif", "indemnity"),
    ("intellectual property", "ip"),
    ("governing law", "governing_law"),
    ("dispute", "dispute_resolution"),
    ("arbitration", "dispute_resolution"),
    ("assign", "assignment"),
    ("force majeure", "force_majeure"),
    ("data protection", "data_protection"),
    ("personal data", "data_protection"),
    ("solicit", "non_solicitation"),
    ("notice", "notices"),
    ("entire agreement", "entire_agreement"),
    ("surviv", "survival"),
]


def _stub_segmenter(pages: list, text: str) -> list[dict]:
    """TEST STUB ONLY — naive heading-regex splitter, never shipped.

    Splits at lines that look like numbered or ALL-CAPS headings and
    labels by keyword. It cannot see unnumbered, unheaded clauses and
    merges them into their neighbours; that weakness is intentional —
    the stub exists to exercise the harness, not to pass thresholds.
    """
    lines = text.splitlines(keepends=True)
    starts: list[int] = []
    offset = 0
    line_offsets: list[tuple[int, int, str]] = []
    for line in lines:
        line_offsets.append((offset, offset + len(line), line.rstrip("\n")))
        offset += len(line)
    for start, _, line in line_offsets:
        if _HEADING_RE.match(line.strip()):
            starts.append(start)
    segments = []
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(text)
        chunk = text[start:end].lower()
        label = "other"
        for keyword, mapped in _KEYWORDS:
            if keyword in chunk:
                label = mapped
                break
        segments.append(
            {
                "start_char": start,
                "end_char": end,
                "clause_type": label,
                "confidence": 0.9 if label != "other" else 0.4,
            }
        )
    return segments


_CONFIDENCE_WORDS = {"low": 0.3, "medium": 0.7, "high": 0.9}


def _real_segmenter(pages: list, text: str) -> list[dict]:
    """Adapter over workstream C's ``segment_document(pages)``.

    Converts ``SegmentedClause`` objects to the harness dict protocol.
    The segmenter's confidence words map to numbers here (low 0.3 /
    medium 0.7 / high 0.9) so the abstention rule (confidence < 0.5)
    treats ``low`` as an abstention.
    """
    from app.services.segmentation import segment_document

    return [
        {
            "start_char": c.start_char,
            "end_char": c.end_char,
            "clause_type": c.clause_type,
            "confidence": _CONFIDENCE_WORDS.get(c.classification_confidence, 0.9),
        }
        for c in segment_document(pages)
    ]


def load_segmenter() -> tuple[object, str]:
    """Return (segmenter callable, mode): 'real' or 'stub' (Phase 1)."""
    try:
        from app.services import segmentation  # noqa: F401

        return _real_segmenter, "real"
    except ImportError:
        return _stub_segmenter, "stub"


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_segmentation_metrics_hand_computed() -> None:
    expected = [
        {"start_char": 0, "end_char": 10},
        {"start_char": 10, "end_char": 20},
    ]
    predicted = [
        {"start_char": 0, "end_char": 10, "clause_type": "term"},
        {"start_char": 10, "end_char": 21, "clause_type": "term"},
    ]
    m = exact_metrics(expected, predicted)
    assert m["true_positives"] == 1
    assert m["precision"] == pytest.approx(0.5)
    assert m["recall"] == pytest.approx(0.5)
    assert m["f1"] == pytest.approx(0.5)
    assert exact_metrics(expected, expected)["f1"] == pytest.approx(1.0)
    assert exact_metrics(expected, [])["f1"] == pytest.approx(0.0)


def test_lenient_metrics_hand_computed() -> None:
    expected = [{"start_char": 0, "end_char": 100}]
    predicted = [{"start_char": 0, "end_char": 50, "clause_type": "term"}]
    m = lenient_metrics(expected, predicted)
    assert m["recall"] == pytest.approx(0.5)
    assert m["precision"] == pytest.approx(1.0)
    assert m["f1"] == pytest.approx(2 / 3)
    assert lenient_metrics(expected, expected)["f1"] == pytest.approx(1.0)


def test_classification_metrics_hand_computed() -> None:
    pairs = [
        ({"label": "term"}, {"clause_type": "term"}),
        ({"label": "term"}, {"clause_type": "payment"}),
        ({"label": "payment"}, {"clause_type": "payment"}),
    ]
    m = classification_metrics(pairs)
    assert m["accuracy"] == pytest.approx(2 / 3)
    assert m["per_class"]["term"]["recall"] == pytest.approx(0.5)
    assert m["per_class"]["payment"]["precision"] == pytest.approx(0.5)
    assert m["confusion"]["term"]["payment"] == 1


def test_dataset_integrity() -> None:
    """Manifest + fixtures are internally consistent (no segmenter needed)."""
    import hashlib

    manifest = load_manifest()
    assert set(manifest["splits"]) == {"dev", "test"}
    assert len(manifest["splits"]["dev"]) == 4
    assert len(manifest["splits"]["test"]) == 4
    assert not (set(manifest["splits"]["dev"]) & set(manifest["splits"]["test"])), (
        "a contract must be in exactly one split"
    )
    total = 0
    for contract_id, contract in manifest["contracts"].items():
        assert contract["split"] in ("dev", "test")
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
            assert 0 <= clause["start_char"] < clause["end_char"] <= len(text)
            assert clause["start_char"] >= prev_end, "spans out of order"
            assert text[clause["start_char"] : clause["end_char"]] == (clause["expected_text"]), (
                clause["id"]
            )
            assert clause["start_page"] <= clause["end_page"]
            prev_end = clause["end_char"]
            total += 1
    assert total == 115, total


def test_dev_split_evaluation() -> None:
    """Phase 1 smoke run on the DEV split.

    With the real segmenter present this gates on the §5 thresholds.
    In stub mode (workstream C not landed) it verifies harness mechanics
    only and states so — thresholds are NOT asserted against the stub.
    """
    manifest = load_manifest()
    segmenter, mode = load_segmenter()
    result = evaluate_split(manifest, "dev", segmenter)
    print_report(result, f"{mode} (dev smoke)")
    assert result["expected_clauses"] == 57
    assert len(result["errors"]) == 57
    assert result["segmentation"]["expected"] == 57
    assert result["segmentation"]["f1"] >= 0.0
    assert result["lenient"]["f1"] >= result["segmentation"]["f1"]
    if mode == "real":
        failures = check_thresholds(result)
        assert not failures, "; ".join(failures)
    else:
        print("STUB MODE: thresholds not gated — harness mechanics only.")


@pytest.mark.skipif(
    os.environ.get("PACTSCOPE_RUN_HELDOUT_EVAL") != "1",
    reason=(
        "Phase 2 only: held-out final evaluation runs on the coordinator's "
        "go-ahead, after workstream C's segmentation code is merged. "
        "Set PACTSCOPE_RUN_HELDOUT_EVAL=1 to run it."
    ),
)
def test_held_out_evaluation() -> None:
    """Phase 2 final evaluation on the HELD-OUT test split.

    Requires the real segmenter; fails if any §5 threshold is missed.
    """
    manifest = load_manifest()
    segmenter, mode = load_segmenter()
    assert mode == "real", (
        "held-out evaluation needs workstream C's real segmenter; only the test stub is available"
    )
    result = evaluate_split(manifest, "test", segmenter)
    print_report(result, "real (held-out final)")
    failures = check_thresholds(result)
    assert not failures, "; ".join(failures)
