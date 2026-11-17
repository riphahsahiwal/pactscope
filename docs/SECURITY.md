# PactScope — Security Notes

Local-development security posture for M0, the credential rotation of
2026-11-17, and the trust boundary around the tenant context. This
document records decisions and verified facts. It contains no secret
values.

## 1. Credential storage and rotation

- Local credentials live in exactly one place: the repository-root
  `.env` (mode `0600`, gitignored — `.gitignore` line 2). The only
  tracked env files are `.env.example` and `web/.env.example`, which
  contain `CHANGE_ME` placeholders. No credential exists in git
  history, in any other file, or in any log.
- The cluster superuser (`postgres`) and the application role
  (`pactscope_app`) have separate passwords. Both were rotated on
  2026-11-17 after the superuser password appeared once in tool
  output during M0 seed debugging (never in a file or commit). The
  rotation is recorded in the M0 completion report addendum; the old
  passwords are invalid for both roles and were verified rejected.
- Rotation is done by `scripts/rotate-credentials.py`
  (run: `backend/.venv/bin/python scripts/rotate-credentials.py`).
  It never prints a credential value: stdout carries only role names
  and pass/fail check results. It updates the roles first, verifies
  new logins work and old logins are rejected, and only then replaces
  `.env` atomically; on any failure it rolls the roles back and leaves
  `.env` untouched. It refuses to run unless `APP_ENV=local`.
- `scripts/db-start.sh` applies passwords from a `0600` temporary SQL
  file in the cluster socket directory (readable by the `postgres` OS
  user), never on a `psql -c` command line, so passwords never appear
  in process listings. The file is removed on exit. `db-reset.sh`
  passes the superuser password via the `PGPASSWORD` environment
  variable (not argv) and unsets it immediately after use.
- The local JWT secret (`LOCAL_AUTH_JWT_SECRET`) was not exposed and
  was not rotated. It is a local-only value; see §4.

## 2. Least-privilege database role

Verified 2026-11-17 on both `pactscope_dev` and `pactscope_test`
(`pg_roles`, `information_schema.role_table_grants`):

| Role | superuser | create role | create db | login | BYPASSRLS |
|---|---|---|---|---|---|
| `postgres` (cluster owner) | yes | yes | yes | yes | yes |
| `pactscope_app` | no | no | no | yes | no |

- `pactscope_app` holds only `SELECT, INSERT, UPDATE, DELETE` on the
  six foundation tables, `SELECT` on `auth.users`, and `USAGE, SELECT`
  on sequences. It owns no table, so RLS applies to it. It has no DDL
  privilege (verified: `CREATE TABLE` as the app role is denied).
- The application server connects only as `pactscope_app`. Migrations
  and seeding connect as the superuser. Nothing else connects.
- Regression tests: `backend/tests/integration/test_security_hardening.py`
  asserts the role flags, the `is_member` grant (§3), and the denied
  `CREATE TABLE`.

## 3. The SECURITY DEFINER membership helper — review

`private.is_member(org_id)` (migration 004; moved from `auth.is_member`
in Phase L1) exists because migration 001's policies queried
`organization_members` from inside a policy on `organization_members`
itself, which PostgreSQL rejects as infinite recursion. The helper
lives in the controlled `private` schema because migration 002's
`auth.is_member` cannot be created on hosted Supabase (writes to the
`auth` schema are blocked, and a custom role cannot execute
`auth.uid()` directly there). Review findings (2026-11-17, updated
Phase L1):

- **Owner:** `postgres` (superuser). **Volatility:** `STABLE`.
  **Search path:** pinned to `''` (`SET search_path = ''`), and every
  table reference is schema-qualified (`public.organization_members`),
  so the function cannot be hijacked by a malicious `search_path` or
  a shadow table.
- **Body:** a single fixed `SELECT EXISTS (...)` with a bound UUID
  parameter. No dynamic SQL, no string concatenation, no injection
  surface beyond the UUID type itself.
- **What it can do:** it reads `organization_members` bypassing RLS,
  but only to answer whether *the caller's own* user id
  (`auth.uid()`) is a member of the given organisation. It returns a
  boolean, never rows.
- **Why the policies work (corrected mechanism, Phase L1):** RLS
  policy expressions are evaluated with the privileges of the user
  running the query — the querying role, not the table owner
  (PostgreSQL documentation, Row Security Policies; migration 003's
  docstring already stated this). The policies work because they call
  a `SECURITY DEFINER` function owned by `postgres`: the function body
  — including the `auth.uid()` call inside it — executes as its owner,
  who holds `USAGE` on the `auth` schema. The querying role needs only
  `EXECUTE` on the helper, which is why the grant below is
  load-bearing for RLS itself, not just hygiene. A policy calling
  `auth.uid()` directly would fail on hosted with 42501; after
  migration 004 no policy does (all ten call `private.is_member`).
- **Execute grant (migration 003, carried to `private` by 004):**
  `REVOKE ALL ... FROM PUBLIC; GRANT EXECUTE ... TO pactscope_app`.
  Before 003 the default PUBLIC grant applied; the practical exposure
  was small (the oracle only answers about the caller's own
  membership, and organisation ids are unguessable UUIDs), but least
  privilege requires the restriction. The same grant now applies to
  `private.is_member` and to the `private.current_user_id()` wrapper.
