# RAGForge Shared Contracts (v1)

Published by Agent 1. **Source of truth for cross-agent interfaces.** Code-level contracts:

| Contract | File |
|---|---|
| Config (all tunables) | `backend/app/core/config.py` |
| Error types + envelope | `backend/app/core/errors.py` |
| ORM / DB schema | `backend/app/db/models/*.py` |
| Node interface | `backend/app/nodes/contract.py` |
| Edge value types | `backend/app/nodes/values.py` |
| Flow graph schema | `backend/app/flows/schema.py` |
| Run event schema | `backend/app/runtime/events.py` |
| Job queue contract | `backend/app/jobs/contract.py` |

Changing any of these requires Agent 1 approval and updating this doc.

## 1. Conventions

- Base path `/api/v1`. JSON, `snake_case` fields, UUID ids, ISO-8601 UTC timestamps.
- Auth: `Authorization: Bearer <JWT>` on all endpoints except `/health`, `/ready`, `/auth/register`, `/auth/login`.
- Tenancy: every project-scoped route is `/projects/{project_id}/...`; the service layer
  loads the project filtered by the caller's `organization_id` and returns **404** (not 403) when
  it is not visible. Child resources are always queried with `project_id` in the WHERE clause.
- Errors: every non-2xx body is `{"error": {"code", "message", "details"?, "request_id"}}`.
  Request-schema failures → 422 `code="request_validation_failed"`, `details.errors=[{loc,msg}]`.
- Every response carries `X-Request-ID` (echoed if the client sent one).
- Lists return `{"items": [...]}` (no pagination in MVP; ordered newest first unless noted).

## 2. Endpoints

### Health
- `GET /health` → `{"status":"ok"}` (liveness, no DB)
- `GET /ready` → `{"status":"ready","checks":{"database":"ok","pgvector":"ok"}}` or 503

### Auth (Agent 3)
- `POST /auth/register` `{email, password, display_name}` → `201 {access_token, token_type:"bearer", user}` (creates a personal organization)
- `POST /auth/login` `{email, password}` → `{access_token, token_type, user}`; bad creds → 401
- `GET /auth/me` → `User {id, email, display_name, organization_id, created_at}`

### Projects (Agent 3)
- `GET /projects` → `{items: Project[]}`
- `POST /projects` `{name, description?}` → 201 `Project`
- `GET /projects/{pid}` → `Project`
- `PATCH /projects/{pid}` `{name?, description?}` → `Project`
- `DELETE /projects/{pid}` → 204
- `GET /projects/{pid}/overview` → `{project, counts:{knowledge_bases, documents, flows, runs}, recent_runs: RunSummary[]}`

`Project = {id, name, description, created_at, updated_at}`

### Knowledge bases (Agent 4)
- `GET /projects/{pid}/knowledge-bases` → `{items: KnowledgeBase[]}`
- `POST /projects/{pid}/knowledge-bases` `{name, description?, chunk_size?, chunk_overlap?, embedding_provider?}` → 201
- `GET|PATCH|DELETE /projects/{pid}/knowledge-bases/{kbid}` (PATCH: name/description only; chunk params require reindex)
- `GET /embedding-providers` → `{items:[{id, display_name, model, dimension, configured:bool, local_demo:bool}]}`

`KnowledgeBase = {id, project_id, name, description, embedding_provider, embedding_model, embedding_dimension, chunk_size, chunk_overlap, document_count, chunk_count, created_at, updated_at}`

### Documents & chunks (Agent 4)
- `POST /projects/{pid}/knowledge-bases/{kbid}/documents` multipart `file` → 202 `Document` (status `queued`; 413/415 on limit/type errors)
- `GET /projects/{pid}/knowledge-bases/{kbid}/documents` → `{items: Document[]}`
- `GET /projects/{pid}/knowledge-bases/{kbid}/documents/{did}` → `Document`
- `DELETE .../documents/{did}` → 204 (removes file, chunks, vectors)
- `POST .../documents/{did}/reindex` → 202 `Document` (re-queued; allowed for `indexed` and `failed`)
- `GET .../documents/{did}/chunks` → `{items: Chunk[]}` (ordered by chunk_index; no embedding vectors)
- `POST /projects/{pid}/knowledge-bases/{kbid}/search` `{query, top_k?, score_threshold?, metadata_filter?}` → `RetrievalResult`

