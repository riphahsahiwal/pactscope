"""Integration tests for re-segmentation invalidation of risk findings
(M3-B workstream D, docs/m3/04 §8, docs/m3/07 §7.2 founder override).

Every re-segmentation — including a byte-identical one — marks all
``proposed`` findings on the version ``stale`` with reason
``RESEGMENTED``, in the same transaction as the re-segmentation
(``risk_lifecycle.invalidate_findings_for_version``, called from
``clause_service.segment_version`` after the clause DELETE). The
findings and their evidence spans are retained as history, never
deleted; only their status changes and their clause links null out
(ON DELETE SET NULL, migration 009).

C2's analysis service HAS landed (``app/services/analysis.py``,
``run_analysis``), so findings are created through the REAL analysis
run, not directly through the models: every test below segments,
runs a real analysis, then re-segments. The only fakes are the
``segment_document`` replacements for the changed-shape /
classifier-change / parent-failure cases, following the existing
parent-invariant test pattern. Every test exercises the REAL
``segment_version`` path, never a stub of it.

All checks run as ``pactscope_app``, never superuser, except fixture
setup via ``_super_conn`` (the same pattern as
``test_parent_clause_invariant.py`` / ``test_evidence_verifier.py``).
All tests are SERIAL. Fixture text is synthetic.
"""

import threading
import uuid

import pytest
from sqlalchemy import select, text

from app.auth.dependencies import CurrentUser
from app.core.errors import ApiError
from app.database.session import get_session_factory
from app.database.tenant import set_tenant_context
from app.models.tables import (
    AnalysisRun,
    AuditEvent,
    Clause,
    EvidenceSpan,
    FindingEvidence,
    RiskFinding,
)
from app.services import analysis as analysis_service
from app.services import clause_service
from app.services.evidence import VerificationStatus, build_reference, verify_evidence
from app.services.segmentation import SegmentedClause
from tests.conftest import (
    CONTRACT_A_ID,
    ORG_A_ID,
    USER_A_EMAIL,
    USER_A_ID,
    VERSION_A_ID,
)
from tests.integration.test_evidence_verifier import _fake_clause, _segment_a


def _app_session(user_id: uuid.UUID = USER_A_ID):  # type: ignore[no-untyped-def]
    db = get_session_factory()()
    set_tenant_context(db, user_id)
    return db


def _user_a() -> CurrentUser:
    return CurrentUser(user_id=USER_A_ID, email=USER_A_EMAIL, organization_ids=(ORG_A_ID,))


def _create_findings(db):  # type: ignore[no-untyped-def]
    """Run a REAL C2 analysis over the segmented version A and return
    ``(run_id, [finding_ids], [span_ids])``.

    The deterministic rules fire on the standard fixture (7 findings
    at the time of writing); the count is never hardcoded — callers
    use ``len(finding_ids)``. The analysis commits internally, which
    clears the transaction-local tenant setting, so the context is
    re-set before the follow-up reads.
    """
    run = analysis_service.run_analysis(
        db, _user_a(), contract_id=CONTRACT_A_ID, document_version_id=VERSION_A_ID
    )
    assert run.status == "completed", f"analysis did not complete: {run.status}"
    run_id = run.id
    set_tenant_context(db, USER_A_ID)
    findings = list(
        db.execute(select(RiskFinding).where(RiskFinding.analysis_run_id == run_id)).scalars().all()
    )
    finding_ids = [f.id for f in findings]
    assert finding_ids, "analysis produced no findings on the fixture"
    assert all(f.candidate_status == "proposed" for f in findings)
    span_ids = list(
        db.execute(
            select(FindingEvidence.evidence_span_id).where(
                FindingEvidence.finding_id.in_(finding_ids)
            )
        )
        .scalars()
        .all()
    )
    assert span_ids, "analysis produced no evidence spans on the fixture"
    return run_id, finding_ids, span_ids


def _findings(db, *, status=None, exclude_stale=False):  # type: ignore[no-untyped-def]
    """Findings on version A. ``status`` selects one status;
    ``exclude_stale`` is the current-only read-path filter
    (``candidate_status NOT IN ('stale', 'invalidated')``)."""
    set_tenant_context(db, USER_A_ID)
    stmt = select(RiskFinding).where(RiskFinding.document_version_id == VERSION_A_ID)
    if status is not None:
        stmt = stmt.where(RiskFinding.candidate_status == status)
    if exclude_stale:
        stmt = stmt.where(RiskFinding.candidate_status.not_in(["stale", "invalidated"]))
    return list(db.execute(stmt).scalars().all())


