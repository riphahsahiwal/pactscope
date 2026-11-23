#!/usr/bin/env bash
# Start the PactScope local PostgreSQL cluster (port 5433) if it is not
# running, then make sure pactscope_dev / pactscope_test exist with the
# application role. Idempotent; safe to run before any DB work.
# This script touches ONLY the PactScope cluster in <repo>/.pgdata.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
PGDATA="$ROOT/.pgdata"
PORT=5433

# --- PostgreSQL binary discovery (M3C-17) ---------------------------------
# VM replacements wipe the apt binaries (/usr/lib/postgresql/16/bin) while
# .pgdata survives, so no single path may be hardcoded. Resolution order
# (same as backend/app/seed/guards.py::find_pg_bin):
#   1. PATH — only when the directory holding pg_ctl also holds
#      pg_isready and psql (a bare pg_wrapper pg_isready/psql on PATH
#      without pg_ctl does NOT count);
#   2. /usr/lib/postgresql/16/bin (apt install);
#   3. the pgserver fallback
#      ~/.local/lib/python3.12/site-packages/pgserver/pginstall/bin.
# If no location provides the full trio, exit with a diagnostic listing
# every location checked instead of failing later on a missing binary.
resolve_pg_bin() {
  local dir
  if command -v pg_ctl >/dev/null 2>&1; then
    dir="$(dirname "$(command -v pg_ctl)")"
    if [ -x "$dir/pg_isready" ] && [ -x "$dir/psql" ]; then
      printf '%s' "$dir"
      return 0
    fi
  fi
  for dir in "/usr/lib/postgresql/16/bin" \
      "$HOME/.local/lib/python3.12/site-packages/pgserver/pginstall/bin"; do
    if [ -x "$dir/pg_ctl" ] && [ -x "$dir/pg_isready" ] && [ -x "$dir/psql" ]; then
      printf '%s' "$dir"
      return 0
    fi
  done
  return 1
}

if ! PGBIN="$(resolve_pg_bin)"; then
  cat >&2 <<'EOF'
ERROR: no usable PostgreSQL 16 binaries found.
Checked, in order:
  1. PATH (pg_ctl plus pg_isready and psql in the same directory)
  2. /usr/lib/postgresql/16/bin
  3. ~/.local/lib/python3.12/site-packages/pgserver/pginstall/bin
Recovery: reinstall the apt binaries (apt-get update && apt-get install -y
postgresql-16 postgresql-16-pgvector) and re-run this script; if the
pgserver package is also gone, reinstall it (pip install --user pgserver).
The data directory was not touched.
EOF
  exit 1
fi

# --- Data-directory ownership guard (M3C-17) ------------------------------
# The postgres OS user id is VM-dependent (observed 103 on 2026-11-23;
# 999 on an earlier VM — see docs/SETUP.md §0.5). NEVER recreate the
# user with a pinned uid and NEVER hardcode 999 or 103: converge the
# data directory to the CURRENT postgres user instead. Refuse to start
# or bootstrap when the owner disagrees, and refuse a symlinked data
# directory (it could point at another project's cluster).
if [ -L "$PGDATA" ]; then
  echo "ERROR: $PGDATA is a symlink; refusing to start a cluster through it." >&2
  echo "Inspect the link target before proceeding; this script only ever starts the PactScope cluster in <repo>/.pgdata." >&2
  exit 1
fi
if [ -d "$PGDATA" ]; then
  if ! PG_UID="$(id -u postgres 2>/dev/null)"; then
    cat >&2 <<'EOF'
ERROR: the `postgres` OS user is missing (VM replacement wipes it).
Recovery: reinstall the apt binaries (apt-get update && apt-get install -y
postgresql-16 postgresql-16-pgvector) — the install recreates the user —
then re-run this script. Do NOT recreate the user with a pinned uid;
converge the data directory to the recreated user instead (see below).
EOF
    exit 1
  fi
  DATA_UID="$(stat -c %u "$PGDATA")"
  if [ "$DATA_UID" != "$PG_UID" ]; then
    cat >&2 <<EOF
ERROR: refusing to start: .pgdata is owned by uid $DATA_UID but the current
\`postgres\` OS user is uid $PG_UID (ownership diverges after a VM replacement).
Recovery (PactScope data directory ONLY — this does not touch any other
project's cluster):
  sudo chown -R postgres:postgres "$PGDATA"
  chmod 711 /home/hatch   # if pg_ctl then reports Permission denied
Then re-run this script. Never recreate the \`postgres\` user with a pinned
uid (999 or 103) to match the directory; always converge the directory to
the current user.
EOF
    exit 1
  fi
  if ! sudo -u postgres test -r "$PGDATA/PG_VERSION" 2>/dev/null; then
    cat >&2 <<EOF
ERROR: the \`postgres\` user cannot read $PGDATA/PG_VERSION.
This is usually lost traverse permission on /home/hatch (it reverts to
drwxrws---). Recovery: chmod o+x /home/hatch (traverse only, no read
permission), then re-run this script.
EOF
    exit 1
  fi
fi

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
