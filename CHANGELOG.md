# Changelog

## v0.1.0 — 2026-11-28 — First vertical slice

### Added
- Architecture, shared contracts, ADRs 0001–0005; five-agent status board.
- Backend (FastAPI, Python 3.12): auth (Argon2id + JWT), organization-scoped projects, PostgreSQL job queue +
  worker, knowledge bases, document upload validation (size, type, signatures, zip-bomb guards), parsing
  (PDF, DOCX, TXT, Markdown, CSV), chunking, embeddings (local-hash demo, OpenAI-compatible), pgvector retrieval
  with metadata filters, prompt building with injection delimiting, citations, LLM providers (Anthropic,
  local-extractive demo), node registry (8 node types), graph validation, DAG runtime with timeouts, retries,
  cancellation, branch skipping, redacted traces, ordered run events + SSE streaming, flows + versions,
  playground sessions sharing the same runtime.
- Frontend (React + TypeScript + Vite): dashboard, project workspace, knowledge bases with upload/status/chunks/
  search, playground with citations and run inspection, React Flow builder (palette, typed ports, schema-driven
  config, validation, versions, import/export, live runs), run history and execution inspector.
- Local development without Docker (conda PostgreSQL 17 + pgvector on :5433), dev runner, CI workflow,
  GitHub Pages workflow, Render blueprint, security test suite, Playwright E2E scaffold.

### Verified
- Backend: ruff, ruff format, mypy strict, 489 tests passing. Frontend: lint, typecheck, 68 tests, build.
- Live end-to-end slice and data persistence across full restarts.

### Known limitations
- Docker Compose not provided yet; E2E not yet executed (Playwright browsers not installed).
- Evaluation, experiments, deployments/API keys and monitoring are planned (P1).
