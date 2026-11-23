# PactScope

**Commercial Contract Analysis & Risk Intelligence System — private.**

PactScope helps a legal or commercial reviewer inspect an English-language
commercial agreement: extract and organise its clauses, retrieve related
context, identify potential review issues, visualise relationships between
clauses, preserve source evidence, and produce a human-reviewable report.

This is decision-support software, not legal advice. Findings are prompts
for qualified human review, not conclusions about legality, enforceability,
or compliance.

## Status

**M3-C-R3 merged into `main` 2026-11-23 (founder decision F-18, Option A).**
PR #6 merged as `f5371ac` (parents `0e97b68` + `295e14f`); PR #3 / #4 /
#5 superseded via ancestry, never merged separately. Doc follow-up
`14a7b24`. See `docs/PLAN.md` for the full phase status and the
completion reports in `~/workspace/your_files/` (M3-C-R3 report,
F-18 merge execution report).

- **Active versions on `main`:** classifier `m2c-rules-7`, risk rules
  `m3b-rules-4`, extraction `m3c-extraction-1`, Alembic head 010,
  34 RLS policies.
- **Verified on the merged tree:** backend 1286 collected / 1262 passed /
  0 failed / 24 skipped; frontend typecheck 0 / lint 0 / Vitest 73/73 /
  build 0; Playwright 36/36; remote CI run 45156916297 success on
  `f5371ac`. The frozen TEST gate passed 12/12 on candidate `ae1131e`
  (CS recall 1.000, indemnity 1.000); the corpus `m3c-r3-eval-1` is
  SPENT and must never be re-run for tuning.
- **History, not rewritten:** M3-C failed its gate (confidentiality FDP
  0.400 vs ≤0.30); M3-C-R1 passed its 10-bar gate but failed regression
  (CS recall 0.333, Playwright 30/36); M3-C-R2 failed its gate 11/12
  (CS recall 0.778 vs 0.80 bar, Playwright 28/36). Those verdicts
  stand in `docs/PLAN.md` and `docs/MEMORY.md`.
- M1, M2-A/B/C, M3-A are complete and accepted; M3-B is merged;
  M4–M8 remain PLANNED, not implemented. Nothing in this repository
  is a deployed service. No real client contracts are stored here;
  development and test data are synthetic only. STOP: Gate 2 (hosted
  Supabase) is still deferred and not authorised; no deployment, no
  M4–M8 work, and no D-11 fix without separate founder authorization.

## Stack (M0, verified)

- Backend: Python 3.12.3, FastAPI 0.163.1, Pydantic 2.14.3, SQLAlchemy
  2.1.9, Alembic 1.20.1 (sole migration authority).
- Frontend: Next.js 15.5.29, React 19.1.0, TypeScript (strict), Tailwind
  CSS v4, shadcn/ui-style components, Lucide.
- Database: dedicated local PostgreSQL 16.15 cluster for development and
  testing (port 5433, pgvector 0.6.0; see `docs/SETUP.md`). Hosted
  Supabase is **not** configured in M0 Gate 1; Gate 2 is deferred and
  not authorised.
- Auth (M0): local-only JWT stub — dev tokens by email, no password in
  local mode. Hosted auth is Gate 2.
- Tests: pytest (backend, 1286 collected / 1262 passed / 0 failed /
  24 skipped on the merged tree, 2026-11-23), Vitest + React Testing
  Library (frontend, 73/73), Playwright (36/36).
- CI: GitHub Actions (advisory — branch protection is unavailable on
  GitHub Free private repos).

## Quick start (Linux)

```bash
make setup        # backend venv + dependencies, frontend dependencies
make db-init      # create the separate local PostgreSQL 16 cluster (port 5433)
make db-migrate   # apply Alembic migrations to the dev database
make seed         # synthetic seed data (dev only, idempotent)
make dev          # run the API on :8001 and the web app on :3001
                  # (:8000/:3000 are PayableFix's on this machine)
make test         # backend + frontend tests
make lint         # Ruff, mypy, ESLint, TypeScript
make e2e          # Playwright smoke tests
```

Full instructions: `docs/SETUP.md`.

## Separation

PactScope is completely separate from PayableFix (AP Invoice Exception
Agent) and from CaseThread: separate repository, database, storage,
authentication configuration, secrets, and deployment. No data, database,
storage, auth, secret, or deployment is shared with either project.

## Documentation

- `docs/PRD.md` — product requirements and open questions.
- `docs/ARCHITECTURE.md` — system design and decisions.
- `docs/DATABASE.md` — logical schema, tenant isolation, RLS.
- `docs/API.md` — REST API contract (`/api/v1`).
- `docs/DESIGN.md` — design system and accessibility target (WCAG 2.2 AA).
- `docs/RULES.md` — engineering, security, AI-safety, documentation rules.
- `docs/PLAN.md` — phases, work breakdown, status.
- `docs/TESTING.md` — testing and evaluation strategy.
- `docs/SETUP.md` — development setup (Linux + Windows).
- `docs/MEMORY.md` — decision log and technical debt.
- `docs/MERGE_NOTES.md` — how the documentation baseline was merged.
- `AGENTS.md` — operating guide for coding agents.

## Licence

Private / proprietary. This repository is not open source.
