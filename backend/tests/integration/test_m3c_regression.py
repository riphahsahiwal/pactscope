"""M3-C integration regression: pipeline-version bump, version
provenance, STALE lifecycle under v3, migration-009 / RLS
compatibility, and m2a-m2d / R1 / R2 no-regression (workstream E,
docs/m3/30).

Coverage (docs/m3/30 §4):

- ``PIPELINE_VERSION`` is ``"m3c-extraction-1"`` and no
  ``"m1-extraction-1"`` literal survives anywhere under
  ``backend/app`` or ``backend/tests`` (the bump ripple — C's
  docs/m3/28 §6.1 — is closed, including the ``ingestion.py``
  hardcoded fallbacks).
- Determinism under the new version: same bytes + new pipeline
  version -> byte-identical page rows (SHA-256 compared across
  two extractions of a fixed fixture set); spans reconstruct the
  exact stored text (``validate_spans``) on the re-extracted
  fixtures.
- Historical reproduction: the m2a-m2d evaluations re-run under
  frozen ``m2c-rules-1`` AND ``m2c-rules-2`` reproduce their
  recorded baselines exactly (each harness's own
  ``evaluate_split``, real ``parse_document`` +
  ``segment_document`` where the harness supplies pages; the
  frozen harnesses are NOT edited), and v3 shows no regression
  vs v2 on any of the seven splits.
- R1 / R2 DEV full-document baselines under v3 (real extraction
  + segmentation): R1 132/132, R2 197/204 — identical to v2.
- Version provenance: clauses segmented under the active version carry the active classifier
  version (``m2c-rules-7``); explicitly-versioned ``m2c-rules-3`` runs still carry ``m2c-rules-3``;
  the risk engine
  rejects unregistered versions fail-closed (P-02); a finding
  produced under v2 keeps its v2 version and is not rewritten by
  a v3 re-run.
- STALE lifecycle under v3: byte-identical re-segmentation
  stales all findings bound to old clause IDs in the same
  transaction; no silent reattachment.
- Migration 009 compatibility: the original 17 RLS policies are
  unchanged (name set + (table, policy) pairs pinned) and the 17
  migration-009 policies are present (34 total).

DEV material only for the evaluation re-runs; no TEST split is
evaluated here. DB tests are SERIAL and use the shared test DB
(``seeded_db``); check ``ps`` for orphaned pytest/uvicorn before
running them. Fixture text is synthetic.
"""

import hashlib
import importlib
import json
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from app.services import clause_service
from app.services.extraction import (
    DOCX_MIME,
    PDF_MIME,
    PIPELINE_VERSION,
    parse_document,
)
from app.services.risk_rules import (
    KNOWN_CLASSIFIER_VERSIONS as RISK_KNOWN_VERSIONS,
)
from app.services.risk_rules import evaluate_rules
from app.services.segmentation import (
    ACTIVE_CLASSIFIER_VERSION,
    KNOWN_CLASSIFIER_VERSIONS,
    join_pages,
    segment_document,
    validate_spans,
)

BACKEND = Path(__file__).resolve().parents[2]
REPO = BACKEND.parent

NEW_PIPELINE_VERSION = "m3c-extraction-1"
OLD_PIPELINE_VERSION = "m1-extraction-1"
V1 = "m2c-rules-1"
V2 = "m2c-rules-2"
V3 = "m2c-rules-3"
V4 = "m2c-rules-4"
V5 = "m2c-rules-5"
V6 = "m2c-rules-6"
V7 = "m2c-rules-7"

# Fixed fixture set for the determinism / span checks (DEV only;
# ``encrypted.pdf`` is excluded — it is non-deterministic by
# design and raises EncryptedDocument).
DETERMINISM_FIXTURES = [
    ("m1/gold-nda.pdf", PDF_MIME),
    ("m1/gold-supply.pdf", PDF_MIME),
    ("m1/unicode.pdf", PDF_MIME),
    ("m3c-eval/m3c-nda-01.pdf", PDF_MIME),
    ("m3c-eval/m3c-supply-01.pdf", PDF_MIME),
    ("m3c-eval/m3c-saas-01.pdf", PDF_MIME),
    ("m3c-eval/m3c-franchise-01.pdf", PDF_MIME),
]


