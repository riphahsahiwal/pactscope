"""M3-B-R2 workstream B: risk evaluation dataset ``m3b-r2-eval-1`` integrity.

This file is owned by M3-B-R2 workstream B (dataset author). It checks
the ``m3b-r2-eval-1`` manifest and fixtures are internally consistent —
no rule code is imported or run here, and no evaluation is performed
(the harness, ``test_m3b_r2_eval.py``, reads this manifest):

(a) a dataset-integrity test (always runs) that checks the manifest
    and fixtures: version fields, per-file SHA-256, dataset hash
    recomputed from the canonical contracts map, document-text SHA-256
    via the real M1 extraction, every annotated clause span
    reconstructs its expected text exactly from real M1 extraction,
    spans in document order and non-overlapping, labels inside the
    taxonomy, annotations referencing existing clause ids in the same
    contract with severities in the six review-priority labels, no
    duplicate (category, clause-set) per contract, hard negatives
    referencing existing clauses with no same-category collision
    against a gold annotation, upstream-error clauses whose recorded
    segmenter label really differs from the gold label, coverage gaps
    recorded for the dormant rules, at least one deliberately
    ambiguous ``other`` region per split, clause ``number``/``heading``
    fields present (new in schema 0.2 — the harness uses them
    directly instead of regex-parsing numbers from text), and
    per-category support asserted (TEST >= 10 positives + 10 hard
    negatives, DEV >= 5 + 5 per ACTIVE category) — if the dataset is
    short the test FAILS and the dataset is fixed, never the test;
(b) a determinism test (always runs) that regenerates the dataset
    twice in place with the generator and asserts byte-identical
    SHA-256s for every fixture file and the manifest.

The dataset ``m3b-r2-eval-1`` (``backend/tests/fixtures/m3b-r2-eval/``)
is a SEVENTH authoring voice, separate from ``m2a-eval-1``,
``m2b-eval-1``, ``m2c-eval-1``, ``m2d-eval-1``, ``m3b-eval-1`` and
``m3b-r1-eval-1``: fresh invented Australian parties (``Pty Ltd``),
AUD amounts, 2030 dates, Australian governing law (NSW/VIC/QLD/SA;
Sydney/Melbourne/Brisbane/Adelaide courts), formal Australian legal
English ("will", defined terms in quotes, "clause 4.2" / "schedule 2"
cross-references, longer sentences with "subject to" qualifications),
numbered ``1.``/``1.1`` in most contracts and unnumbered ALL-CAPS
descriptive headings in two (D4 SaaS DEV, T5 franchise TEST).
Contract types: the three taxonomy types (NDA, service, supply) plus
SaaS subscription, franchise and distribution — two of each type, one
DEV + one TEST (docs/m3/19-m3b-r2-evaluation-corpus.md).

Gold risk annotations were authored by the dataset author following
the annotation discipline of ``docs/m2/02`` §3 and the design's
written triggers (``docs/m3/07`` §2) — never produced by running the
risk rules. ACTIVE categories are all ten except
``missing_provision`` (DORMANT — no playbook exists) and the absence
rule ``m3b-governing_law-01`` (DORMANT — the M3-A evidence verifier
has no absence support): the dataset carries NO gold annotations for
either, and the contract with no governing-law clause records the
absence as a ``coverage_gap``, never as an annotation.

Run from the repository root (pytest itself runs with cwd
``backend/``, as CI does):
``backend/.venv/bin/python -m pytest backend/tests/evaluation/test_m3b_r2_dataset.py -q``
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from app.services.extraction import parse_document
from tests.evaluation.test_segmentation_eval import TAXONOMY_LABELS

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "m3b-r2-eval"
REPO_ROOT = Path(__file__).resolve().parents[3]
GENERATOR = REPO_ROOT / "scripts" / "generate-m3b-r2-eval-dataset.py"
MANIFEST_PATH = FIXTURES / "manifest.json"
DATASET_VERSION = "m3b-r2-eval-1"

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

EXPECTED_CONTRACTS = 12
EXPECTED_CLAUSES = 442
EXPECTED_DEV_CLAUSES = 204
EXPECTED_TEST_CLAUSES = 238
EXPECTED_ANNOTATIONS = 316
EXPECTED_HARD_NEGATIVES = 181

# Active risk categories (design docs/m3/07 §1.1). ``missing_provision``
# is DORMANT and is deliberately absent: no gold annotation may use it.
ACTIVE_CATEGORIES = [
    "liability_cap",
    "indemnity_scope",
    "termination_rights",
    "auto_renewal",
    "payment_terms",
    "confidentiality_survival",
    "ip_ownership",
    "governing_law",
    "limitation_period",
    "change_of_control",
]
DORMANT_CATEGORIES = ["missing_provision"]
# Six review-priority severity labels (design docs/m3/07 §1.3).
SEVERITIES = {"critical", "high", "medium", "low", "informational", "unrated"}
# Support targets per split: (positives, hard negatives), founder §5.
SUPPORT_TARGETS = {"dev": (5, 5), "test": (10, 10)}


def load_manifest() -> dict:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["dataset_version"] == DATASET_VERSION, manifest.get("dataset_version")
    assert manifest["generator_version"] == "1.0", manifest.get("generator_version")
    assert manifest["taxonomy_version"] == "0.2", manifest.get("taxonomy_version")
    assert manifest["rubric_version"] == "0.1", manifest.get("rubric_version")
    # The dataset was authored against ``m3b-rules-2`` (the rule set in
    # force when the corpus was written); the harness may evaluate a
    # NEWER rule set against it — see test_m3b_r2_eval.py, which
    # parameterizes the rule version and records the evaluated version
    # in its results JSON. This assert pins the AUTHORED-AGAINST
    # version, not the evaluated one.
    assert manifest["rule_set_version"] == "m3b-rules-2", manifest.get("rule_set_version")
    assert manifest["schema_version"] == "0.2", manifest.get("schema_version")
    assert manifest["dataset_status"] == {
        "dev": "development",
        "test": "untouched final evaluation material",
    }, manifest.get("dataset_status")
    # The dataset hash is the SHA-256 of the canonical (sorted-key)
    # JSON of the contracts map, computed by the generator before
    # insertion into the manifest. Recompute it here: a mismatch means
    # the manifest was edited after freezing.
    recomputed = hashlib.sha256(
        json.dumps(manifest["contracts"], sort_keys=True).encode("utf-8")
    ).hexdigest()
    assert manifest["dataset_hash"] == recomputed, manifest.get("dataset_hash")
    return manifest


def document_text(filename: str) -> str:
    """Extract a fixture with the real M1 pipeline; join pages with one ``"\\n"``."""
    data = (FIXTURES / filename).read_bytes()
    mime = PDF_MIME if filename.endswith(".pdf") else DOCX_MIME
    result = parse_document(data, mime)
    return "\n".join(p.text for p in result.pages)


def _fixture_hashes() -> dict[str, str]:
    """SHA-256 of every file in the fixture directory, by filename."""
    return {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(FIXTURES.iterdir())
        if p.is_file()
    }


def test_m3b_r2_dataset_integrity() -> None:
    """Manifest + fixtures are internally consistent (no rule code needed)."""
    manifest = load_manifest()
    assert set(manifest["splits"]) == {"dev", "test"}
    dev = manifest["splits"]["dev"]
    test = manifest["splits"]["test"]
    assert len(dev) == 6 and len(test) == 6
    assert not (set(dev) & set(test)), "DEV/TEST must be disjoint at contract level"
    assert len(manifest["contracts"]) == EXPECTED_CONTRACTS
    contract_types = {
        "nda": 2,
        "service": 2,
        "supply": 2,
        "saas": 2,
        "franchise": 2,
        "distribution": 2,
    }
    seen_types: dict[str, int] = {}
    total_clauses = 0
    total_annotations = 0
    total_hard_negatives = 0
    clauses_per_split = {"dev": 0, "test": 0}
    ambiguous_per_split: dict[str, list[str]] = {"dev": [], "test": []}
    support: dict[str, dict[str, list[int]]] = {
        split: {cat: [0, 0] for cat in ACTIVE_CATEGORIES} for split in ("dev", "test")
    }
    for contract_id, contract in manifest["contracts"].items():
        split = contract["split"]
        assert split in ("dev", "test")
        assert contract_id in manifest["splits"][split]
        assert contract["id"] == contract_id
        seen_types[contract["contract_type"]] = seen_types.get(contract["contract_type"], 0) + 1
        path = FIXTURES / contract["filename"]
        assert path.exists(), path
        assert hashlib.sha256(path.read_bytes()).hexdigest() == contract["sha256"], contract_id
        text = document_text(contract["filename"])
        assert (
            hashlib.sha256(text.encode("utf-8")).hexdigest() == contract["document_text_sha256"]
        ), contract_id
        clause_ids: set[str] = set()
        prev_end = -1
        for clause in contract["clauses"]:
            assert clause["id"] not in clause_ids, clause["id"]
            clause_ids.add(clause["id"])
            assert clause["label"] in TAXONOMY_LABELS, clause
            assert isinstance(clause["ambiguous"], bool), clause["id"]
            assert clause["segmented_label"] in TAXONOMY_LABELS, clause
            # Schema 0.2: authored clause number + heading, used by the
            # harness directly (no regex-parsing of numbers from text).
            # ``clause_number`` is None for the two unnumbered-heading
            # contracts (D4, T5) — the engine tolerates it
            # (``_cross_ref_to`` returns False for a None target).
            # ``heading`` is the attached section title for the first
            # sub-clause under a section and None for later sub-clauses
            # (no section title attaches there); the harness passes it
            # through as-is — ``operative_text`` keeps the full text
            # for a None heading, exactly as for a body-like fragment.
            assert clause["clause_number"] is None or (
                isinstance(clause["clause_number"], str) and clause["clause_number"]
            ), clause
            assert clause["heading"] is None or isinstance(clause["heading"], str), clause
            assert 0 <= clause["start_char"] < clause["end_char"] <= len(text)
            assert clause["start_char"] >= prev_end, f"spans out of order: {clause['id']}"
            assert text[clause["start_char"] : clause["end_char"]] == clause["expected_text"], (
                clause["id"]
            )
            assert clause["start_page"] <= clause["end_page"]
            if clause["ambiguous"]:
                ambiguous_per_split[split].append(clause["id"])
            prev_end = clause["end_char"]
            total_clauses += 1
            clauses_per_split[split] += 1
        by_id = {c["id"]: c for c in contract["clauses"]}
        seen_annotations: set[tuple[str, frozenset]] = set()
        positive_clauses: dict[str, set[str]] = {}
        for ann in contract["risk_annotations"]:
            assert ann["category"] in ACTIVE_CATEGORIES, ann
            assert ann["category"] not in DORMANT_CATEGORIES, ann
            assert ann["severity"] in SEVERITIES, ann
            assert 1 <= len(ann["clause_ids"]) <= 3, ann
            assert len(set(ann["clause_ids"])) == len(ann["clause_ids"]), ann
            for clause_id in ann["clause_ids"]:
                assert clause_id in clause_ids, ann
            key = (ann["category"], frozenset(ann["clause_ids"]))
            assert key not in seen_annotations, f"duplicate annotation: {ann}"
            seen_annotations.add(key)
            assert ann["rival"] is None or isinstance(ann["rival"], str), ann
            assert ann["note"], ann
            positive_clauses.setdefault(ann["category"], set()).update(ann["clause_ids"])
            support[split][ann["category"]][0] += 1
            total_annotations += 1
        for hn in contract["hard_negatives"]:
            assert hn["category"] in ACTIVE_CATEGORIES, hn
            assert hn["clause_id"] in clause_ids, hn
            assert hn["clause_id"] not in positive_clauses.get(hn["category"], set()), (
                f"hard negative collides with a same-category annotation: {hn}"
            )
            assert hn["note"], hn
            support[split][hn["category"]][1] += 1
            total_hard_negatives += 1
        for gap in contract["coverage_gaps"]:
            assert isinstance(gap["rule"], str) and gap["rule"], gap
            assert isinstance(gap["note"], str) and gap["note"], gap
        for ue in contract["upstream_errors"]:
            assert ue["clause_id"] in clause_ids, ue
            clause = by_id[ue["clause_id"]]
            assert ue["gold_label"] == clause["label"], ue
            assert ue["segmented_label"] == clause["segmented_label"], ue
            assert ue["segmented_label"] != ue["gold_label"], (
                f"upstream error not actually mislabelled: {ue}"
            )
            assert ue["note"], ue
    assert seen_types == contract_types, seen_types
    assert total_clauses == EXPECTED_CLAUSES, total_clauses
    assert clauses_per_split["dev"] == EXPECTED_DEV_CLAUSES, clauses_per_split
    assert clauses_per_split["test"] == EXPECTED_TEST_CLAUSES, clauses_per_split
    assert total_annotations == EXPECTED_ANNOTATIONS, total_annotations
    assert total_hard_negatives == EXPECTED_HARD_NEGATIVES, total_hard_negatives
    # No gold annotation for any dormant category, anywhere.
    for contract in manifest["contracts"].values():
        assert not any(
            ann["category"] in DORMANT_CATEGORIES for ann in contract["risk_annotations"]
        ), contract["id"]
    # At least one deliberately ambiguous ``other`` region per split.
    for split, ids in ambiguous_per_split.items():
        assert ids, f"split {split} has no ambiguous region"
    # Founder §5 support targets, per split per active category.
    for split, target in SUPPORT_TARGETS.items():
        for cat in ACTIVE_CATEGORIES:
            pos, neg = support[split][cat]
            assert pos >= target[0], f"{split} {cat}: {pos} positives, target {target[0]}"
            assert neg >= target[1], f"{split} {cat}: {neg} hard negatives, target {target[1]}"
    # The no-governing-law contract records the dormant absence as a
    # coverage gap, never as an annotation.
    gaps = manifest["contracts"]["m3b-r2-distribution-02"]["coverage_gaps"]
    assert {g["rule"] for g in gaps} == {"m3b-governing_law-01", "m3b-missing_provision-01"}, gaps
    # At least two upstream-error cases per split, each verified on the
    # real segmenter (R2 records 24 DEV / 28 TEST).
    for split in ("dev", "test"):
        count = sum(
            len(manifest["contracts"][cid]["upstream_errors"]) for cid in manifest["splits"][split]
        )
        assert count >= 2, f"split {split} has {count} upstream-error cases"


def test_m3b_r2_dataset_determinism() -> None:
    """Two consecutive regenerations produce byte-identical SHA-256s."""
    tmpdir = REPO_ROOT / ".tmp"
    tmpdir.mkdir(exist_ok=True)
    env = dict(os.environ, TMPDIR=str(tmpdir))
    before = _fixture_hashes()
    assert MANIFEST_PATH.name in before, "manifest missing before regeneration"
    for run in (1, 2):
        result = subprocess.run(
            [sys.executable, str(GENERATOR)],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=300,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        after = _fixture_hashes()
        assert after == before, (
            f"regeneration {run} changed fixture bytes: "
            f"{sorted(set(before) ^ set(after)) or [k for k in before if before[k] != after[k]]}"
        )
