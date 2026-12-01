# RAGForge

A visual AI/RAG engineering workspace: knowledge bases with document ingestion, a RAG playground with
citations, a drag-and-drop workflow builder running on a real graph runtime, and node-level execution traces.

Specification: [`build.md`](build.md) · Architecture: [`docs/architecture.md`](docs/architecture.md) ·
Contracts: [`docs/contracts.md`](docs/contracts.md) · Status: [`docs/agent-status.md`](docs/agent-status.md)

## What's new in v0.5

Point RAGForge at your docs and get a cited assistant on your website.

- **Public chat & website widget:** turn on sharing for a deployment to get a hosted chat page
  (`/c/<public_id>`) and a one-line `widget.js` snippet for any site. Conversations are stored server-side
  with memory (follow-up questions work), owners can read transcripts, and every answer shows its sources and a
  grounded badge. Protection: per-IP / per-share / global rate limits, a daily message cap counted in Postgres,
  an on/off switch and link rotation. The link is not domain-locked (stated plainly in the UI).
- **Website sources:** import a page, a sitemap or pages under a path (≤ 20) into a knowledge base through an
  SSRF-hardened fetcher (public addresses only, every redirect re-checked, robots.txt respected, size and rate
  caps). Re-sync skips unchanged pages, re-indexes changed ones and removes vanished ones; citations link back.
- **First run & trust:** one-click sample project (documents, flow, deployment, evaluation — no API key needed),
  a getting-started checklist, an active-LLM banner and grounded badges on playground answers.
- **Platform:** daily usage counters, per-API-key rate limits, an append-only audit log (Settings → Audit log).
- Built by three agents who proposed, cross-reviewed and agreed the scope: see [`docs/v0.5/`](docs/v0.5/) and
  [`docs/v0.5-plan.md`](docs/v0.5-plan.md).

## What's new in v0.4

- **Evaluation studio:** datasets of test questions (expected answer and expected source documents; import
  JSON/JSONL/CSV, export JSON), evaluate a flow version or a code pipeline in the background worker, and read a
  report: retrieval metrics (hit rate@k, precision@k, recall@k, MRR), answer metrics (exact match, contains
  answer, token F1), groundedness and an optional LLM judge (Gemini). A metric only appears when the case has the
  data for it, and evaluator failures are shown as errors, never as 0. Per-case details, re-run errored cases,
  cancel, and compare two runs. See [`docs/v0.4-plan.md`](docs/v0.4-plan.md) for the API.
- **Monitoring dashboard:** runs, error rate, p50/p95 latency, tokens, cost (shown as "—" when no provider
  reports it), runs and latency over time, breakdowns by source (flow, playground, deployment, evaluation),
  flow, deployment and node type, top errors, recent failures and playground feedback; 24h/7d/30d windows,
  auto-refresh every 30 s. Deployment invocations are now recorded as `deployment` runs linked to their
  deployment.

## What's new in v0.3

- **Code pipelines (LangGraph):** write a RAG pipeline as a LangGraph graph chosen from real retrieval techniques
  (hybrid search, RRF, MMR, multi-query, HyDE, reranking, corrective grading, compression, self-check). The Pipeline
  Studio draws the compiled graph as a flow and animates each stage live. See [`docs/pipelines.md`](docs/pipelines.md).
- **AI builder (Gemini):** generate a flow, a code pipeline or Python code from a prompt.
- **AI Copilot:** a project assistant that proposes flows, pipelines, knowledge bases, deployments, secrets and
  navigation. Nothing changes until you click *Apply*, and secret values never pass through the AI.
- **Automatic LLM selection:** your personal key, then a project secret, then the built-in Gemini key, then the
  local demo model.

Full list in [`CHANGELOG.md`](CHANGELOG.md).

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

### v0.2 (see [`CHANGELOG.md`](CHANGELOG.md) and [`docs/agent-status.md`](docs/agent-status.md))

- **Theme:** Light / Dark / System toggle in the header and on the auth pages, persisted in the browser.
- **Bring your own LLM key, or use the built-in Gemini:** each user adds personal Gemini / Anthropic / OpenAI keys
  under *Account → My API keys* (encrypted with AES-256-GCM, write-only, owner-only) and picks one in the
  Playground or on LLM / Agent / Router nodes. With no key selected, RAGForge uses the user's default key, then the
  operator's built-in key (`RAGFORGE_GEMINI_API_KEY`, with `RAGFORGE_DEFAULT_LLM_PROVIDER=gemini`).
