#!/usr/bin/env bash
# Playwright preflight (M3C-16): fail-fast readiness + quota check.
#
# Checks, in order: the PactScope cluster is up on :5433, the three
# corpus operator users are seeded, the API answers /api/v1/health on
# :8001, and each corpus user has enough upload-quota headroom left
# for one full Playwright run. Prints a per-user used/remaining table
# and the time the next quota slot frees, then exits 0 (GO) or 1
# (NO-GO with the reason). Read-only: it never uploads, never seeds,
# never changes a limit, and never touches another project's cluster.
#
# Per-run upload need (measured 2026-11-23 from web/e2e/*.spec.ts,
# accepted uploads only — rejected/aborted uploads create no row):
#   A synthetic-operator-a  10  (clause 2 + risk 2 + segment 2 +
#                                 upload-viewer 3 + segmentation-quality 1)
#   B synthetic-operator-b   7  (clause 1 + risk 3 + segment 2 +
#                                 upload-viewer 1)
#   C synthetic-operator-c   8  (clause 2 + risk 2 + segment 2 +
#                                 upload-viewer 2)
# Total 25 accepted uploads per run against a 30/hour budget (3 users
# x 10/hour). Two back-to-back runs need ~50, so they CANNOT both pass
# without waiting for the first run's uploads to age out of the
# one-hour window — see docs/m3/F19-M3C16-E2E-RELIABILITY.md. This
# script reports that honestly instead of letting the second run 429
# mid-suite.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"

# Per-run accepted-upload need per corpus user (see header).
NEED_A=10
NEED_B=7
NEED_C=8
CAP=10

fail() { echo "NO-GO: $*" >&2; exit 1; }

# --- 1. PostgreSQL binaries + cluster ------------------------------------
if command -v pg_isready >/dev/null 2>&1; then
  PG_ISREADY="$(command -v pg_isready)"
elif [ -x /usr/lib/postgresql/16/bin/pg_isready ]; then
  PG_ISREADY=/usr/lib/postgresql/16/bin/pg_isready
elif [ -x "$HOME/.local/lib/python3.12/site-packages/pgserver/pginstall/bin/pg_isready" ]; then
  PG_ISREADY="$HOME/.local/lib/python3.12/site-packages/pgserver/pginstall/bin/pg_isready"
else
  fail "no pg_isready found (PATH, /usr/lib/postgresql/16/bin, pgserver fallback). Run scripts/db-start.sh after reinstalling PostgreSQL 16."
fi
"$PG_ISREADY" -h 127.0.0.1 -p 5433 >/dev/null 2>&1 \
  || fail "PactScope cluster is not up on 127.0.0.1:5433. Run scripts/db-start.sh first."

# --- 2. Credentials + psql -------------------------------------------------
[ -f "$ROOT/.env" ] || fail "no $ROOT/.env; the preflight needs DATABASE_URL_SUPERUSER from it."
# shellcheck disable=SC1091
set -a; . "$ROOT/.env"; set +a
if command -v psql >/dev/null 2>&1; then
  PSQL="$(command -v psql)"
elif [ -x /usr/lib/postgresql/16/bin/psql ]; then
  PSQL=/usr/lib/postgresql/16/bin/psql
elif [ -x "$HOME/.local/lib/python3.12/site-packages/pgserver/pginstall/bin/psql" ]; then
  PSQL="$HOME/.local/lib/python3.12/site-packages/pgserver/pginstall/bin/psql"
else
  fail "no psql found (PATH, /usr/lib/postgresql/16/bin, pgserver fallback)."
fi
# Strip +psycopg: psql does not accept the SQLAlchemy scheme. The
# superuser URL points at the postgres maintenance DB; swap the
# database name to pactscope_dev (same pattern as scripts/db-migrate.sh).
SUPER_URL="${DATABASE_URL_SUPERUSER//postgresql+psycopg/postgresql}"
SUPER_URL="${SUPER_URL%/*}/pactscope_dev"

