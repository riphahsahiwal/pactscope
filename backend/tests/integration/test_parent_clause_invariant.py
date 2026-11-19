"""Integration tests for the parent_clause_id invariant (M2-B workstream D,
extended in M2-C workstream D, enforced at the database level by
migration 008 in M3-A workstream B).

A clause's parent (when set) must belong to the SAME ``document_version``
(hence same contract, same tenant). Enforcement is now TWO layers:
``clause_service.validate_parent_links`` (docs/m2/01 §13) at the
service boundary, AND migration 008 in the database — the same-version
composite FK (deferred), the self-parent CHECK, and the deferred
acyclic trigger. The database layer binds every writer, including
direct SQL as the app role; the service layer keeps the generic 422
and the pre-commit check. The two M2-C residual pins are INVERTED
here (direct SQL now fails); the service layer itself is unchanged —
``validate_parent_links`` still checks version membership only, and
still does not need to detect self-parents or cycles, because the
database now rejects those shapes before they can be stored.

Covers: cross-version / cross-contract / cross-tenant parents rejected
with the same generic 422 as a nonexistent parent (no leak), including
mixed valid+foreign parent lists and nested-chain cases; a valid
same-version parent persists; a dangling parent reference from the
segmenter is rejected with 422 and the whole operation rolls back
(pre-existing clauses preserved); forward/self parent references — the
only way to express a parent cycle through the segment path — are
rejected the same way; deep nesting (4 levels) persists through the
segment path; re-segmentation with a new shape drops every old parent
link; segmentation + re-segmentation leave page text byte-identical.
Direct app-role SQL is now rejected by the database for every invalid
parent shape (cross-version, cross-tenant, nonexistent, self-parent,
2-cycle, 3-cycle — the full battery lives in
``test_migration_008.py``). All checks run as ``pactscope_app``,
never superuser, except fixture setup via ``_super_conn``. Fixture
text is synthetic.
"""

import hashlib
import uuid

import psycopg
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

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

_JOINED = PAGE_1 + "\n" + PAGE_2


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


def _count_clauses(db, version_id=None):  # type: ignore[no-untyped-def]
    """Clauses visible to user A, optionally restricted to one version.

    Re-sets the tenant context first: a prior commit/rollback clears
    the transaction-local setting, and without it RLS returns no rows.
    """
    set_tenant_context(db, USER_A_ID)
    stmt = select(func.count()).select_from(Clause)
    if version_id is not None:
        stmt = stmt.where(Clause.document_version_id == version_id)
    return db.execute(stmt).scalar_one()


def _insert_clause_as_app(db, version_id, parent_id, ordinal, clause_id=None):  # type: ignore[no-untyped-def]
    """Direct app-role SQL INSERT of one clause row (bypasses service
    validation by construction — used only to probe what the DATABASE
    itself enforces). Returns the clause id. Caller commits/rolls back."""
    clause_id = clause_id or uuid.uuid4()
    db.execute(
        text(
            "INSERT INTO clauses (id, document_version_id, parent_clause_id, "
            "clause_type, text_content, start_page, end_page, start_char, "
            "end_char, ordinal, classification_confidence) VALUES "
            "(:id, :vid, :pid, 'term', 'x', 1, 1, 0, 1, :ord, 'low')"
        ),
        {"id": clause_id, "vid": version_id, "pid": parent_id, "ord": ordinal},
    )
    db.flush()
    return clause_id


def _fake_clause(ordinal, clause_number, parent_ordinal, end_char, clause_type="term"):  # type: ignore[no-untyped-def]
    """A SegmentedClause slicing the joined fixture text [0:end_char).

    Spans are prefixes of the joined text, so ``validate_spans`` passes;
    only the parent linkage is under test, never real segmentation.
    """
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


def _page_snapshot(db):  # type: ignore[no-untyped-def]
    """(sha256, [(page_number, text_content), ...]) for version A pages."""
    set_tenant_context(db, USER_A_ID)
    rows = db.execute(
        select(DocumentPage.page_number, DocumentPage.text_content)
        .where(DocumentPage.document_version_id == VERSION_A_ID)
        .order_by(DocumentPage.page_number)
    ).all()
    digest = hashlib.sha256("\n".join(t for _, t in rows).encode("utf-8")).hexdigest()
    return digest, [(n, t) for n, t in rows]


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


# --- M2-C workstream D: nested-hierarchy regression coverage ---