- **Project secrets:** encrypted per-project secrets (e.g. MCP server auth headers), referenced by name, never
  returned by the API. See [`docs/security.md`](docs/security.md).
- **Orchestration nodes:** a tool-using Agent node (built-in KB search, calculator, current time, MCP tools),
  an LLM Router node and a Merge node. Each agent step is recorded in the run trace.
- **Flow templates:** "New from template" gallery (RAG Q&A, Agentic RAG, router to specialist agents, research
  agent with MCP tools).
- **Deployments and API keys:** publish a flow version as an authenticated HTTP endpoint
  (`POST /api/v1/public/deployments/{slug}/invoke`). Keys are shown once and can be revoked.
- **MCP server and client:** RAGForge exposes its knowledge bases, deployments and an `ask` tool over MCP
  (streamable HTTP, API-key auth). It can also call external MCP servers from flows.
- **Demo seed script:** `infra/scripts/seed_demo.py` creates a demo project end to end (see below).

### Code pipelines (LangGraph)

A code pipeline is a `PipelineSpec` (which techniques to use) compiled into a LangGraph `StateGraph`. The graph
the server runs is the same graph the Pipeline Studio draws, so the picture is never out of date.

- **Techniques:** similarity search (pgvector), PostgreSQL full-text keyword search, hybrid retrieval with
  reciprocal rank fusion, MMR, multi-query, HyDE, query decomposition, BM25 and LLM reranking, corrective RAG
  (grading with a query-rewrite loop), contextual compression and a groundedness self-check.
- **Presets:** Naive similarity RAG, Hybrid search + RRF, Multi-query + MMR, HyDE, Corrective RAG (CRAG) and
  "Advanced: everything on".
- **Pipeline Studio:** live flow view, per-stage trace, compare mode, Python code export, deploy as an API.
- **Flow node:** `rag.code_pipeline` runs a saved pipeline inside any flow.
- **Endpoints** (JWT auth; project access checked):

| Method and path | Purpose |
|---|---|
| `GET /api/v1/pipeline-presets` | List the presets |
| `POST /api/v1/pipelines/compile` | Compile a spec into the topology (nodes, edges, layout) and Python code |
| `GET`, `POST /api/v1/projects/{project_id}/pipelines` | List or create code pipelines |
| `GET`, `PATCH`, `DELETE /api/v1/projects/{project_id}/pipelines/{pipeline_id}` | Read, update or delete a pipeline |
| `POST /api/v1/projects/{project_id}/pipeline-runs` | Run a pipeline and return the answer and per-stage trace |
| `POST /api/v1/projects/{project_id}/pipeline-runs/stream` | Same request; streams Server-Sent Events |
| `POST /api/v1/projects/{project_id}/pipelines/{pipeline_id}/flow` | Create a flow that wraps the pipeline, ready to deploy |

Example (replace the placeholders; never paste real tokens into scripts or commits):

```bash
export API=http://localhost:8000
export TOKEN=...                 # access token from sign-in
export PROJECT_ID=...            # project UUID
export PIPELINE_ID=...           # saved code pipeline UUID

curl -sS -X POST "$API/api/v1/projects/$PROJECT_ID/pipeline-runs" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d "{\"question\": \"What is the refund policy?\", \"pipeline_id\": \"$PIPELINE_ID\"}"
```

Without `pipeline_id`, send a `spec` (and optionally `knowledge_base_id`) instead.

### AI builder and Copilot

Gemini helps in three places. All AI endpoints live under `/api/v1/projects/{project_id}/ai` and use the same
automatic LLM choice as the rest of the app (personal key, project secret, built-in Gemini, then local demo).

- **Generate flows:** `POST .../ai/flows/generate` turns a prompt into a validated flow. Graphs that fail
  validation get one repair round; with `create: true` a valid flow is saved as version 1.
