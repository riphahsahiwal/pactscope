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
   server-side. The verified user context is established with
   `set_tenant_context` FIRST (Phase L2 fix — in M0 the membership
   query ran before the context was set and always returned no rows;
   see §5, now closed). The resulting `CurrentUser` is frozen
   (immutable).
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
- The JWT verifier for hosted mode already exists and is tested
  locally (Phase L2, `backend/app/auth/supabase.py`), but it is NOT
  wired into any route yet — route wiring is a Gate 2 step. Its
  rules: issuer and JWKS URL come only from fixed settings
  (`SUPABASE_JWT_ISSUER` / `SUPABASE_JWKS_URL`), never from a token
  (`jku`/`x5u` headers are ignored; `kid` only selects among keys
  already fetched from the trusted URL); algorithm allowlist is
  exactly `{"ES256"}` — HS256, RS256, and `none` are rejected before
  any key lookup, and there is NO fallback to the local HS256 secret;
  signature, issuer, audience (`authenticated`), expiry, and a UUID
  `sub` are all verified; the JWKS document is cached for 10 minutes
  and an unknown `kid` triggers exactly one cache-busting refetch
  (key rotation), after which an unknown key fails; a JWKS fetch
  failure falls back to a still-fresh cache only, and fails closed
  with no cache; no token, key material, or claim is ever logged.
  The verifier was tested against a real local mock JWKS endpoint
  (26-test matrix, `tests/integration/test_supabase_jwt.py`) —
  including forged/tampered tokens, wrong issuer/audience, expired
  tokens, HS256/RS256/`none` rejection, unknown and revoked keys,
  rotation, unavailable and malformed JWKS, and a no-secrets-in-logs
  check. What the local matrix does NOT prove: verification against
  Supabase's real JWKS endpoint, real key rotation, real pooler
  behaviour, and real Auth-issued tokens — those remain hosted-only
  (Gate 2 checklist, TBD-15).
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
- **M2-A (2026-11-18):** migration 007 adds three `clauses` RLS
  policies (SELECT/INSERT/DELETE, same `private.is_member` predicate
  via the version→contract join; no UPDATE policy — re-segmentation
  deletes + re-inserts in one transaction). Policy set is now
  seventeen. Segmentation never writes source documents, never
  fabricates evidence spans (every stored span reconstructs the exact
  supporting text, asserted in tests), and treats document text as
  untrusted data, never instructions. No new dependency, no change to
  the §8 accepted-vulnerability register.
- **M3-A (2026-11-19, workstream B):** the parent-clause invariant is now enforced in the database by migration 008 (same-version composite FK, self-parent CHECK, deferred acyclic trigger with a recursive ancestor walk), on top of the unchanged service validation. The M2-C residual is CLOSED for every non-superuser writer: direct app-role SQL is rejected for cross-version, cross-contract, cross-tenant, nonexistent, self-parent, 2-cycle, and 3-cycle parents (battery in `backend/tests/integration/test_migration_008.py`); the two M2-C residual-pinning tests were inverted. The trigger function is plain (invoker rights, NOT SECURITY DEFINER) with a pinned empty search path, so RLS applies to its internal reads and it can never see another tenant's rows; a cross-tenant parent is rejected by the FK, whose check bypasses RLS. The remaining caveat: no DB constraint binds a superuser — a superuser can disable or drop the trigger (and the FK); a superuser's accidental bad write fails while they stand. Detection: no runtime detector exists; the audit queries in `docs/m2/01` §13 find every violation class. The tripwire is unchanged: a second clause-writing path must call `validate_parent_links` (or rely on the database, which now enforces the invariant for any writer). No new dependency, no change to the §8 register.
- **M3-B (2026-11-20, workstream B):** migration 009 adds the five risk tables (`analysis_runs`, `risk_findings`, `evidence_spans`, `finding_evidence`, `risk_rule_outcomes`) and seventeen RLS policies (policy set 17 → 34, zero drift on the old seventeen, verified fail-closed in the migration). All five tables use `private.is_member` via the contract join (direct, or via the version → contract join, or via the finding → contract join); no policy calls `auth.uid()` directly. The only UPDATE policies are the two narrow ones: `risk_findings_update` (only `proposed` → `stale`/`invalidated`, by a member of the owning organisation) and `analysis_runs_update` (only `queued`/`running` → `running`/`completed`/`failed`/`cancelled`); `evidence_spans`, `finding_evidence`, and `risk_rule_outcomes` have no UPDATE grant at all. **Residual, stated honestly:** RLS cannot compare OLD vs NEW column values, so neither narrow policy can prevent an UPDATE that also changes other columns in the same statement (e.g. a `proposed` → `stale` update that also rewrites `severity` or `contract_id`). The service layer is the only writer and its invalidation/status functions update only the columns they own (pinned by tests in `backend/tests/integration/test_migration_009_rls.py`); a compromised app-role session could change more, which is the same trust-boundary residual as everywhere else (`pactscope_app` is the trust boundary). Two things the narrow policies do guarantee: no writer can move a finding out of `proposed` to anything but `stale`/`invalidated`, no writer can move a run backwards, and no writer from another tenant can touch the row at all (the USING clause carries the membership predicate — a status-only USING, caught during verification, would have let any member update any tenant's row). The `invalidated` state is reachable only with a NULL reason (the policy WITH CHECK restates the table CHECK; the brief's literal text would have made it unreachable). Full detail in `docs/m3/10-m3b-schema.md` §5. No new dependency, no change to the §8 register.

