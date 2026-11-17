#!/usr/bin/env bash
# Initialise the PactScope local PostgreSQL 16 cluster.
#
# Creates a COMPLETELY SEPARATE cluster from PayableFix (which lives in
# ~/workspace/ap-invoice-exception-agent/.pgdata on port 5432) and from the
# unused Debian default cluster in /var/lib/postgresql (ephemeral: wiped
# on VM replacement). This cluster:
#   data directory: <repo>/.pgdata   (home persists across VM replacements)
#   port:           5433
#   databases:      pactscope_dev, pactscope_test
#   app role:       pactscope_app (least privilege, never a superuser)
#
# Idempotent: safe to re-run. It never touches any other cluster.
# Passwords are generated at runtime and written only to .env (gitignored,
# mode 600). This script contains no credential.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
PGDATA="$ROOT/.pgdata"
PGBIN="/usr/lib/postgresql/16/bin"
PORT=5433

# The postgres OS user must be able to traverse the repo path.
chmod 711 /home/hatch "$ROOT" 2>/dev/null || true

# Generate the local .env if it does not exist yet (never overwrite).
if [ ! -f "$ROOT/.env" ]; then
  APP_PW="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
  SUPER_PW="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
  JWT_SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
  {
    echo "APP_ENV=local"
    echo "DATABASE_URL=postgresql+psycopg://pactscope_app:${APP_PW}@127.0.0.1:${PORT}/pactscope_dev"
    echo "DATABASE_URL_TEST=postgresql+psycopg://pactscope_app:${APP_PW}@127.0.0.1:${PORT}/pactscope_test"
    echo "DATABASE_URL_SUPERUSER=postgresql+psycopg://postgres:${SUPER_PW}@127.0.0.1:${PORT}/postgres"
    echo "LOCAL_AUTH_JWT_SECRET=${JWT_SECRET}"
    echo "API_BASE_URL=http://127.0.0.1:8000"
  } > "$ROOT/.env"
  chmod 600 "$ROOT/.env"
  echo "Created .env with generated local-only credentials (gitignored)."
fi

# shellcheck disable=SC1091
set -a; . "$ROOT/.env"; set +a
APP_PW="${DATABASE_URL#*pactscope_app:}"
APP_PW="${APP_PW%%@*}"
SUPER_PW="${DATABASE_URL_SUPERUSER#*postgres:}"
SUPER_PW="${SUPER_PW%%@*}"

if [ ! -f "$PGDATA/PG_VERSION" ]; then
  echo "Initialising new PostgreSQL 16 cluster in $PGDATA (port $PORT)..."
  sudo -u postgres "$PGBIN/initdb" -D "$PGDATA" -U postgres \
    --auth-local=trust --auth-host=scram-sha-256 >/dev/null
  cat >> "$PGDATA/postgresql.conf" <<EOF

# PactScope local cluster (M0) — separate from PayableFix (port 5432).
port = $PORT
listen_addresses = '127.0.0.1'
unix_socket_directories = '$PGDATA/sockets'
EOF
  mkdir -p "$PGDATA/sockets"
  chown postgres:postgres "$PGDATA/sockets"
fi

bash "$ROOT/scripts/db-start.sh"

echo "PactScope cluster ready on port $PORT."
