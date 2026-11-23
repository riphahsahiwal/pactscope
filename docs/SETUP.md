# Development Setup Guide

**Status:** M0 Gate 1 verified on Linux 2026-11-17 (see §0). The Windows
sections below are the original planned path and are NOT yet verified
against the scaffold; the Linux path in §0 is the authoritative one.
Repository: https://github.com/riphahsahiwal/pactscope (private, `main`).
Supabase project/region and hosting provider are TBD — Gate 2 is deferred
and not authorised.

## 0. Linux setup — M0 verified (Ubuntu 24.04, 2026-11-17)

No Docker is used anywhere in this project. Docker cannot run on the
development VM, and the M0 authorisation excludes it. The local
PostgreSQL alternative is a dedicated PostgreSQL 16 cluster owned by
this project (own data directory, own port 5433), created by
`scripts/db-init.sh`. Do not use `docker`, `supabase start`, or
container-based tests/CI.

### 0.1 Prerequisites (verified versions)

| Tool | Verified version | Notes |
|---|---|---|
| Python | 3.12.3 | Backend venv at `backend/.venv` |
| Node.js / npm | 24.22.1 / 10.9.4 | Frontend at `web/` (not `frontend/`) |
| Git / gh CLI | 2.43.0 / 2.102 | `gh` logged in as `riphahsahiwal` |
| PostgreSQL | 16.15 + pgvector 0.6.0 | Installed via apt; see §0.2 |
| Playwright Chromium | cached (1.65.1) | `npm run e2e` reuses the cache; no download |

Ports are chosen to avoid PayableFix on this machine: API **:8001**
(PayableFix API is :8000), web **:3001** (PayableFix web is :3000),
PostgreSQL **:5433** (PayableFix cluster is :5432). Never start
PactScope on PayableFix's ports, and never touch the PayableFix
cluster at `~/workspace/ap-invoice-exception-agent/.pgdata`.

### 0.2 First-time setup

```bash
git clone https://github.com/riphahsahiwal/pactscope.git
cd pactscope
make setup       # backend venv + pinned deps; web npm ci
make db-init     # creates the cluster (port 5433), pactscope_dev/_test,
                 # least-privilege role pactscope_app; writes .env (gitignored)
make db-migrate  # Alembic migrations to the dev DB
make seed        # synthetic seed data (dev only, idempotent)
```

`db-init.sh` installs `postgresql-16` and `postgresql-16-pgvector` via
apt if missing. It does not start, stop, or modify any other cluster.
Verify the PayableFix cluster is untouched afterwards
(`pg_controldata` on its data directory still shows a clean shutdown
state, or its services still respond on :5432/:8000/:3000).

### 0.2a Local data tooling (Phase L3)

All of these refuse non-local, non-PactScope targets (see
`app/seed/guards.py`); they can never touch PayableFix or CaseThread.

```bash
# Synthetic corpus (3 orgs, 3 contracts, 19 pages): verify + seed dev
backend/.venv/bin/python scripts/seed-corpus.py seed
backend/.venv/bin/python scripts/seed-corpus.py verify     # hash-check fixtures
backend/.venv/bin/python scripts/seed-corpus.py generate   # regenerate fixtures + manifest

# Retention: 30-day cleanup of temporary synthetic records (dry-run by default)
backend/.venv/bin/python scripts/retention.py              # dry run
backend/.venv/bin/python scripts/retention.py --apply      # actually delete

# Backup (Domain A): pg_dump into gitignored backups/ (max 30 days / 10 files)
backend/.venv/bin/python scripts/backup.py --db pactscope_dev --purpose daily

# Restore drill (Domains A/B/C) into a scratch database
backend/.venv/bin/python scripts/restore.py \
  --dump backups/pactscope-pactscope_dev-<stamp>-daily.dump \
  --target pactscope_restore_drill --domain all
```

### 0.3 Run

```bash
make dev         # API on http://127.0.0.1:8001, web on http://127.0.0.1:3001
```

Or separately: `make dev-api`, `make dev-web`. Check health:

```bash
curl http://127.0.0.1:8001/api/v1/health   # {"status":"ok",...}
curl http://127.0.0.1:8001/api/v1/ready    # {"status":"ready"}
```

Sign in at http://127.0.0.1:3001/sign-in with the seeded synthetic
email `synthetic-reviewer@example.invalid`. **Local-only auth stub:**
no password is used in local mode; the backend issues a dev token by
email (`POST /api/v1/auth/dev-token`). Real authentication arrives
with hosted auth in Gate 2. Never use this stub outside local
development.

