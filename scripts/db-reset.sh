#!/usr/bin/env bash
# Drop and recreate the PactScope dev + test databases, re-apply migrations,
# and re-seed the dev database. LOCAL ONLY. Destroys local synthetic data.
# Never run against a hosted database.
set -euo pipefail
cd "$(dirname "$0")/.."
bash scripts/db-start.sh >/dev/null
set -a; . ./.env; set +a
SUPER_PW="${DATABASE_URL_SUPERUSER#*postgres:}"
SUPER_PW="${SUPER_PW%%@*}"
export PGPASSWORD="$SUPER_PW"
PSQL="/usr/lib/postgresql/16/bin/psql -h 127.0.0.1 -p 5433 -U postgres -d postgres -v ON_ERROR_STOP=1 -q"
for db in pactscope_dev pactscope_test; do
  $PSQL -c "DROP DATABASE IF EXISTS $db;"
  $PSQL -c "CREATE DATABASE $db;"
done
unset PGPASSWORD
bash scripts/db-migrate.sh
bash scripts/db-migrate.sh test
backend/.venv/bin/python scripts/seed.py
echo "PactScope databases reset, migrated, and seeded."