`Document = {id, knowledge_base_id, filename, content_type, size_bytes, status: queued|processing|indexed|failed|deleted, error_message, metadata, chunk_count, created_at, updated_at, indexed_at}`
`Chunk = {id, document_id, chunk_index, content, char_start, char_end, metadata}`
`metadata_filter` = `{key: value}` exact-match on chunk/document metadata (applied in SQL, pre-ranking).

### Node types & flows (Agent 3)
- `GET /node-types` → `{items: NodeDefinition[]}` (see `nodes/contract.py`; `config_schema` is JSON Schema)
- `GET /projects/{pid}/flows` → `{items: FlowSummary[]}`
- `POST /projects/{pid}/flows` `{name, description?, graph?}` → 201 `Flow` (graph defaults to empty)
- `GET /projects/{pid}/flows/{fid}` → `Flow = {id, project_id, name, description, graph: FlowGraph, latest_version, created_at, updated_at}`
- `PUT /projects/{pid}/flows/{fid}` `{name?, description?, graph?}` → `Flow` (saves draft)
- `DELETE /projects/{pid}/flows/{fid}` → 204
- `POST /projects/{pid}/flows/{fid}/validate` `{graph?}` → `{valid: bool, issues: ValidationIssue[]}` (validates body graph or saved draft)
- `POST /projects/{pid}/flows/{fid}/versions` `{note?}` → 201 `FlowVersion` (snapshots current draft; refuses invalid graphs with 422)
- `GET /projects/{pid}/flows/{fid}/versions` → `{items: FlowVersion[]}`; `GET .../versions/{n}`; `POST .../versions/{n}/restore` → `Flow`
- `POST /projects/{pid}/flows/{fid}/runs` `{inputs: {<input node id>: string}, version?: int}` → 202 `Run` (validates first; 422 with issues if invalid)

`FlowSummary = {id, name, description, latest_version, node_count, updated_at}`

### Runs (Agent 3)
- `GET /projects/{pid}/runs?flow_id=&source=` → `{items: RunSummary[]}`
- `GET /projects/{pid}/runs/{rid}` → `RunDetail = Run + {node_runs: NodeRun[]}`
- `GET /projects/{pid}/runs/{rid}/events?after=<seq>` → `{items: RunEvent[]}`
- `GET /projects/{pid}/runs/{rid}/stream` → SSE. Each SSE message: `id: <sequence>`, `event: <type>`, `data: <RunEvent JSON>`. Supports `Last-Event-ID` / `?after=` to resume. Stream closes after a terminal run event. Keep-alive comments every 15s. (EventSource cannot send headers, so the stream also accepts `?access_token=`.)
- `POST /projects/{pid}/runs/{rid}/cancel` → 202 `Run`

`Run = {id, project_id, flow_id, flow_version, source: flow|playground, status: queued|running|succeeded|failed|cancelled, inputs, outputs, error:{code,message}|null, metrics:{duration_ms, prompt_tokens, completion_tokens, total_tokens, cost_usd (null when unknown)}, created_at, started_at, finished_at}`
`RunSummary = Run minus graph_snapshot`
`NodeRun = {node_id, node_type, status, inputs, outputs, error, metrics, logs:[{ts, level, message}], attempts, duration_ms, started_at, finished_at}`

### Playground (Agent 3; RAG nodes by Agent 4)
- `GET /projects/{pid}/playground/sessions` / `POST` `{title?, knowledge_base_id?}` / `DELETE .../{sid}`
- `GET /projects/{pid}/playground/sessions/{sid}/messages` → `{items: Message[]}` (oldest first)
- `POST /projects/{pid}/playground/sessions/{sid}/messages` `{question, knowledge_base_id, config: PlaygroundConfig}` → 202 `{user_message, assistant_message, run}`. The assistant message starts `status:"pending"`; it is finalized by the run (content + citations). Client follows `run` via the SSE stream then refetches messages.
- `POST .../messages/{mid}/feedback` `{rating: 1|-1}` → Message
- `DELETE .../sessions/{sid}/messages` → 204 (clear session)

