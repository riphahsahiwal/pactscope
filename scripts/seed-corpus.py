#!/usr/bin/env python3
"""Seed the synthetic contract corpus (Phase L3).

Usage (from the repo root)::

    backend/.venv/bin/python scripts/seed-corpus.py [generate|verify|seed] [--db pactscope_dev]

- ``generate``: materialise the fixture files + manifest from the
  corpus spec (idempotent; files are rewritten byte-identically).
- ``verify``: check every fixture file against the manifest hashes.
- ``seed`` (default): verify the fixtures, then seed the corpus into
  the target database (idempotent).

DEV/TEST ONLY. Refuses to run unless ``APP_ENV=local`` and the target
database is a PactScope database (guarded by ``app.seed.guards``).
"""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import psycopg  # noqa: E402

from app.seed.corpus import materialise_fixtures, seed_corpus, verify_fixtures  # noqa: E402
from app.seed.guards import GuardError, ensure_local_target  # noqa: E402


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
    parser.add_argument("command", nargs="?", choices=["generate", "verify", "seed"], default="seed")
    parser.add_argument("--db", default="pactscope_dev")
    args = parser.parse_args()

    if args.command == "generate":
        result = materialise_fixtures()
        print(f"Corpus fixtures materialised: {result['files_written']} files; manifest at {result['manifest']}.")
        return 0

    if args.command == "verify":
        result = verify_fixtures()
        if result["missing"] or result["corrupted"]:
            print(f"Corpus fixtures FAILED: missing={result['missing']} corrupted={result['corrupted']}", file=sys.stderr)
            return 1
        print(f"Corpus fixtures OK: {result['checked']} files verified against the manifest.")
        return 0

    env = load_env()
    if env.get("APP_ENV") != "local":
        print("seed-corpus.py refuses to run: APP_ENV is not 'local'.", file=sys.stderr)
        return 1
    super_url = env.get("DATABASE_URL_SUPERUSER", "")
    if not super_url:
        print("seed-corpus.py needs DATABASE_URL_SUPERUSER in .env.", file=sys.stderr)
        return 1
    target = super_url.replace("postgresql+psycopg://", "postgresql://")
    target = target.rsplit("/", 1)[0] + f"/{args.db}"
    try:
        ensure_local_target(target)
    except GuardError as exc:
        print(f"seed-corpus.py refuses to run: {exc}", file=sys.stderr)
        return 1
    with psycopg.connect(target, autocommit=True) as conn:
        counts = seed_corpus(conn)
    print(f"Seeded corpus into {args.db}: {counts} (idempotent — re-runs add nothing).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
