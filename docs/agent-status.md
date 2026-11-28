# Agent Status Board

_Last updated: 2026-11-28 by Agent 1_

**Current milestone:** First vertical slice VERIFIED end to end (M1–M4 core). Next: E2E run, CI on GitHub, deployment.

| Agent | Task | Priority | Status | Tests | Blocker |
|---|---|---|---|---|---|
| Agent 1 | Architecture, contracts, DB foundation, integration | P0 | COMPLETE (M0); integration verified | backend gate green (484 passed); live slice + restart persistence verified | — |
| Agent 2 | Frontend (React/Vite/React Flow) | P0 | REVIEW | lint, typecheck, 68/68 tests, build pass; UI checked in browser | — |
| Agent 3 | Backend API, auth, flows, runtime, jobs, playground | P0 | REVIEW (stopped before report; verified by Agent 1) | included in 484 passed | — |
| Agent 4 | Ingestion, providers, pgvector retrieval, RAG nodes | P0 | COMPLETE | 200 passed in own suites | — |
| Agent 5 | Makefile, CI, security tests, docs, e2e | P0 | REVIEW (stopped before report) | security suite passes; e2e not run (no browsers) | Playwright browsers not installed |

## Completed
- M0: repo inspected (only `build.md` existed); architecture, contracts (`docs/contracts.md`), ADRs 0001–0005.
- Shared code contracts: config, errors, ORM models (14 tables), node contract + edge values, flow schema, run events, job contract, auth primitives, tenant access, test fixtures.
- Local PostgreSQL 17.12 + pgvector 0.8.1 on :5433 (`infra/scripts/dev-db.sh`), DBs `ragforge` / `ragforge_test`.
- Initial Alembic migration (verified upgrade → downgrade → upgrade from empty DB).

## Verified 2026-11-28 (Agent 1, live stack via infra/scripts/dev.sh)
- Register → project → KB → upload TXT → worker indexes (2 chunks) → search → playground question →
  SSE events (16, ordered) → answer with 2 citations → run trace (6 nodes) → feedback.
- Visual flow: create, validate (valid + invalid case), version v1, run → succeeded.
- Restart of PostgreSQL + API + worker + web: all data present.
- Browser: login, dashboard, playground (answer, citations, sources), flow editor canvas.
- Fixes by Agent 1 during integration: raw secrets in flow configs rejected (422);
  project deletion removes stored files; alembic path_separator warning.

## In progress / next
- Playwright browser install + E2E run; push to GitHub + CI run; deployment (awaiting user confirmation/credentials).

## Blocked / incidents
- Disk filled up (132 MB free) mid-session; all agents were stopped and restarted after space recovered. User chose to continue without clearing caches; Playwright browser download deferred.
- Homebrew PostgreSQL unavailable (no Xcode CLT) → conda-forge (ADR 0005).
- Port 5432 occupied by the user's Postgres.app → RAGForge uses 5433.

## Decisions
- Docker deferred per user instruction (ADR 0005); not claimed as working.

## Risks
- Low free disk (~6–8 GB).
- E2E browser tests cannot run until Playwright browsers are installed.
- Real LLM answers require `RAGFORGE_ANTHROPIC_API_KEY`; without it the labeled local-extractive demo provider is used.