`PlaygroundConfig = {top_k?, score_threshold?, metadata_filter?, system_prompt?, prompt_template?, llm_provider?, model?, temperature?, max_tokens?, no_answer_behavior?: "refuse"|"answer_anyway"}`
`Message = {id, role: user|assistant, content, status: pending|complete|failed, run_id, citations: CitationSource[], config, feedback, created_at}`

The playground executes the built-in RAG graph `Input → Knowledge Base → Retriever → Prompt Template → LLM → Output` through the **same runtime** as visual flows.

### Providers (Agent 4)
- `GET /llm-providers` → `{items:[{id, display_name, models:[...], default_model, configured, local_demo}]}`

## 3. Node types (registry IDs)

| Type | Owner | Inputs | Outputs | Config |
|---|---|---|---|---|
| `core.input` | A3 | – | `text: text` | `{name, default_value?}` — value comes from run `inputs[node_id]` |
| `core.output` | A3 | `value: any` | – | `{name}` — run `outputs[node_id]` |
| `core.text_transform` | A3 | `text: text` | `text: text` | `{operation: trim\|lowercase\|uppercase\|template, template?}` (`{{text}}` placeholder) |
| `core.condition` | A3 | `text: text` | `true: text`, `false: text` | `{operator: contains\|equals\|not_empty\|regex, value?, case_sensitive?}` — only the matching port is active |
| `rag.knowledge_base` | A4 | – | `knowledge_base: knowledge_base` | `{knowledge_base_id}` — validate exists in project |
| `rag.retriever` | A4 | `query: text`, `knowledge_base: knowledge_base` | `retrieval: retrieval` | `{top_k, score_threshold, metadata_filter}` |
| `rag.prompt_template` | A4 | `question: text`, `retrieval: retrieval` (optional) | `prompt: prompt` | `{system_prompt, template, no_answer_behavior, no_answer_text}` |
| `rag.llm` | A4 | `prompt: prompt` | `answer: answer`, `text: text` | `{provider, model, temperature, max_tokens}` |

Edge compatibility: source type == target type, or target type `any`. An input port accepts at most one edge.
Nodes are registered in `backend/app/nodes/registry.py` (Agent 3), which imports `app.nodes.core.*` (A3) and `app.nodes.rag.*` (A4).

## 4. Execution model

1. `POST .../runs` → validate graph → insert `Run(status=queued, graph_snapshot)` + `run.queued` event + `Job(kind=execute_run)` in one transaction.
2. Worker claims job (`FOR UPDATE SKIP LOCKED`) → runtime compiles graph (topological order) → executes nodes, persisting `NodeRun` + `RunEvent`s with strictly increasing `sequence`.
3. Node failure → node `failed`, downstream `skipped`, run `failed`. Cancellation checks `runs.cancel_requested` between nodes and cancels the running node task.
4. Per-node timeout = `definition.timeout_seconds or settings.node_default_timeout_seconds`; whole-run timeout = `settings.run_timeout_seconds`. Retries per `definition.max_retries` only for errors marked retryable (provider errors).
5. Traces store inputs/outputs with values of fields listed in `secret_config_fields` and any key matching `api_key|secret|token|password` redacted as `"***"`.

## 5. Ingestion model

Upload (API) → validate size/extension/signature → store under `storage_root/<project>/<kb>/<uuid><ext>` → `Document(queued)` + `Job(ingest_document, {document_id})` → worker: `processing` → parse → normalize → reject empty text (`failed`, message) → chunk → embed (batched) → replace chunks → `indexed` (chunk_count, indexed_at). Any failure → `failed` with sanitized `error_message`; reindex re-queues.

## 6. File ownership

| Area | Owner |
|---|---|
| `backend/app/core/`, `db/`, `nodes/contract.py`, `nodes/values.py`, `flows/schema.py`, `runtime/events.py`, `jobs/contract.py`, `docs/architecture.md`, `docs/contracts.md`, `docs/decisions/`, root README | Agent 1 |
| `frontend/**` | Agent 2 |
| `backend/app/{api,auth,projects,flows,runtime,runs,jobs,playground,observability}/`, `app/main.py`, `app/worker.py`, `app/nodes/{registry.py,core/}`, `alembic/` | Agent 3 |
| `backend/app/{knowledge_bases,ingestion,rag,providers}/`, `app/nodes/rag/` | Agent 4 |
| `infra/`, `.github/`, `Makefile`, `docs/{testing,security}.md`, `backend/tests/conftest.py` + fixtures, `e2e/` | Agent 5 |

