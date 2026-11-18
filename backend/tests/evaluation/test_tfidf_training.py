"""Training reproducibility tests for the TF-IDF experiment (``m2a-tfidf-1``).

What is tested here (docs/m2/07 §6):

- Two fits from the same DEV data + seed produce identical predictions.
- LEAKAGE: the fitted vocabulary contains NO token that appears only
  in the held-out TEST split or in the independent ``m2b-eval-1``
  corpus — i.e. the vectorizer was fit on training data only.
- The per-class TRAINING support table (DEV, 57 clauses) is recorded
  and asserted, with the minimum-support rule applied.
- ``scripts/train-tfidf.py`` writes a valid artifact + config +
  summary, and the committed artifact's recorded SHA-256 matches the
  file on disk.
- The frozen segmenter is untouched: it still reports
  ``classifier_version == "m2a-rules-2"``, and TF-IDF classification
  of its spans returns those spans unchanged.

No database is needed by these tests (pure classification on fixture
text), but they live under ``tests/`` so the shared conftest session
fixture still runs; run serially like the rest of the suite.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import joblib

from app.ml.tfidf_classifier import (
    CLASSIFIER_VERSION,
    DEFAULT_CONFIG,
    classify_segments,
    fit_tfidf,
    predict_texts,
    reliably_learned_labels,
)
from app.services.segmentation import segment_document
from tests.evaluation.test_segmentation_eval import (
    document_text_and_boundaries,
    load_manifest,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
M2B_MANIFEST_PATH = FIXTURES / "m2b-eval" / "manifest.json"
CONFIG_PATH = Path(__file__).resolve().parent / "m2b-tfidf-config.json"
ARTIFACT_DIR = FIXTURES / "m2b-tfidf"
REPO_ROOT = Path(__file__).resolve().parents[3]
TRAIN_SCRIPT = REPO_ROOT / "scripts" / "train-tfidf.py"

# Per-class DEV training support (m2a-eval-1 DEV, 57 clauses, 4 contracts).
# Asserted, not just printed: a silent training-data change must fail.
EXPECTED_DEV_SUPPORT = {
    "confidentiality": 5,
    "data_protection": 1,
    "definitions": 6,
    "delivery": 4,
    "dispute_resolution": 2,
    "entire_agreement": 2,
    "force_majeure": 2,
    "governing_law": 3,
    "indemnity": 1,
    "ip": 2,
    "liability_cap": 6,
    "non_solicitation": 1,
    "notices": 3,
    "other": 1,
    "payment": 4,
    "survival": 2,
    "term": 4,
    "termination": 4,
    "warranties": 4,
}


def load_dev_rows() -> list[dict[str, str]]:
    """(contract, text, label) rows from the DEV split ONLY."""
    manifest = load_manifest()
    rows: list[dict[str, str]] = []
    for contract_id in manifest["splits"]["dev"]:
        for clause in manifest["contracts"][contract_id]["clauses"]:
            rows.append(
                {
                    "contract": contract_id,
                    "text": clause["expected_text"],
                    "label": clause["label"],
                }
            )
    return rows


def load_eval_only_texts() -> list[str]:
    """Clause texts that must NEVER be training data: TEST + m2b-eval-1."""
    manifest = load_manifest()
    texts = [
        clause["expected_text"]
        for contract_id in manifest["splits"]["test"]
        for clause in manifest["contracts"][contract_id]["clauses"]
    ]
    m2b = json.loads(M2B_MANIFEST_PATH.read_text(encoding="utf-8"))
    texts.extend(
        clause["expected_text"]
        for contract in m2b["contracts"].values()
        for clause in contract["clauses"]
    )
    return texts


def test_dev_training_support_table() -> None:
    """Per-class TRAINING support, printed and asserted (docs/m2/07 §3)."""
    rows = load_dev_rows()
    assert len(rows) == 57
    model = fit_tfidf([row["text"] for row in rows], [row["label"] for row in rows])
    assert model.training_support == EXPECTED_DEV_SUPPORT
    print("\nTraining support (DEV, 57 clauses):")
    for label in sorted(model.training_support):
        count = model.training_support[label]
        learned = "learned" if count >= model.config.min_support else "REPORTED ONLY"
        print(f"  {label:20s} {count}  {learned}")
    # Labels with zero DEV support can never be predicted by this model.
    assert "assignment" not in model.training_support
    assert "renewal" not in model.training_support
    assert "assignment" not in model.classes
    assert "renewal" not in model.classes
    # Minimum-support rule: only 10 of 19 present labels reach support >= 3.
    assert reliably_learned_labels(model.training_support) == [
        "confidentiality",
        "definitions",
        "delivery",
        "governing_law",
        "liability_cap",
        "notices",
        "payment",
        "term",
        "termination",
        "warranties",
    ]


def test_two_fits_identical_predictions() -> None:
    """Determinism: two fits from the same data + seed agree exactly."""
    rows = load_dev_rows()
    texts = [row["text"] for row in rows]
    labels = [row["label"] for row in rows]
    first = fit_tfidf(texts, labels, DEFAULT_CONFIG)
    second = fit_tfidf(texts, labels, DEFAULT_CONFIG)
    first_preds = predict_texts(first, texts)
    second_preds = predict_texts(second, texts)
    assert [p.clause_type for p in first_preds] == [p.clause_type for p in second_preds]
    assert [p.confidence for p in first_preds] == [p.confidence for p in second_preds]
    assert [p.abstained for p in first_preds] == [p.abstained for p in second_preds]
    assert first.vocabulary_size == second.vocabulary_size


def test_unseen_vocabulary_abstains_on_dev_model() -> None:
    """Gibberish (no shared vocabulary) abstains under the DEV model.

    With 19 classes the zero-vector prediction's max probability sits
    near the uniform level (~1/19), below the 0.15 threshold — the
    model says it does not know, which is the honest answer here.
    """
    rows = load_dev_rows()
    model = fit_tfidf([row["text"] for row in rows], [row["label"] for row in rows])
    (prediction,) = predict_texts(model, ["zebra quantum fjord xylophone"])
    assert prediction.confidence < model.config.abstention_threshold
    assert prediction.abstained is True


def test_no_leakage_vocabulary_is_training_only() -> None:
    """The vocabulary holds NO token appearing only in TEST / m2b-eval-1."""
    rows = load_dev_rows()
    model = fit_tfidf([row["text"] for row in rows], [row["label"] for row in rows])
    analyzer = model.vectorizer.build_analyzer()
    dev_tokens = {token for row in rows for token in analyzer(row["text"])}
    eval_tokens = {token for text in load_eval_only_texts() for token in analyzer(text)}
    only_in_eval = eval_tokens - dev_tokens
    leaked = sorted(set(model.vectorizer.vocabulary_) & only_in_eval)
    assert leaked == [], f"vocabulary leaked eval-only tokens: {leaked[:10]}"


def test_training_script_writes_valid_artifact(tmp_path: Path) -> None:
    """``scripts/train-tfidf.py`` produces artifact + config + summary."""
    result = subprocess.run(
        [sys.executable, str(TRAIN_SCRIPT), "--out-dir", str(tmp_path)],
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT),
        timeout=300,
    )
    assert result.returncode == 0, result.stderr
    summary = json.loads(result.stdout)
    assert summary["classifier_version"] == CLASSIFIER_VERSION
    assert summary["training_clauses"] == 57
    assert summary["training_support"] == EXPECTED_DEV_SUPPORT
    artifact_path = tmp_path / "model.joblib"
    assert artifact_path.exists()
    assert (tmp_path / "config.json").exists()
    assert (tmp_path / "summary.json").exists()
    recorded_sha = json.loads((tmp_path / "summary.json").read_text())["artifact_sha256"]
    assert recorded_sha == hashlib.sha256(artifact_path.read_bytes()).hexdigest()
    # The saved artifact predicts identically to a fresh in-memory fit.
    rows = load_dev_rows()
    texts = [row["text"] for row in rows]
    fresh = fit_tfidf(texts, [row["label"] for row in rows])
    payload = joblib.load(artifact_path)
    assert payload["classifier_version"] == CLASSIFIER_VERSION
    assert payload["training_data_version"] == "m2a-eval-1"
    from app.ml.tfidf_classifier import FittedTfidfModel, TfidfConfig

    loaded = FittedTfidfModel(
        vectorizer=payload["vectorizer"],
        classifier=payload["classifier"],
        config=TfidfConfig.from_dict(payload["config"]),
        classes=tuple(payload["classes"]),
        training_support=payload["training_support"],
    )
    assert [p.clause_type for p in predict_texts(loaded, texts)] == [
        p.clause_type for p in predict_texts(fresh, texts)
    ]


def test_committed_artifact_matches_recorded_sha() -> None:
    """The committed artifact's SHA-256 matches its committed summary."""
    summary_path = ARTIFACT_DIR / "summary.json"
    artifact_path = ARTIFACT_DIR / "model.joblib"
    assert summary_path.exists(), "run scripts/train-tfidf.py to create it"
    assert artifact_path.exists(), "run scripts/train-tfidf.py to create it"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["artifact_sha256"] == hashlib.sha256(artifact_path.read_bytes()).hexdigest()
    assert summary["training_support"] == EXPECTED_DEV_SUPPORT
    assert summary["classifier_version"] == CLASSIFIER_VERSION


