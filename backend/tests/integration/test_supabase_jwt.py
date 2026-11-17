"""Verification matrix: the Supabase-compatible JWT verifier (Phase L2).

The verifier is tested against a real local JWKS endpoint (see
``_jwks_mock.py``) so the fetch, cache, and key-rotation paths are
exercised for real. Every row of the matrix asserts the exact failure
mode — a token must fail for the right reason, never for an accidental
one, and a valid token must verify from the trusted JWKS only.
"""

import base64
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.auth.supabase import (
    SupabaseTokenError,
    clear_jwks_cache,
    get_supabase_current_user,
    verify_supabase_token,
)
from app.core.errors import ApiError
from tests.conftest import ORG_A_ID, TEST_APP_URL, USER_A_ID
from tests.integration._jwks_mock import (
    AUDIENCE,
    ISSUER,
    MockJwksServer,
    make_ec_keypair,
    make_token,
)

LOCAL_SECRET = "test-only-local-dev-secret-not-for-production"


@pytest.fixture()
def jwks_server():
    """A mock JWKS endpoint serving key-1; key-2 is the rotation key."""
    clear_jwks_cache()
    server = MockJwksServer()
    priv1, jwk1 = make_ec_keypair("key-1")
    priv2, jwk2 = make_ec_keypair("key-2")
    attacker_priv, _attacker_jwk = make_ec_keypair("key-1")  # same kid, other key
    server.keys = [jwk1]
    server.priv1, server.priv2, server.attacker_priv = priv1, priv2, attacker_priv
    server.jwk1, server.jwk2 = jwk1, jwk2
    yield server
    server.stop()
    clear_jwks_cache()


def _verify(server, token):
    return verify_supabase_token(token, jwks_url=server.url, issuer=ISSUER, audience=AUDIENCE)


def test_valid_token_verifies(jwks_server):
    token = make_token(jwks_server.priv1, "key-1", sub=USER_A_ID)
    claims = _verify(jwks_server, token)
    assert claims["sub"] == str(USER_A_ID)
    assert claims["iss"] == ISSUER
    assert claims["aud"] == AUDIENCE
    assert jwks_server.requests == 1


def test_second_verify_uses_cache(jwks_server):
    token = make_token(jwks_server.priv1, "key-1", sub=USER_A_ID)
    _verify(jwks_server, token)
    _verify(jwks_server, token)
    assert jwks_server.requests == 1  # one fetch, then the 10-minute cache


def test_wrong_signature_rejected(jwks_server):
    """Signed by a different key that claims the same kid."""
    token = make_token(jwks_server.attacker_priv, "key-1", sub=USER_A_ID)
    with pytest.raises(SupabaseTokenError):
        _verify(jwks_server, token)


def test_tampered_payload_rejected(jwks_server):
    token = make_token(jwks_server.priv1, "key-1", sub=USER_A_ID)
    head, payload, sig = token.split(".")
    tampered_payload = payload[:-1] + ("A" if payload[-1] != "A" else "B")
    with pytest.raises(SupabaseTokenError):
        _verify(jwks_server, f"{head}.{tampered_payload}.{sig}")


def test_wrong_issuer_rejected(jwks_server):
    token = make_token(
        jwks_server.priv1, "key-1", sub=USER_A_ID, issuer="https://evil.example/auth/v1"
    )
    with pytest.raises(SupabaseTokenError, match="issuer"):
        _verify(jwks_server, token)


def test_wrong_audience_rejected(jwks_server):
    token = make_token(jwks_server.priv1, "key-1", sub=USER_A_ID, audience="someone-else")
    with pytest.raises(SupabaseTokenError, match="audience"):
        _verify(jwks_server, token)


def test_expired_token_rejected(jwks_server):
    past = datetime.now(UTC) - timedelta(minutes=5)
    token = make_token(jwks_server.priv1, "key-1", sub=USER_A_ID, exp=past)
    with pytest.raises(SupabaseTokenError, match="expired"):
        _verify(jwks_server, token)


def test_hs256_token_rejected_without_fallback(jwks_server):
    """An HS256 token signed with the local secret must fail — and must
    never be re-tried with the local secret after asymmetric verification
    fails. The algorithm check happens before any key lookup, so the
    JWKS endpoint is not even contacted."""
    payload = {
        "sub": str(USER_A_ID),
        "email": "synthetic-reviewer-a@example.invalid",
        "iss": ISSUER,
        "aud": AUDIENCE,
        "iat": datetime.now(UTC),
        "exp": datetime.now(UTC) + timedelta(minutes=30),
    }
    token = jwt.encode(payload, LOCAL_SECRET, algorithm="HS256", headers={"kid": "key-1"})
    with pytest.raises(SupabaseTokenError, match="not allowed"):
        _verify(jwks_server, token)
    assert jwks_server.requests == 0


