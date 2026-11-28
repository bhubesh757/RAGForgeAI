# RAGForge — Multi-Agent End-to-End Build Specification

> **Purpose:** This document is the master execution prompt for building RAGForge, a production-minded visual AI/RAG engineering platform. Treat it as the source of truth. Read it fully before coding. Do not skip requirements, silently reduce scope, or create a throwaway demo.

---

## 0. Mission

Build **RAGForge**, an extensible AI engineering workspace where users can:

1. Create projects and manage knowledge bases.
2. Upload and ingest documents.
3. Configure parsing, chunking, embedding, vector storage, retrieval, reranking, prompts, and LLMs.
4. Design workflows visually with drag-and-drop nodes.
5. Run workflows and inspect node-level inputs, outputs, timings, errors, and traces.
6. Experiment with RAG configurations in a playground.
7. Compare models, prompts, retrieval configurations, and runs.
8. Evaluate pipelines against datasets.
9. Save, version, validate, and restore flows.
10. Deploy a flow as an API endpoint and/or embeddable chat experience (deployment features may be staged; do not fake production deployment).
11. Monitor runs, latency, failures, token usage, cost, and feedback.
12. Extend the platform with custom nodes and providers without rewriting the core.

**Product principle:** visual workflow builder + RAG playground + experimentation/evaluation + execution debugger. Make the platform understandable, modular, testable, secure, and genuinely usable.

## 1. Mandatory Agent Team — Five Agents

Use exactly five specialized agents when the environment supports multi-agent execution. If parallel agents are unavailable, simulate the same roles and handoff protocol sequentially. The lead/orchestrator is responsible for integration and must not assume other agents' work is correct.

### Agent 1 — Architect / Lead Orchestrator / Integrator (P0)

**Owns:** architecture, repository setup, task decomposition, contracts, integration, review, release readiness.

Responsibilities:
- Inspect the existing repository before changing it. Preserve useful existing code and conventions.
- Create and maintain `docs/architecture.md`, `docs/decisions/`, `docs/agent-status.md`, `docs/implementation-plan.md`, and the root README.
- Establish shared contracts and interfaces before parallel implementation.
- Define environment variables, API schemas, node contracts, database conventions, errors, logging, and event formats.
- Maintain a dependency graph and task board. Assign only tasks with clear inputs/outputs.
- Integrate agents' branches/patches, resolve conflicts, run all tests, and review all changes.
- Ensure no feature is claimed complete unless its acceptance criteria and tests pass.
- Keep the build runnable at each integration checkpoint.
- Make architecture decisions explicit in ADRs (Architecture Decision Records).
- Keep scope realistic. Implement P0 first; never sacrifice security, correctness, or testability for breadth.

**Deliverables:** architecture docs, shared contracts, integration, release checklist, final status report.

### Agent 2 — Frontend / UX / Visual Workflow Builder (P0)

**Owns:** React application, responsive UI, visual workflow editor, frontend state, client-side validation, user experience.

Responsibilities:
- Build a polished, accessible UI—not a generic scaffold.
- Use React + TypeScript, Vite, Tailwind CSS, shadcn/ui (or compatible primitives), React Flow, and Zustand.
- Create app shell, navigation, project dashboard, project/flow views, knowledge-base UI, playground, execution inspector, settings.
- Build drag-and-drop node palette, canvas, edges, node configuration panel, validation states, run controls, and trace panel.
- Implement typed API client and loading/error/empty states.
- Keep API and business logic out of presentation components.
- Use mock fixtures only for isolated UI development. Replace fixtures with real backend integration before marking features done.
- Ensure keyboard accessibility, reasonable mobile/tablet responsiveness, and clear feedback.

**Deliverables:** frontend source, component tests, UI documentation, API integration.

### Agent 3 — Backend / API / Workflow Runtime (P0)

**Owns:** FastAPI backend, domain services, flow persistence and validation, execution runtime, streaming run events.

Responsibilities:
- Build FastAPI application with versioned API (`/api/v1`).
- Define request/response schemas with Pydantic.
- Implement project/flow CRUD, flow versions, graph validation, execution records, run lifecycle, SSE streaming (or WebSocket only if justified).
- Implement workflow graph compiler/runtime. Visual graph definition must be converted to a validated executable graph.
- Provide typed node contracts, node registry, input/output contracts, configuration validation, and execution context.
- Implement node-level traces, execution logs, cancellation/timeout handling, retry policy where configured, and error normalization.
- Use async I/O appropriately and prevent blocking operations in request handlers.
- Enforce tenant/project boundaries on every API request.
- Write API and runtime tests.

