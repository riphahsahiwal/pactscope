"""Integration tests for clause segmentation persistence (M2-A).

Covers: segment-a-version persists clauses with exact span
reconstruction; invalid offsets are rejected (service validation +
database CHECKs); re-segmentation is idempotent; tenant isolation
holds at the DB level as the app role; all checks run as
``pactscope_app``, never superuser. Fixture text is synthetic.
"""

import uuid

import pytest
from psycopg.errors import InsufficientPrivilege
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.auth.dependencies import CurrentUser
from app.database.session import get_session_factory
from app.database.tenant import set_tenant_context
from app.models.tables import AuditEvent, Clause
from app.services import clause_service
from app.services.segmentation import ACTIVE_CLASSIFIER_VERSION
from tests.conftest import (
    ORG_A_ID,
    USER_A_EMAIL,
    USER_A_ID,
    USER_B_ID,
    VERSION_A_ID,
    _super_conn,
)

PAGE_1 = (
    "1. Confidentiality\nEach party shall keep confidential information secret.\n\n"
    "1.1 Exceptions\nDisclosure required by law is permitted.\n"
    "(a) A court order requires disclosure.\n\n"
    "2. Term\nThis agreement shall remain in effect for two years."
)
PAGE_2 = (
    "2.1 Renewal\nIt shall automatically renew each year.\n\n"
    "3. Governing Law\nThe laws of Pakistan shall apply."
)


def _app_session(user_id: uuid.UUID = USER_A_ID):  # type: ignore[no-untyped-def]
    db = get_session_factory()()
    set_tenant_context(db, user_id)
    return db


def _set_version_ready_and_pages() -> None:
    """Superuser-side fixture: version A is ready with two pages of
    synthetic text (bypasses RLS, as a fixture would)."""
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE document_versions SET extraction_status = 'ready' WHERE id = %s",
                (str(VERSION_A_ID),),
            )
            cur.execute(
                "UPDATE document_pages SET text_content = %s WHERE id IN "
                "(SELECT id FROM document_pages WHERE document_version_id = %s "
                "ORDER BY page_number LIMIT 1)",
                (PAGE_1, str(VERSION_A_ID)),
            )
            cur.execute(
                "INSERT INTO document_pages (id, document_version_id, page_number, "
                "text_content, extraction_quality) VALUES (gen_random_uuid(), %s, 2, %s, 'good')",
                (str(VERSION_A_ID), PAGE_2),
            )
    finally:
        conn.close()


def _user_a() -> CurrentUser:
    return CurrentUser(user_id=USER_A_ID, email=USER_A_EMAIL, organization_ids=(ORG_A_ID,))


def test_segment_persists_clauses_with_exact_spans(seeded_db):
    """Segmenting a ready version persists clauses whose text is
    exactly the concatenated-text slice at their offsets, with the
    right pages, hierarchy, and classifier version."""
    _set_version_ready_and_pages()
    db = _app_session()
    try:
        _version, clauses = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert [c.clause_number for c in clauses] == ["1", "1.1", "1.1(a)", "2", "2.1", "3"]
        # 1.1 "Exceptions" and 1.1(a) have no keyword signal of their
        # own, so they inherit the parent section's label
        # (docs/m2/02 §3.5): both elaborate clause 1, Confidentiality.
        assert [c.clause_type for c in clauses] == [
            "confidentiality",
            "confidentiality",
            "confidentiality",
            "term",
            "renewal",
            "governing_law",
        ]
        assert clauses[2].parent_clause_id == clauses[1].id
        assert clauses[4].parent_clause_id == clauses[3].id
        # M3-B-R2: the production segmenter now stores the active rules
        # version m2c-rules-2 (docs/m3/20); m2c-rules-1 is frozen
        # and remains available only for evaluation baselines.
        assert all(c.classifier_version == ACTIVE_CLASSIFIER_VERSION for c in clauses)
        # Span reconstruction against the concatenated text.
        joined = PAGE_1 + "\n" + PAGE_2
        for clause in clauses:
            assert clause.text_content == joined[clause.start_char : clause.end_char]
        # The multi-page clause (2. Term) starts on page 1 and ends
        # on page 2 only if its text crosses the separator — here
        # clause "2" ends on page 1 and "2.1" starts on page 2.
        assert clauses[3].start_page == 1 and clauses[3].end_page == 1
        assert clauses[4].start_page == 2 and clauses[4].end_page == 2
        # The audit event is content-free. The service committed, so
        # the transaction-local tenant setting is gone (M1 bug #3) —
        # re-set it before reading.
        set_tenant_context(db, USER_A_ID)
        events = (
            db.execute(select(AuditEvent).where(AuditEvent.event_type == "clauses.segmented"))
            .scalars()
            .all()
        )
        assert len(events) == 1
        assert events[0].metadata_["clause_count"] == 6
        assert "Confidentiality" not in str(events[0].metadata_)
    finally:
        db.close()


