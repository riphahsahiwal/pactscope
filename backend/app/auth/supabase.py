"""Supabase-compatible JWT verification (Phase L2, local only).

Verifies asymmetric (ES256) JWTs issued by Supabase Auth against the
project's JWKS endpoint. This module is the hosted-mode verifier; it is
NOT wired into any route yet (local development still uses the HS256
stub in ``app.auth.local``). Route wiring happens at Gate 2, when a
real Supabase project exists.

Security rules (all tested in ``tests/integration/test_supabase_jwt.py``):

- The issuer and the JWKS URL come ONLY from fixed application
  settings (``SUPABASE_JWT_ISSUER`` / ``SUPABASE_JWKS_URL``). A token
  header's ``jku``/``x5u``/``kid`` never selects a key source: ``kid``
  only selects among keys already fetched from the trusted URL.
- Algorithm allowlist is exactly ``{"ES256"}``. Any other algorithm —
  including HS256, RS256, and ``none`` — is rejected outright. There is
  NO fallback to the local HS256 secret: a token that fails asymmetric
  verification is never re-tried with a symmetric key.
- Signature, issuer, audience, expiry, and ``sub`` (must be a UUID)
  are all verified on every token.
- The JWKS response is cached for 10 minutes (Supabase's own JWKS
  guidance). An unknown ``kid`` triggers exactly one cache-busting
  refetch (key rotation); if the key is still unknown, verification
  fails. A JWKS fetch failure falls back to a still-fresh cache only;
  with no cache it fails closed.
- Nothing sensitive is ever logged: no token, no key material, no
  claims (no ``sub``, no email). Logs carry only the key id, the
  algorithm, and a fixed failure category.
"""

import json
import logging
import threading
import time
import urllib.error
import urllib.request
from typing import Any
from uuid import UUID

import jwt
from fastapi import Depends, Header
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser, _load_current_user
from app.core.config import get_settings
from app.core.errors import unauthenticated
from app.database.session import get_db

logger = logging.getLogger(__name__)

ALLOWED_ALGORITHMS = ("ES256",)
DEFAULT_AUDIENCE = "authenticated"
JWKS_CACHE_TTL_SECONDS = 600  # 10 minutes, per Supabase JWKS guidance
JWKS_FETCH_TIMEOUT_SECONDS = 5

_cache_lock = threading.Lock()
_jwks_cache: dict[str, tuple[float, dict[str, Any]]] = {}


class SupabaseTokenError(ValueError):
    """A Supabase token is missing, malformed, expired, or unverifiable."""


def _fetch_jwks(jwks_url: str) -> dict[str, Any]:
    """Fetch and parse a JWKS document, keyed by ``kid``.

    Returns a mapping of key id to a PyJWT-verifiable public key. Only
    EC P-256 keys for ES256 are accepted; any other key in the document
    is ignored (never used). Raises SupabaseTokenError on any fetch or
    parse failure — the caller decides whether a fresh cache may cover
    it.
    """
    request = urllib.request.Request(
        jwks_url,
        headers={"Accept": "application/json", "User-Agent": "pactscope-api"},
    )
    try:
        with urllib.request.urlopen(request, timeout=JWKS_FETCH_TIMEOUT_SECONDS) as response:
            if response.status != 200:
                raise SupabaseTokenError("JWKS endpoint returned an error status.")
            document = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise SupabaseTokenError("JWKS endpoint could not be read.") from exc
    if not isinstance(document, dict) or not isinstance(document.get("keys"), list):
        raise SupabaseTokenError("JWKS document is malformed.")
    keys: dict[str, Any] = {}
    for entry in document["keys"]:
        if not isinstance(entry, dict):
            continue
        kid = entry.get("kid")
        if entry.get("kty") != "EC" or entry.get("crv") != "P-256":
            continue
        if entry.get("alg") not in (None, "ES256"):
            continue
        if not isinstance(kid, str) or not kid:
            continue
        try:
            keys[kid] = jwt.algorithms.ECAlgorithm.from_jwk(json.dumps(entry))
        except Exception:  # malformed key material — skip, never use
            continue
    if not keys:
        raise SupabaseTokenError("JWKS document contains no usable ES256 key.")
    return keys


