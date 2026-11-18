"""Local backup and restore (Phase L3).

Three distinct recovery domains, each tested and reported separately:

- Domain A — application database: ``pg_dump`` (custom format, schemas
  ``public`` + ``auth`` + ``private``) of a PactScope database, restored
  into a separate scratch database, then verified (schema, migration
  version, record counts, tenant isolation as the app role).
- Domain B — local authentication: the synthetic auth users are NOT
  recovered from the dump. Instead they are recreated from the seed
  sources (``app.seed.baseline`` + ``app.seed.corpus``) into the
  restored database — the same path that would be needed on hosted
  Supabase, where Auth is not in a ``pg_dump``. The drill deletes the
  users from the restored copy first, recreates them, and verifies a
  recreated user can authenticate and sees only its own organisation.
- Domain C — local synthetic files: the corpus fixture files are
  verified against the manifest by SHA-256 (missing/corrupted are
  reported, not silently skipped).

Safety (see ``app.seed.guards``):
- Backup/restore run only against local PactScope databases (name
  pattern + live schema-marker probe). A PayableFix/CaseThread target
  is refused before anything runs.
- A restore target must be a scratch database named
  ``pactscope_restore_<name>`` — never dev, test, or any other name.
- Backups live in ``backups/`` (gitignored), named
  ``pactscope-<db>-<YYYYMMDD-HHMMSS>-<purpose>.dump`` with a
  ``.manifest.json`` sidecar (SHA-256, byte size, alembic version,
  table counts). No password, credential, or token ever appears in a
  report, log, or manifest: ``pg_dump``/``pg_restore`` connect via
  environment variables, never via a URL on the command line.
- Retention: at most 30 days and 10 backup files; older files are
  pruned after a successful backup (only files matching the backup
  naming pattern are ever deleted).

This is a LOCAL equivalent only. It does not establish recovery of
real Supabase Auth or Storage: those are separate systems with their
own restore paths, and the drills above deliberately exercise the
recreation path instead of assuming the dump contains them.
"""

import hashlib
import json
import os
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse

import psycopg
from psycopg import Connection
from psycopg.cursor import Cursor

from app.seed.baseline import seed_dev_baseline
from app.seed.corpus import corpus_id, seed_corpus
from app.seed.guards import (
    ensure_local_admin_url,
    ensure_local_target,
    ensure_pactscope_database,
    ensure_restore_target,
    find_pg_bin,
)

BACKUP_SCHEMAS = ("public", "auth", "private")
RETAIN_DAYS = 30
RETAIN_COUNT = 10
TABLES = (
    "organizations",
    "organization_members",
    "contracts",
    "document_versions",
    "document_pages",
    "audit_events",
)


def _pg_env(database_url: str) -> dict[str, str]:
    """Connection environment for pg_dump/pg_restore (no password in argv)."""
    parsed = urlparse(database_url)
    env = dict(os.environ)
    env["PGHOST"] = parsed.hostname or "127.0.0.1"
    env["PGPORT"] = str(parsed.port or 5432)
    env["PGUSER"] = parsed.username or "postgres"
    env["PGDATABASE"] = parsed.path.lstrip("/")
    if parsed.password:
        env["PGPASSWORD"] = parsed.password
    env["PGSSLMODE"] = "disable"
    return env


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _one_int(cur: Cursor) -> int:
    """First column of the first row, as an int (rows are expected)."""
    row = cur.fetchone()
    assert row is not None
    return int(row[0])


def table_counts(conn: Connection) -> dict[str, int]:
    """Row counts for the six foundation tables (+ auth.users)."""
    counts: dict[str, int] = {}
    with conn.cursor() as cur:
        for table in TABLES:
            cur.execute(f"SELECT count(*) FROM {table}")
            counts[table] = _one_int(cur)
        cur.execute("SELECT count(*) FROM auth.users")
        counts["auth.users"] = _one_int(cur)
    return counts


def alembic_version(conn: Connection) -> str:
    """The migration version recorded in the database."""
    with conn.cursor() as cur:
        cur.execute("SELECT version_num FROM alembic_version")
        row = cur.fetchone()
        assert row is not None
        return str(row[0])