def test_saved_config_matches_code_defaults() -> None:
    """The saved evaluation config is the config the code actually uses."""
    raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    assert raw["classifier_version"] == CLASSIFIER_VERSION
    assert raw["training_data_version"] == "m2a-eval-1"
    assert raw["training_split"] == "dev"
    assert raw["training_clauses"] == 57
    assert raw["training_support"] == EXPECTED_DEV_SUPPORT
    assert raw["abstention_threshold"] == DEFAULT_CONFIG.abstention_threshold
    assert raw["min_support"] == DEFAULT_CONFIG.min_support
    assert raw["vectorizer"]["ngram_range"] == list(DEFAULT_CONFIG.ngram_range)
    assert raw["classifier"]["C"] == DEFAULT_CONFIG.classifier_c
    assert raw["classifier"]["solver"] == DEFAULT_CONFIG.solver
    assert raw["classifier"]["random_state"] == DEFAULT_CONFIG.random_state


def test_frozen_segmenter_untouched_and_spans_preserved() -> None:
    """Segmenter still ``m2a-rules-2``; TF-IDF returns its spans unchanged."""
    text, _boundaries, pages = document_text_and_boundaries("dev-nda-01.pdf")
    segmented = segment_document(pages)
    assert len(segmented) == 18
    assert {c.classifier_version for c in segmented} == {"m2a-rules-2"}
    segments = [
        {
            "start_char": c.start_char,
            "end_char": c.end_char,
            "text": text[c.start_char : c.end_char],
        }
        for c in segmented
    ]
    rows = load_dev_rows()
    model = fit_tfidf([row["text"] for row in rows], [row["label"] for row in rows])
    results = classify_segments(segments, model)
    assert len(results) == len(segments)
    for segment, result in zip(segments, results, strict=True):
        assert result["start_char"] == segment["start_char"]
        assert result["end_char"] == segment["end_char"]
        assert result["classifier_version"] == CLASSIFIER_VERSION
