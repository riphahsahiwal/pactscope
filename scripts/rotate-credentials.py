#!/usr/bin/env python3
"""Rotate the PactScope local PostgreSQL credentials (local only).

Rotates both the cluster superuser (``postgres``) and the application
role (``pactscope_app``) passwords, and rewrites the repository-root
``.env`` (mode 0600, gitignored) with the new values.

Security rules this script follows — it is itself part of the control:

- Credential values are NEVER printed, logged, or written anywhere
  except the database roles and the 0600 ``.env``. Only role names and
  pass/fail check results reach stdout.
- The old passwords exist only in process memory. They are used once to
  verify they are rejected after rotation, then discarded.
- The database roles are updated BEFORE ``.env`` is replaced, and the
  new ``.env`` is written to a temporary file and atomically renamed
  into place, so a failure leaves the old, working ``.env`` untouched.
  If a role update fails after the other succeeded, both roles are
  rolled back to the old passwords (best effort) before exiting.
- The script connects to the cluster as superuser over the local Unix
  socket (initdb used ``--auth-local=trust``), never over TCP with a
  password, so no credential appears on any command line.
- Refuses to run unless ``APP_ENV=local`` in ``.env``.

Usage (from the repository root)::

    backend/.venv/bin/python scripts/rotate-credentials.py

Exit code 0 means both roles were rotated, ``.env`` was updated, and
all verification checks passed.
"""

from __future__ import annotations

import os
import secrets
import stat
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = ROOT / ".env"
PGDATA = ROOT / ".pgdata"
PORT = 5433

APP_URL_KEYS = ("DATABASE_URL", "DATABASE_URL_TEST")
SUPER_URL_KEY = "DATABASE_URL_SUPERUSER"


def _read_env() -> dict[str, str]:
    """Read the root .env into a dict (values stay in memory only)."""
    env: dict[str, str] = {}
    for line in ENV_PATH.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        env[key.strip()] = value.strip()
    return env


def _replace_password(url: str, new_password: str) -> str:
    """Return the URL with its password component replaced."""
    parts = urlsplit(url)
    if not parts.password:
        raise ValueError("URL has no password component to rotate.")
    netloc = f"{parts.username}:{new_password}@{parts.hostname}"
    if parts.port:
        netloc += f":{parts.port}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def _alter_password(cur, role: str, password: str) -> None:
    """Set a role password with a safely quoted literal.

    NOTE: ``ALTER ROLE ... PASSWORD %s`` with a bound parameter is
    rejected by PostgreSQL (utility statements do not accept bind
    parameters), so the password is composed with ``sql.Literal``,
    which quotes it correctly. The composed statement is sent to the
    server only and is never printed or logged.
    """
    cur.execute(
        sql.SQL("ALTER ROLE {} PASSWORD {}").format(
            sql.Identifier(role), sql.Literal(password)
        )
    )


def _check_login(url: str, label: str) -> bool:
    """Return True iff a TCP login with the given URL succeeds.

    NOTE: psycopg does not accept SQLAlchemy's ``postgresql+psycopg://``
    scheme — the ``+psycopg`` driver suffix must be stripped first
    (the test suite does the same). A malformed URL raises here and
    must count as a failed check, never as a "rejected" login.
    """
    dsn = url.replace("postgresql+psycopg://", "postgresql://", 1)
    try:
        with (
            psycopg.connect(dsn, connect_timeout=5) as conn,
            conn.cursor() as cur,
        ):
            cur.execute("SELECT 1")
            cur.fetchone()
        return True
    except Exception as exc:  # noqa: BLE001 — type only, never the URL
        print(f"  (login check '{label}' raised {type(exc).__name__})", file=sys.stderr)
        return False