def test_mixed_list_with_cross_version_parent_rejected(seeded_db):
    """(a) nested chain: a VALID same-version grandparent plus a parent
    from ANOTHER version of the same contract — the whole list is
    rejected with the generic 422, and nothing is written."""
    valid_id = _insert_version_and_clause(VERSION_A_ID, CONTRACT_A_ID)
    foreign_id = _insert_version_and_clause(VERSION_A2_ID, CONTRACT_A_ID, version_number=2)
    db = _app_session()
    try:
        before = _count_clauses(db)
        with pytest.raises(ApiError) as excinfo:
            clause_service.validate_parent_links(db, VERSION_A_ID, [valid_id, foreign_id])
        _same_generic_422(excinfo)
        assert _count_clauses(db) == before
        assert _count_clauses(db, VERSION_A_ID) == 1
    finally:
        db.close()


def test_mixed_list_with_cross_contract_parent_rejected(seeded_db):
    """(b) nested chain: a VALID same-version grandparent plus a parent
    from a DIFFERENT contract of the same tenant — rejected, nothing
    written."""
    valid_id = _insert_version_and_clause(VERSION_A_ID, CONTRACT_A_ID)
    _insert_org_a_second_contract()
    foreign_id = _insert_version_and_clause(VERSION_A2_ID, CONTRACT_A2_ID)
    db = _app_session()
    try:
        before = _count_clauses(db)
        with pytest.raises(ApiError) as excinfo:
            clause_service.validate_parent_links(db, VERSION_A_ID, [valid_id, foreign_id])
        _same_generic_422(excinfo)
        assert _count_clauses(db) == before
    finally:
        db.close()


def test_mixed_list_with_cross_tenant_parent_rejected(seeded_db):
    """(c) nested chain: a VALID same-version grandparent plus a parent
    from ANOTHER tenant's contract — rejected with an error identical
    to the nonexistent-parent error, and nothing is written."""
    valid_id = _insert_version_and_clause(VERSION_A_ID, CONTRACT_A_ID)
    foreign_id = _insert_version_and_clause(VERSION_B_ID, CONTRACT_B_ID)
    db = _app_session()
    try:
        before = _count_clauses(db)
        with pytest.raises(ApiError) as excinfo:
            clause_service.validate_parent_links(db, VERSION_A_ID, [valid_id, foreign_id])
        _same_generic_422(excinfo)
        with pytest.raises(ApiError) as excinfo_missing:
            clause_service.validate_parent_links(db, VERSION_A_ID, [uuid.uuid4()])
        assert excinfo_missing.value.status_code == excinfo.value.status_code
        assert excinfo_missing.value.code == excinfo.value.code
        assert excinfo_missing.value.message == excinfo.value.message
        assert _count_clauses(db) == before
    finally:
        db.close()


def test_nonexistent_parent_rejected_at_both_layers(seeded_db):
    """(e) a parent pointing at a non-existent clause id: the service
    validation rejects it with the generic 422, and the database
    itself rejects a direct insert with a foreign-key violation —
    so a dangling parent cannot be stored at either layer, and no
    partial rows are written. TIMING NOTE (migration 008): the
    composite FK is DEFERRABLE INITIALLY DEFERRED, so the violation
    surfaces at COMMIT, not at flush — the old existence-only FK was
    immediate, and a test expecting a flush-time error would now be
    wrong. The service-layer half is unchanged."""
    missing_id = uuid.uuid4()
    db = _app_session()
    try:
        assert _count_clauses(db, VERSION_A_ID) == 0
        with pytest.raises(ApiError) as excinfo:
            clause_service.validate_parent_links(db, VERSION_A_ID, [missing_id])
        _same_generic_422(excinfo)
        # Flush succeeds (deferred FK); the commit rejects the row.
        _insert_clause_as_app(db, VERSION_A_ID, missing_id, 0)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        assert _count_clauses(db, VERSION_A_ID) == 0
    finally:
        db.close()


def test_forward_and_self_parent_references_rejected_by_segment(seeded_db, monkeypatch):
    """(d) parent cycles through the segment path. The segmenter can
    only express a parent as an earlier ordinal, so a cycle has to be
    a forward or self reference — both are rejected at resolution
    time with 422, and the prior good segmentation survives intact
    after every attempt (no partial persist). A 3-cycle attempt
    (A→C, C→B, B→A) fails at its first clause for the same reason."""
    _set_version_ready_and_pages()
    db = _app_session()
    try:
        _, first = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert len(first) == 6
        first_ids = {c.id for c in first}

        def _check_prior_intact():  # type: ignore[no-untyped-def]
            set_tenant_context(db, USER_A_ID)
            remaining = db.execute(select(Clause)).scalars().all()
            assert {c.id for c in remaining} == first_ids
            assert len(remaining) == 6

        # Self reference: clause 0 as its own parent.
        monkeypatch.setattr(
            clause_service,
            "segment_document",
            lambda pages: [_fake_clause(0, "1", 0, 1)],
        )
        with pytest.raises(ApiError) as excinfo:
            clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        _same_generic_422(excinfo)
        _check_prior_intact()

        # 2-cycle attempt: clause 0's parent is clause 1 (not yet
        # inserted), clause 1's parent is clause 0.
        monkeypatch.setattr(
            clause_service,
            "segment_document",
            lambda pages: [
                _fake_clause(0, "1", 1, 1),
                _fake_clause(1, "1.1", 0, 2),
            ],
        )
        with pytest.raises(ApiError) as excinfo:
            clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        _same_generic_422(excinfo)
        _check_prior_intact()

        # 3-cycle attempt: A→C, C→B, B→A as parent ordinals [2, 0, 1].
        monkeypatch.setattr(
            clause_service,
            "segment_document",
            lambda pages: [
                _fake_clause(0, "1", 2, 1),
                _fake_clause(1, "1.1", 0, 2),
                _fake_clause(2, "1.2", 1, 3),
            ],
        )
        with pytest.raises(ApiError) as excinfo:
            clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        _same_generic_422(excinfo)
        _check_prior_intact()
    finally:
        db.close()


