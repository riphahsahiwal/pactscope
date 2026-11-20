"""Integration tests for the M3-B persistence gate (workstream C2,
docs/m3/07 §6, docs/m3/12).

Covers: a correct span persists verified; a forged (mismatched)
span rejects the whole candidate with no rows; a stale clause
(re-segmented first) rejects STALE; a cross-tenant reference
rejects; a wrong-version reference rejects; critical with one
span rejects; critical with the same span twice rejects (counts
as one); partial verification rejects the WHOLE candidate;
exclusion re-check at gate time (confidence lowered after
evaluation); duplicate candidates are dropped visibly; the
rejection path is durable (outcome row + audit event present
after the run completes); no contract text in audit events.

All checks run as ``pactscope_app``, never superuser, except
fixture setup via ``_super_conn`` (the same pattern as
``test_clauses.py`` / ``test_evidence_verifier.py``). Fixture
text is synthetic. Helpers defined here are imported by
``test_analysis_runs.py`` and ``test_analysis_api.py`` (the
same cross-file precedent as ``test_clauses.py`` helpers).
"""

import uuid
from dataclasses import replace

from sqlalchemy import select

from app.auth.dependencies import CurrentUser
from app.database.session import get_session_factory
from app.database.tenant import set_tenant_context
from app.models.tables import (
    AuditEvent,
    EvidenceSpan,
    FindingEvidence,
    RiskFinding,
    RiskRuleOutcome,
)
from app.repositories import clauses as clauses_repo
from app.repositories import documents as documents_repo
from app.repositories import risk as risk_repo
from app.services import analysis as analysis_service
from app.services import clause_service
from app.services.evidence import VerificationResult, VerificationStatus
from app.services.risk_rules import RULE_SET_VERSION, evaluate_rules
from app.services.segmentation import ACTIVE_CLASSIFIER_VERSION, join_pages
from tests.conftest import (
    CONTRACT_A_ID,
    CONTRACT_B_ID,
    ORG_A_ID,
    ORG_B_ID,
    USER_A_EMAIL,
    USER_A_ID,
    USER_B_EMAIL,
    USER_B_ID,
    VERSION_A_ID,
    _super_conn,
)

#: Custom single-page fixture: a liability cap below the fees
#: figure + an uncapped indemnity + a payment clause. The real
#: segmenter labels the three clauses liability_cap / indemnity /
#: payment, and the engine emits 6 candidates (including the
#: critical ``m3b-liability_cap-04`` with 3 spans) and 5
#: abstentions (verified against the pure engine before these
#: tests were written).
PAGE_X = (
    "1. Liability Cap\n"
    "The Supplier's total liability shall not exceed USD 100.\n\n"
    "2. Indemnity\n"
    "The Supplier shall indemnify the Customer for any and all losses howsoever arising.\n\n"
    "3. Payment\n"
    "The Customer shall pay USD 5,000 in fees within 30 days of invoice."
)

VERSION_A2_ID = uuid.UUID("d0c00000-0000-4000-8000-0000000000a2")
VERSION_B_ID = uuid.UUID("d0c00000-0000-4000-8000-0000000000b2")


def _app_session(user_id: uuid.UUID = USER_A_ID):  # type: ignore[no-untyped-def]
    db = get_session_factory()()
    set_tenant_context(db, user_id)
    return db


def _user_a() -> CurrentUser:
    return CurrentUser(user_id=USER_A_ID, email=USER_A_EMAIL, organization_ids=(ORG_A_ID,))


def _user_b() -> CurrentUser:
    return CurrentUser(user_id=USER_B_ID, email=USER_B_EMAIL, organization_ids=(ORG_B_ID,))


def _set_custom_pages(page_texts: list[str]) -> None:
    """Superuser-side fixture: version A is ready with the given
    page texts (replaces the seeded single page)."""
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE document_versions SET extraction_status = 'ready' WHERE id = %s",
                (str(VERSION_A_ID),),
            )
            cur.execute(
                "DELETE FROM document_pages WHERE document_version_id = %s",
                (str(VERSION_A_ID),),
            )
            for number, text in enumerate(page_texts, start=1):
                cur.execute(
                    "INSERT INTO document_pages (id, document_version_id, "
                    "page_number, text_content, extraction_quality) VALUES "
                    "(gen_random_uuid(), %s, %s, %s, 'good')",
                    (str(VERSION_A_ID), number, text),
                )
    finally:
        conn.close()


