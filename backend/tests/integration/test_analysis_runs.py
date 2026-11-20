"""Integration tests for analysis runs (M3-B workstream C2,
docs/m3/07 §3, docs/m3/12).

Covers: preconditions P-01/P-02/P-03/P-05/P-06/P-07 (each with
its exact error code); idempotency (same inputs → same run id,
same candidate ids, no duplicates; after re-segmentation → a
new run with new candidates); run lifecycle (queued → running →
completed rows, summary counts matching the engine); failed
runs (injected mid-persist error, engine failure, data-
integrity halt — no verified findings left behind, retry
creates a new run, a prior good run survives intact);
concurrency direction 1 (a re-segmentation attempted mid-run
blocks on the shared version-row lock, then stales the findings
once the run completes); determinism
(findings match a direct engine evaluation); no contract text
in logs.

All checks run as ``pactscope_app``, never superuser, except
fixture setup via ``_super_conn``. Fixture text is synthetic.
"""

import hashlib
import logging
import threading
from pathlib import Path

import pytest
from sqlalchemy import select, text

from app.core.errors import ApiError
from app.database.tenant import set_tenant_context
from app.models.tables import AnalysisRun, AuditEvent, RiskFinding, RiskRuleOutcome
from app.repositories import risk as risk_repo
from app.services import analysis as analysis_service
from app.services import clause_service
from app.services.risk_rules import RULE_SET_VERSION
from app.services.segmentation import ACTIVE_CLASSIFIER_VERSION
from tests.conftest import (
    CONTRACT_A_ID,
    USER_A_ID,
    VERSION_A_ID,
    _super_conn,
)
from tests.integration.test_analysis_gate import (
    PAGE_X,
    VERSION_B_ID,
    _app_session,
    _counts_for_run,
    _engine_evaluation,
    _insert_version_b,
    _run_custom_fixture,
    _segment_version_a,
    _set_custom_pages,
    _update_clause_text,
    _user_a,
    _user_b,
)


def _expect_api_error(callable_, status_code, code):  # type: ignore[no-untyped-def]
    """Assert a call raises ApiError with the exact code."""
    try:
        callable_()
    except ApiError as exc:
        assert exc.status_code == status_code, (exc.status_code, exc.code)
        assert exc.code == code, exc.code
        return exc
    raise AssertionError(f"expected ApiError {status_code}/{code}")


def _insert_clause_row(version_id, ordinal, text, start, end, classifier_version):  # type: ignore[no-untyped-def]
    """Superuser-side fixture: one clause row for a version."""
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO clauses (id, document_version_id, clause_number, "
                "heading, clause_type, text_content, start_page, end_page, "
                "start_char, end_char, ordinal, classification_confidence, "
                "classifier_version) VALUES (gen_random_uuid(), %s, %s, %s, %s, "
                "%s, 1, 1, %s, %s, %s, 'high', %s)",
                (
                    str(version_id),
                    str(ordinal + 1),
                    f"Clause {ordinal + 1}",
                    "liability_cap",
                    text,
                    start,
                    end,
                    ordinal,
                    classifier_version,
                ),
            )
    finally:
        conn.close()


def _tamper_version_sha(version_id, new_sha) -> None:  # type: ignore[no-untyped-def]
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE document_versions SET sha256 = %s WHERE id = %s",
                (new_sha, str(version_id)),
            )
    finally:
        conn.close()


def _findings_for_run(db, run_id):  # type: ignore[no-untyped-def]
    set_tenant_context(db, USER_A_ID)
    return (
        db.execute(select(RiskFinding).where(RiskFinding.analysis_run_id == run_id)).scalars().all()
    )


def test_p01_unsegmented_version_refused(seeded_db):
    """P-01: a version with no clause rows is refused 409 NOT_SEGMENTED."""
    db = _app_session()
    try:
        _expect_api_error(
            lambda: analysis_service.run_analysis(
                db, _user_a(), contract_id=CONTRACT_A_ID, document_version_id=VERSION_A_ID
            ),
            409,
            "NOT_SEGMENTED",
        )
    finally:
        db.close()


