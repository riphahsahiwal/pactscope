#!/usr/bin/env bash
# Stop the PactScope local PostgreSQL cluster (port 5433) only.
# Does not touch the PayableFix cluster (port 5432) or any other cluster.
set -euo pipefail
cd "$(dirname "$0")/.."
PGDATA="$PWD/.pgdata"
PGBIN="/usr/lib/postgresql/16/bin"
if [ -f "$PGDATA/postmaster.pid" ]; then
  sudo -u postgres "$PGBIN/pg_ctl" -D "$PGDATA" -m fast stop
  echo "PactScope PostgreSQL stopped."
else
  echo "PactScope PostgreSQL is not running."
fi
