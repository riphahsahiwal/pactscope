"""Integration tests for the parent_clause_id invariant (M2-B workstream D).

A clause's parent (when set) must belong to the SAME ``document_version``
(hence same contract, same tenant). Enforcement is service-layer
validation in ``clause_service.validate_parent_links`` (docs/m2/01 §13),
called by ``segment_version`` before commit — the only write path for
clause rows (see the grep note in docs/m2/01 §13).

Covers: cross-version / cross-contract / cross-tenant parents rejected
with the same generic 422 as a nonexistent parent (no leak); a valid
same-version parent persists; a dangling parent reference from the
segmenter is rejected with 422 and the whole operation rolls back
(pre-existing clauses preserved); re-segmentation re-links children to
the NEW parent rows; segmentation leaves page text byte-identical and
every persisted clause reconstructs from the joined text. All checks
run as ``pactscope_app``, never superuser. Fixture text is synthetic.
"""

import hashlib
import uuid

import pytest
from sqlalchemy import func, select

from app.auth.dependencies import CurrentUser
from app.core.errors import ApiError
from app.database.session import get_session_factory
from app.database.tenant import set_tenant_context
from app.models.tables import Clause, DocumentPage
from app.services import clause_service
from app.services.segmentation import SegmentedClause
from tests.conftest import (
    CONTRACT_A_ID,
    CONTRACT_B_ID,
    ORG_A_ID,
    USER_A_EMAIL,
    USER_A_ID,
    VERSION_A_ID,
    _super_conn,
)
from tests.integration.test_clauses import PAGE_1, PAGE_2, _set_version_ready_and_pages

# A second contract in org A (cross-contract fixture) and its version.
CONTRACT_A2_ID = uuid.UUID("c0ffee00-0000-4000-8000-0000000000a2")
VERSION_A2_ID = uuid.UUID("d0c00000-0000-4000-8000-0000000000a2")
VERSION_B_ID = uuid.UUID("d0c00000-0000-4000-8000-0000000000b2")


def _app_session(user_id: uuid.UUID = USER_A_ID):  # type: ignore[no-untyped-def]
    db = get_session_factory()()
    set_tenant_context(db, user_id)
    return db


def _user_a() -> CurrentUser:
    return CurrentUser(user_id=USER_A_ID, email=USER_A_EMAIL, organization_ids=(ORG_A_ID,))


def _insert_version_and_clause(version_id, contract_id, clause_id=None, version_number=1):
    """Superuser-side fixture: a version row plus one clause row in it.

    Returns the clause id. The clause satisfies every CHECK so the only
    thing under test is the parent invariant, not span validity.
    """
    clause_id = clause_id or uuid.uuid4()
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO document_versions (id, contract_id, version_number, "
                "storage_bucket, storage_object_key, mime_type, file_size_bytes, "
                "sha256, extraction_status, created_by) VALUES (%s, %s, %s, "
                "'pactscope-test', %s, 'application/pdf', 1234, %s, 'ready', %s) "
                "ON CONFLICT (id) DO NOTHING",
                (
                    str(version_id),
                    str(contract_id),
                    version_number,
                    f"synthetic/{version_id}/v1.pdf",
                    "b" * 64,
                    str(USER_A_ID),
                ),
            )
            cur.execute(
                "INSERT INTO clauses (id, document_version_id, clause_type, "
                "text_content, start_page, end_page, start_char, end_char, "
                "ordinal, classification_confidence) VALUES (%s, %s, 'term', 'x', "
                "1, 1, 0, 1, 0, 'low') ON CONFLICT (id) DO NOTHING",
                (str(clause_id), str(version_id)),
            )
    finally:
        conn.close()
    return clause_id


def _insert_org_a_second_contract() -> None:
    """Superuser-side fixture: contract A2 in org A with one version."""
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO contracts (id, organization_id, title, contract_type, "
                "status, created_by) VALUES (%s, %s, 'Synthetic NDA A2', 'nda', "
                "'draft', %s) ON CONFLICT (id) DO NOTHING",
                (str(CONTRACT_A2_ID), str(ORG_A_ID), str(USER_A_ID)),
            )
    finally:
        conn.close()


def _same_generic_422(excinfo) -> None:
    """A foreign parent must be indistinguishable from a nonexistent one."""
    assert excinfo.value.status_code == 422
    assert excinfo.value.code == "INVALID_PARENT_CLAUSE"


def test_cross_version_parent_rejected(seeded_db):
    """A parent clause from ANOTHER version of the SAME contract is
    rejected, and the error reveals nothing about the foreign row."""
    foreign_id = _insert_version_and_clause(VERSION_A2_ID, CONTRACT_A_ID, version_number=2)
    db = _app_session()
    try:
        with pytest.raises(ApiError) as excinfo:
            clause_service.validate_parent_links(db, VERSION_A_ID, [foreign_id])
        _same_generic_422(excinfo)
    finally:
        db.close()


def test_cross_contract_parent_rejected(seeded_db):
    """A parent clause from a DIFFERENT contract of the same tenant is
    rejected with the same generic 422."""
    _insert_org_a_second_contract()
    foreign_id = _insert_version_and_clause(VERSION_A2_ID, CONTRACT_A2_ID)
    db = _app_session()
    try:
        with pytest.raises(ApiError) as excinfo:
            clause_service.validate_parent_links(db, VERSION_A_ID, [foreign_id])
        _same_generic_422(excinfo)
    finally:
        db.close()