def test_p02_null_classifier_version_refused(seeded_db):
    """P-02: a clause row with NULL classifier_version blocks the run."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _insert_clause_row(VERSION_A_ID, 0, PAGE_X[:50], 0, 50, None)
        _expect_api_error(
            lambda: analysis_service.run_analysis(
                db, _user_a(), contract_id=CONTRACT_A_ID, document_version_id=VERSION_A_ID
            ),
            422,
            "CLASSIFIER_VERSION_UNKNOWN",
        )
    finally:
        db.close()


def test_p02_mixed_classifier_versions_refused(seeded_db):
    """P-02: clause rows from two classifier versions cannot be
    attributed to one run."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _insert_clause_row(VERSION_A_ID, 0, PAGE_X[:50], 0, 50, "m2c-rules-1")
        _insert_clause_row(VERSION_A_ID, 1, PAGE_X[50:100], 50, 100, "m2a-rules-2")
        _expect_api_error(
            lambda: analysis_service.run_analysis(
                db, _user_a(), contract_id=CONTRACT_A_ID, document_version_id=VERSION_A_ID
            ),
            422,
            "CLASSIFIER_VERSION_UNKNOWN",
        )
    finally:
        db.close()


def test_p02_unknown_classifier_version_refused(seeded_db):
    """P-02: a recorded but unrecognised classifier version blocks the run."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _insert_clause_row(VERSION_A_ID, 0, PAGE_X[:50], 0, 50, "m9-rules-9")
        _expect_api_error(
            lambda: analysis_service.run_analysis(
                db, _user_a(), contract_id=CONTRACT_A_ID, document_version_id=VERSION_A_ID
            ),
            422,
            "CLASSIFIER_VERSION_UNKNOWN",
        )
    finally:
        db.close()


def test_p03_changed_version_refused(seeded_db):
    """P-03: after a completed run, a version whose stored sha256
    changed is refused 422 VERSION_CHANGED."""
    db = _app_session()
    try:
        run = _run_custom_fixture(db)
        assert run.status == "completed"
        _tamper_version_sha(VERSION_A_ID, "c" * 64)
        _expect_api_error(
            lambda: analysis_service.run_analysis(
                db, _user_a(), contract_id=CONTRACT_A_ID, document_version_id=VERSION_A_ID
            ),
            422,
            "VERSION_CHANGED",
        )
    finally:
        db.close()


def test_p05_manifest_records_versions_and_hashes(seeded_db):
    """P-05: taxonomy 0.2 + rubric 0.1 + verifier + rule-module
    hash + document/page hashes are recorded in the manifest."""
    db = _app_session()
    try:
        run = _run_custom_fixture(db)
        assert run.status == "completed"
        manifest = run.model_manifest
        assert manifest["taxonomy_version"] == "0.2"
        assert manifest["rubric_version"] == "0.1"
        assert manifest["verifier_version"] == "evidence-verifier-1"
        assert manifest["rule_version"] == RULE_SET_VERSION
        assert manifest["classifier_version"] == ACTIVE_CLASSIFIER_VERSION
        assert manifest["run_purpose"] == "evaluation"
        assert manifest["d10_review_record"] is None
        assert manifest["missing_provision_playbook"] is None
        assert manifest["missing_provision_reason"] == "no playbook chosen"
        expected_hash = hashlib.sha256(
            (
                Path(__file__).resolve().parents[2] / "app" / "services" / "risk_rules.py"
            ).read_bytes()
        ).hexdigest()
        assert manifest["rule_module_hash"] == expected_hash
        assert manifest["document_sha256"] == "a" * 64  # seeded version hash
        assert manifest["page_text_hash"] == hashlib.sha256(PAGE_X.encode("utf-8")).hexdigest()
    finally:
        db.close()


def test_p06_cross_tenant_refused(seeded_db):
    """P-06: another tenant's contract, or a version of another
    contract, is 404 (never 403, never a leak)."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
        _insert_version_b()
        _expect_api_error(
            lambda: analysis_service.run_analysis(
                db, _user_b(), contract_id=CONTRACT_A_ID, document_version_id=VERSION_A_ID
            ),
            404,
            "RESOURCE_NOT_FOUND",
        )
        _expect_api_error(
            lambda: analysis_service.run_analysis(
                db,
                _user_a(),
                contract_id=CONTRACT_A_ID,
                document_version_id=VERSION_B_ID,
            ),
            404,
            "RESOURCE_NOT_FOUND",
        )
    finally:
        db.close()


