#!/usr/bin/env bash
# Apply Alembic migrations to the PactScope dev database (local cluster).
# Usage: scripts/db-migrate.sh [test]  — with "test", migrates the test DB.
set -euo pipefail
cd "$(dirname "$0")/.."
bash scripts/db-start.sh >/dev/null
set -a; . ./.env; set +a
if [ "${1:-}" = "test" ]; then
  export DATABASE_URL="$DATABASE_URL_TEST"
fi
cd backend
.venv/bin/alembic upgrade head
