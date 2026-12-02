# v0.5 review — A (Product & Experience)

All three of us independently put **embed/widget** and **website ingestion** in our top 3. That settles the
headline: *"point RAGForge at your docs site, put a cited chatbot on your website."* The open questions are how
we merge the overlapping designs and what we cut.

## Agree
- **B #1 web sources:** I adopt B's `kb_sources` model (one source → many documents, sha256 skip, vanished URL →
  delete). It also fixes the ephemeral-disk "can't re-index" problem, which I had missed. Caps: max_pages ≤ 25.
- **C #3 fetcher:** generalise `mcp/ssrf.py` into `core/net_guard.py`. Re-check every redirect hop, 2 MB cap,
  10 s timeout, content-type allow-list, robots.txt. C owns it. Tests use MockTransport only, no live network.
- **B #2 conversations:** a widget that forgets the previous turn doesn't feel like a product. This joins the
  embed feature (see merge). The honest demo-mode condensed query (last turn + message) is fine.
- **Quotas (B #3 / C #4):** we need them, but only as far as protecting the public chat. Fold them into the
  embed feature.

## Disagree / defer
- **RBAC + invites (C #2): defer to v0.6.** Every router gets a role dependency, which is the highest risk of
  merge conflicts and authorization regressions while three of us build in parallel. B rates it L as well. Keep
  one small piece: **audit-lite**, an append-only `audit_events` table written on embed enable/rotate, API key
  create/revoke, secret create/delete and deployment publish/delete. build.md requires it and it doesn't touch
  the routers.
- **Eval deploy gate (B #4):** good differentiator, but it's a stretch for v0.5. Skip unless B finishes early.
- **Webhooks (C #5):** cut.
- **Usage metering beyond caps:** drop the full `GET /usage` with grouping and per-key monthly quotas from v0.5.
  Ship one table and a "messages today / cap" number in the UI.

## Merges (concrete)
1. **Embed = C's token/security model + B's conversations + my hosted page/UX.**
   - My iframe-only design can't enforce embedder origins, because the iframe's requests always come from
     github.io. C's `frame-ancestors` doesn't work either, since Pages can't send headers. Resolution: two
     surfaces on the same API:
     (a) **`widget.js` shadow-DOM bubble.** It calls `/public/embed/*` directly from the customer's page, so the
     real `Origin` header is checked by C's per-route CORS middleware (echo the origin only if it matches the
     allow-list, no credentials).
     (b) **Hosted share page `/c/:token`** on Pages, for "share a link". The Pages origin is always allowed.
   - Identifier: C's rotatable public `rfe_` embed token, scope `chat`, bound to one deployment. The token is the
     only thing in the snippet. No slug enumeration; a uniform 404 for unknown, disabled or wrong-origin.
   - One chat service (B) behind both `POST /public/embed/chat` (embed token) and B's
     `POST /public/deployments/{slug}/chat` (API key). The service returns `{conversation_id, run_id, answer,
     citations[{n, title, source_url, snippet}], grounding}`. Use B's random UUID conversation ids. Skip signed
     session ids: a UUID plus the token binding is enough.
   - Answers render as escaped markdown. Inputs are question-only. No trace or prompt in the response.
2. **Quotas: one table.** B's `usage_daily` (project, deployment, api_key nullable, day, requests, errors,
   tokens) is written by B. C enforces the per-minute in-memory limits per IP/token/deployment and the DB daily
   cap from `embed.daily_message_cap`, and returns 429 with `Retry-After`. Per-key overrides only if cheap.
3. **Website import:** B owns data, job and HTML extraction (stdlib `html.parser`). C owns the fetcher and SSRF
   tests. A owns the "Add source → Website" UI, the source list with sync status, and the "from URL" badge plus
   clickable `source_url` on citations.

## Feasibility worries
- **Public endpoint + LLM cost:** the daily cap must be in the DB and fail closed. The kill switch is the embed
  `enabled` flag.
- **Cold start:** the first widget message can take 30–60 s. The widget shows a "Waking up…" state, and I'll
  pre-warm with `GET config` when the widget loads.
- **Conversation storage on free Postgres:** keep B's caps (50 messages/conversation, 1 000
  conversations/deployment, pruned) and an owner delete.
- **Website import RAM:** sequential pages, streamed byte caps. JS-rendered sites extract nothing, and the UI
  says so.
- **e2e:** the widget test needs a second origin. Serve `embed-demo.html` from a separate local port in
  Playwright (C).
- **Migrations:** three, chained from `b0a7c0000006` in this order: web sources (B), conversations + usage (B),
  embed tokens + audit (C). B fixes the ids.

## Top-3 for v0.5 (provisional)
1. **Chat on your website.** Embed widget, hosted share page, conversations with memory, daily cap, audit-lite.
2. **Website sources.** URL/sitemap → KB, re-sync, citations that link back.
3. **First-run + trust (S/M, mostly A).** "Explore a sample project" (B moves `seed_demo.py` logic into
   `projects/sample.py`), a Getting-started checklist computed from data, a grounded badge on answers using the
   v0.4 lexical groundedness check, and an LLM-mode banner.

## Provisional ownership
- **A (frontend):** Deployments → Share tab (token, origins, branding, cap, snippet, live preview),
  `PublicChatPage` `/c/:token`, `public/widget.js` (vanilla, no build deps), conversations viewer, KB Website
  source UI, onboarding/sample/checklist, grounded badge and citation cards, Playwright specs for UI flows.
- **B (backend/data):** migrations; `kb_sources`, `SYNC_SOURCE` job and `ingestion/html.py`; chat service,
  conversations and history in the prompt/retriever; `usage_daily` writes; sample-project service; grounding in
  responses.
- **C (platform/security):** `core/net_guard.py` with the SSRF suite; `embed/` (tokens, origin CORS middleware,
  public routes calling B's chat service); rate limits and daily-cap enforcement; `audit/` lite; security tests;
  the second-origin e2e; Render config check.

**Gate demo:** fresh account → sample project → add a docs URL as a source → publish → widget on a second origin
gives a cited, grounded answer and handles a follow-up → a non-allowed origin is blocked → hitting the cap
returns 429 → the conversation and run show up in Monitoring.
