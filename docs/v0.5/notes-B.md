# Agent B build notes (backend & data)

No contract shape changed. Clarifications and small deviations for A, C and the lead:

## Contract S: website sources
* Imported page documents: `filename` = page `<title>` (else `host/path`), `content_type` = `text/markdown`
  (extracted text, stored as `.md`) or `application/pdf`. `DocumentOut.source_id/source_url` are set for them.
* Each page is indexed **inline in the `sync_source` job**, one page at a time (no separate ingest jobs), so a
  source flips from `syncing` to `idle`/`failed` only after its pages are indexed.
* `last_report.failed` also counts pages with no readable text (JS-only pages) and pages whose indexing failed.
  A page that fails to fetch keeps its previous copy (it is not counted as "removed").
* A `syncing` source not updated for 30 min counts as abandoned (e.g. a Render restart), so `sync` is allowed again.
* Pre-check: `net_guard.check_url_allowed` runs in the request (it does a DNS lookup); 400 `url_not_allowed`.
  URL validation (422) rejects non-http(s), credentials in the URL and whitespace; fragments are dropped.

## Contract P: public chat
* Memory is passed as one **reserved run input `__chat__`** = `{message, history, retrieval_query}` (added to
  `run.inputs` after validation, so it shows in the run inspector). A Prompt Template may use `{history}`.
  Templates *without* `{history}` still get the history: it is prepended to the user message under a fixed
  "Earlier messages in this conversation…" preamble. The Retriever uses `retrieval_query` only when its own
  query equals the visitor's message (so other retrievers in a flow are untouched).
* `retrieval_query`: with a non-demo model (via `app.ai.llm.select_model`) one rewrite call (10 s timeout);
  otherwise or on any error "previous user message + current message".
* The message goes to the flow's **first Input node**. A flow with other required inputs answers a failed
  `ChatReply` (`answer_failed`, generic text), not a 422.
* Server-side run timeout for chat is 80 s (below the page's 90 s client timeout).
* Failed replies are stored as assistant messages with the generic error text (so transcripts show them) and
  counted in `usage_daily` with `errors += 1`. The daily cap counts all share messages (ok + failed).
* `demo` is true when any node reported the `local-extractive` provider.
* API-key chat (`POST /public/deployments/{slug}/chat`) uses the same `invoke` dependency (per-key limit and
  `X-RateLimit-*` headers). A paused deployment answers 409 `deployment_paused` there (as invoke); on the public
  page it is the uniform 404.
* `invoke` (and the MCP `invoke_deployment` tool) now tag runs `channel="api"` and call `record_usage`
  (MCP passes no api_key_id). Playground runs are counted in `usage_daily` with channel `playground`.

## Playground
* `MessageOut` gains `grounding` (null while pending / no context). It is stored inside the message's `config`
  JSON (`playground_messages` has no column for it and that model is not B's) and is stripped from `config` in
  responses. Playground citations gain `source_url` (null for uploads).
* Search results and eval results do **not** carry `source_url` (those modules are not B's).

## Contract O: sample project
* `POST /projects/sample` returns 201 (created) or 200 (existing; it does not count against 3/hour/user).
  Eval job `run_after` = now + 20 s; documents use local-hash embeddings; share starts disabled with 3 starters.
* `infra/scripts/seed_demo.py` now calls `POST /projects/sample` (new `--sample-only` flag); the seeding logic
  lives in `backend/app/projects/sample.py`.

## Lead
* Shared one-line registrations done: four `include_router` lines in `app/api/router.py`, model exports in
  `app/db/models/__init__.py`, `JobKind.SYNC_SOURCE` + handler.
* `alembic check` reports only C's expression index `uq_usage_daily_counter` (expected: it is created in raw
  migration form); B's tables match the models.
