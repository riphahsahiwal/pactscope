"""API tests: contract endpoints, authentication, tenant scoping."""

from datetime import UTC

import jwt

from tests.conftest import (
    CONTRACT_A_ID,
    CONTRACT_B_ID,
    USER_A_EMAIL,
)


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_list_contracts_requires_auth(api_client) -> None:  # type: ignore[no-untyped-def]
    """No token → 401 with the standard error envelope."""
    response = api_client.get("/api/v1/contracts")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_list_contracts_returns_only_own_tenant(api_client, token_a, token_b) -> None:  # type: ignore[no-untyped-def]
    """Each user lists only their own organisation's contracts."""
    response_a = api_client.get("/api/v1/contracts", headers=_auth(token_a))
    assert response_a.status_code == 200
    body_a = response_a.json()
    assert body_a["total"] == 1
    assert [c["id"] for c in body_a["items"]] == [str(CONTRACT_A_ID)]
    assert body_a["items"][0]["title"] == "Synthetic Service Agreement A"

    response_b = api_client.get("/api/v1/contracts", headers=_auth(token_b))
    assert response_b.status_code == 200
    assert [c["id"] for c in response_b.json()["items"]] == [str(CONTRACT_B_ID)]


def test_get_other_tenants_contract_returns_404(api_client, token_a) -> None:  # type: ignore[no-untyped-def]
    """Looking up another tenant's contract returns 404, not 403 (no leak)."""
    response = api_client.get(f"/api/v1/contracts/{CONTRACT_B_ID}", headers=_auth(token_a))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


def test_get_own_contract_returns_200(api_client, token_a) -> None:  # type: ignore[no-untyped-def]
    """Looking up your own contract returns it."""
    response = api_client.get(f"/api/v1/contracts/{CONTRACT_A_ID}", headers=_auth(token_a))
    assert response.status_code == 200
    assert response.json()["id"] == str(CONTRACT_A_ID)


def test_forged_token_is_rejected(api_client) -> None:  # type: ignore[no-untyped-def]
    """A token signed with a different secret is rejected with 401."""
    from datetime import datetime, timedelta

    import app.auth.local as local_module

    now = datetime.now(UTC)
    forged = jwt.encode(
        {
            "sub": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
            "email": USER_A_EMAIL,
            "iss": local_module.ISSUER,
            "iat": now,
            "exp": now + timedelta(minutes=60),
        },
        "a-different-secret-that-is-long-enough-123456",
        algorithm=local_module.ALGORITHM,
    )
    response = api_client.get("/api/v1/contracts", headers=_auth(forged))
    assert response.status_code == 401


def test_token_for_unknown_user_is_rejected(api_client) -> None:  # type: ignore[no-untyped-def]
    """A well-signed token for a user that does not exist is rejected."""
    import uuid

    from app.auth.local import issue_dev_token

    token = issue_dev_token(
        uuid.UUID("99999999-9999-9999-9999-999999999999"), "nobody@example.invalid"
    )
    response = api_client.get("/api/v1/contracts", headers=_auth(token))
    assert response.status_code == 401


def test_dev_token_endpoint_issues_token_for_known_user(api_client) -> None:  # type: ignore[no-untyped-def]
    """POST /auth/dev-token returns a usable token for a known local user."""
    response = api_client.post("/api/v1/auth/dev-token", json={"email": USER_A_EMAIL})
    assert response.status_code == 200
    token = response.json()["access_token"]
    listed = api_client.get("/api/v1/contracts", headers=_auth(token))
    assert listed.status_code == 200
    assert listed.json()["total"] == 1


def test_dev_token_endpoint_rejects_unknown_email(api_client) -> None:  # type: ignore[no-untyped-def]
    """POST /auth/dev-token with an unknown email returns 401 (no enum)."""
    response = api_client.post("/api/v1/auth/dev-token", json={"email": "nobody@example.invalid"})
    assert response.status_code == 401


def test_ready_reports_database_up(api_client) -> None:  # type: ignore[no-untyped-def]
    """GET /api/v1/ready returns ready while the test DB is up."""
    response = api_client.get("/api/v1/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "ready"


def test_audit_events_for_own_contract(api_client, token_a) -> None:  # type: ignore[no-untyped-def]
    """M1 Activity section: events on the contract and its versions,
    newest first; metadata only."""
    from tests.conftest import ORG_A_ID, USER_A_ID, VERSION_A_ID, _super_conn

    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            # Distinct created_at values: same-transaction inserts
            # share a timestamp, and the id tiebreak is random (UUIDv4),
            # so "newest first" needs explicit times to be deterministic.
            cur.execute(
                "INSERT INTO audit_events (organization_id, event_type, actor_user_id, "
                "resource_type, resource_id, metadata, created_at) VALUES "
                "(%s, 'document.uploaded', %s, 'document_version', %s, '{}', "
                "now() - interval '1 minute'), "
                "(%s, 'document.extraction_completed', %s, 'document_version', %s, '{}', "
                "now())",
                (
                    str(ORG_A_ID),
                    str(USER_A_ID),
                    str(VERSION_A_ID),
                    str(ORG_A_ID),
                    str(USER_A_ID),
                    str(VERSION_A_ID),
                ),
            )
    finally:
        conn.close()
    response = api_client.get(
        f"/api/v1/contracts/{CONTRACT_A_ID}/audit-events", headers=_auth(token_a)
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 2
    assert [item["event_type"] for item in body["items"]] == [
        "document.extraction_completed",
        "document.uploaded",
    ]
    assert body["items"][0]["actor_user_id"] == str(USER_A_ID)


def test_audit_events_cross_tenant_is_404(api_client, token_b) -> None:  # type: ignore[no-untyped-def]
    """Another tenant's contract audit trail is indistinguishable from
    a missing contract."""
    response = api_client.get(
        f"/api/v1/contracts/{CONTRACT_A_ID}/audit-events", headers=_auth(token_b)
    )
    assert response.status_code == 404


def test_audit_events_requires_auth(api_client) -> None:  # type: ignore[no-untyped-def]
    response = api_client.get(f"/api/v1/contracts/{CONTRACT_A_ID}/audit-events")
    assert response.status_code == 401