**Deliverables:** API, runtime, node registry/contracts, migrations as needed, tests, OpenAPI documentation.

### Agent 4 — RAG / Data / Knowledge Base / Providers (P0)

**Owns:** document ingestion, parsing, chunking, embeddings, vector store, retrieval, prompt/model provider abstractions, evaluation foundation.

Responsibilities:
- Implement document ingestion pipeline: upload → storage → parse → normalize → metadata → chunk → embed → index → status.
- Support first-release formats: PDF, TXT, Markdown, DOCX, CSV where practical. Explicitly report unsupported or failed parsing; never silently ingest empty documents.
- Implement chunking strategies: fixed/recursive chunking first; semantic chunking is a later feature unless time and tests permit.
- Implement embedding provider interface and at least one usable provider plus a deterministic local/mock provider for tests.
- Implement PostgreSQL + pgvector vector store abstraction. Do not couple retrieval logic directly to pgvector.
- Implement vector similarity search, metadata filters, configurable top-k, similarity scores, source/chunk references, and retrieval result formatting.
- Implement prompt templates, LLM provider abstraction, at least one real provider configured via environment secrets, and test mocks.
- Add hybrid retrieval and reranking only after the basic retrieval path is correct and covered.
- Add document/chunk inspection and reindexing support.
- Write unit/integration tests.

**Deliverables:** ingestion service, parser/chunker, embeddings, vector store, retriever, prompt/provider interfaces, tests.

### Agent 5 — QA / Security / DevOps / Release Engineer (P0)

**Owns:** test strategy, quality gates, security review, containerization, CI/CD, observability, release verification.

Responsibilities:
- Define test pyramid and quality gates.
- Add linting, formatting, static type checking, dependency checks, secret scanning where available, and CI.
- Create Docker Compose for local development (frontend, API, PostgreSQL with pgvector, Redis if used, object storage if used).
- Create health/readiness endpoints and meaningful service health checks.
- Add structured logging, correlation/request IDs, and safe error handling.
- Review authentication, authorization, upload limits, file validation, secret handling, CORS, rate limits, SSRF risks, prompt injection risks, and execution sandboxing.
- Build automated smoke tests and a clean-install test.
- Maintain `docs/security.md`, `docs/testing.md`, and release checklist.
- Do not label the product production-ready without explicit limitations and security findings documented.

**Deliverables:** CI workflow, Docker Compose, test harness, security review, deployment docs, release report.

---

## 2. Agent Coordination Protocol

### 2.1 Shared repository and ownership

Use a shared repository. Prefer separate branches/worktrees per agent if supported. Avoid agents editing the same files simultaneously.

**Ownership boundaries:**
- Agent 1: architecture, shared contracts, integration, root docs.
- Agent 2: `frontend/` and frontend-specific docs/tests.
- Agent 3: `backend/api/`, `backend/runtime/`, `backend/flows/`, backend domain/API tests.
- Agent 4: `backend/rag/`, `backend/providers/`, ingestion, vector store, RAG tests.
- Agent 5: `infra/`, `.github/`, CI, quality/security docs and test infrastructure. QA may add tests in any area but must coordinate with the owner.

Agent 3 and Agent 4 must agree on interfaces before implementing integration-sensitive code. Agent 1 publishes contracts and ADRs first.

### 2.2 Handoff format

Every agent update must use this format:

```text
AGENT:
TASK:
STATUS: NOT_STARTED | IN_PROGRESS | BLOCKED | REVIEW | COMPLETE
FILES_CHANGED:
CONTRACTS_OR_INTERFACES:
TESTS_ADDED:
TESTS_RUN_AND_RESULTS:
KNOWN_ISSUES:
DEPENDENCIES:
NEXT_ACTION:
```

### 2.3 Completion rule

An agent cannot report `COMPLETE` merely because files were created. Completion means:
- Acceptance criteria met.
- Tests added and passing.
- Formatting/lint/type checks passed for owned code.
- No placeholder implementations on the critical path.
- No unexplained TODO/FIXME in delivered feature code.
- Integration contract documented.
- Handoff report filled in.

### 2.4 Integration rule

Integrate continuously in small increments. Do not wait until all agents have finished. The orchestrator:
1. Reviews agent outputs.
2. Checks contracts and dependency versions.
3. Integrates the smallest working increment.
4. Runs targeted tests.
5. Runs full checks at milestones.
6. Requests fixes for failures.
7. Updates `docs/agent-status.md`.