def test_p07_review_purpose_refused_without_d10(seeded_db):
    """P-07: a review-purpose run without a D-10 record is
    refused 422 REVIEW_NOT_COMPLETE (D-10 is deferred with no
    record in M3-B, so ALL review-purpose runs refuse)."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
        _expect_api_error(
            lambda: analysis_service.run_analysis(
                db,
                _user_a(),
                contract_id=CONTRACT_A_ID,
                document_version_id=VERSION_A_ID,
                purpose="review",
            ),
            422,
            "REVIEW_NOT_COMPLETE",
        )
        run = analysis_service.run_analysis(
            db,
            _user_a(),
            contract_id=CONTRACT_A_ID,
            document_version_id=VERSION_A_ID,
            purpose="evaluation",
        )
        assert run.status == "completed"
    finally:
        db.close()


def test_idempotency_same_inputs_same_run(seeded_db):
    """Same inputs → the same run id, the same candidate ids, no
    duplicate rows."""
    db = _app_session()
    try:
        run1 = _run_custom_fixture(db)
        assert run1.status == "completed"
        run2 = analysis_service.run_analysis(
            db, _user_a(), contract_id=CONTRACT_A_ID, document_version_id=VERSION_A_ID
        )
        assert run2.id == run1.id
        assert run2.status == "completed"
        findings1 = _findings_for_run(db, run1.id)
        findings2 = _findings_for_run(db, run2.id)
        assert [f.id for f in findings1] == [f.id for f in findings2]
        assert len(findings1) == 6
        set_tenant_context(db, USER_A_ID)
        run_rows = (
            db.execute(select(AnalysisRun).where(AnalysisRun.document_version_id == VERSION_A_ID))
            .scalars()
            .all()
        )
        assert len(run_rows) == 1
    finally:
        db.close()


def test_concurrent_same_version_analyses_return_one_run(seeded_db, monkeypatch):
    """Two analyses of the same version started concurrently
    return the SAME run (same id, same candidates, no duplicate
    findings). The row lock is FOR SHARE — shareable — so the
    ``pg_advisory_xact_lock`` on the version id is what
    serialises the two runs: the second waits until the first
    finishes, then idempotency returns the first run.

    Regression for the 2026-11-20 live wedge: the lock was
    FOR UPDATE, which the working session's FK checks
    (``FOR KEY SHARE``) conflict with, so the first live
    ``run_analysis`` deadlocked on its own ``INSERT INTO
    analysis_runs``."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
        real_evaluate = analysis_service.evaluate_rules
        started = threading.Event()
        release = threading.Event()

        def _pausing(clauses, pages, **kwargs):  # type: ignore[no-untyped-def]
            started.set()
            assert release.wait(timeout=15), "engine hook never released"
            return real_evaluate(clauses, pages, **kwargs)

        monkeypatch.setattr(analysis_service, "evaluate_rules", _pausing)
        outcomes: dict = {}

        def _runner(name):  # type: ignore[no-untyped-def]
            runner_db = _app_session()
            try:
                outcomes[name] = analysis_service.run_analysis(
                    runner_db,
                    _user_a(),
                    contract_id=CONTRACT_A_ID,
                    document_version_id=VERSION_A_ID,
                )
            except Exception as exc:  # noqa: BLE001 — captured for the test assertion
                outcomes[name] = exc
            finally:
                runner_db.close()

        first = threading.Thread(target=_runner, args=("first",), daemon=True)
        first.start()
        try:
            assert started.wait(timeout=15), "first analysis never reached the engine"
            second = threading.Thread(target=_runner, args=("second",), daemon=True)
            second.start()
            # The second run waits on the advisory lock while the
            # first is paused mid-engine; it must NOT 409.
            release.set()
            first.join(timeout=15)
            second.join(timeout=15)
            assert not first.is_alive(), "first analysis did not finish after release"
            assert not second.is_alive(), "second analysis did not finish after release"
        finally:
            release.set()
            first.join(timeout=15)
        assert not isinstance(outcomes.get("first"), Exception), outcomes.get("first")
        assert not isinstance(outcomes.get("second"), Exception), outcomes.get("second")
        run1, run2 = outcomes["first"], outcomes["second"]
        assert run1.status == "completed" and run2.status == "completed"
        assert run2.id == run1.id
        findings = _findings_for_run(db, run1.id)
        assert len(findings) == 6
        set_tenant_context(db, USER_A_ID)
        run_rows = (
            db.execute(select(AnalysisRun).where(AnalysisRun.document_version_id == VERSION_A_ID))
            .scalars()
            .all()
        )
        assert len(run_rows) == 1
    finally:
        db.close()