def _segment_version_a(db):  # type: ignore[no-untyped-def]
    """Segment version A as user A; returns the persisted clauses."""
    _version, clauses = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
    return clauses


def _insert_version(version_id, contract_id, object_key, version_number) -> None:  # type: ignore[no-untyped-def]
    """Superuser-side fixture: a second version row + one page."""
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO document_versions (id, contract_id, version_number, "
                "storage_bucket, storage_object_key, mime_type, file_size_bytes, "
                "sha256, extraction_status, created_by) VALUES (%s, %s, %s, "
                "'pactscope-test', %s, 'application/pdf', 1234, %s, 'ready', %s)",
                (
                    str(version_id),
                    str(contract_id),
                    version_number,
                    object_key,
                    "b" * 64,
                    str(USER_A_ID),
                ),
            )
            cur.execute(
                "INSERT INTO document_pages (id, document_version_id, page_number, "
                "text_content, extraction_quality) VALUES (gen_random_uuid(), %s, 1, %s, 'good')",
                (str(version_id), PAGE_X),
            )
    finally:
        conn.close()


def _insert_version_b() -> None:
    """A version under contract B (other tenant)."""
    _insert_version(VERSION_B_ID, CONTRACT_B_ID, "synthetic-b/v1.pdf", 1)


def _insert_version_a2() -> None:
    """A second version under contract A (same tenant)."""
    _insert_version(VERSION_A2_ID, CONTRACT_A_ID, "synthetic-a/v2.pdf", 2)


def _gate_inputs(db, version_id=VERSION_A_ID):  # type: ignore[no-untyped-def]
    """(joined_text, page_quality, children_ids) for gate calls."""
    set_tenant_context(db, USER_A_ID)
    pages = documents_repo.list_pages(db, USER_A_ID, version_id, limit=100, offset=0)
    joined = join_pages(pages)
    page_quality = {p.page_number: p.extraction_quality for p in pages}
    clauses = clauses_repo.list_clauses(db, USER_A_ID, version_id, limit=1000, offset=0)
    children_ids = {c.parent_clause_id for c in clauses if c.parent_clause_id is not None}
    return joined.text, page_quality, children_ids


def _engine_evaluation(db, version_id=VERSION_A_ID):  # type: ignore[no-untyped-def]
    """The engine's evaluation over a version's stored rows."""
    set_tenant_context(db, USER_A_ID)
    clauses = clauses_repo.list_clauses(db, USER_A_ID, version_id, limit=1000, offset=0)
    pages = documents_repo.list_pages(db, USER_A_ID, version_id, limit=100, offset=0)
    return evaluate_rules(
        clauses,
        pages,
        document_version_id=version_id,
        classifier_version=ACTIVE_CLASSIFIER_VERSION,
    )


def _make_running_run(db, user, contract_id, version_id):  # type: ignore[no-untyped-def]
    """A bare run row (status running) for direct gate calls."""
    set_tenant_context(db, user.user_id)
    manifest = {
        "rule_version": RULE_SET_VERSION,
        "rule_module_hash": "test-only-hash",
        "classifier_version": ACTIVE_CLASSIFIER_VERSION,
        "taxonomy_version": "0.2",
        "rubric_version": "0.1",
        "verifier_version": "evidence-verifier-1",
        "document_sha256": "a" * 64,
        "page_text_hash": "b" * 64,
        "run_purpose": "evaluation",
        "d10_review_record": None,
        "missing_provision_playbook": None,
        "missing_provision_reason": "no playbook chosen",
    }
    run = risk_repo.create_run(
        db,
        user.user_id,
        contract_id=contract_id,
        document_version_id=version_id,
        input_fingerprint="test-only-fingerprint",
        model_manifest=manifest,
        status="running",
    )
    db.commit()
    set_tenant_context(db, user.user_id)
    return run