# --- 3. Seed state: the three corpus operators exist in auth.users --------
SEED_OK="$("$PSQL" "$SUPER_URL" -t -A -c \
  "SELECT count(*) FROM auth.users WHERE email IN \
   ('synthetic-operator-a@example.invalid', \
    'synthetic-operator-b@example.invalid', \
    'synthetic-operator-c@example.invalid');" 2>/dev/null)" \
  || fail "cannot query auth.users; is the dev database seeded (scripts/seed.py)?"
[ "$SEED_OK" = "3" ] \
  || fail "only $SEED_OK/3 corpus operator users seeded; run scripts/seed.py first."

# --- 4. API liveness ---------------------------------------------------------
API_HEALTH="$(curl -s -m 5 -o /dev/null -w '%{http_code}' http://127.0.0.1:8001/api/v1/health 2>/dev/null || echo 000)"
[ "$API_HEALTH" = "200" ] \
  || fail "API does not answer /api/v1/health on :8001 (HTTP $API_HEALTH). Start it: make dev-api (backend uvicorn on :8001)."

# --- 5. Quota headroom -------------------------------------------------------
# Uploaded versions in the last hour per corpus user. The query runs
# as the superuser on purpose: the app role is RLS-scoped and sees 0
# rows without app.current_user_id set, which would falsely report a
# clear window. User ids are the deterministic seed ids (uuid5 over
# pactscope-corpus:user:<key>).
read -r USED_A USED_B USED_C OLDEST_A OLDEST_B OLDEST_C <<EOF
$("$PSQL" "$SUPER_URL" -t -A -F ' ' -c "
SELECT
  (SELECT count(*) FROM document_versions WHERE created_by = (SELECT id FROM auth.users WHERE email = 'synthetic-operator-a@example.invalid') AND created_at >= now() - interval '1 hour'),
  (SELECT count(*) FROM document_versions WHERE created_by = (SELECT id FROM auth.users WHERE email = 'synthetic-operator-b@example.invalid') AND created_at >= now() - interval '1 hour'),
  (SELECT count(*) FROM document_versions WHERE created_by = (SELECT id FROM auth.users WHERE email = 'synthetic-operator-c@example.invalid') AND created_at >= now() - interval '1 hour'),
  (SELECT coalesce(to_char(min(created_at), 'HH24:MI:SS'), '-') FROM document_versions WHERE created_by = (SELECT id FROM auth.users WHERE email = 'synthetic-operator-a@example.invalid') AND created_at >= now() - interval '1 hour'),
  (SELECT coalesce(to_char(min(created_at), 'HH24:MI:SS'), '-') FROM document_versions WHERE created_by = (SELECT id FROM auth.users WHERE email = 'synthetic-operator-b@example.invalid') AND created_at >= now() - interval '1 hour'),
  (SELECT coalesce(to_char(min(created_at), 'HH24:MI:SS'), '-') FROM document_versions WHERE created_by = (SELECT id FROM auth.users WHERE email = 'synthetic-operator-c@example.invalid') AND created_at >= now() - interval '1 hour');")
EOF

printf '%-12s %6s %9s %9s %12s\n' "user" "used/10" "need" "remaining" "oldest-in-window"
for row in "A $USED_A $NEED_A $OLDEST_A" "B $USED_B $NEED_B $OLDEST_B" "C $USED_C $NEED_C $OLDEST_C"; do
  # shellcheck disable=SC2086
  set -- $row
  printf '%-12s %6s %9s %9s %12s\n' "$1" "$2/10" "$3" "$((CAP - $2))" "$4"
done

GO=1
[ "$USED_A" -le $((CAP - NEED_A)) ] || { echo "user A short by $((USED_A + NEED_A - CAP)) upload(s) for a full run." >&2; GO=0; }
[ "$USED_B" -le $((CAP - NEED_B)) ] || { echo "user B short by $((USED_B + NEED_B - CAP)) upload(s) for a full run." >&2; GO=0; }
[ "$USED_C" -le $((CAP - NEED_C)) ] || { echo "user C short by $((USED_C + NEED_C - CAP)) upload(s) for a full run." >&2; GO=0; }
[ "$GO" = "1" ] || fail "quota headroom insufficient for one full run. Wait until the oldest in-window uploads age out (oldest + 1h, shown above) and re-run this script; do not raise the limit or skip the check."
echo "GO: cluster up, seed present, API healthy, quota headroom sufficient for one full run."