def test_resegmentation_creates_new_run(seeded_db):
    """After re-segmentation the next analysis is a NEW run with
    NEW candidates (the clause-set hash changes the fingerprint,
    per design §7.2 — the old run's findings are never silently
    transferred to the new clause rows)."""
    db = _app_session()
    try:
        run1 = _run_custom_fixture(db)
        findings1 = _findings_for_run(db, run1.id)
        assert len(findings1) == 6
        _segment_version_a(db)  # re-segment: same pages, new clause ids
        run2 = analysis_service.run_analysis(
            db, _user_a(), contract_id=CONTRACT_A_ID, document_version_id=VERSION_A_ID
        )
        assert run2.id != run1.id
        assert run2.status == "completed"
        findings2 = _findings_for_run(db, run2.id)
        assert len(findings2) == 6
        assert {f.id for f in findings1}.isdisjoint({f.id for f in findings2})
        assert {f.rule_id for f in findings1} == {f.rule_id for f in findings2}
    finally:
        db.close()


def test_run_lifecycle_and_summary(seeded_db):
    """A completed run carries completed_at + a summary whose
    counts match the engine's own evaluation."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
        evaluation = _engine_evaluation(db)
        run = analysis_service.run_analysis(
            db, _user_a(), contract_id=CONTRACT_A_ID, document_version_id=VERSION_A_ID
        )
        assert run.status == "completed"
        assert run.completed_at is not None
        assert run.error_code is None
        summary = run.model_manifest.get("summary") or {}
        assert summary["candidates_persisted"] == len(evaluation.candidates) == 6
        assert summary["rejected_verification"] == 0
        assert summary["abstentions"] == len(evaluation.abstentions) == 5
        per_category = summary["per_category"]
        assert per_category["liability_cap"] == {
            "candidates": 2,
            "rejected_verification": 0,
            "abstentions": 2,
        }
        assert per_category["indemnity_scope"]["candidates"] == 3
        assert per_category["payment_terms"]["abstentions"] == 3
        set_tenant_context(db, USER_A_ID)
        outcomes = (
            db.execute(select(RiskRuleOutcome).where(RiskRuleOutcome.analysis_run_id == run.id))
            .scalars()
            .all()
        )
        assert len(outcomes) == 6 + 5
        assert len(_audit_events(db, "risk.run_completed")) == 1
    finally:
        db.close()


def _audit_events(db, event_type):  # type: ignore[no-untyped-def]
    set_tenant_context(db, USER_A_ID)
    return db.execute(select(AuditEvent).where(AuditEvent.event_type == event_type)).scalars().all()


def test_findings_match_engine_evaluation(seeded_db):
    """Determinism: the persisted findings are exactly the
    engine's candidates (same rule ids, same evidence clause-id
    sets), in the engine's deterministic order."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
        evaluation = _engine_evaluation(db)
        run = analysis_service.run_analysis(
            db, _user_a(), contract_id=CONTRACT_A_ID, document_version_id=VERSION_A_ID
        )
        findings = _findings_for_run(db, run.id)
        expected = sorted(
            (c.rule_id, tuple(sorted(str(e.clause_id) for e in c.evidence)))
            for c in evaluation.candidates
        )
        set_tenant_context(db, USER_A_ID)
        actual = []
        for finding in findings:
            spans = risk_repo.list_spans_for_finding(db, USER_A_ID, finding.id)
            actual.append(
                (
                    finding.rule_id,
                    tuple(sorted(str(span.clause_id) for span, _ in spans)),
                )
            )
        assert sorted(actual) == expected
    finally:
        db.close()