def _get_keys(jwks_url: str, *, force_refresh: bool = False) -> dict[str, Any]:
    """Return the cached JWKS keys for a URL, refetching when stale."""
    now = time.monotonic()
    with _cache_lock:
        cached = _jwks_cache.get(jwks_url)
        if cached and not force_refresh and now - cached[0] < JWKS_CACHE_TTL_SECONDS:
            return cached[1]
    try:
        keys = _fetch_jwks(jwks_url)
    except SupabaseTokenError:
        with _cache_lock:
            cached = _jwks_cache.get(jwks_url)
            if cached and now - cached[0] < JWKS_CACHE_TTL_SECONDS:
                # A fetch failure is covered by a still-fresh cache only.
                return cached[1]
        raise
    with _cache_lock:
        _jwks_cache[jwks_url] = (now, keys)
    return keys


def clear_jwks_cache() -> None:
    """Empty the JWKS cache (tests; never used in request handling)."""
    with _cache_lock:
        _jwks_cache.clear()


def verify_supabase_token(
    token: str,
    *,
    jwks_url: str | None = None,
    issuer: str | None = None,
    audience: str = DEFAULT_AUDIENCE,
) -> dict:
    """Verify a Supabase-issued JWT and return its claims.

    ``jwks_url``/``issuer`` default to the fixed application settings;
    they are never taken from the token. Raises SupabaseTokenError on
    any failure. The token itself and its claims are never logged.
    """
    settings = get_settings()
    jwks_url = jwks_url or settings.supabase_jwks_url
    issuer = issuer or settings.supabase_jwt_issuer
    if not jwks_url or not issuer:
        raise SupabaseTokenError("Supabase JWT verification is not configured.")
    if not token or token.count(".") != 2:
        raise SupabaseTokenError("Token is malformed.")
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise SupabaseTokenError("Token header is malformed.") from exc
    alg = header.get("alg")
    kid = header.get("kid")
    if alg not in ALLOWED_ALGORITHMS:
        # No fallback: an unsupported algorithm (HS256, none, RS256, …)
        # is rejected here, before any key is looked up.
        logger.warning("Supabase token rejected: unsupported algorithm %r", alg)
        raise SupabaseTokenError("Token algorithm is not allowed.")
    if not isinstance(kid, str) or not kid:
        raise SupabaseTokenError("Token has no key id.")
    keys = _get_keys(jwks_url)
    key = keys.get(kid)
    if key is None:
        # Key rotation: refetch once, bypassing the cache. If the key is
        # still unknown (revoked, or never issued), fail.
        logger.info("Supabase token key id %s not cached; refetching JWKS", kid)
        keys = _get_keys(jwks_url, force_refresh=True)
        key = keys.get(kid)
    if key is None:
        logger.warning("Supabase token rejected: unknown key id %s", kid)
        raise SupabaseTokenError("Token signing key is unknown.")
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=list(ALLOWED_ALGORITHMS),
            issuer=issuer,
            audience=audience,
            options={"require": ["sub", "exp", "iss", "aud"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise SupabaseTokenError("Token has expired.") from exc
    except jwt.InvalidIssuerError as exc:
        raise SupabaseTokenError("Token issuer is not trusted.") from exc
    except jwt.InvalidAudienceError as exc:
        raise SupabaseTokenError("Token audience is not trusted.") from exc
    except jwt.PyJWTError as exc:
        raise SupabaseTokenError("Token verification failed.") from exc
    try:
        UUID(str(claims.get("sub")))
    except (ValueError, TypeError) as exc:
        raise SupabaseTokenError("Token subject is not a valid user id.") from exc
    return claims


def get_supabase_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> CurrentUser:
    """Authenticate a request with a Supabase JWT (hosted mode).

    Same contract as ``get_current_user`` but verifies an ES256 token
    against the configured JWKS endpoint instead of the local stub.
    NOT mounted on any route in L2 — route wiring is a Gate 2 step.
    Raises 401 on any failure.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise unauthenticated()
    token = authorization[len("Bearer ") :].strip()
    if not token:
        raise unauthenticated()
    try:
        claims = verify_supabase_token(token)
    except SupabaseTokenError as exc:
        raise unauthenticated() from exc
    user_id = UUID(str(claims["sub"]))
    row = db.execute(
        text("SELECT id, email FROM auth.users WHERE id = :uid"),
        {"uid": user_id},
    ).first()
    if row is None:
        raise unauthenticated()
    return _load_current_user(db, user_id, str(row.email))