## 5. Known limitation (M0, not a vulnerability) — CLOSED in Phase L2

`get_current_user` loaded the caller's memberships *before* the tenant
context was set for the request, so the `organization_members` query
ran with `auth.uid()` still `NULL` and returned no rows: in M0,
`CurrentUser.organization_ids` was always empty. Authorisation in M0
did not depend on it — it rested on RLS plus the repository membership
join — and `require_organization_member` was unused, so nothing was
incorrectly permitted.

**Fixed in Phase L2 (2026-11-18):** `get_current_user` now calls
`set_tenant_context(db, user_id)` immediately after the `auth.users`
existence check and before the membership query (one line, plus a
shared `_load_current_user` helper used by both the local and the
Supabase dependencies). Five regression tests in
`tests/integration/test_membership_loading.py` pin the behaviour:
memberships populated for both seeded members, empty for a known
non-member, `require_organization_member` passes for a member and
404s for a non-member. The principal test was demonstrated failing
before the fix (`organization_ids=()`) and passing after it. No
migration was needed; the RLS policies are unchanged.

## 6. Local authentication stub — retention rule

`backend/app/auth/local.py` is strictly local development. It issues
short-lived (60-minute) tokens only for users that exist in the local
`auth.users` stub, only when `APP_ENV=local` and a secret is set, and
tokens are never logged. It must be replaced by Supabase Auth in
Gate 2 (see §4) and must never be used against any hosted database.

## 7. Negative identity battery and context-leakage invariants (Phase L2)

`tests/integration/test_negative_identity.py` (17 tests) is the
standing battery for "every wrong identity fails closed":

- **Forged/tampered:** wrong-secret, tampered, expired, wrong-issuer,
  unknown-user, and garbage tokens, plus malformed `Authorization`
  headers — all 401 with the `UNAUTHENTICATED` envelope.
- **Cross-tenant:** each user lists only their own contract; the other
  tenant's contract detail returns 404 with no trace of the other
  tenant's data in the body; a swapped token gets 404, not data.
- **Leakage:** sequential requests as different users on one client
  (one pooled engine) each see only their own data; an unauthenticated
  request after an authenticated one is still 401; at the database
  level, the tenant context is gone after COMMIT and after ROLLBACK,
  and a second session checked out from the application's engine pool
  sees `auth.uid()` NULL. Without any context the app role reads zero
  rows from `contracts` and `organization_members` (fail closed).

Two findings from building the battery, both fixed in L2:

1. **The API test suite was silently running the app as superuser.**
   The test-harness migration fixture set `DATABASE_URL` to the
   superuser URL and never restored it, so the application's engine
   connected as `postgres` — and a superuser bypasses RLS. The
   API-level tenant tests therefore never actually exercised
   row-level security (the repository join still enforced scoping,
   which is why they passed). The fixture now restores the app-role
   URL and clears the settings cache, and the full suite passes with
   the app connected as `pactscope_app`. Any future test that needs
   the superuser must use `_super_conn()` explicitly, never the
   application's engine.
2. **A test-authoring trap:** on an autocommit connection, a
   transaction-local `set_config` vanishes before the next statement
   — the context and the read must share one explicit transaction.
   (The same property is what makes the context leak-proof; the test
   now documents it.)

## 8. Dependency vulnerability register (A3, 2026-11-18)

The JavaScript dependency tree is NOT vulnerability-free and is NOT
described as security-cleared anywhere. The Python tree is clean
(`pip-audit`: no known vulnerabilities, re-run 2026-11-18 against
the final pinned lockfile).