def test_mid_persist_error_fails_run_and_retries_clean(seeded_db, monkeypatch):
    """A DB error mid-persist rolls the candidate transaction
    back: the run fails, NO verified findings are left behind,
    and a retry creates a new run that completes."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)

        def _exploding(*args, **kwargs):  # type: ignore[no-untyped-def]
            raise RuntimeError("injected persist failure")

        monkeypatch.setattr(risk_repo, "create_evidence_span", _exploding)
        run = analysis_service.run_analysis(
            db, _user_a(), contract_id=CONTRACT_A_ID, document_version_id=VERSION_A_ID
        )
        assert run.status == "failed"
        assert run.error_code == "INTERNAL_ERROR"
        assert run.completed_at is not None
        findings, _, _, candidates, _ = _counts_for_run(db, run.id)
        assert findings == [] and candidates == []
        assert len(_audit_events(db, "risk.run_failed")) == 1
        monkeypatch.undo()
        run2 = analysis_service.run_analysis(
            db, _user_a(), contract_id=CONTRACT_A_ID, document_version_id=VERSION_A_ID
        )
        assert run2.id != run.id
        assert run2.status == "completed"
        assert len(_findings_for_run(db, run2.id)) == 6
    finally:
        db.close()


def test_engine_failure_fails_run_and_retries_clean(seeded_db, monkeypatch):
    """A worker failure (the engine raises mid-run) fails the
    run with no findings, and a retry completes cleanly."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)

        def _raising(*args, **kwargs):  # type: ignore[no-untyped-def]
            raise RuntimeError("injected engine failure")

        monkeypatch.setattr(analysis_service, "evaluate_rules", _raising)
        run = analysis_service.run_analysis(
            db, _user_a(), contract_id=CONTRACT_A_ID, document_version_id=VERSION_A_ID
        )
        assert run.status == "failed"
        assert run.error_code == "INTERNAL_ERROR"
        assert _findings_for_run(db, run.id) == []
        monkeypatch.undo()
        run2 = analysis_service.run_analysis(
            db, _user_a(), contract_id=CONTRACT_A_ID, document_version_id=VERSION_A_ID
        )
        assert run2.id != run.id
        assert run2.status == "completed"
    finally:
        db.close()