- **`private.current_user_id()` (migration 004):** a `SECURITY
  DEFINER`, `postgres`-owned wrapper returning `auth.uid()` — the
  identity read-back path for the application role on hosted, where
  the role cannot call `auth.uid()` directly. Locally it returns the
  stub's value; on hosted it returns Supabase's verified JWT subject.
- **`auth.uid()` is deliberately not restricted.** It is
  invoker-rights (not SECURITY DEFINER), returns only the caller's
  own transaction setting, and is invoked implicitly by policies for
  whichever role queries a protected table.

## 4. Trust boundary: `app.current_user_id`

How the tenant identity reaches the database, and what prevents
spoofing.

### Local (M0) chain — verified in code and tests

1. The client sends only a `Bearer` token. It never sends a user id,
   organisation id, or role; those values are never read from the
   request body, query, or headers.
2. `get_current_user` (`backend/app/auth/dependencies.py`) verifies
   the token with `verify_token` (`backend/app/auth/local.py`):
   HS256 signature against `LOCAL_AUTH_JWT_SECRET`, issuer
   `pactscope-local-dev`, 60-minute expiry, `sub`/`email`/`exp`/`iss`
   all required, `sub` must be a UUID. Tampered, wrong-secret, expired,
   and unknown-user tokens are all rejected with 401 (unit-tested).
3. The `user_id` is then confirmed to exist in `auth.users`, and the
   caller's memberships are read from `organization_members`
   server-side. The resulting `CurrentUser` is frozen (immutable).
4. Service code calls `set_tenant_context(db, user.user_id)`, which
   runs `SELECT set_config('app.current_user_id', :uid, true)` — the
   third argument makes the setting **transaction-local**: it lives
   only for the current request transaction and never leaks between
   requests or pooled connections.
5. RLS policies read the setting through `private.is_member()`, which
   calls `auth.uid()` inside its SECURITY DEFINER body. When the
   setting is absent, `auth.uid()` is `NULL` and every policy returns
   no rows — fail closed (integration-tested).
6. Repository queries additionally join `organization_members` on the
   same `user_id` (defence in depth); RLS is the enforcement layer,
   not the join.

### What would have to go wrong to spoof a tenant

- An attacker would need a valid token for the victim's user id, which
  requires the JWT secret (local-only, never committed, never logged)
  or a vulnerability in the token verification above — none is known.
- Direct database access bypasses the API entirely: anyone who can
  connect as `pactscope_app` can call `set_config` themselves. That
  is why the database port (`5433`) binds only to `127.0.0.1`, the app
  role password is a generated secret in the `0600` `.env`, and the
  cluster is never exposed to a network. In local development the
  database is trusted infrastructure, not a security boundary; the
  boundary is the API's token verification.
- `require_organization_member` (404, not 403, to avoid disclosing
  existence) exists for future per-organisation endpoints; it is not
  called anywhere in M0.

### Hosted environment (Gate 2 — deferred, not authorised)

When Supabase Auth replaces the local stub, the design must change
in these specific ways; the local pattern must not be carried over
unchanged:

- The local JWT stub (`backend/app/auth/local.py`) is deleted or
  disabled by an environment gate, never left reachable. Token
  issuance is refused outside `APP_ENV=local` already; in hosted
  mode the module must not be importable by request paths at all.
- The user id must come from Supabase Auth's verified JWT, via
  PostgreSQL's `auth.uid()` (which reads `request.jwt.claims`),
  not from a backend-set `app.current_user_id` setting. A setting
  that any database session can write is not a trust boundary once
  the database is reachable from hosted services. The backend reads
  the identity back through the `private.current_user_id()` wrapper
  (migration 004) — the app role cannot call `auth.uid()` directly
  on hosted (42501) — and the JWT signature and claims are verified
  before any database request context is set.
- The application must connect through the Supabase connection
  pooler as a least-privilege role, and the database must never be
  directly reachable from the public internet. RLS policies must be
  re-verified against the Supabase `auth.uid()` implementation
  before any hosted data is used. No policy may call `auth.uid()`
  directly; every policy goes through `private.is_member`.
- The `auth.users` stub table and the local `auth.uid()` function are
  replaced by Supabase Auth's own `auth` schema; migration 001's
  local definitions are a documented deviation, not the hosted design.
  Migration 001's stub block is guarded: on a Supabase-managed
  database it is skipped (Phase L1), and migration 002's whole
  upgrade is skipped there as well — the policies are re-pointed by
  migration 004 in the same `upgrade head` run.

## 5. Known limitation (M0, not a vulnerability)

`get_current_user` loads the caller's memberships *before* the tenant
context is set for the request, so the `organization_members` query
runs with `auth.uid()` still `NULL` and returns no rows: in M0,
`CurrentUser.organization_ids` is always empty. Authorisation in M0
does not depend on it — it rests on RLS plus the repository membership
join — and `require_organization_member` is unused, so nothing is
incorrectly permitted. In Gate 2 the membership load must happen
after the tenant context is established (or be derived from the
Supabase JWT claims), and this note must be closed with a test that
`organization_ids` is populated.

## 6. Local authentication stub — retention rule

`backend/app/auth/local.py` is strictly local development. It issues
short-lived (60-minute) tokens only for users that exist in the local
`auth.users` stub, only when `APP_ENV=local` and a secret is set, and
tokens are never logged. It must be replaced by Supabase Auth in
Gate 2 (see §4) and must never be used against any hosted database.
