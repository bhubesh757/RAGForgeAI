# Changelog

## v0.2.0 — 2026-11-29 — Orchestration, secrets, MCP and deployments

Status: backend gate green (ruff, mypy, 672 tests), frontend gate green (lint, typecheck, 106 tests, build).
Verified locally against real Gemini: playground answer with citation, agentic deployment invoke (KB search +
calculator tool calls), MCP initialize / tools/list / ask.

### Added
- **Bring your own LLM key:** personal keys per user (`/me/llm-keys`, Account → My API keys) with a key picker
  in the Playground and LLM / Agent / Router nodes; fallback to the operator's built-in Gemini key.
- **Default Gemini model is now `gemini-3.5-flash`** (`gemini-2.5-*` is no longer available to new API keys).
- **Theme:** Light / Dark / System toggle (header and auth pages), persisted in the browser and applied before
  first paint (`data-theme` on `<html>`).
- **Secret manager:** per-project secrets encrypted with AES-256-GCM (AAD = project and name). Optional
  `RAGFORGE_SECRETS_ENCRYPTION_KEY`, otherwise an HKDF key derived from the JWT secret. Values are write-only.
  Provider keys resolve per project: explicit credential name, then the conventional secret, then the server key.
  ADR 0006.
- **Orchestration:** `orchestration.agent` (tool-using agent with KB search, calculator, current time and MCP
  tools; every step traced), `orchestration.router` (LLM or keyword routing with one active port), and
  `orchestration.merge`. Provider tool calling for Gemini and Anthropic; a deterministic local demo path.
- **Flow templates:** `GET /flow-templates` and `POST /projects/{id}/flows/from-template`, with a "New from
  template" gallery.
- **API keys and deployments:** project-scoped `rfk_` keys (hashed, shown once, scopes `invoke` and `mcp`,
  revocable); deployments of a flow version at `POST /api/v1/public/deployments/{slug}/invoke`, with a
  per-key rate limit.
- **MCP server:** `POST /api/v1/mcp` (streamable HTTP, JSON responses) with tools `list_knowledge_bases`,
  `search_knowledge_base`, `ask`, `list_deployments`, `invoke_deployment`. Connect with
  `claude mcp add --transport http`.
- **MCP client:** register external MCP servers per project, refresh their tools, call them from the
  `tools.mcp_tool` node, and offer them to the agent node. Outbound SSRF guard (ADR 0007).
- **Operations:** `infra/scripts/seed_demo.py` (demo workspace, `--dry-run`), `render.yaml` and `.env.example`
  entries for `RAGFORGE_PUBLIC_API_BASE_URL` and `RAGFORGE_SECRETS_ENCRYPTION_KEY`.
- **Docs and tests:** `docs/security.md` v0.2 controls, `docs/contracts.md` v0.2 endpoints, ADRs 0006 and 0007,
  Playwright theme test.

### Changed
- Palette categories `orchestration` and `tools`; Deployments leaves the "Planned" list.
- Flow validation accepts a `credential` field holding a secret name (never a raw value).

### Security notes
- Changing the secrets encryption key, or the JWT secret when no explicit key is set, makes stored secrets
  unreadable; there is no rotation job yet (see docs/security.md, F13).
- Rate limiting is in-memory and applies only to public deployment invocation (F14).

### Known limitations
- Secret rotation and re-encryption are manual.
- Evaluation and monitoring remain planned.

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