def _spans(db):  # type: ignore[no-untyped-def]
    """Evidence spans on version A."""
    set_tenant_context(db, USER_A_ID)
    return list(
        db.execute(select(EvidenceSpan).where(EvidenceSpan.document_version_id == VERSION_A_ID))
        .scalars()
        .all()
    )


def _invalidation_events(db):  # type: ignore[no-untyped-def]
    """``risk.findings_invalidated`` audit events for version A."""
    set_tenant_context(db, USER_A_ID)
    return list(
        db.execute(
            select(AuditEvent)
            .where(AuditEvent.event_type == "risk.findings_invalidated")
            .where(AuditEvent.resource_id == VERSION_A_ID)
            .order_by(AuditEvent.created_at)
        )
        .scalars()
        .all()
    )


def _clause_content(db):  # type: ignore[no-untyped-def]
    """Clause rows for version A excluding id/created_at (the
    idempotency comparison: identical content, fresh ids).
    ``parent_clause_id`` is excluded too: it is a fresh id on every
    run by construction, so it cannot be byte-identical across runs
    — the parent LINK is re-established by ordinal (pinned by the
    parent-invariant tests), not by id survival."""
    set_tenant_context(db, USER_A_ID)
    clauses = (
        db.execute(select(Clause).where(Clause.document_version_id == VERSION_A_ID)).scalars().all()
    )
    return sorted(
        (
            c.document_version_id,
            c.clause_number,
            c.heading,
            c.clause_type,
            c.text_content,
            c.start_page,
            c.end_page,
            c.start_char,
            c.end_char,
            c.ordinal,
            c.classification_confidence,
            c.classifier_version,
        )
        for c in clauses
    )


def _assert_staled(db, finding_ids, span_ids, *, expected_count):  # type: ignore[no-untyped-def]
    """Shared assertions for a re-segmentation that staled findings:
    every previously-proposed finding is ``stale`` with reason
    ``RESEGMENTED``; finding + span rows are retained (not deleted)
    with their clause links nulled out; exactly one invalidation
    audit event exists with the right count; the current-only list
    is empty and the stale list returns them."""
    stale = _findings(db, status="stale")
    assert {f.id for f in stale} == set(finding_ids)
    assert all(f.invalidation_reason == "RESEGMENTED" for f in stale)
    assert all(f.primary_clause_id is None for f in stale)
    # Retained, not deleted: the same finding and span rows exist.
    assert {f.id for f in _findings(db)} == set(finding_ids)
    spans = _spans(db)
    assert {s.id for s in spans} == set(span_ids)
    assert all(s.clause_id is None for s in spans)
    assert all(s.quoted_text for s in spans)  # historical record kept
    # One invalidation event, content-free, with the right count.
    events = _invalidation_events(db)
    assert len(events) == 1
    assert events[0].metadata_["invalidated_count"] == expected_count
    assert events[0].metadata_["reason"] == "RESEGMENTED"
    assert events[0].metadata_["document_version_id"] == str(VERSION_A_ID)
    assert events[0].actor_user_id == USER_A_ID
    assert events[0].resource_type == "document_version"
    # Read-path default: current-only list is empty; stale list
    # returns them.
    assert _findings(db, exclude_stale=True) == []
    assert {f.id for f in _findings(db, status="stale")} == set(finding_ids)


# --- Byte-identical re-segmentation -------------------------------------


def test_byte_identical_resegmentation_stales_findings(seeded_db):
    """Founder override of design §7.2: re-segmenting with the SAME
    pages and the SAME classifier version (byte-identical clause set,
    fresh ids) still stales every previously-proposed finding — the
    design's byte-identical exception is NOT adopted, because M3-A
    deletes and recreates clause ids on every run. The clause rows
    stay idempotent in content; only the findings go stale. The
    persisted staleness agrees with the verifier: the old evidence
    reference fails STALE while a fresh reference verifies OK."""
    db = _app_session()
    try:
        first = _segment_a(db)
        assert len(first) == 6
        _, finding_ids, span_ids = _create_findings(db)
        old_ref = build_reference(first[0], CONTRACT_A_ID)
        assert verify_evidence(db, USER_A_ID, old_ref).status == VerificationStatus.OK
        content_before = _clause_content(db)
        ids_before = {c.id for c in first}

        set_tenant_context(db, USER_A_ID)
        _, second = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert len(second) == 6
        # Idempotency preserved: identical rows excluding id, fresh ids.
        assert _clause_content(db) == content_before
        assert {c.id for c in second}.isdisjoint(ids_before)

        _assert_staled(db, finding_ids, span_ids, expected_count=len(finding_ids))
        # Persisted staleness agrees with the verifier.
        assert verify_evidence(db, USER_A_ID, old_ref).status == VerificationStatus.STALE
        new_ref = build_reference(second[0], CONTRACT_A_ID)
        assert verify_evidence(db, USER_A_ID, new_ref).status == VerificationStatus.OK

        # A further re-segmentation finds nothing proposed left to
        # stale: already-stale rows are untouched and NO second
        # invalidation event is written.
        set_tenant_context(db, USER_A_ID)
        clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert len(_invalidation_events(db)) == 1
        stale = _findings(db, status="stale")
        assert {f.id for f in stale} == set(finding_ids)
        assert all(f.invalidation_reason == "RESEGMENTED" for f in stale)
    finally:
        db.close()