def _counts_for_run(db, run_id):  # type: ignore[no-untyped-def]
    """(findings, spans, joins, candidate outcomes, rejected outcomes)."""
    set_tenant_context(db, USER_A_ID)
    findings = (
        db.execute(select(RiskFinding).where(RiskFinding.analysis_run_id == run_id)).scalars().all()
    )
    spans = db.execute(select(EvidenceSpan)).scalars().all()
    joins = db.execute(select(FindingEvidence)).scalars().all()
    outcomes = (
        db.execute(select(RiskRuleOutcome).where(RiskRuleOutcome.analysis_run_id == run_id))
        .scalars()
        .all()
    )
    candidates = [o for o in outcomes if o.outcome == "candidate"]
    rejected = [o for o in outcomes if o.outcome == "rejected_verification"]
    return findings, spans, joins, candidates, rejected


def _audit_events(db, event_type):  # type: ignore[no-untyped-def]
    set_tenant_context(db, USER_A_ID)
    return db.execute(select(AuditEvent).where(AuditEvent.event_type == event_type)).scalars().all()


def _update_clause_text(clause_id, new_text) -> None:  # type: ignore[no-untyped-def]
    """Superuser-side fixture edit of one clause row's text."""
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE clauses SET text_content = %s WHERE id = %s",
                (new_text, str(clause_id)),
            )
    finally:
        conn.close()


def _update_clause_confidence(clause_id, confidence) -> None:  # type: ignore[no-untyped-def]
    """Superuser-side fixture edit of one clause row's confidence."""
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE clauses SET classification_confidence = %s WHERE id = %s",
                (confidence, str(clause_id)),
            )
    finally:
        conn.close()


def _run_custom_fixture(db):  # type: ignore[no-untyped-def]
    """Segment PAGE_X and run a full analysis; returns the run."""
    _set_custom_pages([PAGE_X])
    _segment_version_a(db)
    return analysis_service.run_analysis(
        db, _user_a(), contract_id=CONTRACT_A_ID, document_version_id=VERSION_A_ID
    )


def test_correct_span_persists_verified(seeded_db):
    """A correct span persists: verified finding + spans + joins
    + candidate outcome + content-free audit event."""
    db = _app_session()
    try:
        run = _run_custom_fixture(db)
        assert run.status == "completed"
        findings, spans, joins, candidates, rejected = _counts_for_run(db, run.id)
        assert len(findings) == 6
        assert len(candidates) == 6
        assert len(rejected) == 0
        assert len(spans) == 10  # 1+2+1+2+3+1 evidence spans
        assert len(joins) == 10
        joined_text, _, _ = _gate_inputs(db)
        for finding in findings:
            assert finding.evidence_verification_status == "verified"
            assert finding.candidate_status == "proposed"
            assert finding.review_status == "unreviewed"
            assert finding.rule_version == RULE_SET_VERSION
            assert finding.classifier_version == ACTIVE_CLASSIFIER_VERSION
        for span in spans:
            assert span.verification_status == "verified"
            assert span.quoted_text == joined_text[span.start_char : span.end_char]
        persisted = _audit_events(db, "risk.candidate_persisted")
        assert len(persisted) == 6
        for event in persisted:
            assert event.metadata_["analysis_run_id"] == str(run.id)
            assert "span_count" in event.metadata_
        assert _audit_events(db, "risk.candidate_rejected") == []
        assert len(_audit_events(db, "risk.run_completed")) == 1
    finally:
        db.close()