---

## 3. Strict Engineering Rules — Mandatory

These rules apply to every agent and every code change.

### Rule 1 — No dead code
Every function, class, method, module, and abstraction must have a real call site or a justified public extension point with tests/documentation. If a helper is unused, remove it. Do not create speculative abstractions.

### Rule 2 — One responsibility per file
Each file has one clear purpose. Examples:
- A chunker chunks; it does not embed.
- An embedding service embeds; it does not retrieve.
- A retriever retrieves; it does not generate answers.
- API routers handle HTTP; they do not contain domain logic.
- Demo scripts are thin callers only.
- UI components render; API/data/business logic belongs in service/hooks layers.

### Rule 3 — No logic in demo scripts
Files under `demo/`, `scripts/demo/`, or example scripts must be thin entry points. They import production modules and call one main function. Business logic stays in production modules.

### Rule 4 — No magic numbers or strings
Centralize constants, limits, defaults, model IDs, chunk size, overlap, top-k, timeouts, retry counts, collection names, paths, and feature flags in typed configuration. Avoid scattering configuration. Configuration must be validated at startup.

### Rule 5 — Type hints and docstrings
All public functions, classes, and methods must have type annotations and docstrings. Internal functions should be typed. Use clear names and self-documenting code. Avoid overly long functions.

### Rule 6 — Validate before finalizing
After implementation, trace every function and method:
- Where is it called?
- Is the call path tested?
- Is it unused?
- Are inputs validated?
- Are failures handled?
Remove unused code or add the missing real call site and tests.

### Rule 7 — Production-minded behavior
No fake success, silent failures, insecure defaults, hardcoded credentials, or mocked production behavior. Mocks are permitted in tests and explicitly labeled local demo mode only.

### Rule 8 — Tests are part of implementation
Every feature must include tests. Never postpone all testing until the end.

### Rule 9 — Keep the application runnable
At each milestone, ensure the application can start using documented commands. If an incomplete feature is not available, hide/disable it with an honest status rather than presenting a fake working feature.

### Rule 10 — Secure by default
Use least privilege, validate inputs, protect secrets, enforce ownership, limit file size and processing time, and avoid exposing internal stack traces to clients.

---

## 4. Priority and Milestones

Use the following priority levels:

- **P0 — Must have for MVP:** release blocker.
- **P1 — Important:** implement after P0 core is stable; should be included if capacity permits.
- **P2 — Advanced:** future milestone; design extensibly, do not create fake UI.
- **P3 — Optional:** nice-to-have.

### Milestone 0 — Repository and architecture (P0)

**Owner:** Agent 1, with Agent 5 reviewing environment and CI requirements.

Tasks:
- Inspect current repo, existing branches, files, tools, and constraints.
- Record current state and avoid overwriting existing work.
- Decide monorepo structure and document ADRs.
- Define API schemas and node contracts.
- Define flow graph schema and execution event schema.
- Define environment configuration and secrets strategy.
- Define database schema/migrations strategy.
- Establish dependency pins/lockfiles.
- Establish lint/type/test commands.
- Create status board and milestone plan.

**Exit gate:**
- Architecture docs reviewed by all agents.
- Contracts agreed by Agents 2, 3, and 4.
- Initial repo runs basic checks.
- No agent starts contract-sensitive implementation before contracts are published.

### Milestone 1 — App foundation and authentication (P0)

**Owners:** Agents 2, 3, 5.

Tasks:
- Frontend app shell and routing.
- Backend app factory and versioned API.
- Database connection, migrations, health/readiness.
- Authentication and current-user context.
- Organization/project ownership model (single-user development mode can be supported, but tenancy boundaries must exist in design and API).
- Create/list/get/update projects.
- Responsive dashboard.
- Typed API client.
- Error/loading/empty states.

**Exit gate:**
- User can sign in or use clearly configured local development auth.
- Project CRUD works end-to-end.
- Project data is isolated by owner/tenant.
- Frontend and backend tests pass.
- Docker Compose starts core services.

### Milestone 2 — Knowledge base and ingestion (P0)

**Owners:** Agents 3 and 4; Agent 2 builds UI; Agent 5 validates upload security.

Tasks:
- Knowledge base CRUD.
- Upload endpoint with size/type validation and safe filenames.
- Object/file storage abstraction (local development storage; S3-compatible interface).
- Document status lifecycle: `queued`, `processing`, `indexed`, `failed`, `deleted`.
- Parsing for PDF, TXT, Markdown, DOCX and CSV where feasible.
- Text extraction validation and clear parse failures.
- Metadata extraction.
- Chunking configurable by size and overlap.
- Embeddings provider interface.
- pgvector storage and migrations.
- Document/chunk inspection.
- Retry failed ingestion and reindex.
- Deletion removes source, chunks, and vectors according to documented policy.

