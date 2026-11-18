#!/usr/bin/env python3
"""Storage sweep — dry-run orphan report (Phase M1, docs/m1/02 §7).

Lists stored objects with no matching ``document_versions`` row and
temp files older than 1 hour, so leftovers are visible even if a code
path misses one. The sweep NEVER deletes on its own; deletion is a
manual, reviewed action.

Usage (from the repo root)::

    backend/.venv/bin/python scripts/storage-sweep.py [--db pactscope_dev]

LOCAL ONLY. Refuses to run unless ``APP_ENV=local`` and the target is
a PactScope database (name pattern + live schema-marker probe). It can
never touch PayableFix or CaseThread.
"""

import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import psycopg  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.seed.guards import GuardError, ensure_local_target  # noqa: E402
from app.services.storage import LocalFilesystemStorage  # noqa: E402

STALE_TMP_SECONDS = 3600


def load_env() -> dict[str, str]:
    env: dict[str, str] = dict(os.environ)
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                env.setdefault(key.strip(), value.strip())
    return env


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="pactscope_dev")
    args = parser.parse_args()

    env = load_env()
    if env.get("APP_ENV") != "local":
        print("storage-sweep.py refuses to run: APP_ENV is not 'local'.", file=sys.stderr)
        return 1
    super_url = env.get("DATABASE_URL_SUPERUSER", "")
    if not super_url:
        print("storage-sweep.py needs DATABASE_URL_SUPERUSER in .env.", file=sys.stderr)
        return 1
    target = super_url.replace("postgresql+psycopg://", "postgresql://")
    target = target.rsplit("/", 1)[0] + f"/{args.db}"
    try:
        ensure_local_target(target)
    except GuardError as exc:
        print(f"storage-sweep.py refuses to run: {exc}", file=sys.stderr)
        return 1

    settings = get_settings()
    storage = LocalFilesystemStorage(settings.storage_local_root)
    stored_keys = set(storage.list_keys())
    with psycopg.connect(target) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT storage_object_key FROM document_versions")
            known_keys = {row[0] for row in cur.fetchall()}
    orphans = sorted(stored_keys - known_keys)
    stale_tmp = storage.list_stale_tmp(STALE_TMP_SECONDS)
    print(f"Storage sweep (dry run, nothing deleted) on {args.db}:")
    print(f"  stored objects: {len(stored_keys)}")
    print(f"  orphan objects (no document_versions row): {len(orphans)}")
    for key in orphans:
        print(f"    orphan: {key}")
    print(f"  stale temp files (>1h old): {len(stale_tmp)}")
    for name in stale_tmp:
        print(f"    stale tmp: {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
