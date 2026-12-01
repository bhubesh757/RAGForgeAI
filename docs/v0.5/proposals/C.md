# v0.5 proposal — Agent C (Platform, Security & Integrations)

## Findings from exploring the code
- `api_keys/rate_limit.py`: in-memory sliding window, per process, keyed by API key only; limits are global settings (`deployment_rate_limit_requests`, `mcp_rate_limit_requests`). Fine for one Render instance; resets on restart/cold start; no per-key or per-deployment override, no daily quota.
- Public invoke = `POST /public/deployments/{slug}/invoke` with `Bearer rfk_...` (scope `invoke`). No browser-safe path: CORS is a fixed allow-list (`cors_origins`) and a key in page JS would leak.
- `mcp/ssrf.py` already has a tested SSRF guard (scheme allow-list, metadata hosts, resolved-IP check, no redirects). Reusable for URL ingestion.
- Identity: `Organization` -> users via `user.organization_id`; `projects/access.py` checks org only. No roles, no invites, no members API. No audit log table anywhere (build.md §Security requires it).
- Secrets encrypted (AES key via config/HKDF); prod validator enforces JWT secret. Request-id middleware exists.

## Ranking
1. Embeddable chat widget + public chat endpoint (L)
2. Team members + RBAC + invite links + audit log (M-L)
3. URL / website ingestion with SSRF-safe crawler (M)
4. Per-key / per-deployment quotas + usage (S-M)
5. Outbound webhooks (Slack-compatible) (S) — stretch only

