"""Negative identity battery (Phase L2).

Every way an identity can be wrong — forged, tampered, expired,
unknown, missing, or leaked across a boundary — must fail closed with
401 (or 404 where existence must not leak). The battery runs at the
API level (through the real request path, app-role connection) and at
the database level (raw app-role connections), because a check that
only passes as a superuser proves nothing.

Context-leakage coverage: the tenant context is transaction-local
(``set_config(..., true)``) and must never survive a commit, a
rollback, a pooled-connection checkout, or a subsequent request from a
different user.
"""

import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.auth.local import ALGORITHM, ISSUER, issue_dev_token
from tests.conftest import (
    CONTRACT_A_ID,
    CONTRACT_B_ID,
    TEST_APP_URL,
    USER_A_ID,
)

WRONG_SECRET = "a-different-secret-that-never-issues-tokens"


def _app_role_conn():
    """A raw psycopg connection as pactscope_app (least privilege)."""
    import psycopg

    url = TEST_APP_URL.replace("postgresql+psycopg", "postgresql")
    return psycopg.connect(url, autocommit=True)


def _craft_token(**overrides):
    """Issue a local token with overridden claims (forgery simulation)."""
    secret = overrides.pop("secret", "test-only-local-dev-secret-not-for-production")
    now = datetime.now(UTC)
    payload = {
        "sub": str(USER_A_ID),
        "email": "synthetic-reviewer-a@example.invalid",
        "iss": ISSUER,
        "iat": now,
        "exp": now + timedelta(minutes=30),
    }
    payload.update(overrides)
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


# --- Forged / tampered / invalid tokens (API level) -----------------------


def test_no_token_rejected(api_client):
    resp = api_client.get("/api/v1/contracts")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "UNAUTHENTICATED"


def test_garbage_token_rejected(api_client):
    resp = api_client.get("/api/v1/contracts", headers={"Authorization": "Bearer not-a-token"})
    assert resp.status_code == 401