# --- Changed-shape re-segmentation --------------------------------------


def test_changed_shape_resegmentation_stales_findings(seeded_db, monkeypatch):
    """Re-segmentation with a different clause shape (6 clauses → 2)
    stales every previously-proposed finding, same assertions."""
    db = _app_session()
    try:
        _segment_a(db)
        _, finding_ids, span_ids = _create_findings(db)
        monkeypatch.setattr(
            clause_service,
            "segment_document",
            lambda pages: [
                _fake_clause(0, "1", None, 1),
                _fake_clause(1, "1.1", 0, 2),
            ],
        )
        _, second = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert len(second) == 2
        _assert_staled(db, finding_ids, span_ids, expected_count=len(finding_ids))
    finally:
        db.close()


# --- Classifier-version-change re-segmentation --------------------------


def test_classifier_version_change_resegmentation_stales_findings(seeded_db, monkeypatch):
    """Re-segmentation under a different classifier version stales
    every previously-proposed finding — and the reason is still
    ``RESEGMENTED`` per the founder's rule: the finer reason codes
    are available but unused in M3-B because the rule stales
    everything without comparing old vs new clause sets."""
    db = _app_session()
    try:
        _segment_a(db)
        _, finding_ids, span_ids = _create_findings(db)

        # Two clauses under the old classifier version, built with
        # _fake_clause and re-typed to m2a-rules-2.
        def _fake_m2a_simple(pages):  # type: ignore[no-untyped-def]
            out = []
            for fake in (
                _fake_clause(0, "1", None, 1),
                _fake_clause(1, "1.1", 0, 2),
            ):
                out.append(
                    SegmentedClause(
                        ordinal=fake.ordinal,
                        clause_number=fake.clause_number,
                        heading=fake.heading,
                        clause_type=fake.clause_type,
                        text_content=fake.text_content,
                        start_page=fake.start_page,
                        end_page=fake.end_page,
                        start_char=fake.start_char,
                        end_char=fake.end_char,
                        classification_confidence=fake.classification_confidence,
                        classifier_version="m2a-rules-2",
                        parent_ordinal=fake.parent_ordinal,
                    )
                )
            return out

        monkeypatch.setattr(clause_service, "segment_document", _fake_m2a_simple)
        monkeypatch.setattr(clause_service, "ACTIVE_CLASSIFIER_VERSION", "m2a-rules-2")
        _, second = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert len(second) == 2
        assert all(c.classifier_version == "m2a-rules-2" for c in second)
        _assert_staled(db, finding_ids, span_ids, expected_count=len(finding_ids))
        # No finer reason code is assigned: still RESEGMENTED.
        assert all(f.invalidation_reason == "RESEGMENTED" for f in _findings(db, status="stale"))
    finally:
        db.close()


# --- No silent transfer ---------------------------------------------------


def test_no_silent_transfer_new_run_produces_new_findings(seeded_db):
    """After re-segmentation, a NEW analysis run produces NEW finding
    rows (new ids): no old finding id is reused and no old finding's
    status flips back to ``proposed``."""
    db = _app_session()
    try:
        first = _segment_a(db)
        assert len(first) == 6
        _, old_finding_ids, _ = _create_findings(db)
        set_tenant_context(db, USER_A_ID)
        _, second = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert len(second) == 6
        _, new_finding_ids, _ = _create_findings(db)
        assert set(new_finding_ids).isdisjoint(set(old_finding_ids))
        stale = _findings(db, status="stale")
        assert {f.id for f in stale} == set(old_finding_ids)
        current = _findings(db, exclude_stale=True)
        assert {f.id for f in current} == set(new_finding_ids)
        assert all(f.candidate_status == "proposed" for f in current)
        # The re-segmentation wrote exactly one invalidation event
        # (for the old findings); the new run writes none.
        assert len(_invalidation_events(db)) == 1
        assert _invalidation_events(db)[0].metadata_["invalidated_count"] == len(old_finding_ids)
    finally:
        db.close()


