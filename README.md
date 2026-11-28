# RAGForge

A visual AI/RAG engineering workspace: knowledge bases with document ingestion, a RAG playground with
citations, a drag-and-drop workflow builder running on a real graph runtime, and node-level execution traces.

Specification: [`build.md`](build.md) · Architecture: [`docs/architecture.md`](docs/architecture.md) ·
Contracts: [`docs/contracts.md`](docs/contracts.md) · Status: [`docs/agent-status.md`](docs/agent-status.md)

## What works today (verified end to end)

- Register / sign in (Argon2id + JWT), projects scoped to your organization.
- Knowledge bases: upload PDF, DOCX, TXT, Markdown, CSV → parse → chunk → embed → stored in PostgreSQL + pgvector
  by a background worker. Status lifecycle, chunk inspection, search, reindex, retry, delete.
- Playground: ask a question → retrieval → prompt → LLM → answer with `[n]` citations and source chunks,
  run inspection, feedback, persisted sessions.
- Flow builder (React Flow): node palette, typed ports, config panel generated from node schemas, validation,
  versions/restore, import/export, run with live SSE node status, cancel.
- Runs: history, per-node inputs/outputs/logs/errors/timings, ordered event log. Secrets are redacted in traces,
  and flows containing raw secret values are rejected.
- Data survives restarts of the database, API, worker and frontend.

Not built yet (shown as "Planned" in the UI): evaluation, experiment comparison, deployments/API keys,
monitoring, Docker Compose (deferred, see ADR 0005).

## Providers

| Kind | Provider | When |
|---|---|---|
| Embeddings | `local-hash` | Default. Deterministic local demo embeddings (lexical, no model). |
| Embeddings | `openai` | Set `RAGFORGE_OPENAI_API_KEY` (any OpenAI-compatible endpoint via `RAGFORGE_OPENAI_BASE_URL`). |
| LLM | `local-extractive` | Default. **Local demo**: composes the answer from retrieved sources; no model is called. |
| LLM | `anthropic` | Set `RAGFORGE_ANTHROPIC_API_KEY` (model: `RAGFORGE_ANTHROPIC_MODEL`, default `claude-sonnet-5-5`). |
| LLM | `gemini` | Set `RAGFORGE_GEMINI_API_KEY` (model: `RAGFORGE_GEMINI_MODEL`, default `gemini-2.5-flash`; supports temperature). |
| Embeddings | `gemini` | Same key; `RAGFORGE_GEMINI_EMBEDDING_MODEL` (default `gemini-embedding-001`) at `RAGFORGE_GEMINI_EMBEDDING_DIMENSION` (default 768). |

The UI labels local demo providers explicitly. To make Gemini the default, set
`RAGFORGE_DEFAULT_LLM_PROVIDER=gemini` and/or `RAGFORGE_DEFAULT_EMBEDDING_PROVIDER=gemini`.
A knowledge base keeps the embedding provider it was created with.

## Prerequisites

- Python 3.12 and [`uv`](https://docs.astral.sh/uv/)
- Node.js 20+ and npm
- conda (used only to install a project-local PostgreSQL 17 + pgvector into `.local/pg`)

## Quick start (no Docker)

```bash
cp .env.example .env                    # optional: add provider keys
infra/scripts/dev-db.sh install         # PostgreSQL 17 + pgvector into .local/pg (one time)
infra/scripts/dev-db.sh init            # creates ragforge + ragforge_test DBs on port 5433
(cd backend && uv sync && uv run alembic upgrade head)
(cd frontend && npm ci)
infra/scripts/dev.sh                    # API :8000, worker, web :5173 (Ctrl-C stops all)
```

Open http://localhost:5173 and create an account.

The database runs on **port 5433** so it doesn't conflict with another local PostgreSQL on 5432.
Start/stop it with `infra/scripts/dev-db.sh start|stop|status`.

A `Makefile` wraps these commands, but on macOS `make` requires the Xcode Command Line Tools
(`xcode-select --install`); the scripts above work without them.

## Checks

```bash
cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app && uv run pytest
cd frontend && npm run lint && npm run typecheck && npm run test && npm run build
```

Backend tests run against the `ragforge_test` database (override with `RAGFORGE_TEST_DATABASE_URL`);
the schema is migrated from empty on every test session. See [`docs/testing.md`](docs/testing.md) and
[`docs/security.md`](docs/security.md).

## Layout

```text
backend/    FastAPI app (app/), Alembic migrations, pytest suite
frontend/   React + TypeScript + Vite, React Flow, Zustand, TanStack Query
infra/      local DB, dev runner, audit and secret-scan scripts
e2e/        Playwright critical-path test (browsers not yet installed)
docs/       architecture, contracts, ADRs, testing, security, status
```
