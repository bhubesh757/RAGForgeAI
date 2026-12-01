# Agent C build notes (deviations and integration items)

## For the lead to integrate
1. **Retry-After / X-RateLimit-* on 429.** `RateLimitedError` (and `DailyCapReachedError`) now carry a
   `headers` dict (`Retry-After`, `X-RateLimit-Limit`, `X-RateLimit-Remaining`), but the AppError handler in
   `backend/app/api/errors.py` (not owned by C) does not forward them. One-line patch in `_handle_app_error`:
   `return error_response(request, exc.status_code, exc.code, exc.message, exc.details, headers=getattr(exc, "headers", None))`.
   Without it the 429 body is correct (`details.retry_after_seconds`) but the headers are missing. Success responses
   already carry `X-RateLimit-*` (set from the API-key dependency).
2. **`record_usage` hooks are B's.** C ships `record_usage`/`get_today` but the invoke, chat and playground paths must call
   `record_usage` (B's route order: load share, `limits.enforce_public_chat`, run, `record_usage`, commit).
3. **Audit calls B must add:** `share.enabled|disabled|rotated`, `deployment.created|deleted` through
   `app.audit.service.record_audit` (allow-listed metadata keys: name, scopes, prefix, slug, kind, enabled,
   rate_limit_per_minute, rate_limit_per_min, daily_message_cap, version). Secrets and API key actions are done.
   Secret audit rows have `ip = null` because the secrets router (not C's) does not pass `request`.
4. `app/mcp/ssrf.py` is now a thin delegate (same names, same messages, 422 `mcp_url_not_allowed`).
5. Ruff note: `app/ingestion/html_extract.py`, `knowledge_bases/sources_service.py`, `nodes/rag/prompt_template.py`,
   `playground/*` (B's files) had lint findings (E501, RUF001) when C ran `ruff check .`; not touched by C.

## Interface details / deviations (all documented signatures still work)
* `net_guard.check_url_allowed(url, settings)` never allows private networks (no dev relaxation). The shared
  `validate_url(...)` (extra, keyword-only options: subject, allow_private, resolver, error_cls, allowed_ports)
  returns the resolved addresses. Tests must monkeypatch `app.core.net_guard.resolve_host` (looked up at call
  time) to avoid real DNS for hostnames.
* `net_guard` also refuses numeric-looking hosts (decimal/hex/octal/short IPv4 forms) outright, because resolvers
  disagree on them (macOS resolves `0177.0.0.1` as public 177.0.0.1).
* `web_fetch.iter_pages(..., transport=None, resolver=None)`: extra optional `resolver` for tests. With an injected
  `transport`, IP pinning is skipped (SSRF validation still runs). `web_fetch.WebFetchError` is a frozen dataclass
  `{code, message}` (not an exception). robots.txt requests use the same transport (a mock must answer
  `/robots.txt`, a 404 means allowed). For `kind="sitemap"` the sitemap itself is not yielded: the first item is the
  first listed page; if the sitemap cannot be read, the single item is an error for the start URL. `max_pages` is
  clamped to `web_source_max_pages`. `content_type` is lower-cased without parameters; pdf, html, xhtml, plain, markdown
  are accepted for pages.
* `usage_daily` uniqueness is a COALESCE expression unique index (`uq_usage_daily_counter`), not NULLS NOT DISTINCT
  (works on any Postgres); the upsert is raw SQL in `usage/service.py`.
* `enforce_public_chat` raises `DailyCapReachedError` (subclass of `RateLimitedError`, code `daily_cap_reached`)
  and `LimitsUnavailableError` (503 `limits_unavailable`) when the DB read fails (fail closed).
* `api_keys`: `PATCH /projects/{pid}/api-keys/{id}` rejects values above `api_key_max_rate_per_min` with 422 and `0`/negative
  with 422; the effective limit for invoke is `min(key limit or deployment_rate_limit_requests, api_key_max_rate_per_min)`.
  `RateLimitedError` is still importable from `app.api_keys.rate_limit`.
* e2e: no `webServer` second port; `v05-embed.spec.ts` serves the customer-site page from a fake origin via
  `page.route` (still cross-origin). It needs a running API (`E2E_API_URL`) and B's/A's routes and selectors
  (chat textbox, "Send" button, `article`/`assistant-message` for replies). Not run by C (no stack here).
* `tests/security_v05/test_public_chat_security.py` skips until the public chat routes are mounted.