- **Generate pipelines:** `POST .../ai/pipelines/generate` proposes a `PipelineSpec` from a prompt.
- **Generate code:** `POST .../ai/code/generate` adapts the Python for a spec. The code is checked for syntax and
  is never executed by the server.
- **Copilot:** `POST .../ai/copilot` chats with the project. It reads project resources and returns *proposals*
  (create flow, pipeline, knowledge base, deployment, secret, or navigate). Proposals run only when you click
  *Apply*. Secrets are created by name and description only; values are entered in the Secrets page.
- **Status:** `GET .../ai/status` reports the provider and model, and `local_demo: true` when only the demo model
  is available (the features still work with deterministic fallbacks).

Not built yet (shown as "Planned" in the UI): evaluation, experiment comparison, monitoring, Docker Compose
(deferred, see ADR 0005).

## Providers

| Kind | Provider | When |
|---|---|---|
| Embeddings | `local-hash` | Default. Deterministic local demo embeddings (lexical, no model). |
| Embeddings | `openai` | Set `RAGFORGE_OPENAI_API_KEY` (any OpenAI-compatible endpoint via `RAGFORGE_OPENAI_BASE_URL`). |
| LLM | `local-extractive` | Default. **Local demo**: composes the answer from retrieved sources; no model is called. |
| LLM | `anthropic` | Set `RAGFORGE_ANTHROPIC_API_KEY` (model: `RAGFORGE_ANTHROPIC_MODEL`, default `claude-sonnet-5-5`). |
| LLM | `gemini` | Set `RAGFORGE_GEMINI_API_KEY` (model: `RAGFORGE_GEMINI_MODEL`, default `gemini-3.5-flash`; supports temperature). |
| Embeddings | `gemini` | Same key; `RAGFORGE_GEMINI_EMBEDDING_MODEL` (default `gemini-embedding-001`) at `RAGFORGE_GEMINI_EMBEDDING_DIMENSION` (default 768). |
| LLM / Embeddings | project secret `GEMINI_API_KEY` (v0.2) | Set the key in the project's **Secrets** page. Takes precedence over the server key for that project. Choose a credential by secret name in the LLM config. |
| LLM / Embeddings | `anthropic`, `openai` (project secrets `ANTHROPIC_API_KEY` / `OPENAI_API_KEY`, v0.2) | Same resolution as Gemini: explicit `credential` name, then the conventional project secret, then the server key. |
| Tools | MCP servers (v0.2) | Register an external server per project (`/projects/{id}/mcp-servers`). Private network targets are blocked in production (`RAGFORGE_MCP_ALLOW_PRIVATE_NETWORKS`). |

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

## Demo workspace (v0.2 seed script)

`infra/scripts/seed_demo.py` (standard library only) registers or logs in a demo account, creates the
project "RAGForge Demo (Gemini)", optionally stores `GEMINI_API_KEY` as a project secret, uploads the
handbook fixture, waits for indexing, creates flows from templates, creates an API key and a deployment
for the Agentic RAG flow, and asks one playground question.

```bash
export RAGFORGE_DEMO_EMAIL=demo@example.com
export RAGFORGE_DEMO_PASSWORD='choose-a-long-password'
export GEMINI_API_KEY=...                  # optional; never printed or logged
python3 infra/scripts/seed_demo.py --api https://ragforge-api-62iu.onrender.com
python3 infra/scripts/seed_demo.py --dry-run   # only checks GET /health (default --api http://localhost:8000)
```

The script is idempotent where cheap (it reuses resources by name). The API key token is printed once;
store it then. Render's free tier can cold-start, so the script retries gateway errors with backoff.

## Connect Claude Code (MCP, v0.2)

With a key that has the `mcp` scope (create one on the project's **API keys** page):

```bash
claude mcp add --transport http ragforge https://ragforge-api-62iu.onrender.com/api/v1/mcp --header "Authorization: Bearer rfk_..."
```

The project's **MCP** page shows the same command with your URL. The server exposes `list_knowledge_bases`,
`search_knowledge_base`, `ask`, `list_deployments` and `invoke_deployment`.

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
infra/      local DB, dev runner, audit and secret-scan scripts, demo seed script
e2e/        Playwright suites: critical path and theme (browsers not yet installed)
docs/       architecture, contracts, ADRs, testing, security, status
```
