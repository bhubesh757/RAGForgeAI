# v0.5 proposal — B (Backend & Data)

Basis: read `backend/app/{db/models,deployments,api_keys,jobs,ingestion,evaluations,monitoring,mcp/ssrf}`,
build.md M7–M8, v0.4-plan. Key facts that shape this list:
- Raw uploads live on **ephemeral disk** (`/tmp/ragforge-storage`) — after a Render restart, chunks survive
  in Postgres but the source files are gone, so "re-index" is impossible today. Sources that can be
  re-fetched fix this structurally.
- Public invoke (`POST /public/deployments/{slug}/invoke {inputs}`) is **stateless**; neither playground nor
  deployments feed chat history to the LLM. A deployed bot cannot hold a conversation.
- Job queue already supports `run_after` (delayed jobs) and has 3 kinds; adding kinds is cheap.
- Rate limiter is in-memory, per-key, single process — fine on one Render instance; no usage accounting exists
  beyond `deployments.invocation_count`.
- SSRF guard (`app/mcp/ssrf.py`: DNS resolve + public-IP check, no redirects) is reusable for URL fetching.

## 1. Web sources: URL / sitemap ingestion with re-sync (rank 1, effort M–L)
**Value:** "Point it at my docs site" is the #1 thing people pay a RAG product for; no file juggling,
and content stays fresh. Also solves the ephemeral-disk problem (source of truth is the URL).
**Data:** new `kb_sources` (id, project_id, knowledge_base_id, kind `url|sitemap`, url, max_pages ≤ 50,
status `idle|syncing|failed`, last_synced_at, last_error jsonb, page_count, created_by);
`documents` + `source_id` (FK, nullable, ON DELETE CASCADE), `source_url` (text, nullable), unique
(`source_id`, `source_url`). Existing `sha256` used to skip unchanged pages on re-sync.
**API** (`/api/v1/projects/{pid}/knowledge-bases/{kb}/sources`): `GET` list, `POST {kind,url,max_pages?}` (202,
queues first sync), `POST /{id}/sync` (202), `DELETE /{id}` (removes its documents/chunks).
**Worker:** new `JobKind.SYNC_SOURCE`: fetch (C's SSRF-safe fetcher: https/http only, per-hop redirect
re-check, 2 MB/page cap, 10 s timeout, text/html|text/plain|application/pdf only, same-host for sitemap
entries, ≤ 1 req/s), HTML → text (stdlib `html.parser`, strip script/style/nav; no new heavy dep), then
upsert Document: unchanged hash → skip; changed → replace chunks; vanished URL → delete. Text is stored via
storage then ingested in-process (reuse `pipeline._build_index`), one job per source, sequential pages to cap RAM.
**Files:** `db/models/knowledge.py`, migration, `knowledge_bases/sources*.py` (new), `ingestion/html.py` (new),
`ingestion/pipeline.py` (small refactor to ingest from bytes), `jobs/contract.py` + `handlers.py`.
**Risks:** SSRF (C owns fetcher + tests); legal/robots — honour `robots.txt` Disallow for our UA, cap pages;
RAM — stream with byte cap, process pages one at a time; tests must not hit network (httpx MockTransport).
**Demo:** add `https://bhubesh757.github.io/RAGForgeAI/` (or a public docs page) as source → pages appear
with "from URL" badge → ask a question in Playground with citations linking to the page → "Sync now" shows
"3 unchanged, 1 updated".

## 2. Conversations for deployed bots (memory) (rank 2, effort M)
**Value:** turns a deployment into a real chatbot (pairs with any embed/widget work from A/C): follow-up
questions ("and how much does *it* cost?") work; owners can read transcripts.
**Data:** `deployment_conversations` (id, deployment_id, project_id, external_user (≤128, optional),
message_count, created_at, last_message_at); `deployment_messages` (id, conversation_id, role, content,
run_id, created_at). Retention cap: last 50 messages/conversation; history window to the LLM: last 6 turns
/ 4k chars.
**API:** public `POST /public/deployments/{slug}/chat {message, conversation_id?, user?}` →
`{conversation_id, run_id, answer, citations, status}` (same API-key auth/scopes/rate limit as invoke);
owner `GET /projects/{pid}/deployments/{id}/conversations` and `/{cid}/messages`.
**Runtime:** history passed to the flow as a reserved input `history` (rendered text); Prompt Template
exposes `{history}`; Retriever uses a *condensed query* (demo mode: last user turn + current message
concatenation — honest and deterministic; Gemini: one rewrite call). No change to the graph schema.
**Files:** `db/models/deployments.py`, migration, `deployments/{conversations,router,service,execution}.py`,
`nodes/rag/prompt_template.py`, `nodes/rag/retriever.py` (optional condense flag).
**Risks:** PII in stored transcripts → retention limit + owner delete endpoint; DB growth on free Postgres
(cap per deployment, e.g. 1 000 conversations, oldest pruned).
**Demo:** curl or the deployment test panel: "What does RAGForge do?" → "Does *it* support MCP?" — second
answer cites MCP docs; open Conversations tab and see the transcript linked to runs.

