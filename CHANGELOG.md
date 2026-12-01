# Changelog

## [0.5.0] - 2026-12-02

### Added
- **Public chat & embed:** deployment shares (`/projects/{id}/deployments/{id}/share`, rotate), public API
  `/public/chat/{public_id}` (config, messages, feedback, conversation), owner conversations API, hosted page
  `/c/:publicId`, `widget.js` + `embed-demo.html`; server-side conversation memory passed to flows as a reserved
  input (`{history}` in prompt templates; conversation-aware retrieval query); grounded badge; uniform 404 for
  unknown/disabled/paused shares; no traces in public responses.
- **Website sources:** `/knowledge-bases/{id}/sources` (page / sitemap / crawl ≤ 20 pages), `SYNC_SOURCE` worker
  job with hash-based re-sync, `documents.source_url`; SSRF-hardened fetcher `core/net_guard.py` +
  `ingestion/web_fetch.py` (ports 80/443, IP pinning, per-hop re-check, robots.txt, size/time/rate caps,
  descriptive User-Agent).
- **Onboarding:** `POST /projects/sample`, project overview `onboarding` checklist, active-LLM banner,
  playground starter questions and grounding.
- **Platform:** `usage_daily`, rate limiting with `Retry-After` / `X-RateLimit-*`, daily caps (fail closed),
  `api_keys.rate_limit_per_minute`, `audit_events` + `/audit-events` + Settings → Audit log, trusted-proxy aware
  client IP (`RAGFORGE_TRUSTED_PROXY_COUNT`).
- Migrations `c5e0b1000007`, `5a4ec0000008`, `05a9e0000009`, `a0d1e0000010`.
- E2E: `v05-onboarding-share`, `v05-embed` (cross-origin customer page).

### Changed
- Deployment invokes and MCP invokes record `channel="api"` and usage.
- Version 0.5.0.


## [0.4.0] - 2026-12-01

### Added
- **Evaluation studio** (`/projects/{id}/eval-datasets`, `/projects/{id}/eval-runs`): datasets and cases with
  import/export; evaluation runs executed by the worker (`run_evaluation` job) against a flow version (real runs
  with `source=evaluation`) or a code pipeline; metrics `hit_rate@k`, `precision@k`, `recall@k`, `mrr`,
  `exact_match`, `contains_answer`, `token_f1`, `groundedness`, optional `judge_faithfulness` /
  `judge_relevance`; per-case results, summary with latency p50/p95, re-run failed cases, cancel, run snapshot
  for reproducibility. Evaluation page with dataset editor, run dialog, live progress, report and run comparison.
- **Monitoring** (`/projects/{id}/monitoring/summary`, `/monitoring/failures`): SQL aggregation of runs and node
  runs with zero-filled UTC buckets, percentiles, tokens, cost, breakdowns, top errors and feedback. Monitoring
  page with KPI tiles, SVG charts (accessible, table fallback), breakdown tables and auto-refresh.
- `runs.deployment_id` and run sources `deployment` / `evaluation`; index on `runs (project_id, created_at)`.
- E2E: evaluation + monitoring test.

### Changed
- Evaluation and Monitoring are real sections in the project navigation (no longer "Planned").
- Version 0.4.0.


## [0.3.0] - 2026-11-30

### Added
- **Code pipelines (LangGraph):** RAG pipelines written as LangGraph graphs from a `PipelineSpec`. Techniques:
  similarity search (pgvector), PostgreSQL full-text keyword search, hybrid retrieval with reciprocal rank fusion,
  MMR diversification, multi-query, HyDE, query decomposition, BM25 and LLM reranking, corrective RAG (document
  grading with a query-rewrite loop), contextual compression and a groundedness self-check. Six presets, from
  "Naive similarity RAG" to "Advanced: everything on".
- **Pipeline Studio:** the compiled LangGraph topology is drawn as a flow and animates live while a run streams
  (`node_started`, `node_finished`, `node_failed`); per-stage trace; compare mode; export of a pipeline as a
  standalone Python script; save and deploy a pipeline as an API through a flow that uses `rag.code_pipeline`,
  deployable with the existing Deployments API.
- **`rag.code_pipeline` flow node:** runs a saved code pipeline inside any flow, with one trace line per LangGraph
  stage.
- **Code pipeline endpoints:** `GET /pipeline-presets`, `POST /pipelines/compile`, CRUD under
  `/projects/{id}/pipelines`, `POST /projects/{id}/pipeline-runs` and its SSE `/stream` variant.
- **AI builder (Gemini):** generate a flow, a code pipeline or Python code from a prompt. Generated flows pass the
  same graph validator as hand-built flows; generated code is checked for syntax but never executed on the server.
- **AI Copilot:** a project-level assistant that proposes actions: create a flow, pipeline, knowledge base or
  deployment; create a secret (name and description only); or navigate. Every proposal needs an explicit Apply
  before anything changes. Secret values never pass through the AI.
- **Automatic LLM selection:** a personal key first, then a project secret, then the built-in Gemini key, then the
  local demo model. The AI features report `local_demo: true` when only the demo model is available.

### Changed
- Gemini helper calls (query rewriting, grading, reranking) default to `gemini-3.1-flash-lite`; answers keep the
  configured model.
- Version 0.3.0 in the backend package, the FastAPI metadata and the frontend package.

### Fixed
- Pipeline Studio: the graph is re-framed once its nodes are measured, and can zoom out far enough that every
  preset (up to the 14-stage "Advanced" graph) fits; switching presets no longer leaves the graph cut off.
- Flow builder: a successful Save now shows a `Saved.` notice (replacing a stale import notice), as the E2E
  selector contract documents.
- E2E: Pipeline Studio test (`e2e/tests/pipelines.spec.ts`: run the Corrective RAG preset, save, deploy); the
  critical path opens the inspector's Trace tab before following `Open full run page`, and tolerates the duplicate
  empty-state `New …` buttons. This makes the E2E job green again on `main`.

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