def test_segment_rejects_non_ready_version(seeded_db):
    """Segmenting a queued version is a 409, and nothing is stored."""
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE document_versions SET extraction_status = 'queued' WHERE id = %s",
                (str(VERSION_A_ID),),
            )
    finally:
        conn.close()
    db = _app_session()
    try:
        from app.core.errors import ApiError

        with pytest.raises(ApiError) as excinfo:
            clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert excinfo.value.status_code == 409
        assert db.execute(select(Clause)).scalars().all() == []
    finally:
        db.close()


def test_resegment_is_idempotent(seeded_db):
    """Re-segmenting the same version produces identical clause rows
    excluding id/created_at, with no duplicates and no orphans."""
    _set_version_ready_and_pages()
    db = _app_session()
    try:
        _, first = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        first_rows = [
            (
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
            for c in first
        ]
        first_parent_numbers = [
            next((p.clause_number for p in first if p.id == c.parent_clause_id), None)
            for c in first
        ]
        # Re-set the tenant context: the service committed, and the
        # setting is transaction-local (M1 bug #3).
        set_tenant_context(db, USER_A_ID)
        _, second = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        second_rows = [
            (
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
            for c in second
        ]
        assert second_rows == first_rows
        second_parent_numbers = [
            next((p.clause_number for p in second if p.id == c.parent_clause_id), None)
            for c in second
        ]
        assert second_parent_numbers == first_parent_numbers
        assert len(second) == len(first) == 6
        set_tenant_context(db, USER_A_ID)
        total = db.execute(select(func.count()).select_from(Clause)).scalar_one()
        assert total == 6
    finally:
        db.close()


def test_invalid_offsets_rejected_at_db_level(seeded_db):
    """A clause row whose span violates the CHECKs is rejected by
    the database itself (defence in depth behind the service
    validation)."""
    _set_version_ready_and_pages()
    db = _app_session()
    try:
        with pytest.raises(IntegrityError):
            db.execute(
                text(
                    "INSERT INTO clauses (document_version_id, clause_type, "
                    "text_content, start_page, end_page, start_char, end_char, "
                    "ordinal, classification_confidence) VALUES "
                    "(:vid, 'term', 'x', 1, 1, 10, 5, 0, 'low')"
                ),
                {"vid": VERSION_A_ID},
            )
            db.flush()
        db.rollback()
    finally:
        db.close()


def test_tenant_isolation_at_db_level(seeded_db, app_role_conn):
    """As user B, clauses of org A's version are invisible and
    uninsertable at the DB level (RLS, app role)."""
    _set_version_ready_and_pages()
    db = _app_session()
    try:
        clause_service.segment_version(db, _user_a(), VERSION_A_ID)
    finally:
        db.close()
    with app_role_conn.cursor() as cur:
        cur.execute("SELECT set_config('app.current_user_id', %s, true)", (str(USER_B_ID),))
        cur.execute("SELECT id FROM clauses")
        assert cur.fetchall() == []
        with pytest.raises(InsufficientPrivilege):
            cur.execute(
                "INSERT INTO clauses (document_version_id, clause_type, text_content, "
                "start_page, end_page, start_char, end_char, ordinal, "
                "classification_confidence) VALUES (%s, 'term', 'x', 1, 1, 0, 1, 0, 'low')",
                (str(VERSION_A_ID),),
            )
    app_role_conn.rollback()
    with app_role_conn.cursor() as cur:
        cur.execute("SELECT set_config('app.current_user_id', %s, true)", (str(USER_A_ID),))
        cur.execute("SELECT count(*) FROM clauses")
        assert cur.fetchone()[0] == 6
    app_role_conn.rollback()


def test_checks_run_as_app_role_never_superuser(seeded_db):
    """The engine under test connects as pactscope_app (L3
    regression pattern): RLS applies and the role is not a
    superuser."""
    from app.database.session import get_engine

    with get_engine().connect() as conn:
        row = conn.execute(
            text("SELECT current_user, rolsuper FROM pg_roles WHERE rolname = current_user")
        ).first()
        assert row is not None
        assert row[0] == "pactscope_app"
        assert row[1] is False