Tests live in `backend/tests/<area>/` owned by the area's owner.

## 7. Python integration points (cross-agent)

| Symbol | Owner | Used by |
|---|---|---|
| `app.main.create_app() -> FastAPI` | A3 | tests, uvicorn (`app.main:app`) |
| `app.api.deps.DbSession`, `AppSettings` | A1 | all routers |
| `app.auth.dependencies.CurrentUser` | A1 | all protected routers |
| `app.projects.access.get_accessible_project(session, project_id, user) -> Project` | A1 | all project-scoped services |
| `app.jobs.queue.enqueue_job(session, kind: JobKind, payload: dict, project_id: UUID \| None) -> Job` | A3 | A4 (ingestion), A3 (runs) |
| `app.jobs.handlers` registry: `{JobKind.INGEST_DOCUMENT: app.ingestion.pipeline.handle_ingest_job, JobKind.EXECUTE_RUN: app.runtime.executor.handle_execute_run_job}` | A3 (wires) | worker |
| `app.ingestion.pipeline.handle_ingest_job(payload, session_factory, settings)` (a `JobHandler`) | A4 | worker |
| `app.jobs.worker.run_pending_jobs(session_factory, settings) -> int` (drain queue; used by tests) and `app.worker` (`python -m app.worker` loop) | A3 | tests, ops |
| `app.knowledge_bases.router.router` (KB + documents + chunks + search) and `app.providers.router.router` (`/embedding-providers`, `/llm-providers`) — `APIRouter`s without prefix; A3 mounts them under `/api/v1` | A4 | `app.api.router` |
| `app.nodes.rag` exports `RAG_NODE_HANDLERS: list[type[NodeHandler]]`; `app.nodes.core` exports `CORE_NODE_HANDLERS` | A4 / A3 | `app.nodes.registry` |
| `app.runtime.runs.create_run(session, *, project_id, graph, inputs, source, flow_id, flow_version, user_id) -> Run` (validate + insert run + queued event + enqueue job) | A3 | flows routes, playground |
| `tests/conftest.py` fixtures: `settings`, `session_factory`, `db_session`, `client`, `register_user`, `auth_headers`, `drain_jobs` | A1/A5 | all tests |

Schema migrations: only Agent 3 adds Alembic revisions (on request from others). The initial revision is generated
from `app/db/models` by Agent 1.

## 8. v0.2 additions

Added 2026-11-29 from `docs/v0.2-plan.md` (Contracts S, T, D). Paths were cross-checked against the
routers at integration time; if a router differs, the router is authoritative and this section is fixed.
All v0.2 routes keep the conventions in section 1 (envelope, 404-for-invisible, `{items}` lists).

### Secrets (Contract S)
- `GET /projects/{pid}/secrets` → `{items: SecretOut[]}`
- `POST /projects/{pid}/secrets` `{name, value, description?}` → 201 `SecretOut` (409 on duplicate name)
- `PATCH /projects/{pid}/secrets/{sid}` `{value?, description?}` → `SecretOut`
- `DELETE /projects/{pid}/secrets/{sid}` → 204
- `SecretOut = {id, name, description, preview, created_at, updated_at, last_used_at}`. `preview` is `"••••abcd"`
  or `""` (values under 12 characters). **No endpoint returns a value.**
- `name` matches `^[A-Z][A-Z0-9_]{0,63}$`.
- `GET /projects/{pid}/providers` → same shape as `GET /llm-providers`/`/embedding-providers`, with `configured`
  reflecting project secrets and `credential_source: "server" | "project_secret" | null`.
- Node config field `credential` holds a secret **name**, never a value.

### Agent tools and orchestration nodes (Contract T)
- Python: `app.orchestration.tools.AgentTool(name, description, parameters, call)`; `name` matches
  `^[a-zA-Z0-9_-]{1,64}$`.
- `orchestration.agent`: inputs `task: text` (required), `context: any`; outputs `answer: answer`, `text: text`.
  Config: `provider`, `model`, `credential`, `system_prompt`, `max_steps` (capped by settings), `temperature`,
  `knowledge_base_ids`, `builtin_tools` (`knowledge_base_search`, `calculator`, `current_time`), `mcp_server_ids`.
  Each step is logged and returned in the answer metadata as `steps`.