def test_none_algorithm_rejected(jwks_server):
    header = (
        base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode())
        .rstrip(b"=")
        .decode()
    )
    payload = (
        base64.urlsafe_b64encode(
            json.dumps({"sub": str(USER_A_ID), "iss": ISSUER, "aud": AUDIENCE}).encode()
        )
        .rstrip(b"=")
        .decode()
    )
    with pytest.raises(SupabaseTokenError, match="not allowed"):
        _verify(jwks_server, f"{header}.{payload}.")
    assert jwks_server.requests == 0


def test_rs256_token_rejected(jwks_server):
    """A valid RS256 signature is still rejected: ES256 only."""
    rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    payload = {
        "sub": str(USER_A_ID),
        "iss": ISSUER,
        "aud": AUDIENCE,
        "iat": datetime.now(UTC),
        "exp": datetime.now(UTC) + timedelta(minutes=30),
    }
    token = jwt.encode(payload, rsa_key, algorithm="RS256", headers={"kid": "key-1"})
    with pytest.raises(SupabaseTokenError, match="not allowed"):
        _verify(jwks_server, token)
    assert jwks_server.requests == 0


def test_unknown_kid_rejected_after_one_refetch(jwks_server):
    """A key the JWKS never serves is rejected; the verifier refetched
    exactly once (rotation attempt) and then stopped."""
    token = make_token(jwks_server.priv2, "key-2", sub=USER_A_ID)
    with pytest.raises(SupabaseTokenError, match="unknown"):
        _verify(jwks_server, token)
    assert jwks_server.requests == 2  # initial fetch + one rotation refetch


def test_key_rotation_succeeds(jwks_server):
    """The server rotates between the first fetch and the refetch."""
    jwks_server.swap_after_first = [jwks_server.jwk1, jwks_server.jwk2]
    token = make_token(jwks_server.priv2, "key-2", sub=USER_A_ID)
    claims = _verify(jwks_server, token)
    assert claims["sub"] == str(USER_A_ID)
    assert jwks_server.requests == 2


def test_revoked_key_rejected_after_cache_clear(jwks_server):
    """A key removed from the JWKS is rejected once the cache is cold."""
    jwks_server.keys = [jwks_server.jwk2]  # key-1 revoked server-side
    token = make_token(jwks_server.priv1, "key-1", sub=USER_A_ID)
    with pytest.raises(SupabaseTokenError, match="unknown"):
        _verify(jwks_server, token)


def test_revoked_key_still_verifies_inside_cache_window(jwks_server):
    """Documented cache behaviour: a key revoked server-side still
    verifies until the 10-minute cache expires. The window is bounded
    by the TTL and is the standard JWKS trade-off."""
    token = make_token(jwks_server.priv1, "key-1", sub=USER_A_ID)
    _verify(jwks_server, token)
    assert jwks_server.requests == 1
    jwks_server.keys = [jwks_server.jwk2]  # key-1 revoked server-side
    claims = _verify(jwks_server, token)
    assert claims["sub"] == str(USER_A_ID)
    assert jwks_server.requests == 1  # no refetch: the fresh cache covered it


def test_jwks_unavailable_fails_closed_without_cache(jwks_server):
    jwks_server.fail_with = (500, b"internal error")
    token = make_token(jwks_server.priv1, "key-1", sub=USER_A_ID)
    with pytest.raises(SupabaseTokenError):
        _verify(jwks_server, token)


def test_jwks_unavailable_covered_by_fresh_cache(jwks_server):
    token = make_token(jwks_server.priv1, "key-1", sub=USER_A_ID)
    _verify(jwks_server, token)  # warms the cache
    jwks_server.fail_with = (500, b"internal error")
    claims = _verify(jwks_server, token)
    assert claims["sub"] == str(USER_A_ID)


def test_malformed_jwks_rejected(jwks_server):
    token = make_token(jwks_server.priv1, "key-1", sub=USER_A_ID)
    for body in (b"not json", b'{"keys": "nope"}', b'{"keys": []}', b'{"keys": [{"kty": "RSA"}]}'):
        jwks_server.fail_with = (200, body)
        clear_jwks_cache()
        with pytest.raises(SupabaseTokenError):
            _verify(jwks_server, token)
    jwks_server.fail_with = None