def test_forged_quoted_text_rejects_whole_candidate(seeded_db):
    """A candidate whose claimed quotation no longer matches its
    clause row is rejected whole: no finding, span, or join row
    for it, but a durable rejection outcome + audit event."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
        evaluation = _engine_evaluation(db)
        two_span = next(c for c in evaluation.candidates if len(c.evidence) == 2)
        forged_evidence = (
            two_span.evidence[0],
            replace(two_span.evidence[1], quoted_text="forged quotation, not the clause text"),
        )
        forged = replace(two_span, evidence=forged_evidence)
        run = _make_running_run(db, _user_a(), CONTRACT_A_ID, VERSION_A_ID)
        joined_text, page_quality, children_ids = _gate_inputs(db)
        result = analysis_service.gate_candidate(
            db,
            _user_a(),
            run=run,
            candidate=forged,
            joined_text=joined_text,
            page_quality=page_quality,
            children_ids=children_ids,
        )
        assert result.outcome == "rejected"
        assert result.failure_code == "TEXT_MISMATCH"
        findings, spans, joins, candidates, rejected = _counts_for_run(db, run.id)
        assert findings == [] and spans == [] and joins == [] and candidates == []
        assert len(rejected) == 1
        assert rejected[0].rule_id == two_span.rule_id
        assert rejected[0].verification_failure_code == "TEXT_MISMATCH"
        assert rejected[0].finding_id is None
        events = _audit_events(db, "risk.candidate_rejected")
        assert len(events) == 1
        assert events[0].metadata_["rule_id"] == two_span.rule_id
        assert events[0].metadata_["failure_code"] == "TEXT_MISMATCH"
    finally:
        db.close()


def test_stale_clause_rejects(seeded_db):
    """A candidate built from pre-re-segmentation clause rows
    rejects STALE once re-segmentation has replaced the rows."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
        evaluation = _engine_evaluation(db)
        candidate = evaluation.candidates[0]
        _segment_version_a(db)  # re-segment: new clause ids
        run = _make_running_run(db, _user_a(), CONTRACT_A_ID, VERSION_A_ID)
        joined_text, page_quality, children_ids = _gate_inputs(db)
        result = analysis_service.gate_candidate(
            db,
            _user_a(),
            run=run,
            candidate=candidate,
            joined_text=joined_text,
            page_quality=page_quality,
            children_ids=children_ids,
        )
        assert result.outcome == "rejected"
        assert result.failure_code == "STALE"
        findings, spans, joins, candidates, rejected = _counts_for_run(db, run.id)
        assert findings == [] and spans == [] and joins == [] and candidates == []
        assert len(rejected) == 1
        assert rejected[0].verification_failure_code == "STALE"
    finally:
        db.close()


def test_cross_tenant_reference_rejects(seeded_db):
    """A candidate citing another tenant's clause rejects: RLS
    hides the foreign row, so the gate sees a missing clause
    and fails closed as STALE (indistinguishable from a deleted
    clause by design)."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
        evaluation = _engine_evaluation(db)
        candidate = evaluation.candidates[0]
        # A run owned by tenant B, gated as user B.
        _insert_version_b()
        db_b = _app_session(USER_B_ID)
        try:
            run_b = _make_running_run(db_b, _user_b(), CONTRACT_B_ID, VERSION_B_ID)
            joined_text, page_quality, children_ids = _gate_inputs(db)
            result = analysis_service.gate_candidate(
                db_b,
                _user_b(),
                run=run_b,
                candidate=candidate,
                joined_text=joined_text,
                page_quality=page_quality,
                children_ids=children_ids,
            )
        finally:
            db_b.close()
        assert result.outcome == "rejected"
        assert result.failure_code == "STALE"
        set_tenant_context(db, USER_B_ID)
        findings = (
            db.execute(select(RiskFinding).where(RiskFinding.analysis_run_id == run_b.id))
            .scalars()
            .all()
        )
        assert findings == []
    finally:
        db.close()


def test_wrong_version_reference_rejects(seeded_db):
    """A candidate citing a clause of a DIFFERENT version of the
    same contract rejects WRONG_VERSION."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
        _insert_version_a2()
        _version2, clauses2 = clause_service.segment_version(db, _user_a(), VERSION_A2_ID)
        assert len(clauses2) == 3
        evaluation2 = _engine_evaluation(db, VERSION_A2_ID)
        candidate = evaluation2.candidates[0]
        run = _make_running_run(db, _user_a(), CONTRACT_A_ID, VERSION_A_ID)
        joined_text, page_quality, children_ids = _gate_inputs(db)
        result = analysis_service.gate_candidate(
            db,
            _user_a(),
            run=run,
            candidate=candidate,
            joined_text=joined_text,
            page_quality=page_quality,
            children_ids=children_ids,
        )
        assert result.outcome == "rejected"
        assert result.failure_code == "WRONG_VERSION"
        findings, spans, joins, candidates, rejected = _counts_for_run(db, run.id)
        assert findings == [] and candidates == []
        assert len(rejected) == 1
    finally:
        db.close()


