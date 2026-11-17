#!/usr/bin/env bash
# Start the PactScope local PostgreSQL cluster (port 5433) if it is not
# running, then make sure pactscope_dev / pactscope_test exist with the
# application role. Idempotent; safe to run before any DB work.
# This script touches ONLY the PactScope cluster in <repo>/.pgdata.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
PGDATA="$ROOT/.pgdata"
PGBIN="/usr/lib/postgresql/16/bin"
PORT=5433

# shellcheck disable=SC1091
set -a; . "$ROOT/.env"; set +a
APP_PW="${DATABASE_URL#*pactscope_app:}"
APP_PW="${APP_PW%%@*}"
SUPER_PW="${DATABASE_URL_SUPERUSER#*postgres:}"
SUPER_PW="${SUPER_PW%%@*}"

if ! "$PGBIN/pg_isready" -h 127.0.0.1 -p "$PORT" >/dev/null 2>&1; then
  if [ ! -f "$PGDATA/PG_VERSION" ]; then
    echo "No PactScope cluster found; run scripts/db-init.sh first." >&2
    exit 1
  fi
  sudo -u postgres "$PGBIN/pg_ctl" -D "$PGDATA" -l "$PGDATA/logfile" start >/dev/null
  for _ in $(seq 1 30); do
    "$PGBIN/pg_isready" -h 127.0.0.1 -p "$PORT" >/dev/null 2>&1 && break
    sleep 1
  done
fi

# Bootstrap via the local socket as the postgres OS user (initdb used
# --auth-local=trust, so no password exists yet on a fresh cluster).
# After this block sets the passwords, TCP password auth works.
#
# SECURITY (2026-11-17 rotation hardening): passwords are applied from a
# 0600 temporary SQL file, never on a psql -c command line, so they never
# appear in process listings, shell history, or logs. The file is removed
# on exit, success or failure.
PSQL="sudo -u postgres $PGBIN/psql -h $PGDATA/sockets -p $PORT -U postgres -d postgres -v ON_ERROR_STOP=1 -q"
esc_sql() { printf '%s' "$1" | sed "s/'/''/g"; }
# The temp file must live where the postgres OS user can read it: the
# cluster socket directory (postgres-owned). $ROOT/tmp is root-owned
# 0700, so psql running as postgres could not read a file there.
SQL_FILE="$(mktemp "$PGDATA/sockets/db-start-credentials.XXXXXX.sql")"
chmod 600 "$SQL_FILE"
chown postgres:postgres "$SQL_FILE"
trap 'rm -f "$SQL_FILE"' EXIT
{
  printf "ALTER ROLE postgres PASSWORD '%s';\n" "$(esc_sql "$SUPER_PW")"
  if ! $PSQL -t -A -c "SELECT 1 FROM pg_roles WHERE rolname='pactscope_app';" | grep -q 1; then
    printf "CREATE ROLE pactscope_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '%s';\n" "$(esc_sql "$APP_PW")"
  else
    printf "ALTER ROLE pactscope_app PASSWORD '%s';\n" "$(esc_sql "$APP_PW")"
  fi
} > "$SQL_FILE"
$PSQL -f "$SQL_FILE" >/dev/null
for db in pactscope_dev pactscope_test; do
  if ! $PSQL -t -A -c "SELECT 1 FROM pg_database WHERE datname = '$db';" | grep -q 1; then
    echo "Creating database $db"
    $PSQL -c "CREATE DATABASE $db;"
  fi
  # Extensions can only be created by a superuser; do it here so the
  # least-privilege app role can use vector without superuser rights.
  sudo -u postgres "$PGBIN/psql" -h "$PGDATA/sockets" -p "$PORT" -U postgres -d "$db" -v ON_ERROR_STOP=1 -q \
    -c "CREATE EXTENSION IF NOT EXISTS vector;"
done
echo "PactScope PostgreSQL is up on port $PORT (pactscope_dev, pactscope_test)."
