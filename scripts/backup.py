#!/usr/bin/env python3
"""Take a local PactScope database backup (Phase L3, Domain A).

Usage (from the repo root)::

    backend/.venv/bin/python scripts/backup.py --db pactscope_dev --purpose daily

Writes ``backups/pactscope-<db>-<timestamp>-<purpose>.dump`` plus a
``.manifest.json`` sidecar (SHA-256, byte size, restore-list entries),
verifies the dump immediately, and prunes backups older than 30 days
or beyond the 10 most recent.

LOCAL ONLY. Refuses unless ``APP_ENV=local`` and the source is a
PactScope database. No credential ever appears in the report or logs.
"""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.seed.backup import backup_database  # noqa: E402
from app.seed.guards import GuardError  # noqa: E402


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
    return env


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="pactscope_dev", choices=["pactscope_dev", "pactscope_test"])
    parser.add_argument("--purpose", default="manual")
    args = parser.parse_args()

    env = load_env()
    if env.get("APP_ENV") != "local":
        print("backup.py refuses to run: APP_ENV is not 'local'.", file=sys.stderr)
        return 1
    super_url = env.get("DATABASE_URL_SUPERUSER", "")
    if not super_url:
        print("backup.py needs DATABASE_URL_SUPERUSER in .env.", file=sys.stderr)
        return 1
    source_url = super_url.replace("postgresql+psycopg://", "postgresql://")
    source_url = source_url.rsplit("/", 1)[0] + f"/{args.db}"
    backup_dir = Path(__file__).resolve().parent.parent / "backups"
    try:
        report = backup_database(source_url, purpose=args.purpose, backup_dir=backup_dir)
    except (GuardError, RuntimeError) as exc:
        print(f"backup.py failed: {exc}", file=sys.stderr)
        return 1
    print(f"Backup OK: {report['dump']}")
    print(f"  sha256: {report['sha256']}")
    print(f"  bytes: {report['bytes']}  restore-list entries: {report['restore_list_entries']}")
    if report["pruned"]:
        print(f"  pruned old backups: {report['pruned']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
