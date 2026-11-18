#!/usr/bin/env python3
"""Seed the PactScope DEVELOPMENT database with synthetic data (M0).

Creates exactly one synthetic organisation, one synthetic user (member
with role ``reviewer``), and one synthetic contract *metadata* record.
No contract text is seeded.

Idempotent: safe to run repeatedly — rows are inserted with fixed UUIDs
and ``ON CONFLICT DO NOTHING``.

DEV ONLY. Refuses to run unless ``APP_ENV=local`` and the target database
is ``pactscope_dev``. Never run against a real database.

Usage (from the repo root)::

    backend/.venv/bin/python scripts/seed.py
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.seed.baseline import DEV_CONTRACT_ID, DEV_ORG_ID, seed_dev_baseline  # noqa: E402


def load_env() -> dict[str, str]:
    """Load the repo-root .env file (no third-party dependency)."""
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
    env = load_env()
    if env.get("APP_ENV") != "local":
        print("seed.py refuses to run: APP_ENV is not 'local'.", file=sys.stderr)
        return 1
    database_url = env.get("DATABASE_URL_SUPERUSER", "")
    if not database_url:
        print("seed.py needs DATABASE_URL_SUPERUSER in .env.", file=sys.stderr)
        return 1
    # The superuser URL points at /postgres; target the dev database.
    # psycopg does not accept the SQLAlchemy "postgresql+psycopg" scheme.
    target = database_url.replace("postgresql+psycopg://", "postgresql://")
    target = target.rsplit("/", 1)[0] + "/pactscope_dev"
    if "pactscope_dev" not in target:
        print("seed.py refuses to run: target is not pactscope_dev.", file=sys.stderr)
        return 1

    import psycopg

    with psycopg.connect(target, autocommit=True) as conn:
        seed_dev_baseline(conn)
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM organizations WHERE id = %s", (DEV_ORG_ID,))
            orgs = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM contracts WHERE id = %s", (DEV_CONTRACT_ID,))
            contracts = cur.fetchone()[0]
    print(
        f"Seeded pactscope_dev: {orgs} synthetic org, 1 synthetic user, "
        f"{contracts} synthetic contract (idempotent — re-runs add nothing)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
