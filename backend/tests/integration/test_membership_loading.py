"""Regression tests: CurrentUser.organization_ids (Phase L2).

M0 limitation: ``get_current_user`` loaded the caller's memberships
BEFORE the tenant context was set, so the ``organization_members``
query ran with ``auth.uid()`` still NULL and RLS returned no rows —
``organization_ids`` was always empty. The fix (one line in
``dependencies.py``) establishes the verified user context with
``set_tenant_context`` immediately after the ``auth.users`` existence
check and before the membership query.

These tests call ``get_current_user`` directly over a session built
explicitly from the app-role URL — the same least-privilege
``pactscope_app`` connection the API uses in production, so the RLS
behaviour under test is the real one (the cached application session
factory is NOT used: the test-harness migration fixture leaves
``DATABASE_URL`` on the superuser URL, and a superuser bypasses RLS).
The principal test (memberships populated for a member) FAILED before
the fix and passes after it; see the L2 report for the before/after
evidence.
"""

import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.dependencies import (
    CurrentUser,
    get_current_user,
    require_organization_member,
)
from app.auth.local import issue_dev_token
from app.core.errors import ApiError
from tests.conftest import (
    ORG_A_ID,
    ORG_B_ID,
    TEST_APP_URL,
    USER_A_ID,
    USER_B_ID,
    _super_conn,
)

USER_C_ID = uuid.UUID("cccccccc-cccc-cccc-cccc-cccccccccccc")
USER_C_EMAIL = "synthetic-reviewer-c@example.invalid"


def _current_user(token: str) -> CurrentUser:
    """Call get_current_user over a genuine app-role connection.

    The session factory cached by the application must NOT be used
    here: the test-harness migration fixture leaves ``DATABASE_URL``
    pointing at the superuser URL, so the cached engine connects as
    ``postgres`` — and a superuser bypasses RLS, which would hide the
    very bug these tests pin. This engine is built explicitly from the
    app-role URL (``TEST_APP_URL``), the same least-privilege
    connection the API uses in production, so the RLS behaviour under
    test is the real one.
    """
    engine = create_engine(TEST_APP_URL)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = factory()
    try:
        return get_current_user(authorization=f"Bearer {token}", db=session)
    finally:
        session.close()
        engine.dispose()


def test_memberships_populated_for_member(seeded_db, token_a):
    """A member's organization_ids lists their organisations.

    PRINCIPAL test: failed before the L2 fix (empty tuple) and passes
    after it.
    """
    user = _current_user(token_a)
    assert user.user_id == USER_A_ID
    assert user.email == "synthetic-reviewer-a@example.invalid"
    assert user.organization_ids == (ORG_A_ID,)


def test_memberships_populated_for_second_member(seeded_db, token_b):
    """The second seeded member sees only their own organisation."""
    user = _current_user(token_b)
    assert user.user_id == USER_B_ID
    assert user.organization_ids == (ORG_B_ID,)


def test_memberships_empty_for_non_member(seeded_db):
    """A known user with no memberships gets an empty list (correctly).

    This test passed before the fix too — it pins the empty case as
    correct for non-members, so the fix cannot be mistaken for
    "always return something".
    """
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO auth.users (id, email) VALUES (%s, %s) ON CONFLICT (id) DO NOTHING",
                (str(USER_C_ID), USER_C_EMAIL),
            )
    finally:
        conn.close()
    token_c = issue_dev_token(USER_C_ID, USER_C_EMAIL)
    user = _current_user(token_c)
    assert user.user_id == USER_C_ID
    assert user.organization_ids == ()


def test_require_organization_member_passes_for_member(seeded_db, token_a):
    """require_organization_member does not raise for a real member."""
    user = _current_user(token_a)
    require_organization_member(ORG_A_ID, user)


def test_require_organization_member_404_for_non_member(seeded_db, token_a):
    """require_organization_member raises 404 for a non-member org."""
    user = _current_user(token_a)
    with pytest.raises(ApiError) as exc_info:
        require_organization_member(ORG_B_ID, user)
    assert exc_info.value.status_code == 404
    assert exc_info.value.code == "RESOURCE_NOT_FOUND"