def test_wrong_secret_token_rejected(api_client):
    """A well-formed token signed with the wrong secret is forged."""
    token = _craft_token(secret=WRONG_SECRET)
    resp = api_client.get("/api/v1/contracts", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


def test_tampered_token_rejected(api_client, token_a):
    tampered = token_a[:-1] + ("A" if token_a[-1] != "A" else "B")
    resp = api_client.get("/api/v1/contracts", headers={"Authorization": f"Bearer {tampered}"})
    assert resp.status_code == 401


def test_unknown_user_token_rejected(api_client):
    """A validly signed token for a user that does not exist in
    auth.users is rejected — the token alone is never enough."""
    token = issue_dev_token(uuid.uuid4(), "ghost@example.invalid")
    resp = api_client.get("/api/v1/contracts", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


def test_expired_token_rejected(api_client):
    token = _craft_token(exp=datetime.now(UTC) - timedelta(minutes=5))
    resp = api_client.get("/api/v1/contracts", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


def test_wrong_issuer_token_rejected(api_client):
    token = _craft_token(iss="https://attacker.example/auth/v1")
    resp = api_client.get("/api/v1/contracts", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


def test_malformed_authorization_header_rejected(api_client, token_a):
    resp = api_client.get("/api/v1/contracts", headers={"Authorization": f"Token {token_a}"})
    assert resp.status_code == 401
    resp = api_client.get("/api/v1/contracts", headers={"Authorization": "Bearer "})
    assert resp.status_code == 401


# --- Cross-tenant access ---------------------------------------------------


def test_cross_tenant_list_isolation(api_client, token_a, token_b):
    a = api_client.get("/api/v1/contracts", headers={"Authorization": f"Bearer {token_a}"})
    b = api_client.get("/api/v1/contracts", headers={"Authorization": f"Bearer {token_b}"})
    assert a.status_code == 200 and b.status_code == 200
    assert [c["id"] for c in a.json()["items"]] == [str(CONTRACT_A_ID)]
    assert [c["id"] for c in b.json()["items"]] == [str(CONTRACT_B_ID)]


def test_cross_tenant_detail_returns_404_without_leak(api_client, token_a):
    resp = api_client.get(
        f"/api/v1/contracts/{CONTRACT_B_ID}",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "RESOURCE_NOT_FOUND"
    assert "Synthetic NDA B" not in resp.text  # no trace of the other tenant's data


def test_cross_tenant_token_swap(api_client, token_b):
    """B's token used against A's contract: 404, not A's data."""
    resp = api_client.get(
        f"/api/v1/contracts/{CONTRACT_A_ID}",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert resp.status_code == 404


# --- Transaction-context leakage -------------------------------------------


def test_pooled_context_does_not_leak_between_users(api_client, token_a, token_b):
    """Sequential requests on one client (one pooled engine): each user
    sees only their own data. A context set for A must not carry into
    B's request, and A's second request must still see only A's data."""
    for token, expected in (
        (token_a, str(CONTRACT_A_ID)),
        (token_b, str(CONTRACT_B_ID)),
        (token_a, str(CONTRACT_A_ID)),
    ):
        resp = api_client.get("/api/v1/contracts", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        assert [c["id"] for c in resp.json()["items"]] == [expected]


def test_unauthenticated_after_authenticated_request(api_client, token_a):
    """A successful request must not make the next, unauthenticated
    request succeed — no identity survives the request boundary."""
    ok = api_client.get("/api/v1/contracts", headers={"Authorization": f"Bearer {token_a}"})
    assert ok.status_code == 200
    resp = api_client.get("/api/v1/contracts")
    assert resp.status_code == 401


def test_context_does_not_survive_commit():
    """One app-role connection: context set in a transaction is gone
    after COMMIT (transaction-local setting, verified at the DB)."""
    conn = _app_role_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("BEGIN")
            cur.execute("SELECT set_config('app.current_user_id', %s, true)", (str(USER_A_ID),))
            cur.execute("SELECT auth.uid()")
            assert str(cur.fetchone()[0]) == str(USER_A_ID)
            cur.execute("COMMIT")
            cur.execute("SELECT auth.uid()")
            assert cur.fetchone()[0] is None
    finally:
        conn.close()


def test_context_does_not_survive_rollback():
    """Same, for ROLLBACK: a discarded transaction takes its context
    with it."""
    conn = _app_role_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("BEGIN")
            cur.execute("SELECT set_config('app.current_user_id', %s, true)", (str(USER_A_ID),))
            cur.execute("SELECT auth.uid()")
            assert str(cur.fetchone()[0]) == str(USER_A_ID)
            cur.execute("ROLLBACK")
            cur.execute("SELECT auth.uid()")
            assert cur.fetchone()[0] is None
    finally:
        conn.close()


def test_context_does_not_survive_pool_checkout():
    """Two sessions from the application's (app-role) engine pool: the
    first sets a context and closes; the second must see NULL."""
    from sqlalchemy import text

    from app.database.session import get_session_factory
    from app.database.tenant import set_tenant_context

    factory = get_session_factory()
    db1 = factory()
    try:
        set_tenant_context(db1, USER_A_ID)
        assert db1.execute(text("SELECT auth.uid()")).scalar() == USER_A_ID
    finally:
        db1.close()  # returns the connection to the pool; transaction ends
    db2 = factory()
    try:
        assert db2.execute(text("SELECT auth.uid()")).scalar() is None
    finally:
        db2.close()


def test_rls_blocks_uncontextualised_reads(seeded_db):
    """Without any tenant context the app role sees nothing at all —
    the fail-closed default, checked at the database level."""
    conn = _app_role_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM contracts")
            assert cur.fetchone()[0] == 0
            cur.execute("SELECT count(*) FROM organization_members")
            assert cur.fetchone()[0] == 0
            # NOTE: this connection is autocommit, so each statement is
            # its own transaction — a transaction-local set_config would
            # vanish before the next SELECT. The context and the read
            # must share one explicit transaction.
            cur.execute("BEGIN")
            cur.execute("SELECT set_config('app.current_user_id', %s, true)", (str(USER_A_ID),))
            cur.execute("SELECT count(*) FROM contracts")
            assert cur.fetchone()[0] == 1
            cur.execute("COMMIT")
    finally:
        conn.close()