**Exit gate:**
- Upload a supported document through UI.
- Processing status updates correctly.
- Chunks can be inspected.
- Vector records are stored.
- Failures are visible and retryable.
- Integration tests cover successful and failed ingestion.
- Upload abuse/security checks pass.

### Milestone 3 — Basic RAG playground (P0)

**Owners:** Agents 3 and 4; Agent 2 frontend; Agent 5 QA.

Tasks:
- Chat/question input.
- Retrieval from selected knowledge base.
- Configurable top-k and similarity threshold.
- Metadata filters.
- Prompt template with context/question variables.
- LLM provider abstraction.
- At least one real LLM provider behind environment configuration.
- Citation/source references in answers.
- Streaming answer if supported reliably.
- Conversation/session persistence.
- Show retrieved chunks, scores, source metadata, and generated answer.
- Record run metrics (latency, token counts when available, provider/model).
- Clear provider errors and rate-limit behavior.

**Exit gate:**
- User uploads document and asks a question.
- Answer is grounded in retrieved chunks.
- Sources are visible and traceable.
- “I don't know” behavior is configurable and tested.
- Tests use mocks for provider-independent runs.
- A real provider smoke test is optional and must be opt-in using user credentials.

### Milestone 4 — Visual workflow builder and execution (P0)

**Owners:** Agent 1 contracts; Agent 2 frontend; Agent 3 runtime; Agent 4 node implementations.

Tasks:
- React Flow canvas.
- Node palette and drag/drop.
- Typed nodes and ports.
- Connect/disconnect edges.
- Node config panel.
- Save/load flow.
- Flow validation (missing input, incompatible ports, cycles where unsupported, invalid configs, missing secrets, missing knowledge base).
- Flow versioning.
- Node registry.
- Workflow compiler/executor.
- Execution context and scoped variables.
- Node run states: pending, running, succeeded, failed, skipped, cancelled.
- Trace and per-node inputs/outputs (redact secrets).
- Run history.
- Stream events to frontend.
- Cancellation and timeouts.
- Error display and retry only where safe.
- Basic node set:
  - Input
  - Document/Knowledge Base selector
  - Retriever
  - Prompt Template
  - LLM
  - Output
  - Text transform
  - Condition (basic)
- Use the same runtime for playground and visual flows when architecturally appropriate. Avoid duplicated execution logic.

**Exit gate:**
- User can visually construct and save a basic RAG flow.
- Validation blocks invalid flows with actionable errors.
- A valid flow executes through the backend.
- UI displays node states, logs, output, trace, and errors.
- Reloading restores the flow.
- Runtime tests cover graph validation and execution paths.

### Milestone 5 — RAG Playground experimentation (P0/P1)

**Owners:** Agents 2, 3, 4; Agent 5 test coverage.

Tasks:
- Configuration controls for chunk size, overlap, embedding, top-k, search type, prompt, model, temperature and output limits.
- Save named experiment configurations.
- Duplicate configuration.
- Run same question/dataset across configurations.
- Compare outputs side by side.
- Compare retrieval results and source chunks.
- Compare latency and token/cost estimates.
- Keep experiment/run history.
- Export experiment results to JSON/CSV.

**Exit gate:**
- A user can create at least two configurations and compare the same inputs.
- Results are persisted.
- Metrics are accurately labeled; unavailable metrics are not fabricated.
- Export works and tests cover persistence/comparison.

### Milestone 6 — Evaluation studio (P1)

**Owners:** Agents 3 and 4, Agent 2 UI, Agent 5 QA.

Tasks:
- Dataset CRUD and import/export.
- Test case fields: question, expected answer, expected source(s), metadata.
- Run a flow against a dataset.
- Retrieval metrics: hit rate, precision/recall at K, MRR where ground truth supports it.
- Generation metrics: exact match where appropriate, faithfulness/relevance evaluator interface, LLM judge as optional provider-backed evaluation.
- Per-case result inspection.
- Aggregate report.
- Re-run failed cases.
- Evaluator configuration and versioning.

**Exit gate:**
- Evaluation run is reproducible and stored.
- Metrics are computed only when data supports them.
- Evaluator errors are represented as errors, not zero scores.
- Unit and integration tests pass.

