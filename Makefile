# PactScope — local development commands (M0 Gate 1).
#
# Ports are chosen to avoid PayableFix on this machine:
#   API :8001 (PayableFix API is :8000), web :3001 (PayableFix web is :3000),
#   PostgreSQL :5433 (PayableFix cluster is :5432).
# No Docker anywhere. All state is local and synthetic.

.PHONY: setup dev dev-api dev-web test test-api test-web e2e lint lint-api lint-web \
	db-init db-start db-stop db-migrate db-reset seed

setup: ## Install backend + frontend dependencies
	cd backend && python3 -m venv .venv && .venv/bin/pip install --upgrade pip && .venv/bin/pip install -r requirements.lock
	cd web && npm ci

dev: ## Run API (:8001) and web (:3001) together; Ctrl-C stops both
	bash scripts/db-start.sh
	trap 'kill %1 2>/dev/null || true' INT TERM EXIT; \
	(cd backend && TMPDIR=$$PWD/../tmp .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8001) & \
	(cd web && TMPDIR=$$PWD/../tmp npm run dev -- -p 3001); wait

dev-api: ## Run only the API on :8001
	bash scripts/db-start.sh
	cd backend && TMPDIR=$$PWD/../tmp .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload

dev-web: ## Run only the web app on :3001
	cd web && TMPDIR=$$PWD/../tmp npm run dev -- -p 3001

test: test-api test-web ## Backend + frontend tests

test-api: ## Backend tests (pytest: unit + RLS isolation + API)
	cd backend && TMPDIR=$$PWD/../tmp .venv/bin/python -m pytest tests/ -q

test-web: ## Frontend component tests (Vitest)
	cd web && TMPDIR=$$PWD/../tmp npm test

e2e: ## Playwright smoke (needs API on :8001 + seeded dev DB)
	cd web && TMPDIR=$$PWD/../tmp npm run e2e

lint: lint-api lint-web ## All lint + type checks

lint-api: ## Backend: ruff + mypy
	cd backend && .venv/bin/ruff check app/ tests/ migrations/ && .venv/bin/ruff format --check app/ tests/ migrations/ && .venv/bin/mypy app/

lint-web: ## Frontend: eslint + typecheck
	cd web && npm run lint && npm run typecheck

db-init: ## Create the separate local PostgreSQL 16 cluster (port 5433)
	bash scripts/db-init.sh

db-start: ## Start the local cluster
	bash scripts/db-start.sh

db-stop: ## Stop the local cluster
	bash scripts/db-stop.sh

db-migrate: ## Apply Alembic migrations to the dev DB (usage: make db-migrate [DB=test])
	bash scripts/db-migrate.sh $(DB)

db-reset: ## Reset dev DB from migrations + reseed (dev only)
	bash scripts/db-reset.sh

seed: ## Idempotent synthetic seed for the dev DB
	backend/.venv/bin/python scripts/seed.py