def test_cross_tenant_parent_rejected_without_leak(seeded_db):
    """A parent clause from ANOTHER tenant's version is rejected, and
    the error is identical to the nonexistent-parent error — the
    service must not reveal the other tenant's clause exists."""
    foreign_id = _insert_version_and_clause(VERSION_B_ID, CONTRACT_B_ID)
    db = _app_session()
    try:
        with pytest.raises(ApiError) as excinfo:
            clause_service.validate_parent_links(db, VERSION_A_ID, [foreign_id])
        _same_generic_422(excinfo)
        with pytest.raises(ApiError) as excinfo_missing:
            clause_service.validate_parent_links(db, VERSION_A_ID, [uuid.uuid4()])
        assert excinfo_missing.value.status_code == excinfo.value.status_code
        assert excinfo_missing.value.code == excinfo.value.code
        assert excinfo_missing.value.message == excinfo.value.message
    finally:
        db.close()


def test_same_version_parent_accepted(seeded_db):
    """Positive control: a parent clause in the SAME version validates."""
    parent_id = _insert_version_and_clause(VERSION_A_ID, CONTRACT_A_ID)
    db = _app_session()
    try:
        # No raise for a same-version parent; None parents are trivially fine.
        clause_service.validate_parent_links(db, VERSION_A_ID, [parent_id, None])
        clause_service.validate_parent_links(db, VERSION_A_ID, [])
    finally:
        db.close()


def test_segment_rejects_dangling_parent_reference(seeded_db, monkeypatch):
    """Service path: a segmenter output whose parent reference points
    outside the version's own clause set is rejected with 422 and
    NOTHING is persisted — including a prior good segmentation, which
    the rollback must preserve."""
    _set_version_ready_and_pages()
    db = _app_session()
    try:
        _, first = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert len(first) == 6
        first_ids = {c.id for c in first}
        set_tenant_context(db, USER_A_ID)

        def _bad_segmenter(pages):  # type: ignore[no-untyped-def]
            # A well-formed span (text "1" == joined[0:1]) whose parent
            # reference points outside this version's clause set.
            return [
                SegmentedClause(
                    ordinal=0,
                    clause_number="1",
                    heading="Confidentiality",
                    clause_type="confidentiality",
                    text_content="1",
                    start_page=1,
                    end_page=1,
                    start_char=0,
                    end_char=1,
                    classification_confidence="high",
                    parent_ordinal=99,
                )
            ]

        monkeypatch.setattr(clause_service, "segment_document", _bad_segmenter)
        with pytest.raises(ApiError) as excinfo:
            clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert excinfo.value.status_code == 422
        assert excinfo.value.code == "INVALID_PARENT_CLAUSE"
        # Whole operation rejected: the prior segmentation survives intact.
        set_tenant_context(db, USER_A_ID)
        remaining = db.execute(select(Clause)).scalars().all()
        assert {c.id for c in remaining} == first_ids
    finally:
        db.close()


def test_resegment_relinks_children_to_new_parents(seeded_db):
    """Re-segmentation deletes + re-inserts: children must link to the
    NEW parent rows, never to stale ids from the previous segmentation."""
    _set_version_ready_and_pages()
    db = _app_session()
    try:
        _, first = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        first_by_number = {c.clause_number: c for c in first}
        set_tenant_context(db, USER_A_ID)
        _, second = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        second_by_number = {c.clause_number: c for c in second}
        # Fresh ids throughout, and every child points at a row of THIS run.
        assert {c.id for c in second}.isdisjoint({c.id for c in first})
        for child in second:
            if child.parent_clause_id is not None:
                assert child.parent_clause_id in {c.id for c in second}
                assert child.parent_clause_id not in {c.id for c in first}
        # Same hierarchy shape as the first run.
        assert second_by_number["1.1(a)"].parent_clause_id == second_by_number["1.1"].id
        assert second_by_number["2.1"].parent_clause_id == second_by_number["2"].id
        assert first_by_number["1.1(a)"].parent_clause_id == first_by_number["1.1"].id
        set_tenant_context(db, USER_A_ID)
        total = db.execute(select(func.count()).select_from(Clause)).scalar_one()
        assert total == 6
    finally:
        db.close()


def test_segmentation_leaves_page_text_byte_identical(seeded_db):
    """Experiment path never modifies page text and never fabricates
    spans: page texts hash-identical before/after segmentation, and
    every persisted clause (parents included) reconstructs exactly
    from the joined text."""
    _set_version_ready_and_pages()

    def _page_hash(db):  # type: ignore[no-untyped-def]
        set_tenant_context(db, USER_A_ID)
        rows = (
            db.execute(
                select(DocumentPage.text_content)
                .where(DocumentPage.document_version_id == VERSION_A_ID)
                .order_by(DocumentPage.page_number)
            )
            .scalars()
            .all()
        )
        return hashlib.sha256("\n".join(rows).encode("utf-8")).hexdigest()

    db = _app_session()
    try:
        before = _page_hash(db)
        _version, clauses = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        after = _page_hash(db)
        assert before == after
        joined = PAGE_1 + "\n" + PAGE_2
        assert len(clauses) == 6
        assert any(c.parent_clause_id is not None for c in clauses)
        for clause in clauses:
            assert clause.text_content == joined[clause.start_char : clause.end_char]
            if clause.parent_clause_id is not None:
                parent = next(c for c in clauses if c.id == clause.parent_clause_id)
                assert parent.document_version_id == VERSION_A_ID
    finally:
        db.close()