def test_malformed_token_rejected(jwks_server):
    for bad in ("", "two.parts", "not-a-token", "a.b.c.d"):
        with pytest.raises(SupabaseTokenError):
            _verify(jwks_server, bad)


def test_missing_kid_rejected(jwks_server):
    payload = {
        "sub": str(USER_A_ID),
        "iss": ISSUER,
        "aud": AUDIENCE,
        "iat": datetime.now(UTC),
        "exp": datetime.now(UTC) + timedelta(minutes=30),
    }
    token = jwt.encode(payload, jwks_server.priv1, algorithm="ES256", headers={})
    with pytest.raises(SupabaseTokenError, match="key id"):
        _verify(jwks_server, token)


def test_non_uuid_subject_rejected(jwks_server):
    token = make_token(jwks_server.priv1, "key-1", sub="not-a-uuid")
    with pytest.raises(SupabaseTokenError, match="subject"):
        _verify(jwks_server, token)


def test_jku_header_is_ignored(jwks_server):
    """A token header pointing at an attacker's key URL must never be
    followed: verification uses only the configured JWKS URL."""
    token = make_token(
        jwks_server.priv1,
        "key-1",
        sub=USER_A_ID,
        extra_headers={"jku": "https://evil.example/.well-known/jwks.json"},
    )
    claims = _verify(jwks_server, token)
    assert claims["sub"] == str(USER_A_ID)
    assert jwks_server.requests == 1  # only the trusted URL was fetched


def test_unconfigured_verifier_fails_closed(monkeypatch, jwks_server):
    """No issuer or JWKS URL configured: refuse, never verify."""
    monkeypatch.setattr(
        "app.auth.supabase.get_settings",
        lambda: SimpleNamespace(supabase_jwks_url=None, supabase_jwt_issuer=None),
    )
    token = make_token(jwks_server.priv1, "key-1", sub=USER_A_ID)
    with pytest.raises(SupabaseTokenError, match="not configured"):
        verify_supabase_token(token)


def test_no_secrets_in_logs(jwks_server, caplog):
    """Neither a token, a private key, nor a claim may appear in logs."""
    import logging

    caplog.set_level(logging.INFO, logger="app.auth.supabase")
    good = make_token(jwks_server.priv1, "key-1", sub=USER_A_ID)
    _verify(jwks_server, good)
    bad = make_token(jwks_server.attacker_priv, "key-1", sub=USER_A_ID)
    with pytest.raises(SupabaseTokenError):
        _verify(jwks_server, bad)
    pem = jwks_server.priv1.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    assert good not in caplog.text
    assert bad not in caplog.text
    assert pem not in caplog.text
    assert "synthetic-reviewer-a@example.invalid" not in caplog.text
    assert str(USER_A_ID) not in caplog.text


def test_served_jwks_contains_no_private_material(jwks_server):
    """The mock itself proves the point: the JWKS document carries only
    public key material (no 'd' parameter)."""
    for key in jwks_server.keys:
        assert "d" not in key
        assert key["kty"] == "EC" and key["crv"] == "P-256"


def test_supabase_dependency_loads_memberships(seeded_db, jwks_server, monkeypatch):
    """The Supabase dependency authenticates a Supabase token and loads
    the caller's memberships through the same fixed path as the local
    dependency (context set before the membership query)."""
    monkeypatch.setattr(
        "app.auth.supabase.get_settings",
        lambda: SimpleNamespace(supabase_jwks_url=jwks_server.url, supabase_jwt_issuer=ISSUER),
    )
    token = make_token(jwks_server.priv1, "key-1", sub=USER_A_ID)
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    engine = create_engine(TEST_APP_URL)
    session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    try:
        user = get_supabase_current_user(authorization=f"Bearer {token}", db=session)
    finally:
        session.close()
        engine.dispose()
    assert user.user_id == USER_A_ID
    assert user.organization_ids == (ORG_A_ID,)


def test_supabase_dependency_rejects_bad_token(seeded_db, jwks_server, monkeypatch):
    monkeypatch.setattr(
        "app.auth.supabase.get_settings",
        lambda: SimpleNamespace(supabase_jwks_url=jwks_server.url, supabase_jwt_issuer=ISSUER),
    )
    token = make_token(jwks_server.attacker_priv, "key-1", sub=USER_A_ID)
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    engine = create_engine(TEST_APP_URL)
    session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    try:
        with pytest.raises(ApiError) as exc_info:
            get_supabase_current_user(authorization=f"Bearer {token}", db=session)
    finally:
        session.close()
        engine.dispose()
    assert exc_info.value.status_code == 401