# --- Atomicity ------------------------------------------------------------


def test_invalidation_atomicity_parent_failure_rolls_back(seeded_db, monkeypatch):
    """A failure AFTER the invalidation rolls the whole transaction
    back: a bad parent on the new segmentation (422, following the
    parent-invariant test pattern) leaves the old clauses intact,
    the findings still ``proposed``, and NO
    ``risk.findings_invalidated`` audit event — the invalidation
    never persists without the re-segmentation."""
    db = _app_session()
    try:
        first = _segment_a(db)
        _, finding_ids, span_ids = _create_findings(db)
        clauses_before = _clause_content(db)
        ids_before = {c.id for c in first}
        # Bad parent: clause 1 names ordinal 99, which does not
        # exist in this run — rejected during the insert loop, AFTER
        # the DELETE and the invalidation.
        monkeypatch.setattr(
            clause_service,
            "segment_document",
            lambda pages: [
                _fake_clause(0, "1", None, 1),
                _fake_clause(1, "1.1", 99, 2),
            ],
        )
        with pytest.raises(ApiError) as excinfo:
            clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert excinfo.value.status_code == 422
        assert excinfo.value.code == "INVALID_PARENT_CLAUSE"
        # Rolled back: old clauses intact, findings still proposed,
        # no invalidation event, no new clauses.segmented event.
        set_tenant_context(db, USER_A_ID)
        clauses_now = (
            db.execute(select(Clause).where(Clause.document_version_id == VERSION_A_ID))
            .scalars()
            .all()
        )
        assert {c.id for c in clauses_now} == ids_before
        assert _clause_content(db) == clauses_before
        proposed = _findings(db, status="proposed")
        assert {f.id for f in proposed} == set(finding_ids)
        assert _invalidation_events(db) == []
        assert len(_spans(db)) == len(span_ids)
        set_tenant_context(db, USER_A_ID)
        segmented_events = list(
            db.execute(select(AuditEvent).where(AuditEvent.event_type == "clauses.segmented"))
            .scalars()
            .all()
        )
        assert len(segmented_events) == 1
    finally:
        db.close()


# --- Zero findings --------------------------------------------------------


def test_zero_findings_resegmentation_writes_no_event(seeded_db):
    """A re-segmentation with no findings writes no
    ``risk.findings_invalidated`` event — the event exists only when
    at least one finding was invalidated."""
    db = _app_session()
    try:
        _segment_a(db)
        assert _invalidation_events(db) == []
        set_tenant_context(db, USER_A_ID)
        clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert _invalidation_events(db) == []
    finally:
        db.close()


# --- Version-row lock / concurrency ---------------------------------------


def test_concurrent_segmentation_blocks_on_version_lock(seeded_db, monkeypatch):
    """Two sessions, one version: a ``segment_version`` running in an
    open transaction holds the version-row lock, and a second
    ``segment_version`` on the same version blocks on it — asserted
    with a short ``lock_timeout`` (expect the timeout error, not a
    deadlock), then the first completes and a later call succeeds.

    This test proves the blocking half of the lock protocol
    deterministically; the FK half (re-segmentation nulls clause
    links, so no ``proposed`` row can cite a deleted clause id) is
    pinned by ``_assert_staled`` in the tests above, and the
    analysis-vs-segmentation end state is covered by
    ``test_concurrent_analysis_and_resegmentation`` below.
    """
    db = _app_session()
    try:
        _segment_a(db)
    finally:
        db.close()

    entered = threading.Event()
    release = threading.Event()
    outcome: dict = {}
    original_validate = clause_service.validate_parent_links
    first_call = threading.Event()

    def _blocking_validate(db_inner, version_id, parent_ids):  # type: ignore[no-untyped-def]
        # Only the first call blocks: the holder thread is inside its
        # transaction (lock held since before the DELETE) when it
        # reaches validation; the contender never gets this far.
        if not first_call.is_set():
            first_call.set()
            entered.set()
            release.wait(timeout=15)
        return original_validate(db_inner, version_id, parent_ids)

    monkeypatch.setattr(clause_service, "validate_parent_links", _blocking_validate)

    def _holder():  # type: ignore[no-untyped-def]
        holder_db = _app_session()
        try:
            _, clauses = clause_service.segment_version(holder_db, _user_a(), VERSION_A_ID)
            outcome["clauses"] = len(clauses)
        except Exception as exc:  # noqa: BLE001 — captured for the test assertion
            outcome["error"] = exc
        finally:
            holder_db.close()

    thread = threading.Thread(target=_holder, daemon=True)
    thread.start()
    try:
        assert entered.wait(timeout=15), "holder never reached validation (lock not held)"
        # Contender: blocks on the version-row lock, times out fast.
        db2 = _app_session()
        try:
            db2.execute(text("SET LOCAL lock_timeout = '200ms'"))
            with pytest.raises(ApiError) as excinfo:
                clause_service.segment_version(db2, _user_a(), VERSION_A_ID)
            # A lock timeout surfaces as a 500 (segment_version maps
            # unexpected errors to INTERNAL_ERROR after rollback).
            assert excinfo.value.status_code == 500
        finally:
            db2.close()
    finally:
        release.set()
        thread.join(timeout=15)
        assert not thread.is_alive(), "holder thread did not finish after release"
    assert "error" not in outcome, f"holder failed: {outcome.get('error')!r}"
    assert outcome.get("clauses") == 6
    # The lock is released: a later segmentation succeeds.
    db3 = _app_session()
    try:
        _, clauses = clause_service.segment_version(db3, _user_a(), VERSION_A_ID)
        assert len(clauses) == 6
    finally:
        db3.close()


