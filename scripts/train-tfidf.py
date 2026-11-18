#!/usr/bin/env python3
"""Train the M2-B TF-IDF classification experiment (``m2a-tfidf-1``).

Deterministic, no network, no database. Loads the AUTHORIZED training
data only — the ``m2a-eval-1`` DEV split (57 clauses, 4 contracts) —
fits the vectorizer + classifier from
``backend/tests/evaluation/m2b-tfidf-config.json``, and writes the
fitted artifact + config + summary under
``backend/tests/fixtures/m2b-tfidf/`` for inspection.

Artifact strategy (docs/m2/07 §6): the gate test RETRAINS from the
committed training data on every run, so the persisted artifact is
for inspection only — it is never loaded by the application or by any
gate test. The artifact is a ``joblib`` dump; ``joblib.load`` executes
arbitrary code on untrusted files (CVE-2020-13092), so only artifacts
this repository produced may ever be loaded, and only by inspection
tooling.

Usage (from the repo root, with the repo venv):

    backend/.venv/bin/python scripts/train-tfidf.py [--out-dir DIR]

The summary JSON records the artifact SHA-256, the training support
table, the vocabulary size, and the in-sample accuracy (1.0 is
memorization on 57 clauses, not evidence — the honest estimate is the
leave-one-contract-out accuracy in the config file).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"

sys.path.insert(0, str(BACKEND_DIR))

import joblib  # noqa: E402
from sklearn.metrics import accuracy_score  # noqa: E402

from app.ml.tfidf_classifier import (  # noqa: E402
    CLASSIFIER_VERSION,
    TfidfConfig,
    fit_tfidf,
    predict_texts,
)

DEFAULT_CONFIG_PATH = BACKEND_DIR / "tests" / "evaluation" / "m2b-tfidf-config.json"
DEFAULT_MANIFEST_PATH = BACKEND_DIR / "tests" / "fixtures" / "m2-eval" / "manifest.json"
DEFAULT_OUT_DIR = BACKEND_DIR / "tests" / "fixtures" / "m2b-tfidf"


def load_training_rows(manifest_path: Path) -> list[dict[str, str]]:
    """Load (contract, text, label) rows from the DEV split ONLY.

    ``expected_text`` is the clause text as the frozen segmenter
    produces it (heading + body). TEST and ``m2b-eval-1`` are never
    read here.
    """
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest["dataset_version"] != "m2a-eval-1":
        raise ValueError(f"unexpected dataset version: {manifest['dataset_version']!r}")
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


def load_config(config_path: Path) -> TfidfConfig:
    """Rebuild the training config from the saved evaluation config."""
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    if raw["classifier_version"] != CLASSIFIER_VERSION:
        raise ValueError(f"config is for {raw['classifier_version']!r}, not {CLASSIFIER_VERSION!r}")
    vectorizer = raw["vectorizer"]
    classifier = raw["classifier"]
    return TfidfConfig(
        ngram_range=tuple(vectorizer["ngram_range"]),
        lowercase=bool(vectorizer["lowercase"]),
        sublinear_tf=bool(vectorizer["sublinear_tf"]),
        min_df=int(vectorizer["min_df"]),
        max_df=float(vectorizer["max_df"]),
        classifier_c=float(classifier["C"]),
        class_weight=str(classifier["class_weight"]),
        solver=str(classifier["solver"]),
        max_iter=int(classifier["max_iter"]),
        random_state=int(classifier["random_state"]),
        abstention_threshold=float(raw["abstention_threshold"]),
        min_support=int(raw["min_support"]),
    )


def train_and_save(manifest_path: Path, config_path: Path, out_dir: Path) -> dict[str, object]:
    """Fit on DEV and write artifact + config + summary. Returns the summary."""
    config = load_config(config_path)
    rows = load_training_rows(manifest_path)
    texts = [row["text"] for row in rows]
    labels = [row["label"] for row in rows]
    model = fit_tfidf(texts, labels, config)
    in_sample = accuracy_score(labels, [p.clause_type for p in predict_texts(model, texts)])

    out_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = out_dir / "model.joblib"
    payload = {
        "classifier_version": CLASSIFIER_VERSION,
        "training_data_version": "m2a-eval-1",
        "training_split": "dev",
        "config": config.to_dict(),
        "vectorizer": model.vectorizer,
        "classifier": model.classifier,
        "classes": list(model.classes),
        "training_support": model.training_support,
    }
    joblib.dump(payload, artifact_path)
    sha256 = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
    (out_dir / "config.json").write_text(
        json.dumps(config.to_dict(), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    summary: dict[str, object] = {
        **model.summary(),
        "training_data_version": "m2a-eval-1",
        "training_split": "dev",
        "training_contracts": sorted({row["contract"] for row in rows}),
        "training_clauses": len(rows),
        "in_sample_train_accuracy": float(in_sample),
        "in_sample_note": (
            "In-sample accuracy on 57 clauses is memorization, not "
            "evidence; the honest estimate is the LOCO accuracy in "
            "m2b-tfidf-config.json."
        ),
        "artifact": "model.joblib",
        "artifact_sha256": sha256,
    }
    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST_PATH,
        help="m2a-eval-1 manifest.json (DEV split is read; nothing else)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help="saved evaluation config (m2b-tfidf-config.json)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="directory for model.joblib + config.json + summary.json",
    )
    args = parser.parse_args(argv)
    summary = train_and_save(args.manifest, args.config, args.out_dir)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