- `orchestration.router`: input `text`; outputs `route_a`, `route_b`, `route_c`, `fallback` (text). Only the chosen
  port is active.
- `orchestration.merge`: inputs `a`, `b`, `c`, `d` (optional); output `text`; config `separator` / `template`.
- `GET /flow-templates` → `[{id, name, description, tags, node_count}]` (bare list, as in the plan; verify against the router)
- `POST /projects/{pid}/flows/from-template` `{template_id, name?, knowledge_base_id?}` → 201 `Flow`.
  Templates include "RAG Q&A", "Agentic RAG (tool-using agent)", "Router: support triage → specialist agents"
  and "Research agent with MCP tools".

### API keys (Contract D)
- `GET /projects/{pid}/api-keys` → `{items: ApiKeyOut[]}`
- `POST /projects/{pid}/api-keys` `{name, scopes?: ["invoke","mcp"]}` → 201 `{api_key: ApiKeyOut, token: "rfk_..."}`.
  `token` is returned **once**.
- `DELETE /projects/{pid}/api-keys/{kid}` → 204 (revoke)
- `ApiKeyOut = {id, name, prefix, scopes, created_at, last_used_at, revoked_at}`

### Deployments (Contract D)
- `GET /projects/{pid}/deployments` → `{items: DeploymentOut[]}`
- `POST /projects/{pid}/deployments` `{flow_id, name, slug?, flow_version_id?}` → 201 `DeploymentOut`. Pins the latest
  version when `flow_version_id` is omitted. `slug` is globally unique, `^[a-z0-9-]{3,48}$`.
- `PATCH /projects/{pid}/deployments/{did}` `{status?: "active"|"paused", flow_version_id?, name?}`
- `DELETE /projects/{pid}/deployments/{did}` → 204
- `DeploymentOut = {id, name, slug, flow_id, flow_version_id, flow_version_number, status, invoke_url, created_at,
  updated_at, last_invoked_at, invocation_count}`
- Public: `POST /public/deployments/{slug}/invoke` with `Authorization: Bearer rfk_...` (scope `invoke`, key from the
  deployment's project), body `{inputs: {...}}` → `{run_id, status, outputs, error?}`. Synchronous up to the settings
  timeout; the run is recorded in Runs. Per-key in-memory rate limit (`RAGFORGE_DEPLOYMENT_RATE_LIMIT_REQUESTS` per
  `RAGFORGE_RATE_LIMIT_WINDOW_SECONDS`).

### MCP server (Contract D)
- `POST /mcp`: MCP streamable HTTP, JSON-RPC 2.0. Methods: `initialize`, `notifications/initialized`, `ping`,
  `tools/list`, `tools/call`. JSON responses only. `GET /mcp` → 405.
- Auth: `Authorization: Bearer rfk_...` with scope `mcp`; the project is the key's project. Per-key in-memory limit
  `RAGFORGE_MCP_RATE_LIMIT_REQUESTS` per window.
- Tools: `list_knowledge_bases`, `search_knowledge_base {knowledge_base_id, query, top_k?}`,
  `ask {question, knowledge_base_id?}`, `list_deployments`, `invoke_deployment {slug, inputs}`.
- `GET /projects/{pid}/mcp/connection` → `{url, claude_code_command, claude_desktop_config}`

### MCP client (Contract D)
- `GET /projects/{pid}/mcp-servers` → `{items: McpServerOut[]}`; `POST` `{name, url, headers_credential?, header_name?}`
  (`headers_credential` is a secret **name**; `header_name` defaults to `Authorization`).
- `PATCH` / `DELETE /projects/{pid}/mcp-servers/{sid}`
- `POST /projects/{pid}/mcp-servers/{sid}/refresh` → `{tools: [{name, description, input_schema}]}`
- `POST /projects/{pid}/mcp-servers/{sid}/call` `{tool, arguments}` → `{content, is_error}`
- `McpServerOut = {id, name, url, header_name, headers_credential, enabled, tools, last_refreshed_at, created_at}`
- Node `tools.mcp_tool` (category `tools`): input `input: any`; outputs `text: text`, `result: any`; config
  `server_id`, `tool`, `arguments` (JSON object; string values may contain `{{input}}`).
- SSRF guard: see `docs/security.md` ("v0.2 additions").
