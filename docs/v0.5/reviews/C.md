# v0.5 review — Agent C (Platform, Security & Integrations)

## Overall
Strong convergence: A and B both rank web import top-2 and want a public chat surface; A, B and I all want RBAC deferred or minimised. I withdraw my own #2 (RBAC+audit) as a *headline*: A and B (who both flag the every-route blast radius in a parallel build) are right. I keep only a minimal audit log, which the abuse controls need anyway.

## A's proposal
- #1 Share/embed: agree on product shape. Object to two security points (below). Agree public_id != slug.
- #2 Website import: agree; merge with B #1 (one feature, B owns data/worker, I own the fetcher).
- #3 Sample workspace: agree (A/B domain); note `POST /projects/sample` needs a per-user rate limit and must seed only bundled content (no network).
- #4 Trust/PII masking: agree as post-processing; regex PII masking is best-effort, label it so.
- #5 Teams: agree, defer to v0.6.

## Security review: A's hosted page + iframe vs my rfe_ token + origin allow-list
A's design avoids touching CORS (iframe of the Pages-hosted `/c/<id>`, calls come from the already-allowed Pages origin). That is simpler and I accept it as the base. Gaps to close:
1. `allowed_origins` is not an access control in A's model: the API only ever sees the Pages origin, and the "parent origin passed by the loader" is attacker-controlled. It is fine as a UX hint, but must be documented as such. Real controls are rate limits, daily cap, kill switch. Do not market it as domain-locking.
2. Pages cannot send `frame-ancestors`, so anyone can iframe `/c/<id>` anywhere (clickjacking is low-impact for a chat, but cost abuse is real). Mitigation: per-IP + per-public_id windows, daily cap in Postgres, small max question length, global per-instance ceiling across all public ids.
3. IP identity: behind Render's proxy the client IP is in `X-Forwarded-For`; trust only the last hop Render appends (configurable trusted-proxy count), else the limiter is trivially bypassed or collapses to one IP.
4. Public API CORS: `POST /public/chat/*` is called from the Pages origin, already allowed. Do not add `*`. Credentials stay off (these routes need no cookies).
5. Output safety: answers rendered as escaped text/markdown with no raw HTML; citations return doc title + snippet only (no storage paths, no run trace, no prompt). The widget iframe uses `sandbox="allow-scripts allow-same-origin allow-forms"`-style minimal flags and `referrerpolicy`.
6. Enumeration/info leaks: unknown, disabled, or capped public_id => same 404/429 shape; public_id >= 128-bit random.
7. My rfe_ token: DROP it for v0.5. It adds a second credential type for little gain, since an embed token is public anyway and Origin is spoofable outside browsers. A's public_id plays the same role. Revisit only if we host the widget on a different origin than Pages.

## Security review: B's URL/sitemap sync
Agree with B's fetcher limits (matches my design). Additions I will enforce in the shared fetcher: ports 80/443 only; manual redirect loop, max 3, re-run SSRF check per hop; resolve once and connect to the validated IP (pin) with Host/SNI preserved, to narrow DNS-rebinding; sitemap entries same registrable domain; sitemap index depth 1 and total URL cap before any fetch; decompression-bomb guard (cap decoded bytes, not just Content-Length); no cookies or auth headers; fixed UA; robots.txt fetched through the same guard; `max_pages` hard-capped server-side regardless of request; per-org concurrent sync limit of 1; user-supplied URL never echoed unescaped in `last_error`. Fetched HTML is untrusted: the pipeline already stores text only; note prompt-injection in docs. Tests use MockTransport plus the private-IP table.

## Security review: B's public conversation endpoint
- `external_user` and `conversation_id` are client-supplied: a conversation id must be unguessable (uuid4) AND bound to the key/deployment; never allow reading another deployment's or another key's conversation by id. Treat a mismatch as 404.
- History injection: only server-stored turns are fed to the LLM, never client-sent history (otherwise a caller can forge assistant turns).
- Transcripts store PII: retention caps are good; add owner delete, and exclude transcripts from logs. Cap message length and per-conversation turn count to bound token cost.
- It reuses API-key auth; if A's public chat page also writes conversations, it needs a distinct principal (public_id + per-visitor signed cookie-less session id), not a key. Suggest B's service layer take a "caller identity" so both paths share the same code.

## Quota / metering split with B
B owns data and measurement: `usage_daily`, the upsert hook, `GET /usage`, and the per-key columns (`rate_limit_per_minute`, `monthly_request_quota`) and their migration. I own enforcement: the limiter reads per-key/per-public_id overrides with a global ceiling, 429 + `Retry-After`/`X-RateLimit-*`, fail-closed on counter errors, and the daily cap for public chat (counted from B's `usage_daily` row with a channel column, so one counter source). Contract needed in the plan: a single `usage.record(...)` / `usage.get_today(...)` interface from B, which `api_keys/auth.py` and the public chat route call. In-memory per-minute window stays (single instance, correct on Render free).

## My top-3 for v0.5 and what I own
1. Public chat page + widget (A UI, B config/API, C abuse controls). I own: public-route rate limit/daily-cap enforcement, trusted-proxy IP helper, kill switch + audit events for enable/disable, security tests, and the e2e that embeds the widget.
2. Web sources (B data/worker/API). I own `core/net_guard.py` (generalised from `mcp/ssrf.py`, MCP tests unchanged), the hardened fetcher + robots + sitemap parsing (`ingestion/web_fetch.py`), and its SSRF test table.
3. Quotas/metering enforcement + minimal audit log (`audit_events`, append-only, secret-redacting helper), paired with B #3. Conversations (B #2) is a strong fourth that I would take over RBAC's slot, if capacity allows; sample workspace (A #3) is cheap and should ride along.

Open question for A: are we keeping "allowed embed sites" in the UI given point 1? I suggest renaming it "Suggested sites (not enforced)" or dropping it.