def test_critical_single_span_rejects(seeded_db):
    """A critical candidate with one span is malformed and
    rejects (CRITICAL_SINGLE_SPAN), even though the span itself
    verifies."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
        evaluation = _engine_evaluation(db)
        single = next(c for c in evaluation.candidates if len(c.evidence) == 1)
        forged = replace(single, severity="critical")
        run = _make_running_run(db, _user_a(), CONTRACT_A_ID, VERSION_A_ID)
        joined_text, page_quality, children_ids = _gate_inputs(db)
        result = analysis_service.gate_candidate(
            db,
            _user_a(),
            run=run,
            candidate=forged,
            joined_text=joined_text,
            page_quality=page_quality,
            children_ids=children_ids,
        )
        assert result.outcome == "rejected"
        assert result.failure_code == "CRITICAL_SINGLE_SPAN"
        findings, _, _, candidates, rejected = _counts_for_run(db, run.id)
        assert findings == [] and candidates == []
        assert len(rejected) == 1
    finally:
        db.close()


def test_critical_same_span_twice_rejects(seeded_db):
    """A critical candidate listing the SAME span twice counts
    it as ONE span (adversarial dedup case) and rejects."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
        evaluation = _engine_evaluation(db)
        single = next(c for c in evaluation.candidates if len(c.evidence) == 1)
        doubled = replace(
            single, severity="critical", evidence=(single.evidence[0], single.evidence[0])
        )
        run = _make_running_run(db, _user_a(), CONTRACT_A_ID, VERSION_A_ID)
        joined_text, page_quality, children_ids = _gate_inputs(db)
        result = analysis_service.gate_candidate(
            db,
            _user_a(),
            run=run,
            candidate=doubled,
            joined_text=joined_text,
            page_quality=page_quality,
            children_ids=children_ids,
        )
        assert result.outcome == "rejected"
        assert result.failure_code == "CRITICAL_SINGLE_SPAN"
        findings, _, _, candidates, _ = _counts_for_run(db, run.id)
        assert findings == [] and candidates == []
    finally:
        db.close()


def test_partial_verification_rejects_whole_candidate(seeded_db):
    """A 2-span candidate with ONE bad span rejects as a whole:
    no finding, no span, no join — the good span is not kept."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
        evaluation = _engine_evaluation(db)
        two_span = next(c for c in evaluation.candidates if len(c.evidence) == 2)
        forged_evidence = (
            replace(two_span.evidence[0], quoted_text="tampered first span"),
            two_span.evidence[1],
        )
        forged = replace(two_span, evidence=forged_evidence)
        run = _make_running_run(db, _user_a(), CONTRACT_A_ID, VERSION_A_ID)
        joined_text, page_quality, children_ids = _gate_inputs(db)
        result = analysis_service.gate_candidate(
            db,
            _user_a(),
            run=run,
            candidate=forged,
            joined_text=joined_text,
            page_quality=page_quality,
            children_ids=children_ids,
        )
        assert result.outcome == "rejected"
        findings, spans, joins, candidates, rejected = _counts_for_run(db, run.id)
        assert findings == [] and spans == [] and joins == [] and candidates == []
        assert len(rejected) == 1
    finally:
        db.close()


def test_exclusion_recheck_at_gate_time(seeded_db):
    """A clause that becomes low-confidence AFTER evaluation is
    caught by the gate's exclusion re-check (CLAUSE_EXCLUDED
    with the specific A-01/X-02 reason in the audit event)."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        clauses = _segment_version_a(db)
        evaluation = _engine_evaluation(db)
        candidate = next(c for c in evaluation.candidates if c.rule_id == "m3b-liability_cap-04")
        primary_clause = next(c for c in clauses if c.id == candidate.evidence[0].clause_id)
        _update_clause_confidence(primary_clause.id, "low")
        run = _make_running_run(db, _user_a(), CONTRACT_A_ID, VERSION_A_ID)
        joined_text, page_quality, children_ids = _gate_inputs(db)
        result = analysis_service.gate_candidate(
            db,
            _user_a(),
            run=run,
            candidate=candidate,
            joined_text=joined_text,
            page_quality=page_quality,
            children_ids=children_ids,
        )
        assert result.outcome == "rejected"
        assert result.failure_code == "CLAUSE_EXCLUDED"
        findings, _, _, candidates, rejected = _counts_for_run(db, run.id)
        assert findings == [] and candidates == []
        assert len(rejected) == 1
        events = _audit_events(db, "risk.candidate_rejected")
        assert len(events) == 1
        assert events[0].metadata_["exclusion_reason"] == "A-01/X-02"
    finally:
        db.close()


