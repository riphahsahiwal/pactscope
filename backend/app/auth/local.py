"""Local-only development authentication stub.

WARNING — local development only. This module issues and verifies HS256
JWTs with a secret from ``LOCAL_AUTH_JWT_SECRET``. It is a stand-in for
Supabase Auth until Gate 2 (deferred, not authorised in M0).

Rules:
- Token issuance is refused unless ``APP_ENV=local``.
- Verification always checks the signature, the issuer, and expiry.
- The token carries only the user id (``sub``) and email. It never carries
  an organisation id or a role: those are derived server-side from
  ``organization_members`` on every request.
- Tokens are never logged.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt

from app.core.config import get_settings

ALGORITHM = "HS256"
ISSUER = "pactscope-local-dev"
TOKEN_TTL_MINUTES = 60


class TokenError(ValueError):
    """A token is missing, malformed, expired, or fails verification."""


def issue_dev_token(user_id: UUID, email: str) -> str:
    """Issue a short-lived local dev token for a known user.

    Raises TokenError unless the app runs in local mode and a secret is
    configured.
    """
    settings = get_settings()
    if settings.app_env != "local":
        raise TokenError("Local dev-token issuance is disabled outside local mode.")
    if not settings.local_auth_jwt_secret:
        raise TokenError("LOCAL_AUTH_JWT_SECRET is not configured.")
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "email": email,
        "iss": ISSUER,
        "iat": now,
        "exp": now + timedelta(minutes=TOKEN_TTL_MINUTES),
    }
    return jwt.encode(payload, settings.local_auth_jwt_secret, algorithm=ALGORITHM)


def verify_token(token: str) -> dict:
    """Verify a local dev token and return its claims.

    Raises TokenError on any failure (bad signature, wrong issuer, expiry,
    malformed payload, or a ``sub`` that is not a UUID).
    """
    settings = get_settings()
    if not settings.local_auth_jwt_secret:
        raise TokenError("LOCAL_AUTH_JWT_SECRET is not configured.")
    try:
        claims = jwt.decode(
            token,
            settings.local_auth_jwt_secret,
            algorithms=[ALGORITHM],
            issuer=ISSUER,
            options={"require": ["sub", "email", "exp", "iss"]},
        )
    except jwt.PyJWTError as exc:
        raise TokenError("Token verification failed.") from exc
    try:
        UUID(str(claims.get("sub")))
    except (ValueError, TypeError) as exc:
        raise TokenError("Token subject is not a valid user id.") from exc
    return claims