def test_data_integrity_halt_and_prior_run_survives(seeded_db):
    """A clause row that fails its own span invariant (X-05)
    halts the run with DATA_INTEGRITY, leaves no findings from
    the failed attempt, and the prior good run survives intact."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        clauses = _segment_version_a(db)
        good_run = analysis_service.run_analysis(
            db, _user_a(), contract_id=CONTRACT_A_ID, document_version_id=VERSION_A_ID
        )
        assert good_run.status == "completed"
        assert len(_findings_for_run(db, good_run.id)) == 6
        indemnity = next(c for c in clauses if c.clause_type == "indemnity")
        _update_clause_text(indemnity.id, "tampered clause text that matches no page span")
        bad_run = analysis_service.run_analysis(
            db, _user_a(), contract_id=CONTRACT_A_ID, document_version_id=VERSION_A_ID
        )
        assert bad_run.id != good_run.id
        assert bad_run.status == "failed"
        assert bad_run.error_code == "DATA_INTEGRITY"
        assert _findings_for_run(db, bad_run.id) == []
        # The prior good run is untouched.
        assert len(_findings_for_run(db, good_run.id)) == 6
        set_tenant_context(db, USER_A_ID)
        good = risk_repo.get_run(db, USER_A_ID, good_run.id)
        assert good is not None and good.status == "completed"
    finally:
        db.close()


def test_resegmentation_mid_run_blocks_then_stales(seeded_db, monkeypatch):
    """Concurrency direction 1, D-landed lock protocol: analysis
    holds the version-row lock for the whole run, so a
    re-segmentation attempted mid-run BLOCKS on the same lock
    (here: times out fast via ``lock_timeout``, surfacing as a
    500) instead of deleting clauses under the run. The run
    completes normally; a re-segmentation after it succeeds and
    D's invalidation stales the findings.

    (Pre-D-landing this test asserted the mid-run delete was
    caught by the gate's fresh reads as STALE rejections. With D
    landed, the lock serialises the two operations, so the
    mid-run delete cannot happen — the gate's fresh reads remain
    as the fail-closed fallback if the lock were ever bypassed.)
    """
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
        real_evaluate = analysis_service.evaluate_rules
        started = threading.Event()
        release = threading.Event()

        def _pausing(clauses, pages, **kwargs):  # type: ignore[no-untyped-def]
            started.set()
            assert release.wait(timeout=15), "engine hook never released"
            return real_evaluate(clauses, pages, **kwargs)

        monkeypatch.setattr(analysis_service, "evaluate_rules", _pausing)
        outcome: dict = {}

        def _holder():  # type: ignore[no-untyped-def]
            holder_db = _app_session()
            try:
                outcome["run"] = analysis_service.run_analysis(
                    holder_db,
                    _user_a(),
                    contract_id=CONTRACT_A_ID,
                    document_version_id=VERSION_A_ID,
                )
            except Exception as exc:  # noqa: BLE001 — captured for the test assertion
                outcome["error"] = exc
            finally:
                holder_db.close()

        thread = threading.Thread(target=_holder, daemon=True)
        thread.start()
        try:
            assert started.wait(timeout=15), "analysis never reached the engine (lock not held)"
            # Contender: re-segmentation blocks on the version-row
            # lock held by the run; a short lock_timeout makes the
            # block fail fast instead of hanging.
            db2 = _app_session()
            try:
                db2.execute(text("SET LOCAL lock_timeout = '200ms'"))
                with pytest.raises(ApiError) as excinfo:
                    clause_service.segment_version(db2, _user_a(), VERSION_A_ID)
                assert excinfo.value.status_code == 500
            finally:
                db2.close()
        finally:
            release.set()
            thread.join(timeout=15)
            assert not thread.is_alive(), "analysis thread did not finish after release"
        assert "error" not in outcome, f"analysis failed: {outcome.get('error')!r}"
        run = outcome["run"]
        assert run.status == "completed"
        findings, _, _, candidates, rejected = _counts_for_run(db, run.id)
        assert len(findings) == 6 and len(candidates) == 6 and rejected == []
        # After the run, re-segmentation succeeds — and D's
        # invalidation stales the findings it just produced.
        _segment_version_a(db)
        set_tenant_context(db, USER_A_ID)
        current = risk_repo.list_findings_for_contract(db, USER_A_ID, contract_id=CONTRACT_A_ID)
        stale = risk_repo.list_findings_for_contract(
            db, USER_A_ID, contract_id=CONTRACT_A_ID, candidate_status="stale"
        )
        assert current == [] and len(stale) == 6
    finally:
        db.close()


def test_no_contract_text_in_logs(seeded_db, caplog):
    """Log output during a run carries ids/codes/counts only —
    no clause text."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
        # The session fixture runs Alembic migrations, whose
        # env.py calls logging fileConfig — which disables every
        # logger created before it (collection-time imports),
        # including this service's logger. Levels alone do not
        # re-enable a disabled logger, so clear `disabled` first
        # (test-only workaround for that repo-wide quirk); then
        # set_level (the repo precedent in test_supabase_jwt.py).
        logging.getLogger("app.services.analysis").disabled = False
        caplog.set_level(logging.INFO, logger="app.services.analysis")
        run = analysis_service.run_analysis(
            db, _user_a(), contract_id=CONTRACT_A_ID, document_version_id=VERSION_A_ID
        )
        assert run.status == "completed"
        records = [r for r in caplog.records if r.name == "app.services.analysis"]
        assert len(records) >= 1
        blob = " ".join(r.getMessage() for r in records)
        for snippet in (
            "shall indemnify",
            "USD 5,000",
            "USD 100",
            "total liability",
            "within 30 days",
            "automatically renew",
        ):
            assert snippet not in blob
    finally:
        db.close()