### 8.1 How the findings were measured

- The VM's npm-registry proxy denies the audit endpoint, so every
  `npm audit` ran in GitHub Actions on a temporary branch
  (`audit/js-deps-2026-11-18`, deleted after capture) against the
  exact lockfile to be pinned. The workflow log is the audit record
  (artifact upload is unavailable — the account's Actions artifact
  storage quota is hit).
- Full audit, pre-override (run 44253924241): **19 vulnerabilities
  (2 moderate, 15 high, 2 critical)**.
- Production-only audit, pre-override (`npm audit --omit=dev`,
  run 44298459881): **2 vulnerabilities (1 moderate, 1 high)** —
  only next's nested postcss 8.4.31 and next itself (via postcss).
  The other 17 are dev-only.
- Full audit, post-override (run 44300199071): **17
  vulnerabilities (1 moderate, 14 high, 2 critical)** — exactly
  the 19 minus the two production findings. Production-only audit
  on the override tree: **0 vulnerabilities**.

### 8.2 PostCSS override — adopted (A3)

Next 15.5.29 pins its own postcss at exactly 8.4.31, which carries
four advisories (GHSA-qx2v-qp2m-jg93, GHSA-6g55-p6wh-862q,
GHSA-fxqj-rqcc-2cmp, GHSA-r28c-9q8g-f849; all fixed in postcss
>8.5.22). The tree's top-level postcss was already 8.5.33
(unflagged), so the narrow override below forces next's copy to
the same version instead of upgrading the framework:

```json
"overrides": {
  "next": {
    "postcss": "8.5.33"
  }
}
```