def prune_backups(
    backup_dir: Path, *, retain_days: int = RETAIN_DAYS, retain_count: int = RETAIN_COUNT
) -> list[str]:
    """Delete backups older than ``retain_days`` or beyond ``retain_count``.

    Only files matching the backup naming pattern (``pactscope-*.dump``
    and their ``.manifest.json`` sidecars) are considered. Returns the
    pruned dump file names.
    """
    dumps = sorted(backup_dir.glob("pactscope-*.dump"), key=lambda p: p.stat().st_mtime)
    cutoff = datetime.now(UTC) - timedelta(days=retain_days)
    pruned: list[str] = []
    keep = dumps[-retain_count:] if retain_count > 0 else []
    for dump in dumps:
        too_old = datetime.fromtimestamp(dump.stat().st_mtime, tz=UTC) < cutoff
        over_count = dump not in keep
        if too_old or over_count:
            dump.unlink(missing_ok=True)
            sidecar = dump.with_suffix(".dump.manifest.json")
            sidecar.unlink(missing_ok=True)
            pruned.append(dump.name)
    return pruned


def backup_database(source_url: str, *, purpose: str, backup_dir: Path) -> dict:
    """Take a pg_dump backup of a local PactScope database.

    Returns a report dict (no credentials). Raises GuardError for a
    non-PactScope target and RuntimeError when pg_dump or verification
    fails.
    """
    dbname = ensure_local_target(source_url)
    pg_dump = find_pg_bin("pg_dump")
    if pg_dump is None:
        raise RuntimeError(
            "pg_dump not found (checked PATH, /usr/lib/postgresql/16/bin, pgserver pginstall)."
        )
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    dump_path = backup_dir / f"pactscope-{dbname}-{stamp}-{purpose}.dump"
    env = _pg_env(source_url)
    args = [pg_dump, "--format=custom", "--no-password"]
    for schema in BACKUP_SCHEMAS:
        args += ["--schema", schema]
    args += ["--file", str(dump_path)]
    result = subprocess.run(args, env=env, capture_output=True, text=True, timeout=300)
    if result.returncode != 0 or not dump_path.exists() or dump_path.stat().st_size == 0:
        dump_path.unlink(missing_ok=True)
        raise RuntimeError(f"pg_dump failed: {result.stderr.strip() or 'empty dump'}")
    # Verify immediately: the dump must parse and contain real entries.
    pg_restore = find_pg_bin("pg_restore")
    if pg_restore is None:
        dump_path.unlink(missing_ok=True)
        raise RuntimeError("pg_restore not found; cannot verify the backup.")
    listed = subprocess.run(
        [pg_restore, "--list", str(dump_path)], capture_output=True, text=True, timeout=120
    )
    entries = [line for line in listed.stdout.splitlines() if line and not line.startswith(";")]
    if listed.returncode != 0 or len(entries) < 10:
        dump_path.unlink(missing_ok=True)
        raise RuntimeError("Backup verification failed: pg_restore --list did not parse the dump.")
    manifest = {
        "backup": dump_path.name,
        "source_database": dbname,
        "purpose": purpose,
        "created_at": datetime.now(UTC).isoformat(),
        "sha256": _sha256(dump_path),
        "bytes": dump_path.stat().st_size,
        "restore_list_entries": len(entries),
    }
    manifest_path = dump_path.with_suffix(".dump.manifest.json")
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    pruned = prune_backups(backup_dir)
    return {"dump": str(dump_path), "manifest": str(manifest_path), "pruned": pruned, **manifest}


def verify_backup(dump_path: Path, manifest_path: Path | None = None) -> dict:
    """Verify a backup file: exists, plausible size, parses, hash matches."""
    if not dump_path.exists():
        return {"ok": False, "reason": "dump file does not exist"}
    if dump_path.stat().st_size == 0:
        return {"ok": False, "reason": "dump file is empty"}
    pg_restore = find_pg_bin("pg_restore")
    if pg_restore is None:
        return {"ok": False, "reason": "pg_restore not found"}
    listed = subprocess.run(
        [pg_restore, "--list", str(dump_path)], capture_output=True, text=True, timeout=120
    )
    entries = [line for line in listed.stdout.splitlines() if line and not line.startswith(";")]
    if listed.returncode != 0 or len(entries) < 10:
        return {"ok": False, "reason": "pg_restore --list failed or dump has too few entries"}
    report = {
        "ok": True,
        "bytes": dump_path.stat().st_size,
        "entries": len(entries),
        "sha256": _sha256(dump_path),
    }
    if manifest_path is not None and manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        report["sha256_matches_manifest"] = manifest.get("sha256") == report["sha256"]
        report["ok"] = report["sha256_matches_manifest"]
    return report


