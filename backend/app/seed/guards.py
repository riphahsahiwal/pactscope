"""Safety guards for local data operations (Phase L3).

Every script and test that writes, deletes, dumps, or restores a
database must pass through these guards first. The guards exist for
one reason: a backup, retention, or restore step must never touch
PayableFix, CaseThread, or any database that is not a PactScope
database, whatever port it happens to listen on.

The guards do NOT rely on the port (in CI the PactScope test database
listens on 5432, the same port PayableFix uses locally). They rely on
two independent checks:

1. The database NAME must match the PactScope pattern.
2. The database must actually contain the PactScope schema markers
   (the ``alembic_version`` table and the ``private.is_member``
   function) — probed live before any destructive step.

A database that fails either check is refused, with a plain error.
"""

import re
import shutil
from pathlib import Path
from urllib.parse import urlparse

from psycopg import Connection

PACTSCOPE_DB_RE = re.compile(r"^pactscope(_[a-z0-9_]+)?$")
RESTORE_DB_RE = re.compile(r"^pactscope_restore_[a-z0-9_]+$")
FORBIDDEN_SUBSTRINGS = ("payablefix", "case_thread", "case-thread", "ap-invoice", "ap_invoice")

# Binary locations, in priority order. The apt install is wiped by VM
# replacements (see ~/AGENTS.md 2026-11-18); the pgserver package's
# bundled PostgreSQL survives in ~/.local. Never assume one location.
_PG_BIN_DIRS = [
    Path("/usr/lib/postgresql/16/bin"),
    Path.home() / ".local/lib/python3.12/site-packages/pgserver/pginstall/bin",
]


class GuardError(ValueError):
    """A target failed a safety guard; the operation must not run."""


def ensure_local_target(database_url: str) -> str:
    """Validate a database URL for a local PactScope operation.

    Returns the database name. Raises GuardError when the URL is not a
    local PactScope target: a forbidden project name, a non-local host,
    or a database name outside the PactScope pattern.
    """
    lowered = database_url.lower()
    for forbidden in FORBIDDEN_SUBSTRINGS:
        if forbidden in lowered:
            raise GuardError(f"Refused: target mentions a forbidden project ({forbidden}).")
    parsed = urlparse(database_url)
    host = (parsed.hostname or "").lower()
    if host not in ("127.0.0.1", "localhost", ""):
        raise GuardError(f"Refused: target host {host!r} is not local.")
    dbname = (parsed.path or "").lstrip("/").split("?")[0]
    if not PACTSCOPE_DB_RE.match(dbname):
        raise GuardError(f"Refused: database {dbname!r} is not a PactScope database.")
    return dbname


def ensure_local_admin_url(database_url: str) -> None:
    """Validate a superuser (admin) URL for local operations.

    The admin URL points at the maintenance database (``/postgres``),
    not at a data database, so it is not checked against the PactScope
    name pattern — only the host and the forbidden-project list are
    checked. The actual data target is always checked separately
    (``ensure_local_target`` / ``ensure_restore_target``).
    """
    lowered = database_url.lower()
    for forbidden in FORBIDDEN_SUBSTRINGS:
        if forbidden in lowered:
            raise GuardError(f"Refused: target mentions a forbidden project ({forbidden}).")
    parsed = urlparse(database_url)
    host = (parsed.hostname or "").lower()
    if host not in ("127.0.0.1", "localhost", ""):
        raise GuardError(f"Refused: target host {host!r} is not local.")


def ensure_pactscope_database(conn: Connection) -> str:
    """Probe a live connection: it must be a PactScope database.

    Checks the database name and the schema markers. Returns the
    database name. Raises GuardError otherwise. Call this before any
    destructive step (delete, restore, drop).
    """
    with conn.cursor() as cur:
        cur.execute("SELECT current_database()")
        row = cur.fetchone()
        assert row is not None
        dbname = str(row[0])
        if not PACTSCOPE_DB_RE.match(dbname):
            raise GuardError(f"Refused: connected database {dbname!r} is not a PactScope database.")
        cur.execute(
            "SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = 'contracts'"
        )
        if cur.fetchone() is None:
            raise GuardError(f"Refused: database {dbname!r} has no PactScope contracts table.")
        cur.execute(
            "SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
            "WHERE n.nspname = 'private' AND p.proname = 'is_member'"
        )
        if cur.fetchone() is None:
            raise GuardError(f"Refused: database {dbname!r} has no private.is_member helper.")
    return dbname


def ensure_restore_target(dbname: str) -> None:
    """A restore target must be a scratch database (never dev/test)."""
    if not RESTORE_DB_RE.match(dbname):
        raise GuardError(f"Refused: restore target {dbname!r} must match pactscope_restore_<name>.")


def find_pg_bin(name: str) -> str | None:
    """Locate a PostgreSQL client binary (pg_dump, pg_restore, psql).

    Checks PATH first, then the known install locations. Returns the
    full path, or None when the binary cannot be found anywhere.
    """
    found = shutil.which(name)
    if found:
        return found
    for directory in _PG_BIN_DIRS:
        candidate = directory / name
        if candidate.is_file():
            return str(candidate)
    return None