def main() -> int:
    if not ENV_PATH.exists():
        print("ERROR: .env not found; run scripts/db-init.sh first.", file=sys.stderr)
        return 1
    env = _read_env()
    if env.get("APP_ENV") != "local":
        print("ERROR: refusing to rotate: APP_ENV is not 'local'.", file=sys.stderr)
        return 1
    for key in (*APP_URL_KEYS, SUPER_URL_KEY):
        if key not in env:
            print(f"ERROR: {key} missing from .env.", file=sys.stderr)
            return 1

    old_app_pw = urlsplit(env["DATABASE_URL"]).password
    old_super_pw = urlsplit(env[SUPER_URL_KEY]).password
    if not old_app_pw or not old_super_pw:
        print("ERROR: .env URLs have no password components.", file=sys.stderr)
        return 1

    new_app_pw = secrets.token_urlsafe(32)
    new_super_pw = secrets.token_urlsafe(32)

    # Build the new .env content in memory, write it to a temp file first.
    new_lines: list[str] = []
    for line in ENV_PATH.read_text().splitlines():
        key, _, _ = line.partition("=")
        key = key.strip()
        if key in APP_URL_KEYS:
            new_lines.append(f"{key}={_replace_password(env[key], new_app_pw)}")
        elif key == SUPER_URL_KEY:
            new_lines.append(f"{key}={_replace_password(env[key], new_super_pw)}")
        else:
            new_lines.append(line)
    new_content = "\n".join(new_lines) + "\n"
    fd, tmp_path = tempfile.mkstemp(dir=ROOT, prefix=".env.rotate.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(new_content)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp_path, stat.S_IRUSR | stat.S_IWUSR)

        # Apply the new passwords to the roles via the local socket
        # (trust auth — no password on any command line).
        applied: list[str] = []
        try:
            with psycopg.connect(
                host=str(PGDATA / "sockets"),
                port=PORT,
                user="postgres",
                dbname="postgres",
                autocommit=True,
                connect_timeout=5,
            ) as conn:
                with conn.cursor() as cur:
                    _alter_password(cur, "postgres", new_super_pw)
                    applied.append("postgres")
                    _alter_password(cur, "pactscope_app", new_app_pw)
                    applied.append("pactscope_app")
        except Exception as exc:
            # Best-effort rollback of any role already changed, then fail
            # without touching .env.
            try:
                with psycopg.connect(
                    host=str(PGDATA / "sockets"),
                    port=PORT,
                    user="postgres",
                    dbname="postgres",
                    autocommit=True,
                    connect_timeout=5,
                ) as conn:
                    with conn.cursor() as cur:
                        if "postgres" in applied:
                            _alter_password(cur, "postgres", old_super_pw)
                        if "pactscope_app" in applied:
                            _alter_password(cur, "pactscope_app", old_app_pw)
            except Exception:
                pass
            print(
                f"ERROR: role update failed ({type(exc).__name__}); .env unchanged.",
                file=sys.stderr,
            )
            return 1

        # Verify: new credentials work, old credentials are rejected.
        checks: dict[str, bool] = {}
        new_env = dict(env)
        for key in APP_URL_KEYS:
            new_env[key] = _replace_password(env[key], new_app_pw)
        new_env[SUPER_URL_KEY] = _replace_password(env[SUPER_URL_KEY], new_super_pw)
        checks["new app login (dev)"] = _check_login(new_env["DATABASE_URL"], "dev")
        checks["new app login (test)"] = _check_login(
            new_env["DATABASE_URL_TEST"], "test"
        )
        checks["new superuser login"] = _check_login(new_env[SUPER_URL_KEY], "super")
        checks["old app login rejected"] = not _check_login(env["DATABASE_URL"], "dev")
        checks["old superuser login rejected"] = not _check_login(
            env[SUPER_URL_KEY], "super"
        )
        failed = [name for name, ok in checks.items() if not ok]
        if failed:
            # Roles already carry the new passwords; .env still has the
            # old ones, so roll the roles back and fail loudly.
            try:
                with psycopg.connect(
                    host=str(PGDATA / "sockets"),
                    port=PORT,
                    user="postgres",
                    dbname="postgres",
                    autocommit=True,
                    connect_timeout=5,
                ) as conn:
                    with conn.cursor() as cur:
                        _alter_password(cur, "postgres", old_super_pw)
                        _alter_password(cur, "pactscope_app", old_app_pw)
            except Exception:
                pass
            print(
                "ERROR: post-rotation checks failed ("
                + ", ".join(failed)
                + "); roles rolled back, .env unchanged.",
                file=sys.stderr,
            )
            return 1

        os.replace(tmp_path, ENV_PATH)
        os.chmod(ENV_PATH, stat.S_IRUSR | stat.S_IWUSR)
        tmp_path = ""  # replaced into place; nothing to clean up
        print("Rotated local PostgreSQL credentials for roles: postgres, pactscope_app")
        print("Updated: .env (mode 0600, gitignored); no other file changed.")
        for name in checks:
            print(f"Check passed: {name}")
        print("Old passwords are no longer valid for either role.")
        return 0
    finally:
        if tmp_path and Path(tmp_path).exists():
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