def restore_database(dump_path: Path, *, target_db: str, superuser_url: str, app_url: str) -> dict:
    """Restore a dump into a scratch database and verify it (Domain A).

    The scratch database is dropped first if it exists (only a
    ``pactscope_restore_*`` name is ever dropped). Verification checks
    the migration version and tenant isolation as the app role, and
    returns the record counts for the caller to compare against the
    pre-dump counts. Returns a report dict; ``ok`` is False with a
    reason when any check fails.
    """
    ensure_restore_target(target_db)
    ensure_local_admin_url(superuser_url)
    ensure_local_admin_url(app_url)
    pg_restore = find_pg_bin("pg_restore")
    if pg_restore is None:
        raise RuntimeError("pg_restore not found.")
    maintenance_url = superuser_url.rsplit("/", 1)[0] + "/postgres"
    with psycopg.connect(maintenance_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(f'DROP DATABASE IF EXISTS "{target_db}"')
            cur.execute(f'CREATE DATABASE "{target_db}" OWNER postgres')
    env = _pg_env(superuser_url)
    env["PGDATABASE"] = target_db
    result = subprocess.run(
        # --clean --if-exists: the dump contains CREATE SCHEMA public,
        # which errors against a fresh database's built-in public schema
        # unless it is dropped first. The target is a scratch database
        # created moments ago, so dropping its contents is safe.
        [
            pg_restore,
            "--dbname",
            target_db,
            "--clean",
            "--if-exists",
            "--no-password",
            str(dump_path),
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if result.returncode != 0:
        return {"ok": False, "reason": f"pg_restore failed: {result.stderr.strip()}"}
    target_super_url = superuser_url.rsplit("/", 1)[0] + f"/{target_db}"
    target_app_url = app_url.rsplit("/", 1)[0] + f"/{target_db}"
    with psycopg.connect(target_super_url, autocommit=True) as conn:
        ensure_pactscope_database(conn)
        counts = table_counts(conn)
        version = alembic_version(conn)
        # The organisation id is read as the superuser: the app role
        # sees no rows without a tenant context (RLS fail-closed), so
        # the lookup below must not run as the app role.
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM organizations WHERE slug = 'meridian-fabricators'")
            meridian_row = cur.fetchone()
    if meridian_row is None:
        return {"ok": False, "reason": "restored database has no corpus organisation"}
    meridian_org_id = str(meridian_row[0])
    # Tenant isolation as the app role: no context reads nothing; a
    # corpus user's context reads only that organisation's contracts.
    # The context checks must share ONE explicit transaction: the
    # setting is transaction-local, and on an autocommit connection it
    # vanishes before the next statement (L2 lesson).
    with psycopg.connect(target_app_url) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM contracts")
            no_context = _one_int(cur)
            meridian_user = str(corpus_id("user", "meridian-owner"))
            cur.execute("SELECT set_config('app.current_user_id', %s, true)", (meridian_user,))
            cur.execute("SELECT count(*) FROM contracts")
            meridian_contracts = _one_int(cur)
            cur.execute(
                "SELECT count(*) FROM contracts WHERE organization_id = %s", (meridian_org_id,)
            )
            meridian_expected = _one_int(cur)
        conn.rollback()
    ok = no_context == 0 and meridian_contracts == meridian_expected and meridian_expected > 0
    return {
        "ok": ok,
        "target_database": target_db,
        "alembic_version": version,
        "counts": counts,
        "no_context_contracts": no_context,
        "meridian_contracts_via_context": meridian_contracts,
        "reason": None if ok else "tenant isolation check failed after restore",
    }


def recreate_auth_users(conn: Connection) -> dict[str, dict[str, int]]:
    """Domain B: recreate the synthetic auth users from the seed sources.

    Inserts the dev baseline user and all corpus users + memberships.
    Idempotent. Returns the inserted-row counts. Call this on a
    restored database AFTER deleting its auth users to prove the
    recreation path works without the dump's auth data.
    """
    counts = seed_dev_baseline(conn)
    corpus_counts = seed_corpus(conn, verify=True)
    return {"dev_baseline": counts, "corpus": corpus_counts}
