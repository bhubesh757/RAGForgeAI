# v0.5 review — B (Backend & Data)

## Where we agree
All three proposals converge on **share/embed a deployment** and **website import**. A's "5 minutes from docs
to cited bot on your site" story is the right frame; I support A's #1–#3 as the release spine.

## Merge 1 — Public chat (A#1 + C#1 + B#2) → one feature, one table, one endpoint family
- **Config:** `deployment_shares` (1:1 deployment): `public_id` (random 22 chars, rotatable — this *is* C's
  publishable embed token, so I object to a separate `rfe_` token type: same capability, twice the surface),
  `enabled`, `branding` jsonb (title, welcome, starters, accent), `allowed_origins` text[], `rate_limit_per_min`,
  `daily_message_cap`. Owner API: `GET|PUT /projects/{pid}/deployments/{id}/share`, `POST …/share/rotate`.
- **Public API (A's paths):** `GET /public/chat/{public_id}` (branding only), `POST /public/chat/{public_id}/messages
  {message, conversation_id?}` → `{conversation_id, message_id, answer, citations[{n,filename,source_url?,snippet}],
  grounding?, status}`, `POST …/messages/{message_id}/feedback {value}`. Uniform 404 for unknown/disabled (C).
- **Memory (mine):** server-stored `deployment_conversations` + `deployment_messages` rather than C's stateless signed
  session — owners need transcripts in Monitoring (A's gate demo), and 👎 → eval dataset (A#4) needs a stored
  message. `conversation_id` is a random UUID scoped to the share. Last 6 turns / 4k chars go to the flow as reserved
  input `history`; retriever query = condensed (demo mode: previous user turn + current message, deterministic).
  Retention caps: 50 msgs/conversation, 1 000 conversations/deployment (oldest pruned), owner delete.
- **Runs:** `source=deployment`, plus `runs.channel` (`api|share`) so Monitoring can split them — one nullable
  column in my migration, no Monitoring rewrite.
- **Embedding:** A's iframe approach wins: calls originate from the Pages origin, so global CORS stays untouched
  and C's per-route dynamic CORS middleware is unnecessary for v0.5. Origin allow-list is a soft check (parent
  origin via loader + `document.referrer`), documented honestly; Pages cannot send `frame-ancestors`.
- **Abuse (C):** per-IP + per-public_id sliding window in memory; daily cap counted in Postgres (survives restarts).

## Merge 2 — Website import (A#2 + C#3 + B#1)
Split: **C** owns the fetcher (`core/net_guard.py` generalised from `mcp/ssrf.py`, per-hop redirect re-check,
robots, caps) + its SSRF test table; **B** owns `kb_sources` table, `documents.source_id/source_url`, the
`SYNC_SOURCE` job, HTML→text (stdlib `html.parser`), hash-based re-sync (skip unchanged / replace changed / delete
vanished); **A** the "Add source" UI. Settle limits: `max_pages ≤ 20`, depth ≤ 2, same host, 2 MB/page, 10 s.
I'd drop A's separate discover→confirm round-trip for v0.5 (sync returns a page report instead) — saves an
endpoint and a UI state; add later if needed. Bonus: URL docs are re-fetchable, fixing the ephemeral-disk loss.

## Merge 3 — Usage/quotas (C#4 + B#3)
Keep it to what the share feature needs: **C** owns enforcement (`api_keys/rate_limit.py`, per-key
`rate_limit_per_min` override, `Retry-After`/`X-RateLimit-*` headers) and **one** table `usage_daily`
(project, deployment?, api_key?, channel, day, requests, errors, tokens; atomic upsert) that both the share daily
cap and the key quota read. B calls a single `record_usage()` hook from deployment execution. Usage charts in
Monitoring = stretch.

## Objections / deferrals
- **RBAC (C#2, A#5): defer to v0.6.** It adds a role dependency to every router while A, B, C edit those same
  routers in parallel — highest conflict and regression risk. `users.role` is the right minimal schema when we do it.
- **Audit log alone is cheap (S)** and build.md requires it: `audit_events` + writes on key/secret/deployment/share
  changes. OK as C's stretch, append-only, metadata allow-listed.
- My eval deploy-gate (B#4) and C's webhooks → v0.6. Answer caching → no.
- **A#3 sample workspace: strong yes**, B owns `projects/sample.py` (seed logic moved from `infra/scripts`).
  Needs the worker to finish indexing before the eval run: enqueue the eval job with `run_after` + the eval
  runner already waits/fails clearly; local-hash embeddings → works without a key.
- **A#4 grounded badge:** yes as S — reuse v0.4 lexical groundedness metric in the share/playground response,
  labelled "heuristic". Guardrails/PII masking → v0.6.

## Render free-plan risks
- Cold start (~30–60 s) on first widget message → UI "waking up" + client timeout ≥ 90 s; sync-run timeout stays.
- 512 MB: crawl is sequential, streamed with byte caps; one SYNC_SOURCE job at a time (worker is single-claim).
- In-memory limiter resets on restart → daily caps must be in Postgres (agreed).
- Free Postgres size/expiry → conversation and usage retention caps above; no raw HTML stored, only extracted text.
- Public unauthenticated endpoint spends the *owner's* LLM key → daily cap mandatory, default 200 msgs/day.

## Proposed migration chain (head `b0a7c0000006`)
1. `c5e0b1000007` website sources — B (`kb_sources`, `documents.source_id`, `documents.source_url`)
2. `5a4ec0000008` share + conversations — B (`deployment_shares`, `deployment_conversations`,
   `deployment_messages`, `runs.channel`)
3. `05a9e0000009` usage + key limits — C (`usage_daily`, `api_keys.rate_limit_per_min`)
4. `a0d1e0000010` audit events — C (stretch; skip id if not built)
Tables are independent, so any agent can write theirs in parallel; the chain is fixed only by `down_revision`.

## B's top-3 for v0.5
1. **Public chat & embed** (merged A/B/C) with conversation memory, daily cap, grounded badge.
2. **Website import with re-sync** (C fetcher, B data/job, A UI).
3. **Sample workspace + getting-started checklist** (A UI, B service).
Folded in: usage_daily + per-key limits (C). Stretch: audit log (C). Deferred: RBAC, eval gate, webhooks.
