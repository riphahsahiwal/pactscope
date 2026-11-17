"""Unit tests: health endpoint and the error envelope (no database)."""

from fastapi.testclient import TestClient

from app.main import create_app

client = TestClient(create_app())


def test_health_returns_ok() -> None:
    """GET /api/v1/health answers without touching the database."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "pactscope-api"
    assert body["environment"] == "local"
    assert response.headers["X-Request-ID"].startswith("req_")


def test_unknown_route_returns_error_envelope() -> None:
    """Unknown routes return the standard error envelope, not a stack trace."""
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "RESOURCE_NOT_FOUND"
    assert "request_id" in body["error"]
    assert "Traceback" not in response.text