Why the narrow form: it touches only postcss as a dependency of
next. A flat `"postcss": "8.5.33"` override would have the same
effect on this tree (every postcss copy is already 8.5.33 except
next's), but the narrow form states the intent and limits the
blast radius if a future dependency needs a different postcss.

Adoption evidence (all in scratch before pinning, then re-verified
against the pinned files in the repo):

- The override needed one manual step: npm left the locked
  8.4.31 in place and marked it invalid until the stale nested
  lockfile entry was removed; re-resolution then deduped next's
  postcss to the top-level 8.5.33. Lockfile diff vs the
  un-overridden proposed tree: exactly one entry removed, nothing
  added or changed. `npm ls postcss` shows next → 8.5.33 deduped,
  no 8.4.31 anywhere; `npm ci`, typecheck, lint, Vitest 5/5, and
  the production build all pass (exit 0), and the A2 React-PDF
  browser tests re-run 2/2.
- The override does not change what postcss does at build time
  for this app: it only moves next's bundled copy from 8.4.31 to
  8.5.33, the version the rest of the tree already uses. Next's
  own test suite was not run (out of scope for a patch-level
  dependency move); the repo's typecheck, lint, component tests,
  build, and Playwright smoke tests are the verification, and
  they all pass on the pinned tree.

If a future Next.js upgrade re-pins postcss, re-check the override:
remove it when next's own pinned version is above the vulnerable
range, keep it (and re-audit) otherwise. Never use
`npm audit fix --force` — it would install next 16 (a breaking
major) without review.

### 8.3 Accepted vulnerabilities — conditional, local-only

The founder accepted the remaining findings on 2026-11-18
**conditionally, for local, synthetic-data-only M1 development
only**. Each entry records the advisory, the affected dependency,
what an attacker would need, and the mitigation in place.

| # | Advisory | Severity | Affected dependency | Exploit prerequisites (all absent here) | Mitigation |
|---|---|---|---|---|---|
| 1 | GHSA-5gmw-xhrv-c9v3, GHSA-85c8-ppgw-ccpr — prototype pollution gadget in worker options → RCE | Critical | tinypool 1.1.1 (vitest's worker pool) | Attacker control of vitest worker options | Dev-only tooling; never shipped or run in production. The only code passing worker options is our own test files. |
| 2 | Aggregate via @vitest/mocker, picomatch, tinyglobby, tinypool | Critical | vitest 3.2.7 | As #1, plus attacker-controlled glob patterns (picomatch ReDoS) or test mocks | Dev-only. No untrusted input reaches the test runner (see §8.4). |
| 3 | GHSA-82fw-gwwq-j7x9 — path traversal / arbitrary file read via redirect mock; GHSA-qxg6-89mg-rqv8 — code injection via unauthenticated manual mock registration | Moderate | @vitest/mocker 3.2.7 | Attacker-supplied mock definitions executed by the test runner | Dev-only; mocks are authored in our own test files. |
| 4 | GHSA-fc5q-39xc-vjpf — ReDoS through single-branch repeated extglobs | High | picomatch 2.3.2 (via vitest/vite/eslint chains) | Attacker-controlled glob patterns | Dev-only; patterns are our own build/test config. |
| 5 | Via picomatch / fdir / tinyglobby chains | High | vite 7.3.8, tinyglobby 0.2.17, fdir, fast-glob 3.3.1, micromatch 4.0.8 | As #4 | Dev-only. |
| 6 | Via tinyglobby / parser chains | High | @typescript-eslint/eslint-plugin, parser, type-utils, typescript-estree, utils; @next/eslint-plugin-next; eslint-config-next 15.5.29; eslint-import-resolver-typescript | Attacker-controlled code or config passed to the linter | Lint-time only; the linter runs on our own source. |

The two production-tree findings from §8.1 (postcss + next) are
NOT in this table — they were eliminated by the override in §8.2,
not accepted.

### 8.4 CI trust: no untrusted code runs with privileged credentials

- CI (`.github/workflows/ci.yml`) runs only the repository's own
  tests and build steps. It executes no third-party code beyond
  the pinned major versions of `actions/checkout`, `actions/setup-python`,
  and `actions/setup-node`, and no code fetched from outside the
  repository. Pull requests come only from collaborators (private
  repo); there is no fork-PR execution path.
- The only credentials in CI are ephemeral values created and
  destroyed with the runner (`ci-postgres-password`,
  `ci-app-password`, `ci-only-local-dev-secret`), written to a
  `0600` `.env` by the workflow itself. They are not real
  credentials and never leave the runner.
- The workflow token is least-privilege: `permissions: contents: read`
  at the top of `ci.yml` (added in A3). The jobs need no write
  access — they check out code and run tests.
- The test suite never executes code from uploaded documents:
  M1 extraction (implemented 2026-11-18) parses documents in an
  isolated subprocess with no database credentials (60 s
  parent-enforced timeout, max 2 workers); the parsers
  themselves run only on synthetic fixtures in tests.

### 8.5 Security maintenance — revisit before any public deployment

The following are recorded as security-maintenance work, not as
resolved issues. None blocks local synthetic-only M1 development;
all must be revisited before any public deployment or real-user
data:

- **Framework upgrades:** vitest 3.2.7 → 5.1.0 and next 15.5.29 →
  16.4.6 (the audit's offered fixes for the accepted findings in
  §8.3). Both are breaking majors; re-validate the full frontend
  suite (including the A2 React-PDF browser tests) against the new
  versions before adopting.
- **Re-audit on every dependency change:** run the full audit and
  `npm audit --omit=dev` against the exact lockfile (in CI, since
  the VM proxy denies the audit endpoint) and `pip-audit` against
  the Python lockfile; update this register with any new finding
  and its disposition.
- **PostCSS override review:** see §8.2 — remove the override when
  next's own pinned postcss is above the vulnerable range.
- **Artifact storage quota:** the account's GitHub Actions artifact
  storage quota is hit, so audit output is recorded in workflow
  logs, not artifacts. Freeing quota is a founder-side account
  task, not an A3 blocker.

### 8.6 M2-B dependency addition — scikit-learn 1.9.1 (2026-11-19)

- **Added:** `scikit-learn==1.9.1` (+ transitive pins numpy 2.5.5, scipy 1.18.1,
  joblib 1.6.0, narwhals 2.29.0, threadpoolctl 3.8.0, cloudpickle 3.1.3) for
  the TF-IDF classification experiment only (`m2a-tfidf-1`). Full RULES.md §3
  review in `docs/m2/07`: BSD-3-Clause, actively maintained 1.9 line,
  CPU-only wheels, no GPU, no network at train/eval time, $0.
- **Audit:** `pip-audit -r backend/requirements.lock` (pip-audit 2.10.1,
  2026-11-19) — **no known vulnerabilities found** for the whole lockfile.
  CVE-2024-5206 (TfidfVectorizer token leakage, ≤1.4.1.post1) does not affect
  1.9.1; CVE-2020-13092 (joblib.load code execution on untrusted files) is
  mitigated — only repo-produced artifacts are ever loaded, by inspection
  tooling only, never by the app or any gate test.
- **Register unchanged:** the §8.3 accepted-findings list is unaffected — no
  new finding was introduced by this addition.
