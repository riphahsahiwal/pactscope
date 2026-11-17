"""Local mock JWKS endpoint for Supabase JWT tests (Phase L2).

Serves a real HTTP JWKS document on 127.0.0.1 so the verifier's fetch,
cache, and rotation paths are exercised for real — no HTTP mocking.
Keys are generated in-memory with ``cryptography``; the private half
never leaves this module (the served document contains only public
JWKs).

Usage in a test::

    def test_x(jwks_server, supabase_token):
        token = supabase_token(kid="key-1")  # signed by key-1
        claims = verify_supabase_token(token, jwks_url=jwks_server.url, ...)
"""

import base64
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import jwt
from cryptography.hazmat.primitives.asymmetric import ec

ISSUER = "https://mock-supabase-test.supabase.co/auth/v1"
AUDIENCE = "authenticated"


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def make_ec_keypair(kid: str) -> tuple[object, dict]:
    """Generate an ES256 keypair; return (private key, public JWK)."""
    private_key = ec.generate_private_key(ec.SECP256R1())
    numbers = private_key.public_key().public_numbers()
    size = (numbers.curve.key_size + 7) // 8
    jwk = {
        "kty": "EC",
        "crv": "P-256",
        "x": _b64url(numbers.x.to_bytes(size, "big")),
        "y": _b64url(numbers.y.to_bytes(size, "big")),
        "kid": kid,
        "use": "sig",
        "alg": "ES256",
    }
    return private_key, jwk


def make_token(
    private_key: object,
    kid: str,
    *,
    sub: object,
    issuer: str = ISSUER,
    audience: str = AUDIENCE,
    extra_headers: dict | None = None,
    **claims: object,
) -> str:
    """Sign an ES256 token with the given key (test helper)."""
    from datetime import UTC, datetime, timedelta

    now = datetime.now(UTC)
    payload: dict = {
        "sub": str(sub),
        "email": "synthetic-reviewer-a@example.invalid",
        "iss": issuer,
        "aud": audience,
        "iat": now,
        "exp": now + timedelta(minutes=30),
    }
    payload.update(claims)
    headers = {"kid": kid}
    if extra_headers:
        headers.update(extra_headers)
    return jwt.encode(payload, private_key, algorithm="ES256", headers=headers)


class _Handler(BaseHTTPRequestHandler):
    server: "MockJwksServer"  # type: ignore[assignment]

    def log_message(self, *args: object) -> None:  # silence the server
        pass

    def do_GET(self) -> None:  # noqa: N802 - stdlib handler name
        self.server.requests += 1
        if self.server.swap_after_first is not None:
            # Rotation simulation: serve the old set once, then swap so
            # the verifier's refetch sees the rotated set.
            keys = self.server.keys
            self.server.keys = self.server.swap_after_first
            self.server.swap_after_first = None
        else:
            keys = self.server.keys
        if self.server.fail_with is not None:
            status, body = self.server.fail_with
            self._send(status, body)
            return
        self._send(200, json.dumps({"keys": keys}).encode("utf-8"))

    def _send(self, status: int, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class MockJwksServer(ThreadingHTTPServer):
    """A JWKS server whose served keys and failure mode tests control."""

    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.keys: list[dict] = []
        self.swap_after_first: list[dict] | None = None
        self.fail_with: tuple[int, bytes] | None = None
        self.requests = 0
        self._thread = threading.Thread(target=self.serve_forever, daemon=True)
        self._thread.start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_port}/.well-known/jwks.json"

    def stop(self) -> None:
        self.shutdown()
        self.server_close()
