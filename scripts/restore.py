#!/usr/bin/env python3
"""Run the local backup/restore drill (Phase L3, Domains A/B/C).

Restores a backup dump into a scratch database and verifies each
recovery domain separately:

- Domain A — application database: restore + schema/migration/counts/
  tenant-isolation verification.
- Domain B — local authentication: delete the restored copy's auth
  users, recreate them from the seed sources, verify a recreated user
  can authenticate and sees only its own organisation's records.
- Domain C — local synthetic files: verify the corpus fixtures against
  the manifest by SHA-256; report missing or corrupted files.

Usage (from the repo root)::

    backend/.venv/bin/python scripts/restore.py --dump backups/<file>.dump \\
        --target pactscope_restore_drill [--domain a|b|c|all]

LOCAL ONLY. The target must be a ``pactscope_restore_*`` scratch
database. Refuses any other target. No credential appears in the
report.
"""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import psycopg  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.seed.backup import recreate_auth_users, restore_database, verify_backup  # noqa: E402
from app.seed.corpus import corpus_id, verify_fixtures  # noqa: E402
from app.seed.guards import GuardError  # noqa: E402
from app.auth.dependencies import get_current_user  # noqa: E402
from app.auth.local import issue_dev_token  # noqa: E402


def load_env() -> dict[str, str]:
    env: dict[str, str] = dict(os.environ)
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            env.setdefault(key.strip(), value.strip())
    # Export into the process environment: issue_dev_token reads the
    # settings from os.environ (APP_ENV, LOCAL_AUTH_JWT_SECRET).
    for key, value in env.items():
        os.environ.setdefault(key, value)
    return env


def _urls(env: dict[str, str]) -> tuple[str, str]:
    super_url = env.get("DATABASE_URL_SUPERUSER", "").replace("postgresql+psycopg://", "postgresql://")
    app_url = env.get("DATABASE_URL", "").replace("postgresql+psycopg://", "postgresql://")
    if not super_url or not app_url:
        raise RuntimeError("restore.py needs DATABASE_URL_SUPERUSER and DATABASE_URL in .env.")
    return super_url, app_url


def _domain_b(target_db: str, super_url: str, app_url: str) -> dict:
    """Delete the restored copy's auth users, recreate them, verify auth."""
    target_super_url = super_url.rsplit("/", 1)[0] + f"/{target_db}"
    target_app_url = app_url.rsplit("/", 1)[0] + f"/{target_db}"
    with psycopg.connect(target_super_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM auth.users")
            before = cur.fetchone()[0]
            # Simulate the hosted boundary: Auth is not in the dump, so
            # the restored copy loses its users entirely.
            cur.execute("DELETE FROM audit_events")
            cur.execute("DELETE FROM document_pages")
            cur.execute("DELETE FROM document_versions")
            cur.execute("DELETE FROM contracts")
            cur.execute("DELETE FROM organization_members")
            cur.execute("DELETE FROM organizations")
            cur.execute("DELETE FROM auth.users")
        recreated = recreate_auth_users(conn)
    # A recreated user authenticates and sees only its own organisation.
    engine = create_engine(target_app_url)
    session = sessionmaker(bind=engine)()
    try:
        user_id = corpus_id("user", "meridian-owner")
        token = issue_dev_token(user_id, "synthetic-operator-a@example.invalid")
        current = get_current_user(f"Bearer {token}", db=session)
        org_ids = [str(o) for o in current.organization_ids]
        from app.repositories.contracts import list_contracts

        contracts = list_contracts(session, user_id)
        visible_orgs = {str(c.organization_id) for c in contracts}
    finally:
        session.close()
        engine.dispose()
    meridian_org = str(corpus_id("org", "meridian"))
    ok = (
        before > 0
        and org_ids == [meridian_org]
        and visible_orgs == {meridian_org}
        and len(contracts) == 1
    )
    return {
        "ok": ok,
        "users_before_delete": before,
        "recreated": recreated,
        "authenticated_user_orgs": org_ids,
        "contracts_visible_to_recreated_user": len(contracts),
        "reason": None if ok else "recreated user did not authenticate or saw the wrong records",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dump", required=True)
    parser.add_argument("--target", default="pactscope_restore_drill")
    parser.add_argument("--domain", choices=["a", "b", "c", "all"], default="all")
    args = parser.parse_args()

    env = load_env()
    if env.get("APP_ENV") != "local":
        print("restore.py refuses to run: APP_ENV is not 'local'.", file=sys.stderr)
        return 1
    dump_path = Path(args.dump)
    manifest_path = dump_path.with_suffix(".dump.manifest.json")
    report: dict = {}
    try:
        super_url, app_url = _urls(env)
        if args.domain in ("a", "all"):
            backup_check = verify_backup(dump_path, manifest_path if manifest_path.exists() else None)
            report["domain_a_backup_check"] = backup_check
            if not backup_check["ok"]:
                print(f"Domain A FAILED: backup verification: {backup_check}", file=sys.stderr)
                return 1
            report["domain_a"] = restore_database(
                dump_path, target_db=args.target, superuser_url=super_url, app_url=app_url
            )
            if not report["domain_a"]["ok"]:
                print(f"Domain A FAILED: {report['domain_a']}", file=sys.stderr)
                return 1
        if args.domain in ("b", "all"):
            report["domain_b"] = _domain_b(args.target, super_url, app_url)
            if not report["domain_b"]["ok"]:
                print(f"Domain B FAILED: {report['domain_b']}", file=sys.stderr)
                return 1
        if args.domain in ("c", "all"):
            fixtures = verify_fixtures()
            report["domain_c"] = {
                "ok": not fixtures["missing"] and not fixtures["corrupted"],
                "checked": fixtures["checked"],
                "missing": fixtures["missing"],
                "corrupted": fixtures["corrupted"],
            }
            if not report["domain_c"]["ok"]:
                print(f"Domain C FAILED: {report['domain_c']}", file=sys.stderr)
                return 1
    except (GuardError, RuntimeError) as exc:
        print(f"restore.py failed: {exc}", file=sys.stderr)
        return 1

    for key, value in report.items():
        print(f"{key}: {value}")
    print("Restore drill PASSED for the requested domains.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
