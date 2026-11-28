# RAGForge Architecture

## Components

```text
 Browser (React + Vite, React Flow, Zustand, TanStack Query)
      │  REST /api/v1  +  SSE run streams
      ▼
 API process (FastAPI, uvicorn)  ──────────────┐
  • auth (JWT, Argon2id), tenancy checks        │ enqueue jobs (same TX)
  • projects / KBs / documents / flows / runs   │
  • SSE tails run_events table                  ▼
                                     PostgreSQL 16/17 + pgvector
 Worker process (python -m app.worker) ◀── jobs table (FOR UPDATE SKIP LOCKED)
  • ingest_document: parse → normalize → chunk → embed → index
  • execute_run: compile flow graph → run nodes → persist NodeRun + RunEvents
      │
      ├─ Embedding providers: local-hash (deterministic, local demo), OpenAI-compatible
      ├─ LLM providers: local-extractive (local demo, no model), Anthropic (Claude)
      └─ Local file storage (StorageBackend interface; S3-compatible later)
```

## Backend layout (`backend/app`)

| Package | Responsibility |
|---|---|
| `core/` | config, errors, logging |
| `db/` | engine/session, ORM models |
| `api/` | app wiring: routers aggregation, middleware, error handlers |
| `auth/` | password hashing, JWT, current-user dependency, auth routes/service |
| `projects/` | project CRUD + tenant access check |
| `knowledge_bases/` | KB/document/chunk services + routes |
| `ingestion/` | storage, upload validation, parsers, normalization, chunking, pipeline |
| `providers/` | embedding + LLM provider interfaces and implementations |
| `rag/` | vector store (pgvector), retrieval, prompt building, citations |
| `nodes/` | node contract, edge value types, registry, core + RAG node handlers |
| `flows/` | flow schema, flow CRUD/versions, graph validation |
| `runtime/` | event schema/recorder, graph compiler, executor |
| `runs/` | run records, run routes, SSE streaming |
| `jobs/` | job queue, handler registry; `app/worker.py` loop |
| `playground/` | sessions/messages; executes the built-in RAG graph through `runtime/` |

## Key flows

- **Ingestion** and **flow runs** are always executed by the worker, never inside request handlers.
- The **playground** and the **visual builder** share one runtime: the playground submits the built-in graph
  `Input → Knowledge Base → Retriever → Prompt Template → LLM → Output`.
- **Run events** are appended with a per-run sequence; SSE clients resume with `Last-Event-ID`.
- **Tenancy**: organization → projects → everything else. Every query is scoped by project id after a
  project-access check against the caller's organization.

See `docs/contracts.md` for API/node/event contracts and `docs/decisions/` for ADRs.
