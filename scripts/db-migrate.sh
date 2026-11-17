#!/usr/bin/env bash
# Apply Alembic migrations to a PactScope local database.
# Usage: scripts/db-migrate.sh [test]  — with "test", migrates the test DB.
# Migrations run as the postgres superuser (DDL privileges the
# least-privilege app role does not have). The application server never
# runs migrations and never uses the superuser URL.
set -euo pipefail
cd "$(dirname "$0")/.."
bash scripts/db-start.sh >/dev/null
set -a; . ./.env; set +a
if [ "${1:-}" = "test" ]; then
  TARGET_DB="pactscope_test"
else
  TARGET_DB="pactscope_dev"
fi
# Swap the database name in the superuser URL (…/postgres → …/<target>).
export DATABASE_URL="${DATABASE_URL_SUPERUSER%/postgres}/$TARGET_DB"
cd backend
.venv/bin/alembic upgrade head