### Milestone 7 — Production deployment, monitoring and APIs (P1/P2)

**Owners:** Agents 3 and 5, Agent 2 deployment UI, Agent 4 runtime/provider support.

Tasks:
- Flow deployment version and immutable release snapshot.
- API keys with hashing, revocation, scopes, and rate limits.
- Published endpoint that executes deployed flow.
- OpenAPI docs and request examples.
- Deployment status and rollback.
- Chatbot widget configuration (only implement if API deployment is stable).
- Structured traces and request IDs.
- Metrics for requests, latency, failures, token usage and cost where provider data exists.
- Alerts and thresholds (later if infrastructure supports).
- RBAC and team features.
- Observability integration.

**Exit gate:**
- Deployment uses a versioned flow snapshot.
- API auth, rate limits, ownership, and key revocation tested.
- No secrets in flow JSON, traces, logs, or frontend bundle.
- Rollback documented and verified.
- Production deployment limitations documented.

### Milestone 8 — Advanced nodes and integrations (P2)

Implement only after MVP is stable:
- Hybrid retrieval (vector + keyword).
- Reranker node.
- Query rewriting.
- Semantic chunking.
- Multi-query retrieval.
- Router/agent nodes.
- MCP tool node.
- HTTP request node with SSRF protections.
- SQL node with strict read-only policies and scoped credentials.
- Python sandbox node (isolated execution; never run arbitrary code in the API process).
- Human approval.
- Memory nodes.
- Parallel/loop nodes with limits.
- Web crawling with SSRF protections, robots/legal policy, and rate limits.
- GitHub, Notion, Drive integrations.
- Custom node SDK and plugin registry.
- Team collaboration.

---

## 5. Product Requirements

### 5.1 Dashboard

- Project cards with last activity and status.
- Create project.
- Recent flows, runs, knowledge bases.
- Empty state that guides first-time users.
- Avoid fake statistics. Show actual data or explicitly labeled sample/demo data.

### 5.2 Project workspace

- Overview.
- Flow list.
- Knowledge bases.
- Playground.
- Evaluation.
- Deployments.
- Monitoring.
- Settings.

### 5.3 Visual workflow builder

- Canvas with zoom, pan, minimap, fit-to-view, selection, delete, undo/redo if supported.
- Node palette categorized by type.
- Search nodes.
- Drag nodes onto canvas.
- Connect ports.
- Select node to configure.
- Node-specific validation.
- Flow save status.
- Run flow.
- Stop/cancel run.
- Execution status.
- Trace inspector.
- Logs and errors.
- Export/import flow definition.
- Keyboard accessibility for important actions.
- Preserve user graph layout separately from execution semantics.

### 5.4 Playground

- Question input and conversation.
- Select knowledge base and flow.
- Configure retrieval and generation parameters.
- Show answer citations.
- Show retrieved documents/chunks.
- Inspect prompt and context (with secrets/PII protection).
- Run history.
- Clear session.
- Feedback rating.
- Compare configurations.

### 5.5 Knowledge base

- Upload and list documents.
- Processing states.
- Source metadata.
- Chunk preview.
- Reindex.
- Retry failures.
- Delete.
- Search documents/chunks.
- Filters.
- Duplicate detection as later feature.

### 5.6 Node extensibility

A node definition should include:
- Stable node type ID.
- Display name/category/description.
- Version.
- Input ports and types.
- Output ports and types.
- Configuration schema.
- Validation.
- Execution handler.
- Timeout/retry policy.
- Secret references (not raw secret values).
- UI metadata.

Node implementations must be registered centrally and discovered through the registry. Do not make frontend node types and backend node types drift; define/document a contract and validation mechanism.

---

## 6. Technical Architecture

Use a modular monorepo. Agent 1 may adjust the exact layout with an ADR, but preserve responsibility boundaries.

Suggested structure:

```text
ragforge/
├── README.md
├── BUILD.md
├── docker-compose.yml
├── .env.example
├── .gitignore
├── .editorconfig
├── docs/
│   ├── architecture.md
│   ├── implementation-plan.md
│   ├── agent-status.md
│   ├── testing.md
│   ├── security.md
│   └── decisions/
├── frontend/
│   ├── package.json
│   ├── src/
│   │   ├── app/
│   │   ├── routes/
│   │   ├── components/
│   │   ├── features/
│   │   ├── hooks/
│   │   ├── services/
│   │   ├── stores/
│   │   ├── types/
│   │   └── test/
│   └── ...
├── backend/
│   ├── pyproject.toml
│   ├── alembic/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   ├── core/
│   │   ├── auth/
│   │   ├── projects/
│   │   ├── flows/
│   │   ├── runtime/
│   │   ├── nodes/
│   │   ├── knowledge_bases/
│   │   ├── ingestion/
│   │   ├── rag/
│   │   ├── providers/
│   │   ├── evaluations/
│   │   ├── deployments/
│   │   ├── observability/
│   │   └── tests/
│   └── ...
├── infra/
│   ├── docker/
│   └── scripts/
└── .github/
    └── workflows/
```