## 3. Usage metering + per-key quotas (rank 3, effort S–M)
**Value:** prerequisite for "pay for it": per-project/per-key request + token usage, monthly quotas, and
real 429s that reflect plan limits. Shows in Monitoring and API keys pages.
**Data:** `usage_daily` (project_id, api_key_id nullable, deployment_id nullable, day, requests, errors,
prompt_tokens, completion_tokens; unique on (project_id, api_key_id, deployment_id, day)) written by an
`INSERT … ON CONFLICT DO UPDATE` after each invoke/chat/playground run; `api_keys` + `rate_limit_per_minute`
(default 60), `monthly_request_quota` (nullable). Project-level `plan` jsonb defaults (demo "Free" tier).
**API:** `GET /projects/{pid}/usage?from&to&group_by=day|key|deployment`; `PATCH /api-keys/{id}` gains the two
limit fields; 429 `quota_exceeded` with `{limit, used, resets_at}`.
**Files:** `db/models/{api_keys,usage}.py`, migration, `usage/**` (new), `api_keys/{auth,rate_limit,schemas}.py`,
hook in `deployments/service.py`. Overlaps C (rate limits) — I'd own data + rollup, C the enforcement path.
**Risks:** low; counter writes add one upsert per request (cheap). Tokens are null in local demo mode → show "n/a".
**Demo:** set key quota to 5 → 6th invoke returns 429 `quota_exceeded`; usage chart shows per-key bars.

## 4. Regression evals as a deploy gate (rank 4, effort M)
**Value:** "Don't ship a worse bot": promote a new flow version to a deployment only if its eval score on a
dataset doesn't drop vs the current version. Uses v0.4 evals; differentiating, demo-friendly.
**Data:** `deployments` + `eval_dataset_id` (nullable), `gate` jsonb (`{metric, max_drop}`);
`deployment_promotions` (id, deployment_id, from_version_id, to_version_id, eval_run_id, baseline_run_id,
status `pending|promoted|blocked|failed`, decision jsonb).
**API:** `POST /deployments/{id}/promotions {flow_version_id}` (202) → runs eval on candidate (reuses baseline
eval run if fresh) → auto-repin or block; `GET /deployments/{id}/promotions`.
**Worker:** completion hook in `evaluations/runner.py` calls `promotions.decide()`; no new job kind.
Scheduled nightly evals rejected: Render free sleeps after 15 min idle, so cron would be dishonest.
**Risks:** eval of a dataset of 20 cases ≈ seconds in demo mode, fine; with Gemini, cost/latency → cap 50 cases.
**Demo:** break the prompt in v3 → promotion "blocked: hit_rate 0.90 → 0.40 (max drop 0.05)"; fix → promoted.

## 5. Team members + roles + audit log (rank 5, effort L; mostly C's)
**Value:** collaboration and accountability. **Data:** `organization_members` (org, user, role
`owner|admin|editor|viewer`) replacing implicit `users.organization_id` scoping, `org_invites` (token hash,
role, expires — link-based, no email provider), `audit_events` (org, project, actor, action, target, ip,
created_at). Every router's `get_accessible_project` gains a `min_role` — touches nearly every route, hence L
and high merge-conflict risk in a parallel build. I'd only do it if C takes it as their headline.

## Not proposed
Answer caching (low value at demo traffic; invalidation on KB change adds complexity — revisit with usage data).
Doc versioning beyond #1's hash-based re-sync.

## B's recommendation
Ship **#1 + #2** as the backend headline (product-visible, demo-able without a key), plus **#3** if C pairs on
quota enforcement. #4 is the stretch. Migrations chain from `b0a7c0000006`; each feature gets its own migration
and its own test DB.
