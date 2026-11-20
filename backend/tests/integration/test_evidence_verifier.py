"""Integration tests for the evidence verifier (M3-A workstream C,
docs/m3/03, docs/m3/04).

All checks run as ``pactscope_app``, never superuser, except fixture
setup via ``_super_conn`` (the same pattern as
``test_parent_clause_invariant.py``). Covers: OK after segmentation;
cross-tenant rejection at the DB level (RLS hides the foreign rows,
so verification fails closed); wrong-version and wrong-document
rejection; stale-after-resegmentation — the full lifecycle
(segment → verify OK → re-segment → the SAME old reference fails as
STALE, while a fresh reference verifies OK); the verifier modifies
nothing (byte-compare before/after); and the audit event on
re-segmentation recording the classifier version (docs/m3/04 §4).
Fixture text is synthetic.
"""

import hashlib
import uuid

from sqlalchemy import func, select

from app.auth.dependencies import CurrentUser
from app.database.session import get_session_factory
from app.database.tenant import set_tenant_context
from app.models.tables import AuditEvent, Clause, DocumentPage
from app.services import clause_service
from app.services.evidence import (
    EvidenceReference,
    VerificationStatus,
    build_reference,
    verify_evidence,
)
from app.services.segmentation import ACTIVE_CLASSIFIER_VERSION, SegmentedClause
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
from tests.integration.test_clauses import (
    PAGE_1,
    PAGE_2,
    _set_version_ready_and_pages,
)
from tests.integration.test_parent_clause_invariant import (
    CONTRACT_A2_ID,
    VERSION_A2_ID,
    VERSION_B_ID,
    _insert_org_a_second_contract,
    _insert_version_and_clause,
)

_JOINED = PAGE_1 + "\n" + PAGE_2


def _app_session(user_id: uuid.UUID = USER_A_ID):  # type: ignore[no-untyped-def]
    db = get_session_factory()()
    set_tenant_context(db, user_id)
    return db


def _user_a() -> CurrentUser:
    return CurrentUser(user_id=USER_A_ID, email=USER_A_EMAIL, organization_ids=(ORG_A_ID,))


def _user_b() -> CurrentUser:
    return CurrentUser(user_id=USER_B_ID, email=USER_B_EMAIL, organization_ids=(ORG_B_ID,))


def _segment_a(db):  # type: ignore[no-untyped-def]
    """Segment version A as user A; returns the persisted clauses."""
    _set_version_ready_and_pages()
    _, clauses = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
    return clauses