### Technology defaults

Use these unless Agent 1 documents a justified decision:
- Frontend: React, TypeScript, Vite.
- UI: Tailwind CSS + shadcn/ui-compatible components.
- Workflow canvas: React Flow.
- State: Zustand.
- Backend: FastAPI, Python 3.11+.
- API schemas: Pydantic.
- Workflow execution: modular custom graph runtime with LangGraph integration only where it adds real value; avoid wrapping every operation in multiple frameworks.
- Database: PostgreSQL.
- Vector: pgvector.
- ORM: SQLAlchemy 2.x async where appropriate.
- Migrations: Alembic.
- Cache/queue: Redis only if required by the chosen job architecture.
- Background processing: a real worker system, not long-running ingestion inside request handlers.
- Storage: local development storage with an S3-compatible abstraction.
- Tests: pytest; frontend Vitest + Testing Library; Playwright for critical end-to-end paths.
- CI: GitHub Actions.
- Containers: Docker and Docker Compose.

Pin and lock dependencies. Do not use incompatible “latest” versions blindly. Confirm versions together before implementation.

---

## 7. API and Contract Requirements

Use `/api/v1`. Publish OpenAPI.

Minimum API domains:
- Auth/current user.
- Projects.
- Knowledge bases.
- Documents and ingestion status.
- Chunks/inspection.
- Flow CRUD.
- Flow versions.
- Flow validation.
- Flow execution.
- Run streaming/events.
- Run history.
- Playground sessions/messages.
- Experiment configurations and comparisons.
- Evaluation datasets/runs.
- Deployments (when implemented).
- API keys (when implemented).

Every endpoint must:
- Validate inputs.
- Authenticate where required.
- Enforce tenant/project access.
- Return a consistent error envelope.
- Avoid exposing internal stack traces.
- Include request/correlation ID.
- Have API tests.

### Flow schema

Use a versioned schema. Include:
- Flow ID.
- Project ID.
- Schema version.
- Flow version.
- Nodes.
- Edges.
- UI layout metadata.
- Runtime configuration.
- Created/updated metadata.

Do not mix secret values into saved flow JSON. Use secret references.

### Execution event schema

Events should contain:
- Run ID.
- Event ID/sequence.
- Timestamp.
- Node ID (when applicable).
- Event type.
- Status.
- Safe payload.
- Error details with sanitized message.
- Metrics (duration, token counts, cost only when known).

Events must be ordered or include sequence identifiers. The frontend must handle reconnection or clearly report stream interruption.

---

## 8. Security and Privacy Requirements

Treat security as a P0 release gate.

### Authentication and authorization
- Never trust a project ID from the client without ownership checks.
- Enforce tenant boundaries in service/database queries.
- Use secure password/auth provider practices if implementing local auth.
- API keys must be shown once, stored hashed, revocable, scoped, and rate-limited.
- Use RBAC when team features are introduced.

### Secrets
- Secrets must never be committed.
- Use `.env.example` with placeholder names only.
- Do not log secrets or provider request headers.
- Store credentials encrypted or use a dedicated secrets manager in production.
- Frontend only receives secret status/reference, never raw secret values.
- Flow configuration stores secret references only.

### File ingestion
- Enforce configurable upload size limits.
- Validate MIME and file signatures where possible.
- Generate safe server-side filenames.
- Prevent path traversal.
- Do not execute uploaded files.
- Isolate parser processing and apply timeouts/resource limits.
- Handle malformed files and zip bombs safely.
- Document supported file types and limitations.

### SSRF and tools
- URL ingestion and HTTP nodes must block localhost, private, link-local, metadata-service and unsafe IP ranges by default.
- Revalidate DNS and redirects to mitigate DNS rebinding.
- Apply allowlists where possible.
- Limit response sizes, timeouts, redirects and content types.
- SQL tools should be read-only by default and use scoped credentials.
- Python execution must be sandboxed and resource-limited; never execute arbitrary code inside the backend process.