---
## 1. Embeddable chat widget (`<script>` snippet + hosted chat page)
**Value:** The thing a customer pays for: put a RAG bot on their own site in 2 lines. Turns a deployment into a shippable product.
**Design:** Deployment gets `embed` settings: `enabled`, `allowed_origins[]`, `title`, `welcome`, `theme_color`, `rate_limit_per_min`. New *publishable* token concept: `rfe_...` embed token (public by design, scope `chat` only, bound to ONE deployment + origin list), minted per deployment, rotatable. Endpoints: `GET /public/embed/{slug}/config` (title/theme only), `POST /public/embed/{slug}/chat` (SSE or JSON; body `{message, session_id}`; stateless session id signed by server). Static `widget.js` (built by frontend, served from Pages) injects an iframe/shadow-DOM bubble. Reuses `deployments/execution.py`; only the `question`-style input is allowed (no arbitrary inputs, no tool/secret overrides).
**Security model:**
- Threat: key leakage -> embed token cannot call `/invoke`, MCP or management routes; only chat on its deployment. Revocable.
- Threat: abuse from other sites / bots -> `Origin` header must match allow-list (per-request check, NOT global CORS wildcard; dynamic `Access-Control-Allow-Origin` echoing only matched origin, no credentials). Origin is spoofable by non-browsers, so ALSO per-IP + per-token + per-deployment limits and a hard daily message cap (cost protection for the owner's LLM key).
- Threat: XSS in widget -> render answers as text/escaped markdown, iframe with `sandbox`, strict CSP `frame-ancestors` = allowed origins.
- Threat: prompt injection / data exfil -> same flow guardrails as invoke; return only answer + citation titles (no raw chunk dumps, no trace, no secrets); input length cap.
- Threat: enumeration -> uniform 404 for unknown slug / disabled embed / wrong origin.
**Areas:** new `backend/app/embed/` (router, service, token model), `deployments` schema (embed settings JSON), alembic migration, `main.py` (CORS: custom middleware for `/public/embed/*` only), frontend: Deployments > "Embed" tab (snippet, origins editor, preview) + `public/widget.js` + `/embed/:slug` page.
**Render free:** yes; one extra route; rate limiter stays in-memory (state loss on restart is acceptable, daily cap stored in DB). Stream via SSE works on free plan (cold start delay: widget shows "waking up").
**Tests:** origin allow/deny/missing; token scope isolation (embed token rejected on invoke/MCP and vice versa); disabled/rotated token; rate-limit + daily cap 429; response redaction (no trace/secrets); CORS headers only for matched origin; XSS payload escaped (vitest); e2e: widget page on a second origin answers with citations.
**Effort:** L.
**Demo:** deploy the demo flow, copy snippet into a tiny static HTML page opened from `localhost:xxxx` (allow-listed) -> chat bubble answers with citations; same page from a non-allowed origin gets blocked; hammer it -> visible 429.

## 2. Team members, RBAC, invite links, audit log
**Value:** Makes it a multi-user product (teams, compliance); prerequisite for selling to orgs. Brief notes "no team members/roles yet".
**Design:** `Membership`-style roles on the existing org model: `owner|admin|editor|viewer` stored on `users.role` (org already 1:N users) to avoid a big refactor. Invites WITHOUT email: admin creates invite -> one-time URL `/join?token=...` shown/copyable (token random 32B, only SHA-256 stored, expires 7 d, single use, role preset). Members page: list, change role, remove (cannot demote last owner). Central `require_role(min_role)` dependency applied to mutating routes (viewer = read only; editor = flows/KBs/evals; admin = keys/secrets/deployments/members). `audit_events` table (actor, action, target_type/id, ip, request_id, metadata JSON w/o secrets); written for: login failures, key create/revoke, secret create/delete, deployment publish/delete, role change, invite create/accept, member removal. `GET /audit` (admin) with filters + CSV export.
**Security model:** threats = privilege escalation (server-side role checks on every route, tests per route matrix; roles never taken from client), invite token theft (hash at rest, short TTL, single use, revoke), last-owner lockout, audit tampering (append-only API, no update/delete routes), secret leakage into audit metadata (allow-list of fields, redaction helper), IDOR across orgs (keep org filter in `get_accessible_project`).
**Areas:** `auth/`, new `backend/app/members/`, new `backend/app/audit/`, `projects/access.py`, every router gets a role dependency (broad but mechanical), migration (user role col, invites, audit_events), frontend Settings > Team and Audit pages.
**Render free:** yes (Postgres only; no email provider needed thanks to link invites).
**Tests:** role x route matrix (parametrised), invite lifecycle (expired/reused/wrong org), last-owner guard, audit rows written and secret-free, cross-org isolation, alembic up/down.
**Effort:** M-L (the route sweep is the cost; B should confirm migration approach).
**Demo:** owner invites "bob" -> copy link into an incognito window -> bob registers as viewer, sees data but Create buttons 403/disabled; owner promotes bob; Audit page shows each step.

## 3. URL / website ingestion (SSRF-safe)
**Value:** "Paste your docs URL and chat with it" is the fastest demo-to-value path; no file prep.
**Design:** new KB source type `url`: POST `/knowledge-bases/{id}/sources/url {url, mode: page|same-path crawl, max_pages<=20, depth<=2}`. Worker job fetches via a hardened fetcher, extracts main text (stdlib/`selectolax`-free: BeautifulSoup only if already a dependency; else `html.parser`), stores as document with `source_url`, feeds existing parse -> chunk -> embed pipeline. Re-sync button.
**Security model:** reuse `mcp/ssrf.py` (generalise into `core/net_guard.py`, keeping MCP behaviour); validate EVERY hop manually (redirects followed max 3, re-validated each time), pin resolved IP for the connection to defeat DNS rebinding where httpx transport allows, scheme http/https only, ports 80/443 only, response size cap (2 MB/page, streamed), timeout 10 s, content-type allow-list (html/text/markdown/pdf), same-registrable-domain crawl, honour robots.txt, fixed User-Agent, per-org crawl rate limit and per-KB page cap, no cookies/auth headers forwarded. HTML treated as untrusted data (prompt-injection note in docs; stripped scripts).
**Areas:** `ingestion/` (new url source + fetcher), `core/` guard refactor, `jobs/` handler, KB API + UI "Add URL", migration for `source_url`.
**Render free:** yes; crawl is bounded (<=20 pages) so fits 512 MB and ephemeral disk; outbound internet allowed on Render.
**Tests:** SSRF table (127.0.0.1, 10/8, 169.254.169.254, IPv6 loopback, `localhost`, decimal/hex IP, redirect-to-internal, DNS name resolving to private via monkeypatch), size/timeout caps, robots disallow, crawl bounds, extraction fixture, pipeline end-to-end with local HTTP test server.
**Effort:** M.
**Demo:** ingest `https://docs.python.org/3/tutorial/` (1 page) -> ask a question -> cited answer with source URL; try `http://169.254.169.254/` -> clear "URL not allowed" error.

## 4. Per-key / per-deployment quotas, limits and usage
**Value:** Lets owners sell/ration access; protects their Gemini bill; required companion to #1.
**Design:** `ApiKey` and deployment get optional `rate_limit_per_min` and `daily_quota`; limiter takes per-key override (capped by a global max); daily counter in Postgres (`usage_counters` upsert keyed by key/deployment/date) so it survives restarts; 429 with `Retry-After` + `X-RateLimit-*` headers; usage numbers surfaced in the key list and Monitoring.
**Security model:** DoS/cost abuse; limiter keyed by key id, never raw key; fail closed on counter errors; atomic upsert to avoid races; cannot exceed global ceiling.
**Areas:** `api_keys/{rate_limit,auth,service,schemas}.py`, migration, API-keys UI fields.
**Render free:** yes; in-memory window + DB daily counter (single instance, so in-memory is correct).
**Tests:** per-key override, header values, daily rollover (injected clock), concurrent hits, restart persistence of daily count.
**Effort:** S-M (S if folded into #1).
**Demo:** create key with 3/min -> loop curl -> 4th returns 429 with Retry-After; usage bar updates.

## 5. Outbound webhooks / Slack notifications (stretch)
**Value:** Alerts on failed evals, low-feedback answers, new deployments; Slack incoming-webhook compatible.
**Design:** project-level webhook (URL stored as encrypted secret), events `evaluation.completed|failed`, `feedback.negative`; worker posts JSON with HMAC-SHA256 signature header, 3 retries with backoff, delivery log.
**Security:** same SSRF guard on the target at save AND send time, HMAC signing, no secret/answer-body leakage (ids + summary only), timeout and size caps, per-project rate cap.
**Areas:** new `backend/app/webhooks/`, jobs, Settings UI. **Render free:** yes. **Tests:** SSRF on target, signature verify, retry/backoff, redaction. **Effort:** S-M.
**Demo:** run an evaluation -> message lands in a Slack channel / webhook.site.

## Recommendation for the release (C's view)
Core set: **#1 widget + #4 quotas (fold together)**, **#2 RBAC + audit**, and **#3 URL ingestion** if capacity allows. Shared dependency: #1 and #3 both touch deployments/ingestion owned partly by B; I will own `embed/`, `members/`, `audit/`, `core/net_guard.py`, `api_keys/*`; B should own the migrations chain order and the `ingestion` worker handler.