def _extract_twice(relpath: str, mime: str) -> tuple[str, str, str]:
    """Extract ``relpath`` twice; return (sha256 run 1, sha256 run 2,
    pipeline version). The hash covers the concatenated page texts."""
    data = (BACKEND / "tests" / "fixtures" / relpath).read_bytes()
    digests = []
    version = None
    for _ in range(2):
        parsed = parse_document(data, mime)
        version = parsed.pipeline_version
        digest = hashlib.sha256(
            "\x00".join(p.text for p in parsed.pages).encode("utf-8")
        ).hexdigest()
        digests.append(digest)
    assert version is not None
    return digests[0], digests[1], version


# --- Task 2: pipeline-version bump --------------------------------------


def test_pipeline_version_is_m3c_extraction_1():
    """The bump (coordinator decision): extraction behaviour changed
    (layout-aware blank-line insertion), so the version records the
    new pipeline instead of claiming the M1 pipeline."""
    assert PIPELINE_VERSION == NEW_PIPELINE_VERSION
    assert ACTIVE_CLASSIFIER_VERSION == V7
    assert V3 in KNOWN_CLASSIFIER_VERSIONS
    assert V3 in RISK_KNOWN_VERSIONS


def test_no_stale_pipeline_version_literal_in_code_or_tests():
    """No ``m1-extraction-1`` literal survives under ``backend/app``
    or ``backend/tests`` — every pin site (ingestion fallbacks,
    extraction-metadata assertions) was updated deliberately, not
    left to stamp the old version on new uploads. Historical docs
    (docs/m3/28, the M1 spec examples) are out of scope for this
    scan and are recorded in docs/m3/30 §2."""
    hits = []
    for root in (BACKEND / "app", BACKEND / "tests"):
        for path in sorted(root.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            if path.resolve() == Path(__file__).resolve():
                # This file itself names the old literal as the
                # forbidden value it pins against.
                continue
            if OLD_PIPELINE_VERSION in path.read_text(encoding="utf-8"):
                hits.append(str(path.relative_to(REPO)))
    assert hits == [], f"stale {OLD_PIPELINE_VERSION} literals: {hits}"


def test_extraction_deterministic_under_new_pipeline_version():
    """Same bytes + new pipeline version -> byte-identical page rows:
    two extractions of each fixed fixture hash identically, and
    every run records the new pipeline version."""
    for relpath, mime in DETERMINISM_FIXTURES:
        first, second, version = _extract_twice(relpath, mime)
        assert version == NEW_PIPELINE_VERSION, relpath
        assert first == second, f"non-deterministic extraction: {relpath}"


def test_spans_reconstruct_stored_text_after_bump():
    """Stored-text / offset self-consistency still holds on the
    re-extracted fixtures: every v3 clause span reconstructs its
    exact text from the stored pages (``validate_spans``), and the
    clause rows carry the new classifier version."""
    for relpath, mime in DETERMINISM_FIXTURES:
        data = (BACKEND / "tests" / "fixtures" / relpath).read_bytes()
        parsed = parse_document(data, mime)
        assert parsed.pipeline_version == NEW_PIPELINE_VERSION
        joined = join_pages(parsed.pages)
        clauses = segment_document(parsed.pages, classifier_version=V3)
        assert clauses, f"no clauses segmented: {relpath}"
        assert all(c.classifier_version == V3 for c in clauses)
        validate_spans(clauses, joined.text)


# --- Task 4: historical reproduction (m2a-m2d) ---------------------------


_CONFIDENCE_WORDS = {"low": 0.3, "medium": 0.7, "high": 0.9}


def _versioned_segmenter(version: str):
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


def _completeness_of(result: dict) -> float:
    """Completeness = correctly segmented AND classified / all
    expected clauses. m2c/m2d return it directly; m2a/m2b expose
    the per-clause ``errors`` list, from which it is the same
    ratio (matched_exact and the predicted label equals gold)."""
    if "completeness" in result:
        return result["completeness"]
    expected = result["expected_clauses"]
    correct = sum(
        1 for e in result["errors"] if e["matched_exact"] and e["predicted_label"] == e["label"]
    )
    return correct / expected if expected else 0.0


_MODULES = [
    ("m2a", "test_segmentation_eval", ["dev", "test"], "evaluate_split"),
    ("m2b", "test_m2b_independent_eval", ["eval"], "evaluate_eval_split"),
    ("m2c", "test_m2c_independent_eval", ["dev", "test"], "evaluate_split"),
    ("m2d", "test_m2d_independent_eval", ["dev", "test"], "evaluate_split"),
]

# Recorded baselines (docs/m3/28 §7.1): (exact F1, completeness).
RECORDED_V1 = {
    ("m2a", "dev"): (1.000, 1.000),
    ("m2a", "test"): (1.000, 0.983),
    ("m2b", "eval"): (1.000, 1.000),
    ("m2c", "dev"): (1.000, 1.000),
    ("m2c", "test"): (1.000, 0.931),
    ("m2d", "dev"): (0.942, 0.750),
    ("m2d", "test"): (0.966, 0.810),
}
RECORDED_V2 = {
    ("m2a", "dev"): (1.000, 1.000),
    ("m2a", "test"): (1.000, 0.983),
    ("m2b", "eval"): (1.000, 1.000),
    ("m2c", "dev"): (1.000, 1.000),
    ("m2c", "test"): (1.000, 0.931),
    ("m2d", "dev"): (1.000, 0.817),
    ("m2d", "test"): (1.000, 0.845),
}


def _run_all_splits(version: str) -> dict:
    """Each harness's own ``evaluate_split`` under ``version``;
    returns {(corpus, split): (f1, completeness)}."""
    results: dict = {}
    for corpus, module_name, splits, eval_fn_name in _MODULES:
        mod = importlib.import_module(f"tests.evaluation.{module_name}")
        manifest = mod.load_manifest()
        eval_fn = getattr(mod, eval_fn_name)
        for split in splits:
            if corpus == "m2b":
                result = eval_fn(manifest, _versioned_segmenter(version))
            else:
                result = eval_fn(manifest, split, _versioned_segmenter(version))
            results[(corpus, split)] = (
                round(result["segmentation"]["f1"], 3),
                round(_completeness_of(result), 3),
            )
    return results


def test_m2a_m2d_frozen_v1_reproduces_recorded_baselines():
    """Frozen ``m2c-rules-1`` reproduces all seven m2a-m2d recorded
    baselines exactly (docs/m3/28 §7.1 v1 column)."""
    got = _run_all_splits(V1)
    mismatches = {
        key: (got[key], RECORDED_V1[key]) for key in RECORDED_V1 if got[key] != RECORDED_V1[key]
    }
    assert mismatches == {}, f"v1 reproduction differs: {mismatches}"


def test_m2a_m2d_frozen_v2_reproduces_recorded_baselines():
    """Frozen ``m2c-rules-2`` reproduces all seven m2a-m2d recorded
    baselines exactly (docs/m3/28 §7.1 v2 column)."""
    got = _run_all_splits(V2)
    mismatches = {
        key: (got[key], RECORDED_V2[key]) for key in RECORDED_V2 if got[key] != RECORDED_V2[key]
    }
    assert mismatches == {}, f"v2 reproduction differs: {mismatches}"


def test_m2a_m2d_v3_no_regression_vs_v2():
    """v3 == v2 on all seven m2a-m2d splits (exact F1 and
    completeness). The structural gate applies to TEST, not DEV —
    this is the no-regression bar, not a gate claim."""
    got = _run_all_splits(V3)
    mismatches = {
        key: (got[key], RECORDED_V2[key]) for key in RECORDED_V2 if got[key] != RECORDED_V2[key]
    }
    assert mismatches == {}, f"v3 regressed vs v2: {mismatches}"


# --- Task 4: R1 / R2 DEV baselines under v3 ------------------------------


def _dev_baseline(fixture_dir: str, version: str) -> tuple[int, int, int, float]:
    """Real ``parse_document`` + ``segment_document`` over a
    manifest's DEV contracts; returns (exact, expected, correct,
    completeness). Same shape as workstream C's probe
    (~/workspace/m3c-scratch/eval_r1r2_dev.py)."""
    manifest = json.loads(
        (BACKEND / "tests" / "fixtures" / fixture_dir / "manifest.json").read_text()
    )
    exact = correct = expected_total = 0
    for contract_id in manifest["splits"]["dev"]:
        contract = manifest["contracts"][contract_id]
        data = (BACKEND / "tests" / "fixtures" / fixture_dir / contract["filename"]).read_bytes()
        mime = PDF_MIME if contract["filename"].endswith(".pdf") else DOCX_MIME
        parsed = parse_document(data, mime)
        clauses = segment_document(parsed.pages, classifier_version=version)
        pred_by_span = {(c.start_char, c.end_char): c for c in clauses}
        gold = contract["clauses"]
        expected_total += len(gold)
        for g in gold:
            p = pred_by_span.get((g["start_char"], g["end_char"]))
            if p is not None:
                exact += 1
                if p.clause_type == g["label"]:
                    correct += 1
    return exact, expected_total, correct, round(correct / expected_total, 3)


def test_r1_r2_dev_baselines_unchanged_under_v3():
    """R1 DEV 132/132 exact, 132/132 classification, completeness
    1.000; R2 DEV 197/204 exact, 185/197 classification,
    completeness 0.907 — identical under v2 and v3 (docs/m3/28
    §7.2)."""
    for fixture_dir, expected in (
        ("m3b-r1-eval", (132, 132, 132, 1.000)),
        ("m3b-r2-eval", (197, 204, 185, 0.907)),
    ):
        for version in (V2, V3):
            got = _dev_baseline(fixture_dir, version)
            assert got == expected, f"{fixture_dir} {version}: {got} != {expected}"


# --- Task 4: version provenance + P-02 -----------------------------------


def test_active_clauses_carry_active_and_frozen_versions_stay_selectable():
    """Clauses segmented under the active version carry ``m2c-rules-7``; the frozen versions
    (including ``m2c-rules-3``) remain runnable and selectable and stamp their own version (no
    silent rewrite).
    The ``segment_document`` default stays the frozen
    ``m2a-rules-2`` (docs/m2/01 §16); the production service
    passes the active version explicitly, so this asserts the
    active constant and the explicit-version runs, not the
    default."""
    # Synthetic numbered text (fresh wording, no corpus text).
    text = (
        "1. Definitions\n"
        '1.1 "Widget" means a thing supplied under this agreement.\n\n'
        "2. Fees\n"
        "2.1 The buyer shall pay the fee within thirty days."
    )
    from app.services.extraction import ExtractedPage

    pages = [ExtractedPage(page_number=1, text=text, quality="good", char_count=len(text))]
    for version in (V1, V2, V3):
        clauses = segment_document(pages, classifier_version=version)
        assert clauses, f"no clauses under {version}"
        assert all(c.classifier_version == version for c in clauses), version
    assert clause_service.ACTIVE_CLASSIFIER_VERSION == V7


def test_risk_engine_rejects_unregistered_version_fail_closed():
    """P-02: ``evaluate_rules`` rejects an unregistered classifier
    version with ValueError (the API maps it to 422
    ``CLASSIFIER_VERSION_UNKNOWN``); ``m2c-rules-3`` is accepted."""
    page = SimpleNamespace(page_number=1, extraction_quality="good")
    with pytest.raises(ValueError, match="unknown classifier version"):
        evaluate_rules(
            [],
            [page],
            document_version_id=uuid.uuid4(),
            classifier_version="m9-rules-9",
        )
    with pytest.raises(ValueError, match="must be a non-empty string"):
        evaluate_rules(
            [],
            [page],
            document_version_id=uuid.uuid4(),
            classifier_version="",
        )
    result = evaluate_rules(
        [],
        [page],
        document_version_id=uuid.uuid4(),
        classifier_version=V3,
    )
    assert result.candidates == ()
    assert result.abstentions == ()


# --- Task 4: provenance + STALE under v3 (DB) ----------------------------


def test_v2_findings_keep_version_after_v3_resegmentation(seeded_db, monkeypatch):
    """Persist findings under ``m2c-rules-2``, re-segment under the
    real ``m2c-rules-3``: the old finding rows keep their v2 version
    fields (never rewritten) and go ``stale``/``RESEGMENTED`` with
    clause links nulled; the new clause rows carry v3. Mirrors
    ``test_classifier_version_provenance_r2`` (v1 -> v2) for the
    v2 -> v3 step."""
    from tests.conftest import VERSION_A_ID
    from tests.integration.test_classifier_version_provenance_r2 import (
        _clause_versions,
        _user_a,
    )
    from tests.integration.test_evidence_verifier import _segment_a
    from tests.integration.test_resegmentation_invalidation import (
        _app_session,
        _create_findings,
        _findings,
    )

    db = _app_session()
    try:
        monkeypatch.setattr(clause_service, "ACTIVE_CLASSIFIER_VERSION", V2)
        first = _segment_a(db)
        assert first, "no clauses segmented under v2"
        assert all(c.classifier_version == V2 for c in first)
        _, finding_ids, _ = _create_findings(db)
        old = {
            f.id: (f.classifier_version, f.rule_id, f.rule_version, f.title) for f in _findings(db)
        }
        assert old, "analysis produced no findings under v2"
        assert all(v[0] == V2 for v in old.values())

        monkeypatch.setattr(clause_service, "ACTIVE_CLASSIFIER_VERSION", V3)
        _, second = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert second, "no clauses segmented under v3"
        assert all(c.classifier_version == V3 for c in second)
        assert _clause_versions(db) == [V3]

        after = {f.id: f for f in _findings(db)}
        assert set(after) == set(finding_ids) == set(old)
        for fid, (version, rule_id, rule_version, title) in old.items():
            f = after[fid]
            assert f.classifier_version == version == V2
            assert (f.rule_id, f.rule_version, f.title) == (rule_id, rule_version, title)
            assert f.candidate_status == "stale"
            assert f.invalidation_reason == "RESEGMENTED"
            assert f.primary_clause_id is None
    finally:
        db.close()


def test_byte_identical_resegmentation_under_v7_stales_findings(seeded_db):
    """Under v7, a byte-identical re-segmentation (same pages, same
    classifier version) still stales every previously-proposed
    finding in the same transaction; clause content stays
    idempotent (fresh ids only); no silent reattachment — a new
    analysis run produces NEW finding ids and the old rows stay
    stale."""
    from tests.conftest import VERSION_A_ID
    from tests.integration.test_evidence_verifier import _segment_a
    from tests.integration.test_resegmentation_invalidation import (
        _app_session,
        _assert_staled,
        _clause_content,
        _create_findings,
        _findings,
        _user_a,
    )

    db = _app_session()
    try:
        first = _segment_a(db)
        assert len(first) == 6
        assert all(c.classifier_version == V7 for c in first)
        _, finding_ids, span_ids = _create_findings(db)
        content_before = _clause_content(db)
        ids_before = {c.id for c in first}

        _, second = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert len(second) == 6
        assert all(c.classifier_version == V7 for c in second)
        assert _clause_content(db) == content_before
        assert {c.id for c in second}.isdisjoint(ids_before)

        _assert_staled(db, finding_ids, span_ids, expected_count=len(finding_ids))

        _, new_finding_ids, _ = _create_findings(db)
        assert set(new_finding_ids).isdisjoint(set(finding_ids))
        stale = _findings(db, status="stale")
        assert {f.id for f in stale} == set(finding_ids)
    finally:
        db.close()


# --- Task 4: migration 009 compatibility + original 17 RLS policies ------


EXPECTED_ORIGINAL_17 = {
    ("organizations", "organizations_select"),
    ("organization_members", "organization_members_select"),
    ("contracts", "contracts_select"),
    ("contracts", "contracts_insert"),
    ("contracts", "contracts_update"),
    ("contracts", "contracts_delete"),
    ("document_versions", "document_versions_select"),
    ("document_versions", "document_versions_insert"),
    ("document_versions", "document_versions_update"),
    ("document_pages", "document_pages_select"),
    ("document_pages", "document_pages_insert"),
    ("document_pages", "document_pages_delete"),
    ("clauses", "clauses_select"),
    ("clauses", "clauses_insert"),
    ("clauses", "clauses_delete"),
    ("audit_events", "audit_events_select"),
    ("audit_events", "audit_events_insert"),
}

EXPECTED_009_17 = {
    ("analysis_runs", "analysis_runs_select"),
    ("analysis_runs", "analysis_runs_insert"),
    ("analysis_runs", "analysis_runs_update"),
    ("analysis_runs", "analysis_runs_delete"),
    ("risk_findings", "risk_findings_select"),
    ("risk_findings", "risk_findings_insert"),
    ("risk_findings", "risk_findings_update"),
    ("risk_findings", "risk_findings_delete"),
    ("evidence_spans", "evidence_spans_select"),
    ("evidence_spans", "evidence_spans_insert"),
    ("evidence_spans", "evidence_spans_delete"),
    ("finding_evidence", "finding_evidence_select"),
    ("finding_evidence", "finding_evidence_insert"),
    ("finding_evidence", "finding_evidence_delete"),
    ("risk_rule_outcomes", "risk_rule_outcomes_select"),
    ("risk_rule_outcomes", "risk_rule_outcomes_insert"),
    ("risk_rule_outcomes", "risk_rule_outcomes_delete"),
}


def test_migration_009_and_original_rls_policies_unchanged(seeded_db):
    """Migration 009 compatibility: the original 17 RLS policies are
    present with the same (table, policy) pairs, and the 17
    migration-009 policies are present — 34 total, zero drift.
    (The full upgrade/downgrade/CHECK battery lives in
    ``test_migration_009.py``; this pins the policy set on the
    shared test DB after the M3-C changes.)"""
    from tests.integration.test_resegmentation_invalidation import _app_session

    db = _app_session()
    try:
        rows = db.execute(
            text("SELECT tablename, policyname FROM pg_policies WHERE schemaname = 'public'")
        ).all()
        have = {(r[0], r[1]) for r in rows}
        assert len(have) == 34, f"expected 34 policies, got {len(have)}: {sorted(have)}"
        assert EXPECTED_ORIGINAL_17 <= have, (
            f"original 17 drifted: {sorted(EXPECTED_ORIGINAL_17 - have)}"
        )
        assert EXPECTED_009_17 <= have, (
            f"migration-009 17 drifted: {sorted(EXPECTED_009_17 - have)}"
        )
        assert have == EXPECTED_ORIGINAL_17 | EXPECTED_009_17, (
            f"unexpected policies: {sorted(have - EXPECTED_ORIGINAL_17 - EXPECTED_009_17)}"
        )
    finally:
        db.close()