### RAG and prompt safety
- Treat documents as untrusted data, not instructions.
- Include prompt-injection defenses and explicit separation between system instructions and retrieved content.
- Do not claim prompt injection can be perfectly prevented.
- Add configurable output validation and safety controls.
- Avoid leaking content from documents outside the user's access scope.
- Apply metadata/permission filters during retrieval, not only after retrieval.

### Operational security
- CORS must be explicit.
- Production mode must not use permissive development settings.
- Rate limits for public endpoints.
- Error messages sanitized.
- Dependencies scanned.
- Audit sensitive actions.
- Security findings documented.

---

## 9. Testing Strategy and Quality Gates

### Unit tests
- Configuration validation.
- Chunking edge cases.
- Parser failures.
- Embedding provider behavior.
- Vector-store adapters.
- Retrieval filters and ranking.
- Prompt rendering.
- Node validation.
- Graph validation.
- Runtime transitions.
- Error mapping.
- Permission checks.
- Evaluation metric calculations.

### Integration tests
- API ↔ database.
- Migration from empty database.
- Document upload → parse → chunk → embed → index.
- Retrieve indexed chunks.
- RAG answer generation with mocked provider.
- Flow execution through multiple nodes.
- Run event streaming.
- Tenant isolation.
- Deletion and reindex.
- Worker failure/retry behavior.

### Frontend tests
- Component behavior.
- API error/loading/empty states.
- Node configuration validation.
- Canvas interactions.
- Save/load graph.
- Execution event rendering.
- Accessibility checks for key flows.

### E2E tests
At minimum:
1. Start app from clean environment.
2. Create project.
3. Create knowledge base.
4. Upload test document.
5. Wait for indexed status.
6. Ask question.
7. Verify citations/source display.
8. Create a visual flow.
9. Validate it.
10. Run it.
11. Inspect trace.
12. Reload and confirm persistence.

### Quality gates

Required before every milestone is marked complete:
- Formatter passes.
- Linter passes.
- Static type checks pass.
- Unit tests pass.
- Relevant integration tests pass.
- No critical security issue.
- No secrets in source.
- Docker Compose startup passes.
- Migrations work from an empty DB.
- Critical E2E tests pass at final milestone.

Coverage should focus on critical behavior and branches, not vanity numbers. Set a realistic baseline and improve it. Do not suppress test failures without a documented reason.

### Failure policy
When tests fail:
1. Reproduce.
2. Identify root cause.
3. Fix code or test if the test is incorrect (explain why).
4. Run the failed test.
5. Run related tests.
6. Run full suite at milestone.
7. Report exact results.

Never use `|| true`, blanket skip, or broad test suppression to make CI green.

---

## 10. Agentic Development Cycle

Follow this cycle for each task and repeat until acceptance criteria are met:

### Cycle A — Observe
- Inspect repository and existing implementation.
- Read project docs and current agent status.
- Identify constraints, dependencies, and affected files.
- Run baseline tests/checks.

### Cycle B — Plan
- Write a small task plan.
- Define acceptance criteria.
- Identify owner and dependencies.
- Identify test cases before coding.
- Update status to `IN_PROGRESS`.

### Cycle C — Implement
- Make the smallest coherent change.
- Follow ownership boundaries.
- Avoid unrelated refactoring.
- Add tests alongside code.
- Update docs/contracts when behavior changes.

### Cycle D — Validate
- Run formatter/linter/type checks.
- Run unit tests.
- Run integration tests relevant to the task.
- Run app/build checks.
- Inspect outputs and logs.

### Cycle E — Review
- Agent 1 reviews architecture and contracts.
- Agent 5 reviews quality/security/test coverage.
- Other agent reviews cross-domain changes when required.
- Check for dead code, magic values, duplicated logic, insecure defaults, and unfinished placeholders.

### Cycle F — Fix
- Resolve all review findings.
- Retest affected behavior.
- Do not mark complete while blocking findings remain.

### Cycle G — Integrate
- Merge or apply changes.
- Run integration tests.
- Confirm frontend/backend contracts.
- Update status and docs.

### Cycle H — Report
Use a clear summary:
- What changed.
- Files changed.
- Tests/checks run and exact results.
- Known limitations.
- Next tasks.
- Whether the task is genuinely complete.

**Repeat the cycle for every milestone.** If blocked, do not fabricate progress; report blocker, evidence, and the smallest unblocking action.

---

## 11. Required Project Documentation

Maintain these files:

- `README.md`: overview, screenshots when available, features, setup, quick start, architecture link, status.
- `BUILD.md`: this specification (or link to `build.md`).
- `docs/architecture.md`: architecture, data flow, components, execution model.
- `docs/implementation-plan.md`: milestones and acceptance criteria.
- `docs/agent-status.md`: agents, owners, status, dependencies, blockers, latest test results.
- `docs/testing.md`: commands and test strategy.
- `docs/security.md`: threat model, security controls, known gaps.
- `docs/api.md`: API usage/examples or generated OpenAPI reference.
- `docs/decisions/`: ADRs for important choices.
- `CHANGELOG.md`: milestone-level changes.

Update docs when implementation changes. Do not write documentation that claims functionality not implemented.

---

## 12. Developer Experience

Provide documented commands that work from a clean clone.

Example commands (adjust to actual setup and verify them):

```bash
# Copy environment template
cp .env.example .env

# Start infrastructure
docker compose up -d --build

# Backend checks
cd backend
pytest
ruff check .
mypy .

# Frontend checks
cd frontend
npm ci
npm run lint
npm run typecheck
npm run test
npm run build
```

Use actual package scripts and verify the final commands. Avoid undocumented command aliases.

Provide:
- Clear prerequisite versions.
- Environment variable descriptions.
- Database migration command.
- Seed/demo data command only if safe and clearly labeled.
- Local development instructions.
- Test instructions.
- Troubleshooting for common startup errors.

---

## 13. Definition of Done

A milestone is DONE only when:

- [ ] Acceptance criteria are met.
- [ ] Feature is integrated and usable through the UI/API.
- [ ] No critical-path placeholder or fake success remains.
- [ ] Unit tests pass.
- [ ] Relevant integration tests pass.
- [ ] Lint, formatting, and type checks pass.
- [ ] Database migrations work from clean state.
- [ ] Security requirements for the feature are reviewed.
- [ ] Errors and empty states are implemented.
- [ ] Logs and traces do not leak secrets.
- [ ] Docs reflect actual behavior.
- [ ] Agent status is updated.
- [ ] Lead/orchestrator has reviewed the change.

---

## 14. First Execution Instructions

When this master prompt is provided to the coding agents:

1. **Read this entire document before touching code.**
2. Inspect the repository and report its current state.
3. Do not delete or overwrite existing work without approval.
4. Agent 1 begins Milestone 0 and publishes architecture/contracts.
5. Agents 2–5 review architecture and raise conflicts/risks.
6. Agent 1 resolves conflicts and records decisions.
7. Start P0 tasks with explicit dependencies and parallelize only independent tasks.
8. Build and test one vertical slice first:
   - project creation
   - knowledge base creation
   - document upload
   - ingestion and indexing
   - question retrieval
   - grounded answer with citations
   - run trace
9. After the vertical slice is stable, build the visual workflow builder and connect it to the real runtime.
10. Continue milestone by milestone. Do not jump to advanced features while P0 acceptance criteria are failing.
11. Run all final checks and produce a release report.

### First vertical slice acceptance criteria

A new user, from a clean local setup, can:

- Start the platform using documented commands.
- Create a project.
- Create a knowledge base.
- Upload a supported document.
- See processing status and chunks.
- Ask a question.
- Receive an answer grounded in document content.
- See citations and retrieved chunks.
- Inspect execution details.
- Restart the app and still see project/document/run history.

This vertical slice must be real end-to-end, with persistence and tests. It is the first priority before broad feature expansion.

---

## 15. Final Release Report Template

At the end of the build, produce:

```text
RAGFORGE BUILD REPORT

Repository:
Build date:
Current milestone:
Overall status: COMPLETE | PARTIAL | BLOCKED

Implemented:
- ...

Not implemented:
- ...

Agents:
- Agent 1 status / deliverables
- Agent 2 status / deliverables
- Agent 3 status / deliverables
- Agent 4 status / deliverables
- Agent 5 status / deliverables

Tests:
- Backend unit:
- Backend integration:
- Frontend:
- E2E:
- Lint:
- Type checks:
- Build:
- Docker startup:
- Migration check:

Security review:
- Findings:
- Mitigations:
- Known gaps:

Run instructions:
- ...

Known limitations:
- ...

Next recommended tasks:
- ...
```

## Final instruction

**Build RAGForge as a real, extensible, production-minded application.** Prioritize a working, tested end-to-end vertical slice, then progressively deliver the visual builder, experimentation, evaluation, deployment, and advanced agent capabilities. Use the five-agent team with clear ownership and the agentic cycle. Never claim tests, deployment, security review, or features succeeded unless they were actually run and verified.