def test_deep_nesting_persists_via_segment(seeded_db, monkeypatch):
    """(f)+(g) valid nesting must NOT be over-blocked: a 4-level chain
    (1 → 1.1 → 1.1(a) → 1.1(a)(i)), every parent in the SAME version,
    persists through the segment path with the chain intact."""
    _set_version_ready_and_pages()
    monkeypatch.setattr(
        clause_service,
        "segment_document",
        lambda pages: [
            _fake_clause(0, "1", None, 1),
            _fake_clause(1, "1.1", 0, 2),
            _fake_clause(2, "1.1(a)", 1, 3),
            _fake_clause(3, "1.1(a)(i)", 2, 4),
        ],
    )
    db = _app_session()
    try:
        _, clauses = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert [c.clause_number for c in clauses] == ["1", "1.1", "1.1(a)", "1.1(a)(i)"]
        assert clauses[0].parent_clause_id is None
        assert clauses[1].parent_clause_id == clauses[0].id
        assert clauses[2].parent_clause_id == clauses[1].id
        assert clauses[3].parent_clause_id == clauses[2].id
        assert all(c.document_version_id == VERSION_A_ID for c in clauses)
        # Walk the chain from the deepest clause back to the root.
        by_id = {c.id: c for c in clauses}
        chain, node = [], clauses[3]
        while node is not None:
            chain.append(node.clause_number)
            node = by_id.get(node.parent_clause_id) if node.parent_clause_id else None
        assert chain == ["1.1(a)(i)", "1.1(a)", "1.1", "1"]
        assert _count_clauses(db, VERSION_A_ID) == 4
    finally:
        db.close()


def test_resegment_with_new_shape_drops_old_parents(seeded_db, monkeypatch):
    """(h) re-segmentation replacing a version's clauses with a new
    shape: NO old parent id survives — no old row remains, no new
    parent points at an old row, and the new set is internally
    consistent (every parent is a row of the new run)."""
    _set_version_ready_and_pages()
    db = _app_session()
    try:
        _, first = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert len(first) == 6
        first_ids = {c.id for c in first}
        set_tenant_context(db, USER_A_ID)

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
        second_ids = {c.id for c in second}
        assert second_ids.isdisjoint(first_ids)
        assert second[1].parent_clause_id == second[0].id
        set_tenant_context(db, USER_A_ID)
        remaining = db.execute(select(Clause)).scalars().all()
        assert {c.id for c in remaining} == second_ids
        for child in remaining:
            if child.parent_clause_id is not None:
                assert child.parent_clause_id in second_ids
                assert child.parent_clause_id not in first_ids
    finally:
        db.close()


def test_page_text_unchanged_through_segment_and_resegment(seeded_db, monkeypatch):
    """Page-text immutability through the whole persistence path:
    hash + per-page text of version A's pages are byte-identical
    before segmentation, after segmentation, after re-segmentation,
    and after a re-segmentation with a different clause shape — while
    the clause set itself does change (6 → 2), proving the
    re-segmentations actually ran. No contract text is fabricated or
    silently rewritten, and no page row is added or removed."""
    _set_version_ready_and_pages()
    db = _app_session()
    try:
        before_hash, before_pages = _page_snapshot(db)
        assert before_pages == [(1, PAGE_1), (2, PAGE_2)]
        _, first = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert len(first) == 6
        assert _page_snapshot(db) == (before_hash, before_pages)
        _, second = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert len(second) == 6
        assert _page_snapshot(db) == (before_hash, before_pages)
        monkeypatch.setattr(
            clause_service,
            "segment_document",
            lambda pages: [
                _fake_clause(0, "1", None, 1),
                _fake_clause(1, "1.1", 0, 2),
            ],
        )
        _, third = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert len(third) == 2
        assert _page_snapshot(db) == (before_hash, before_pages)
    finally:
        db.close()


