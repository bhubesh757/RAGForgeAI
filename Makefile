# RAGForge developer commands (native local dev, no Docker; see docs/decisions/0005).
# Run `make help` for the list. Every target is a thin wrapper around a documented command.

SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help

DB_SCRIPT := infra/scripts/dev-db.sh
API_HOST ?= 127.0.0.1
API_PORT ?= 8000

.PHONY: help db-install db-init db-start db-stop db-status migrate api worker web dev \
	install install-backend install-frontend install-e2e \
	check check-backend check-frontend e2e audit secrets

help: ## Show available targets
	@grep -E '^[a-zA-Z0-9_-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-18s %s\n", $$1, $$2}'

# --- Database (conda PostgreSQL + pgvector in .local/) -------------------------------
db-install: ## Install PostgreSQL + pgvector into .local/pg via conda
	$(DB_SCRIPT) install

db-init: ## Create cluster + ragforge/ragforge_test databases with pgvector (idempotent)
	$(DB_SCRIPT) init

db-start: ## Start the local PostgreSQL server
	$(DB_SCRIPT) start

db-stop: ## Stop the local PostgreSQL server
	$(DB_SCRIPT) stop

db-status: ## Show local PostgreSQL status
	$(DB_SCRIPT) status

migrate: ## Apply Alembic migrations to RAGFORGE_DATABASE_URL
	cd backend && uv run alembic upgrade head

# --- Install --------------------------------------------------------------------------
install: install-backend install-frontend ## Install backend + frontend dependencies

install-backend: ## Sync backend virtualenv from uv.lock
	cd backend && uv sync --frozen

install-frontend: ## Install frontend dependencies from package-lock.json
	cd frontend && npm ci

install-e2e: ## Install Playwright test deps and Chromium (downloads a browser)
	cd e2e && npm ci && npx playwright install chromium

# --- Run ------------------------------------------------------------------------------
api: ## Run the API with auto-reload (uvicorn access log off: app logs requests without query strings)
	cd backend && uv run uvicorn app.main:app --host $(API_HOST) --port $(API_PORT) --reload --no-access-log

worker: ## Run the background job worker
	cd backend && uv run python -m app.worker

web: ## Run the Vite dev server
	cd frontend && npm run dev

dev: ## Run api + worker + web together (Ctrl-C stops all)
	infra/scripts/dev.sh

# --- Quality gates --------------------------------------------------------------------
check-backend: ## ruff lint, ruff format check, mypy, pytest (needs ragforge_test DB)
	cd backend && uv run ruff check .
	cd backend && uv run ruff format --check .
	cd backend && uv run mypy app
	cd backend && uv run pytest

check-frontend: ## eslint, tsc, vitest, production build
	cd frontend && npm run lint
	cd frontend && npm run typecheck
	cd frontend && npm run test
	cd frontend && npm run build

check: check-backend check-frontend secrets ## All local quality gates

e2e: ## Playwright critical path (expects api, worker and web already running)
	cd e2e && npx playwright test

audit: ## Dependency vulnerability audit (pip-audit + npm audit)
	infra/scripts/audit.sh

secrets: ## Secret scan (gitleaks history scan if installed + working-tree scanner)
	@if command -v gitleaks >/dev/null 2>&1; then \
		gitleaks detect --source . --redact --no-banner; \
	else \
		echo "gitleaks not installed; history scan skipped (working-tree scan still runs)"; \
	fi
	infra/scripts/scan-secrets.sh