def test_duplicate_candidate_dropped_visibly(seeded_db, monkeypatch):
    """An engine duplicate (same rule + same evidence clause-id
    set twice) is dropped by the gate and recorded as a visible
    DUPLICATE_CANDIDATE rejection, not silently."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
        first_rule_id = _engine_evaluation(db).candidates[0].rule_id
        real_evaluate = evaluate_rules

        def _duplicating(clauses, pages, **kwargs):  # type: ignore[no-untyped-def]
            evaluation = real_evaluate(clauses, pages, **kwargs)
            return type(evaluation)(
                candidates=evaluation.candidates + (evaluation.candidates[0],),
                abstentions=evaluation.abstentions,
            )

        monkeypatch.setattr(analysis_service, "evaluate_rules", _duplicating)
        run = analysis_service.run_analysis(
            db, _user_a(), contract_id=CONTRACT_A_ID, document_version_id=VERSION_A_ID
        )
        assert run.status == "completed"
        findings, _, _, candidates, rejected = _counts_for_run(db, run.id)
        assert len(findings) == 6
        assert len(candidates) == 6
        assert len(rejected) == 1
        assert rejected[0].verification_failure_code == "DUPLICATE_CANDIDATE"
        assert rejected[0].rule_id == first_rule_id
        summary = run.model_manifest.get("summary") or {}
        assert summary["candidates_persisted"] == 6
        assert summary["rejected_verification"] == 1
    finally:
        db.close()


def test_rejection_path_durability(seeded_db, monkeypatch):
    """A rejected candidate's outcome row + audit event are
    present after the run completes (the rejection committed in
    its own transaction while the rest of the run went on)."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        clauses = _segment_version_a(db)
        indemnity_clause = next(c for c in clauses if c.clause_type == "indemnity")
        real_verify = analysis_service.evidence_svc.verify_evidence

        def _failing_verify(db_session, user_id, reference):  # type: ignore[no-untyped-def]
            if reference.clause_id == indemnity_clause.id:
                return VerificationResult(
                    status=VerificationStatus.TEXT_MISMATCH,
                    text_verified=False,
                    label_endorsed=False,
                    detail="injected verification failure",
                    reconstructed_sha256=None,
                    claimed_sha256=None,
                )
            return real_verify(db_session, user_id, reference)

        monkeypatch.setattr(analysis_service.evidence_svc, "verify_evidence", _failing_verify)
        run = analysis_service.run_analysis(
            db, _user_a(), contract_id=CONTRACT_A_ID, document_version_id=VERSION_A_ID
        )
        assert run.status == "completed"
        findings, _, _, candidates, rejected = _counts_for_run(db, run.id)
        # Every candidate citing the indemnity clause rejects (4
        # of the 6); the payment-only candidate persists.
        assert len(findings) == 1
        assert findings[0].rule_id == "m3b-payment_terms-01"
        assert len(rejected) == 5
        assert {r.verification_failure_code for r in rejected} == {"TEXT_MISMATCH"}
        events = _audit_events(db, "risk.candidate_rejected")
        assert len(events) == 5
        assert len(_audit_events(db, "risk.candidate_persisted")) == 1
        summary = run.model_manifest.get("summary") or {}
        assert summary["candidates_persisted"] == 1
        assert summary["rejected_verification"] == 5
    finally:
        db.close()


def test_no_contract_text_in_audit_events(seeded_db):
    """Audit metadata carries ids/codes/counts only — no clause
    text, no quoted spans."""
    db = _app_session()
    try:
        run = _run_custom_fixture(db)
        assert run.status == "completed"
        set_tenant_context(db, USER_A_ID)
        events = db.execute(select(AuditEvent)).scalars().all()
        risk_events = [e for e in events if e.event_type.startswith("risk.")]
        assert len(risk_events) >= 7  # 6 persisted + 1 run completed
        blob = " ".join(str(e.metadata_) for e in risk_events)
        for snippet in (
            "shall indemnify",
            "USD 5,000",
            "USD 100",
            "total liability",
            "within 30 days",
        ):
            assert snippet not in blob
    finally:
        db.close()