def test_direct_sql_cross_version_parent_rejected_by_database(seeded_db):
    """INVERTED M2-C RESIDUAL PIN (migration 008, M3-A): direct
    app-role SQL can NO LONGER insert a child whose parent is in
    ANOTHER version — the same-version composite FK rejects the row
    at commit, and nothing persists. The old version of this test
    asserted the insert SUCCEEDED (the 007 FK checked existence
    only); that behaviour is gone, and this test now pins the
    closed residual. It must NOT be read as permission to write
    clauses outside ``segment_version``."""
    foreign_id = _insert_version_and_clause(VERSION_A2_ID, CONTRACT_A_ID, version_number=2)
    db = _app_session()
    try:
        _insert_clause_as_app(db, VERSION_A_ID, foreign_id, 0)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        set_tenant_context(db, USER_A_ID)
        assert _count_clauses(db, VERSION_A_ID) == 0
    finally:
        db.close()


def test_database_rejects_self_parent_and_cycle(seeded_db):
    """INVERTED M2-C SCOPE PIN (migration 008, M3-A): the database now
    rejects the shapes ``validate_parent_links`` never detected — a
    self-parent row fails the immediate self-parent CHECK, and a
    2-cycle (A parent of B, B parent of A) fails the deferred
    acyclic trigger. The service layer is UNCHANGED: it still checks
    version membership only, and still does not need its own
    acyclicity check, because the database rejects these rows before
    they can be stored. A superuser's accidental bad write fails
    while the trigger stands (a superuser can still disable or drop
    the trigger — no DB constraint binds a superuser; see
    docs/m3/02-database-parent-integrity.md)."""
    # Self-parent, app role: the CHECK fires at the statement.
    self_id = uuid.uuid4()
    db = _app_session()
    try:
        with pytest.raises(IntegrityError):
            _insert_clause_as_app(db, VERSION_A_ID, self_id, 0, clause_id=self_id)
        db.rollback()
        assert _count_clauses(db, VERSION_A_ID) == 0
    finally:
        db.close()
    # Self-parent, superuser fixture path: same rejection. (Raw
    # psycopg raises psycopg.errors.IntegrityError, not SQLAlchemy's —
    # the app-role path above goes through the session and raises the
    # SQLAlchemy one; both are integrity errors.)
    self_id = uuid.uuid4()
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            with pytest.raises(psycopg.errors.IntegrityError):
                cur.execute(
                    "INSERT INTO clauses (id, document_version_id, parent_clause_id, "
                    "clause_type, text_content, start_page, end_page, start_char, "
                    "end_char, ordinal, classification_confidence) VALUES "
                    "(%s, %s, %s, 'term', 'x', 1, 1, 0, 1, 0, 'low')",
                    (str(self_id), str(VERSION_A_ID), str(self_id)),
                )
    finally:
        conn.close()
    # 2-cycle via superuser UPDATE (the app role has no UPDATE):
    # A and B insert cleanly, then closing the cycle fails — and the
    # failed UPDATE leaves the prior state intact.
    cycle_a, cycle_b = uuid.uuid4(), uuid.uuid4()
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO clauses (id, document_version_id, clause_type, "
                "text_content, start_page, end_page, start_char, end_char, "
                "ordinal, classification_confidence) VALUES (%s, %s, 'term', 'x', "
                "1, 1, 0, 1, 1, 'low')",
                (str(cycle_a), str(VERSION_A_ID)),
            )
            cur.execute(
                "INSERT INTO clauses (id, document_version_id, parent_clause_id, "
                "clause_type, text_content, start_page, end_page, start_char, "
                "end_char, ordinal, classification_confidence) VALUES "
                "(%s, %s, %s, 'term', 'x', 1, 1, 0, 1, 2, 'low')",
                (str(cycle_b), str(VERSION_A_ID), str(cycle_a)),
            )
            with pytest.raises(psycopg.errors.IntegrityError):
                cur.execute(
                    "UPDATE clauses SET parent_clause_id = %s WHERE id = %s",
                    (str(cycle_b), str(cycle_a)),
                )
            cur.execute(
                "SELECT id, parent_clause_id FROM clauses "
                "WHERE document_version_id = %s ORDER BY ordinal",
                (str(VERSION_A_ID),),
            )
            rows = {str(r[0]): (str(r[1]) if r[1] else None) for r in cur.fetchall()}
            assert rows[str(cycle_a)] is None
            assert rows[str(cycle_b)] == str(cycle_a)
    finally:
        conn.close()