### 0.4 Checks

```bash
make test        # backend pytest + frontend Vitest
make lint        # ruff + mypy + eslint + tsc
make e2e         # Playwright smoke (needs API on :8001 + seeded dev DB)
make db-migrate DB=test   # migrations on the test DB
```

### 0.5 Known environment quirks

- The VM wipes `/usr/local` and `/tmp` between shell sessions. Install
  Python packages with `pip install --user --break-system-packages`
  for system-wide installs (the project venv is project-local and
  persists). Keep scratch files under the repo (`tmp/`), set `TMPDIR`
  under the project, never `/tmp`.
- A VM replacement can remove the PostgreSQL 16 binaries and the
  `postgres` OS user while the data directory survives. Reinstall
  with apt (`apt-get update && apt-get install -y postgresql-16
  postgresql-16-pgvector` — the update matters: a stale apt index
  reports "Unable to locate package") and restart the cluster with
  `scripts/db-start.sh`; the data directory is not affected. This
  happened during M0 (2026-11-17) and again at the start of L3
  (2026-11-18). **If `scripts/db-start.sh` itself fails because the
  apt binaries are gone (it hardcodes the apt path), do NOT fight
  it: start the cluster directly with the pgserver fallback
  binaries (2026-11-20, twice in one night during M3-B workstream
  E).** If the `postgres` OS user is missing, check the current state
  with `id postgres` first — **do NOT recreate the user with a
  hardcoded uid.** The `postgres` uid is NOT stable across VM
  replacements: it has been observed as 103 (M0 era; also the value
  on this VM on 2026-11-23) and as 999 (after VM replacement #11,
  2026-11-22, when other projects' clusters pinned 999). No single
  uid value is canonical. If the surviving `.pgdata` directory is
  owned by a different uid than the current `postgres` user,
  converge the directory's ownership to the current user (`sudo
  chown -R postgres:postgres .pgdata`) rather than recreating the
  user — recreating the user breaks the other projects' clusters
  that pin the current uid. Then `chmod 711 /home/hatch`, then
  `~/.local/lib/python3.12/site-packages/pgserver/pginstall/bin/pg_ctl
  -D ~/workspace/pactscope/.pgdata start` (run as the `postgres`
  user or via `sudo -u postgres`). **The post-replacement recovery
  procedure is under investigation by F-19 Workstream E — the uid
  discrepancy is not yet fully explained; until that work lands,
  treat every uid value in this section as an observation tied to
  its date, never as a standing fact.** The data directory survives
  intact and the cluster comes up clean; verify with
  `alembic current` on dev + test. A durable fallback exists in the
  `pgserver` Python package (`~/.local/lib/python3.12/site-packages/pgserver/pginstall/bin/`,
  pg_dump 16.2 works from there); the `~/workspace/postgres/pgsql`
  copy does NOT work (its binaries expect hashed libpq sonames from
  the pgserver install). Tooling that shells out to pg_dump/pg_restore
  must resolve the binary robustly (PATH → /usr/lib/postgresql/16/bin
  → pgserver pginstall); see `app/seed/guards.py::find_pg_bin`.
- `psql` does not accept the SQLAlchemy `postgresql+psycopg://` scheme;
  strip `+psycopg` for CLI checks. `psql -h <socket-dir>` defaults to
  port 5432 — always pass `-p 5433` for PactScope.
- If `scripts/db-start.sh` fails with `pg_ctl: could not access
  directory ".../.pgdata": Permission denied`, the home directory has
  lost its traverse permission for other users (`/home/hatch` reverts
  to `drwxrws---`). The cluster runs as the `postgres` OS user and
  cannot reach the data directory without it. Fix: `chmod o+x
  /home/hatch` (traverse only — adds no read permission), then restart
  the cluster. Observed twice on 2026-11-17.

## 1. Prerequisites

| Tool | Initial recommendation | Notes |
|---|---|---|
| Windows | Windows 10/11 + PowerShell | Primary setup path in this guide |
| Git | Current stable | Source control |
| Python | 3.11 or 3.12 | Pin exact tested version after dependency checks |
| Node.js | Current LTS | Pin exact major in `.nvmrc`/`engines` |
| npm | Bundled with Node | Use the package manager selected by the repo |
| Supabase CLI | Current compatible release | Local services and migrations if selected |
| Docker Desktop | Current supported release | Required for local Supabase stack |
| PostgreSQL client | Optional | Only for database inspection where needed |
| Ollama | Optional | Model experiments only; not required to run base web app |
| VS Code | Optional | Python, Ruff, ESLint, Prettier extensions |

Do not assume all NLP dependencies support the newest Python release. Pin a tested version after a clean install. GPU, Xcode, Android Studio, JDK, and Flutter are not required for the web-first MVP.

## 2. Clone and prepare the repository

After the private repository has been created:

```powershell
git clone <REPOSITORY_URL> commercial-contract-risk-intelligence
cd commercial-contract-risk-intelligence
```

The backend/frontend directories and dependency manifests are planned, not verified. Create them according to `ARCHITECTURE.md`, then pin dependencies and commit lockfiles.

## 3. Backend environment — Windows PowerShell

```powershell
cd backend
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks environment activation, use the process-scoped setting for the current terminal only:

```powershell
Set-ExecutionPolicy -Scope Process RemoteSigned
```

If using `pyproject.toml` rather than `requirements.txt`, follow the package manager and lockfile committed by the project. Do not maintain two competing dependency specifications.

## 4. Frontend environment

> M0 note: the frontend directory in this repository is `web/`, not
> `frontend/` (the name used in the original plan). All commands below
> use `web/`.

Open a second PowerShell window:

```powershell
cd web
npm install
npm run dev
```

Use `npm ci` in CI after `package-lock.json` is committed. Do not delete the lockfile to fix an ordinary install problem.

## 5. Supabase local development

> M0 note: NOT APPLICABLE in M0 Gate 1. No Supabase project, hosted
> auth, or hosted storage is created in M0 (Gate 2 deferred, not
> authorised), and Docker is excluded entirely. Local development uses
> the dedicated PostgreSQL 16 cluster in §0.2 and the local-only JWT
> stub documented in §0.3. The commands below are the original planned
> path for a later milestone; do not run them in M0.

The chosen direction is Supabase Auth + PostgreSQL; private Storage is a candidate. Confirm the project's supported CLI install and version before running the commands below.

```powershell
# From the repository root, once the Supabase CLI and config are present
npx supabase --version
npx supabase start
npx supabase status
```

Docker Desktop must be running for the local Supabase stack. Apply migrations using the one migration workflow selected by the project (Supabase CLI migrations OR Alembic, not both). If Supabase CLI is the chosen authority, typical local workflows are:

```powershell
npx supabase migration list
npx supabase db reset
```

Do not connect development code or MCP tools to production while setting up locally. Use synthetic documents and accounts. If a dedicated hosted Supabase project is used, create separate local/test/staging/production credentials and storage; do not reuse PayableFix configuration.

## 6. Environment variables

Copy example files only after the scaffold defines exact names. Never commit `.env`, `.env.local`, service keys, or actual values.

### Backend — candidate names

| Variable | Purpose |
|---|---|
| `APP_ENV` | `local`, `test`, `staging`, `production` |
| `SUPABASE_URL` | Supabase project URL for server-side API integration |
| `SUPABASE_ANON_KEY` | Public/anon key where needed server-side; not an authorization substitute |
| `SUPABASE_SERVICE_ROLE_KEY` | Server/worker only; never expose to browser bundles |
| `SUPABASE_JWKS_URL` | Optional configured JWKS endpoint if required by chosen token-validation method |
| `DATABASE_URL` | Server-side PostgreSQL connection only if backend repository layer requires it |
| `STORAGE_BUCKET` | Private document/report bucket name |
| `MAX_UPLOAD_BYTES` | Maximum upload size |
| `MAX_DOCUMENT_PAGES` | Maximum page count; choose after resource tests |
| `CORS_ORIGINS` | Exact allowed frontend origins |
| `OLLAMA_BASE_URL` | Optional local model runtime endpoint |
| `OLLAMA_MODEL` | Optional selected model identifier |
| `EMBEDDING_MODEL` | Selected embedding model identifier |
| `LOG_LEVEL` | Logging level |
| `SENTRY_DSN` | Optional; configure only with contract-content scrubbing |

### Frontend — candidate names

| Variable | Purpose |
|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | FastAPI base URL |
| `NEXT_PUBLIC_SUPABASE_URL` | Supabase project URL |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Public/anon key; never a service-role key |

Finalize exact variable names in `.env.example` and keep `AGENTS.md` and this file in sync. Generate secrets using a cryptographically secure generator; never copy real secrets into chat, issue trackers, or source control.

## 7. Running the intended stack

> M0 note: steps 1–2 do not apply in M0 (no Docker, no Supabase).
> Use §0.3 instead: `make db-start`, `make db-migrate`, `make seed`,
> then `make dev`.

1. Start Docker Desktop if using local Supabase.
2. Start the local Supabase services with the committed project configuration.
3. Apply migrations using the selected migration authority.
4. Seed only synthetic development fixtures.
5. Start the FastAPI backend, for example `uvicorn app.main:app --reload` from `backend/`.
6. Start the Next.js frontend with `npm run dev` from `web/`.
7. Verify API health/readiness and sign-in using a development account.
8. Upload only a synthetic PDF/DOCX sample and verify page extraction/source navigation.

Ollama is optional. Do not pull a model until its candidate size, license, language performance, and CPU/RAM requirements have been reviewed. The base product should degrade gracefully when Ollama is unavailable.

## 8. First-run checklist

M0-verified items are checked; the rest are not part of M0.

- [x] Python version matches the pinned project version and virtual environment is active. (3.12.3, `backend/.venv`)
- [x] Backend dependencies install from the committed manifest/lockfile. (`backend/requirements.lock`, 43 lines)
- [x] Frontend dependencies install from the committed lockfile. (`web/package-lock.json`, `npm ci`)
- [ ] Local/test Supabase project starts and migrations apply cleanly. — Not M0: no Supabase project in M0; migrations apply to the local cluster instead (verified, see §0).
- [x] RLS is enabled and basic cross-tenant negative tests pass. (22 backend tests, incl. 6 RLS isolation tests)
- [x] Backend starts and `/api/v1/health` responds safely. (Verified live on :8001)
- [x] Frontend starts and authentication works. (Local-only dev-token stub; hosted auth is Gate 2)
- [ ] Private storage policy denies unauthorized object access. — Not M0: no storage in M0.
- [ ] Synthetic PDF and DOCX upload successfully; SHA-256 is stored. — Not M0: upload is Phase 1.
- [ ] Page-level text and extraction warnings are visible. — Not M0: extraction is Phase 1.
- [x] `.env*` files are ignored by Git; no secrets appear in `git status` or commits. (Verified with `git check-ignore` and `git status` before every commit)

## 9. Common errors and troubleshooting

| Symptom | Likely cause / action |
|---|---|
| `Activate.ps1 cannot be loaded` | Use `Set-ExecutionPolicy -Scope Process RemoteSigned` in the current PowerShell process |
| `py` launcher not found | Reinstall Python with the launcher or use the pinned `python` executable |
| Docker/Supabase local stack fails | Confirm Docker Desktop is running and enough disk/RAM is available; inspect CLI status/logs |
| PostgreSQL connection refused | Check Supabase/local DB status, port mapping, and server-side connection string |
| `vector` extension missing | Confirm pgvector support/enablement in the selected database before applying dependent migrations |
| `ModuleNotFoundError` | Activate the correct venv and install from the committed dependency manifest |
| Upload rejected | Check configured size limit, supported type, signature validation, and parser error |
| Storage access denied | Check bucket policy and tenant authorization; do not make the bucket public as a workaround |
| Supabase token rejected | Verify project URL, token issuer/audience, JWKS/SDK method, and clock; never bypass token validation |
| CORS error | Add only the exact local frontend origin to the backend allowlist |
| Ollama unavailable | Treat as an optional component failure; ensure deterministic baseline remains usable |
| High RAM / slow analysis | Measure each stage; reduce concurrency/model size; do not assume a GPU path |

## 10. Logs and debugging

- Backend logs should be structured and include request/run IDs, operation stage, and timings.
- Never log contract text, excerpts, prompts/responses containing contract text, access tokens, secrets, or signed URLs.
- Use browser DevTools Network/Console for frontend debugging; redact headers and payloads before sharing traces.
- Use synthetic or explicitly authorized de-identified documents to reproduce bugs.
- Add a failing regression test before fixing a reproducible defect.
- Record durable implementation lessons in `MEMORY.md`.

## 11. Production caution

Local success does not establish production readiness. Before real contracts are accepted, verify provider region and contractual terms, private storage policies, RLS and backend authorization, retention/deletion, backup/restore, incident response, rate/resource limits, and qualified privacy/legal review.
