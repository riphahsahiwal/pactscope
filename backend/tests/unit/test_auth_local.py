"""Unit tests: the local-only JWT stub (no database)."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.auth.local import ALGORITHM, ISSUER, TokenError, issue_dev_token, verify_token

USER_ID = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
EMAIL = "synthetic-reviewer-a@example.invalid"


def test_issue_and_verify_round_trip() -> None:
    """A token issued locally verifies and carries the right claims."""
    token = issue_dev_token(USER_ID, EMAIL)
    claims = verify_token(token)
    assert claims["sub"] == str(USER_ID)
    assert claims["email"] == EMAIL
    assert claims["iss"] == ISSUER


def test_tampered_token_fails() -> None:
    """Changing one character of the token fails verification."""
    token = issue_dev_token(USER_ID, EMAIL)
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    with pytest.raises(TokenError):
        verify_token(tampered)


def test_token_signed_with_wrong_secret_fails() -> None:
    """A token signed with a different secret is rejected."""
    now = datetime.now(UTC)
    forged = jwt.encode(
        {
            "sub": str(USER_ID),
            "email": EMAIL,
            "iss": ISSUER,
            "iat": now,
            "exp": now + timedelta(minutes=60),
        },
        "a-different-secret-that-is-long-enough-123456",
        algorithm=ALGORITHM,
    )
    with pytest.raises(TokenError):
        verify_token(forged)


def test_expired_token_fails() -> None:
    """An expired token is rejected."""
    import app.auth.local as local_module

    settings = local_module.get_settings()
    now = datetime.now(UTC)
    expired = jwt.encode(
        {
            "sub": str(USER_ID),
            "email": EMAIL,
            "iss": ISSUER,
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(hours=1),
        },
        settings.local_auth_jwt_secret,
        algorithm=ALGORITHM,
    )
    with pytest.raises(TokenError):
        verify_token(expired)


def test_issuance_refused_outside_local_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    """Dev-token issuance is refused when APP_ENV is not local."""
    import app.auth.local as local_module

    settings = local_module.get_settings()
    monkeypatch.setattr(settings, "app_env", "production")
    with pytest.raises(TokenError):
        issue_dev_token(USER_ID, EMAIL)