def test_concurrent_analysis_and_resegmentation(seeded_db, monkeypatch):
    """Analysis running while a re-segmentation is attempted: the two
    operations serialize on the version-row lock (C2's analysis takes
    the SAME lock), and the end state is consistent — the analysis
    run completes, then the re-segmentation stales every finding it
    produced, so no ``proposed`` row cites a deleted clause id and
    the verifier returns STALE for the old references.

    Honest scope note: the analysis is synchronous and fast, so the
    overlap itself is opportunistic — the thread is started first
    and the main thread's segmentation has to load pages, segment,
    and validate spans before it reaches the lock, so the analysis
    normally holds the lock first; but if the analysis ever finished
    before the segmentation started, the end-state assertions below
    would still hold (sequential order, same outcome). The
    DETERMINISTIC proof that the second caller blocks (rather than
    interleaving) is ``test_concurrent_segmentation_blocks_on_version_lock``
    above; this test proves the analysis-vs-segmentation end state
    under concurrent invocation.
    """
    db = _app_session()
    try:
        _segment_a(db)
    finally:
        db.close()

    started = threading.Event()
    outcome: dict = {}
    original_run = analysis_service.run_analysis

    def _signalling_run(*args, **kwargs):  # type: ignore[no-untyped-def]
        started.set()
        return original_run(*args, **kwargs)

    monkeypatch.setattr(analysis_service, "run_analysis", _signalling_run)

    def _analyser():  # type: ignore[no-untyped-def]
        analyser_db = _app_session()
        try:
            run_id, finding_ids, span_ids = _create_findings(analyser_db)
            outcome["run_id"] = run_id
            outcome["finding_ids"] = finding_ids
            outcome["span_ids"] = span_ids
        except Exception as exc:  # noqa: BLE001 — captured for the test assertion
            outcome["error"] = exc
        finally:
            analyser_db.close()

    thread = threading.Thread(target=_analyser, daemon=True)
    thread.start()
    try:
        assert started.wait(timeout=15), "analysis thread never started"
        # Attempt the re-segmentation while the analysis is running:
        # it blocks on the version-row lock until the analysis
        # releases it, then proceeds and stales the analysis's
        # findings in its own transaction.
        db2 = _app_session()
        try:
            _, clauses = clause_service.segment_version(db2, _user_a(), VERSION_A_ID)
            assert len(clauses) == 6
        finally:
            db2.close()
    finally:
        thread.join(timeout=30)
        assert not thread.is_alive(), "analysis thread did not finish"
    assert "error" not in outcome, f"analysis failed: {outcome.get('error')!r}"
    finding_ids = outcome["finding_ids"]
    span_ids = outcome["span_ids"]
    assert finding_ids, "analysis produced no findings"

    db3 = _app_session()
    try:
        # The analysis run completed (not failed).
        set_tenant_context(db3, USER_A_ID)
        run = db3.get(AnalysisRun, outcome["run_id"])
        assert run is not None and run.status == "completed"
        # ...and every finding it produced is now stale, with the
        # clause links nulled out — no proposed row cites a deleted
        # clause id.
        _assert_staled(db3, finding_ids, span_ids, expected_count=len(finding_ids))
    finally:
        db3.close()