def _snapshot(db):  # type: ignore[no-untyped-def]
    """(page sha256, sorted clause rows, audit-event count) for version A.

    Re-sets the tenant context first: a prior commit/rollback clears
    the transaction-local setting, and without it RLS returns no rows.
    """
    set_tenant_context(db, USER_A_ID)
    pages = db.execute(
        select(DocumentPage.page_number, DocumentPage.text_content)
        .where(DocumentPage.document_version_id == VERSION_A_ID)
        .order_by(DocumentPage.page_number)
    ).all()
    page_hash = hashlib.sha256("\n".join(t for _, t in pages).encode("utf-8")).hexdigest()
    clauses = (
        db.execute(select(Clause).where(Clause.document_version_id == VERSION_A_ID)).scalars().all()
    )
    rows = sorted(
        (
            c.id,
            c.document_version_id,
            c.parent_clause_id,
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
    events = db.execute(select(func.count()).select_from(AuditEvent)).scalar_one()
    return page_hash, rows, events


def _fake_clause(ordinal, clause_number, parent_ordinal, end_char, clause_type="term"):  # type: ignore[no-untyped-def]
    """A SegmentedClause slicing the joined fixture text [0:end_char)
    (same shape as the parent-invariant tests' helper)."""
    return SegmentedClause(
        ordinal=ordinal,
        clause_number=clause_number,
        heading=None,
        clause_type=clause_type,
        text_content=_JOINED[0:end_char],
        start_page=1,
        end_page=1,
        start_char=0,
        end_char=end_char,
        classification_confidence="high",
        parent_ordinal=parent_ordinal,
    )


# --- OK path ------------------------------------------------------------


def test_verify_ok_after_segmentation(seeded_db):
    """A reference built from a freshly segmented clause verifies OK
    through the service wrapper (repository reads only)."""
    db = _app_session()
    try:
        clauses = _segment_a(db)
        assert len(clauses) == 6
        ref = build_reference(clauses[0], CONTRACT_A_ID)
        result = verify_evidence(db, USER_A_ID, ref)
        assert result.status == VerificationStatus.OK
        assert result.text_verified is True
        assert result.label_endorsed is False
        assert result.reconstructed_sha256 == result.claimed_sha256
    finally:
        db.close()


def test_wrong_label_not_endorsed_through_service(seeded_db):
    """Through the service path too: a reference offered for the wrong
    label verifies as TEXT and the label is not endorsed."""
    db = _app_session()
    try:
        clauses = _segment_a(db)
        ref = build_reference(clauses[0], CONTRACT_A_ID)
        wrong_label = EvidenceReference(**{**ref.__dict__, "claimed_clause_type": "payment"})
        assert clauses[0].clause_type != "payment"
        result = verify_evidence(db, USER_A_ID, wrong_label)
        assert result.status == VerificationStatus.OK
        assert result.text_verified is True
        assert result.label_endorsed is False
    finally:
        db.close()


def test_text_mismatch_rejected_through_service(seeded_db):
    """An altered quotation fails through the service path, with the
    two hashes recorded and different."""
    db = _app_session()
    try:
        clauses = _segment_a(db)
        ref = build_reference(clauses[0], CONTRACT_A_ID)
        altered = EvidenceReference(
            **{**ref.__dict__, "quoted_text": ref.quoted_text.replace("secret", "public")}
        )
        result = verify_evidence(db, USER_A_ID, altered)
        assert result.status == VerificationStatus.TEXT_MISMATCH
        assert result.text_verified is False
        assert result.reconstructed_sha256 != result.claimed_sha256
    finally:
        db.close()


def test_missing_page_rejected_through_service(seeded_db):
    """Source pages deleted after segmentation: the reference's span
    can no longer be reconstructed from anything stored, so
    verification fails as MISSING_PAGE — fail closed, never a pass
    on the strength of the clause row alone.

    (A reference merely NAMING a wrong page for an existing clause is
    STALE, not MISSING_PAGE: the binding check rejects it first,
    because the reference disagrees with the clause's stored span.)"""
    db = _app_session()
    try:
        clauses = _segment_a(db)
        ref = build_reference(clauses[0], CONTRACT_A_ID)
    finally:
        db.close()
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM document_pages WHERE document_version_id = %s",
                (str(VERSION_A_ID),),
            )
    finally:
        conn.close()
    db = _app_session()
    try:
        result = verify_evidence(db, USER_A_ID, ref)
        assert result.status == VerificationStatus.MISSING_PAGE
        assert result.text_verified is False
    finally:
        db.close()


# --- Cross-tenant (DB-level enforcement) --------------------------------


def test_cross_tenant_reference_rejected(seeded_db):
    """User B verifies a reference to org A's clause: RLS hides the
    clause row from B, so verification fails closed as CROSS_TENANT.
    The DB level — not application goodwill — enforces it: B cannot
    see the clause at all."""
    db = _app_session()
    try:
        clauses = _segment_a(db)
        ref = build_reference(clauses[0], CONTRACT_A_ID)
        # Capture the id while the session is open: the objects expire
        # on commit and the session closes below.
        clause_id = clauses[0].id
    finally:
        db.close()
    db_b = _app_session(USER_B_ID)
    try:
        # Proof the enforcement is at the DB level: as B, the clause
        # row itself is invisible through the tenant-scoped repository.
        from app.repositories import clauses as clauses_repo

        assert clauses_repo.get_clause(db_b, USER_B_ID, clause_id) is None
        result = verify_evidence(db_b, USER_B_ID, ref)
        assert result.status == VerificationStatus.CROSS_TENANT
        assert result.text_verified is False
        assert result.label_endorsed is False
    finally:
        db_b.close()


def test_cross_tenant_clause_from_other_version_rejected(seeded_db):
    """A reference to a clause of ANOTHER tenant's version (inserted
    by the superuser fixture, as in the parent-invariant tests) is
    rejected as CROSS_TENANT for user A — the verifier never verifies
    text it cannot see."""
    foreign_clause_id = _insert_version_and_clause(VERSION_B_ID, CONTRACT_B_ID)
    ref = EvidenceReference(
        contract_id=CONTRACT_B_ID,
        document_version_id=VERSION_B_ID,
        clause_id=foreign_clause_id,
        source_page=1,
        start_char=0,
        end_char=1,
        quoted_text="x",
        classifier_version="",
    )
    db = _app_session()
    try:
        result = verify_evidence(db, USER_A_ID, ref)
        assert result.status == VerificationStatus.CROSS_TENANT
        assert result.text_verified is False
    finally:
        db.close()


# --- Wrong version / wrong document -------------------------------------


def test_wrong_version_rejected(seeded_db):
    """The clause is version A's; the reference names version A2, the
    caller's own second version of the same contract: WRONG_VERSION
    (not STALE, not a pass)."""
    _insert_version_and_clause(VERSION_A2_ID, CONTRACT_A_ID, version_number=2)
    db = _app_session()
    try:
        clauses = _segment_a(db)
        ref = build_reference(clauses[0], CONTRACT_A_ID)
        wrong_version = EvidenceReference(**{**ref.__dict__, "document_version_id": VERSION_A2_ID})
        result = verify_evidence(db, USER_A_ID, wrong_version)
        assert result.status == VerificationStatus.WRONG_VERSION
        assert result.text_verified is False
    finally:
        db.close()


def test_wrong_document_rejected(seeded_db):
    """The clause's contract is A; the reference names the caller's
    own second contract A2: WRONG_DOCUMENT."""
    _insert_org_a_second_contract()
    db = _app_session()
    try:
        clauses = _segment_a(db)
        ref = build_reference(clauses[0], CONTRACT_A_ID)
        wrong_doc = EvidenceReference(**{**ref.__dict__, "contract_id": CONTRACT_A2_ID})
        result = verify_evidence(db, USER_A_ID, wrong_doc)
        assert result.status == VerificationStatus.WRONG_DOCUMENT
        assert result.text_verified is False
    finally:
        db.close()


# --- Lifecycle: stale after re-segmentation (docs/m3/04 §2) -------------


def test_stale_after_resegmentation_same_shape(seeded_db):
    """Full lifecycle, same shape: segment → verify OK → re-segment
    (same pages, same classifier version — new clause ids) → the SAME
    old reference now fails as STALE, while a fresh reference built
    from the new rows verifies OK. Nothing silently transfers."""
    db = _app_session()
    try:
        first = _segment_a(db)
        old_ref = build_reference(first[0], CONTRACT_A_ID)
        assert verify_evidence(db, USER_A_ID, old_ref).status == VerificationStatus.OK
        set_tenant_context(db, USER_A_ID)
        _, second = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert len(second) == 6
        assert {c.id for c in second}.isdisjoint({c.id for c in first})
        # The old reference is stale: its clause id no longer exists.
        result = verify_evidence(db, USER_A_ID, old_ref)
        assert result.status == VerificationStatus.STALE
        assert result.text_verified is False
        # Fresh evidence from the new rows verifies.
        new_ref = build_reference(second[0], CONTRACT_A_ID)
        assert verify_evidence(db, USER_A_ID, new_ref).status == VerificationStatus.OK
    finally:
        db.close()


def test_stale_after_resegmentation_new_shape_and_audit(seeded_db, monkeypatch):
    """Full lifecycle, new shape: re-segmentation with a different
    clause shape invalidates every previously verified reference, and
    the re-segmentation is recorded by the audit event
    ``clauses.segmented`` carrying the classifier version (content-free
    metadata only) — docs/m3/04 §4."""
    db = _app_session()
    try:
        first = _segment_a(db)
        refs = [build_reference(c, CONTRACT_A_ID) for c in first]
        assert all(verify_evidence(db, USER_A_ID, r).status == VerificationStatus.OK for r in refs)
        # Re-segment with a different shape: 2 clauses, not 6.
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
        # Every old reference is now STALE.
        for old_ref in refs:
            result = verify_evidence(db, USER_A_ID, old_ref)
            assert result.status == VerificationStatus.STALE
        # The audit trail records both runs, each with the classifier
        # version and clause count, and no contract text.
        set_tenant_context(db, USER_A_ID)
        events = (
            db.execute(
                select(AuditEvent)
                .where(AuditEvent.event_type == "clauses.segmented")
                .order_by(AuditEvent.created_at)
            )
            .scalars()
            .all()
        )
        assert len(events) == 2
        assert [e.metadata_["clause_count"] for e in events] == [6, 2]
        assert all(e.metadata_["classifier_version"] == ACTIVE_CLASSIFIER_VERSION for e in events)
        # M3-A enrichment (coordinator integration): the event records
        # the version change — first run replaces nothing, second run
        # replaces the 6-clause m2c-rules-2 segmentation.
        assert [e.metadata_["previous_clause_count"] for e in events] == [0, 6]
        assert [e.metadata_["previous_classifier_version"] for e in events] == [
            None,
            ACTIVE_CLASSIFIER_VERSION,
        ]
        assert [e.metadata_["resegmentation"] for e in events] == [False, True]
        assert all(e.metadata_["document_version_id"] == str(VERSION_A_ID) for e in events)
        assert "Confidentiality" not in str([e.metadata_ for e in events])
    finally:
        db.close()


# --- Verifier modifies nothing; reads only ------------------------------


def test_verifier_modifies_nothing(seeded_db):
    """Verification is read-only: page texts (SHA-256), every clause
    row (all columns), and the audit-event count are byte-identical
    before and after verification — for both a passing and a rejecting
    reference."""
    db = _app_session()
    try:
        clauses = _segment_a(db)
        before = _snapshot(db)
        ref = build_reference(clauses[0], CONTRACT_A_ID)
        assert verify_evidence(db, USER_A_ID, ref).status == VerificationStatus.OK
        assert _snapshot(db) == before
        altered = EvidenceReference(
            **{**ref.__dict__, "quoted_text": ref.quoted_text.replace("secret", "public")}
        )
        assert verify_evidence(db, USER_A_ID, altered).status == VerificationStatus.TEXT_MISMATCH
        assert _snapshot(db) == before
        # A cross-tenant attempt by user B also writes nothing.
        db_b = _app_session(USER_B_ID)
        try:
            assert verify_evidence(db_b, USER_B_ID, ref).status == VerificationStatus.CROSS_TENANT
        finally:
            db_b.close()
        assert _snapshot(db) == before
    finally:
        db.close()


def test_verification_works_with_the_database_only(seeded_db):
    """Verification needs no network: the service wrapper performs
    repository reads only (no HTTP, no storage, no external call —
    see the import check in the unit tests), and the whole check runs
    here against the local test database alone. The audit-event count
    is unchanged by verification, confirming no write happened."""
    db = _app_session()
    try:
        clauses = _segment_a(db)
        _, _, events_before = _snapshot(db)
        ref = build_reference(clauses[0], CONTRACT_A_ID)
        assert verify_evidence(db, USER_A_ID, ref).status == VerificationStatus.OK
        _, _, events_after = _snapshot(db)
        assert events_after == events_before
    finally:
        db.close()
