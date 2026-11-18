#!/usr/bin/env python3
"""Synthetic-data retention cleanup (Phase L3).

Deletes temporary synthetic test records older than 30 days from a
PactScope database. Baseline seed fixtures (dev seed + corpus) are
always preserved.

Usage (from the repo root)::

    backend/.venv/bin/python scripts/retention.py [--db pactscope_dev] [--apply]

Without ``--apply`` this is a dry run: it reports exactly what would
be deleted and deletes nothing. With ``--apply`` it deletes.

LOCAL ONLY. Refuses to run unless ``APP_ENV=local`` and the target is
a PactScope database (name pattern + live schema-marker probe). It can
never touch PayableFix or CaseThread.
"""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import psycopg  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.seed.guards import GuardError, ensure_local_target  # noqa: E402
from app.seed.retention import RETENTION_DAYS, cleanup_old_temp_records  # noqa: E402
from app.services.storage import LocalFilesystemStorage  # noqa: E402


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
    parser.add_argument("--db", default="pactscope_dev")
    parser.add_argument("--apply", action="store_true", help="Actually delete (default is a dry run).")
    parser.add_argument("--cutoff-days", type=int, default=RETENTION_DAYS)
    args = parser.parse_args()

    env = load_env()
    if env.get("APP_ENV") != "local":
        print("retention.py refuses to run: APP_ENV is not 'local'.", file=sys.stderr)
        return 1
    super_url = env.get("DATABASE_URL_SUPERUSER", "")
    if not super_url:
        print("retention.py needs DATABASE_URL_SUPERUSER in .env.", file=sys.stderr)
        return 1
    target = super_url.replace("postgresql+psycopg://", "postgresql://")
    target = target.rsplit("/", 1)[0] + f"/{args.db}"
    try:
        ensure_local_target(target)
    except GuardError as exc:
        print(f"retention.py refuses to run: {exc}", file=sys.stderr)
        return 1
    with psycopg.connect(target) as conn:
        storage = LocalFilesystemStorage(get_settings().storage_local_root)
        report = cleanup_old_temp_records(
            conn, cutoff_days=args.cutoff_days, dry_run=not args.apply, storage=storage
        )
    mode = "APPLIED" if args.apply else "DRY RUN (nothing deleted)"
    print(f"Retention {mode} on {report['database']} (cutoff {report['cutoff']}):")
    for table, count in report["deleted"].items():
        print(f"  {table}: {count}")
    print(f"  stored objects to delete: {len(report['stored_objects_to_delete'])}")
    for key in report["stored_objects_to_delete"]:
        print(f"    stored object: {key}")
    print(f"  baseline preserved: {report['preserved_baseline']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
