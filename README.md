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

**Milestone M0 Gate 1 — scaffold in progress.** See `docs/PLAN.md` for the
phase status. Nothing in this repository is a deployed service. No real
client contracts are stored here; development and test data are synthetic
only.

## Stack (M0, verified)

- Backend: Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic (sole
  migration authority).
- Frontend: Next.js 15, React 19, TypeScript (strict), Tailwind CSS,
  shadcn/ui, Lucide.
- Database: dedicated local PostgreSQL 16 cluster for development and
  testing (see `docs/SETUP.md`). Hosted Supabase is **not** configured in
  M0 Gate 1; Gate 2 is deferred and not authorised.
- Tests: pytest (backend), Vitest + React Testing Library (frontend),
  Playwright (end-to-end smoke tests).

## Quick start (Linux)

```bash
make setup        # backend venv + dependencies, frontend dependencies
make db-init      # create the separate local PostgreSQL 16 cluster (port 5433)
make db-migrate   # apply Alembic migrations to the dev database
make seed         # synthetic seed data (dev only, idempotent)
make dev          # run the API on :8000 and the web app on :3000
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
