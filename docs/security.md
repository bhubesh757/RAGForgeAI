# Security model and known gaps

Owner: Agent 5. Status: **MVP, not production-ready.** This document states what is enforced,
how it is tested (`backend/tests/security/`, see docs/testing.md), and what is not yet done.
Last review: 2026-11-28 (code as of the first integration pass; findings at the end).

## Assets and trust boundaries

| Asset | Where |
|---|---|
| User credentials (Argon2id hashes) | `users` table |
| Access tokens (JWT, HS256) | browser `localStorage`, `Authorization` header, SSE `?access_token=` |
| Uploaded documents, chunks, embeddings | `storage_root/<project>/<kb>/<uuid><ext>`, `documents`, `chunks` |
| Flow graphs, run traces, playground history | `flows`, `flow_versions`, `runs`, `node_runs`, `run_events`, playground tables |
| Provider API keys from the environment (`RAGFORGE_*`) | process environment only, never in the DB |
| Project secrets (v0.2, e.g. `GEMINI_API_KEY`) | `project_secrets`, AES-256-GCM encrypted (see v0.2 additions) |
| API keys (v0.2, `rfk_...`) | `api_keys`, SHA-256 hash only; shown once |

Untrusted inputs: every HTTP request, uploaded file content and names, document text (also once
it is inside a prompt), flow graphs/node config, LLM output.

## Authentication (JWT)

- Passwords: Argon2id (`argon2-cffi` defaults), min length `min_password_length` (8), max
  `max_password_length` (1024, DoS guard). Login failures return one generic message; unknown users
  still run a dummy hash to reduce timing-based enumeration.
- Tokens: HS256, claims `sub`, `iat`, `exp`, `typ=access`, all required; algorithm is pinned on decode
  (no `alg=none`, no algorithm confusion). TTL `access_token_ttl_minutes` (default 12 h). No refresh
  tokens and **no revocation**: a stolen token is valid until it expires; deleting the user
  invalidates it (user is looked up on every request).
- Production refuses to start with the built-in dev secret, a secret shorter than 32 characters, or
  a wildcard CORS origin (`Settings._validate_production`; tested).
- Registration is open and reveals whether an email is registered (409). Acceptable for a
  self-hosted MVP; invite-only registration is a later item.
- Tokens live in `localStorage` (readable by any XSS). Mitigations: React escaping, no
  `dangerouslySetInnerHTML` for document/LLM content. HttpOnly cookie sessions + CSRF protection
  are the recommended hardening before multi-user production use.

## Authorization and tenancy

Organization → projects → everything else. Every project-scoped route calls
`get_accessible_project()` (filters by the caller's `organization_id`) and queries children with
`project_id` in the `WHERE` clause; invisible resources return **404**, never 403, so IDs cannot be
probed. Retrieval filters by `project_id` and `knowledge_base_id` in SQL **before** ranking, so
search never sees other tenants' vectors. Flow nodes that reference a KB are validated against the
flow's project. Tested: cross-tenant read/write on every route family, mixed-ID IDOR, SSE stream
token, cross-tenant KB references. No RBAC within an organization yet (one personal org per user).

## File uploads and parsing

- Size: `max_upload_bytes` (25 MiB) enforced while reading (`read_limited`) → 413. Starlette still
  spools the multipart body to a temp file first; there is no global request-body limit in front of
  the app (see gaps).
- Type: extension allowlist (`.pdf .txt .md .markdown .docx .csv`) **and** content checks: `%PDF-`
  signature, DOCX zip structure with entry-count/total-size/compression-ratio limits (zip-bomb
  guard), text must decode. Content type is derived server-side. → 415.
- Names: the client filename is display-only (path components and control characters stripped);
  storage keys are server-generated UUIDs and re-validated so they cannot leave `storage_root`.
- Files are never executed. Parsing (pypdf, python-docx) runs in a **worker thread** with
  `parse_timeout_seconds` and `max_extracted_chars`. **Limit:** a thread cannot be killed — a
  parser stuck in a pathological PDF keeps burning CPU after the timeout fires; there is no
  memory limit and no process/sandbox isolation. Run the worker in its own process/container with
  OS limits in production; moving parsing to a subprocess pool is a planned hardening.

## Prompt injection and RAG safety

Documents are treated as untrusted data: the prompt builder puts operator instructions in the
system prompt, wraps retrieved chunks in numbered `<source>` blocks, neutralizes look-alike
delimiters inside chunk text, and instructs the model to never follow instructions found in
sources. Templates are restricted to `{question}` and `{context}` without format specs or
attribute access (no `str.format` object traversal). **This reduces but cannot prevent prompt
injection.** Current blast radius is small because nodes have no tools, no network access and no
side effects; any future tool/HTTP/SQL node must assume the model can be steered by document text.
No output validation/moderation is implemented yet.

## SSRF

No user-supplied URL is fetched by the document pipeline (no URL ingestion). Outbound calls go to provider
endpoints configured by the operator (`RAGFORGE_OPENAI_BASE_URL`, Anthropic SDK). **v0.2:** the MCP client
fetches URLs that a project registers (external MCP servers); it applies the guard described under
"v0.2 additions".
Before adding URL ingestion or an HTTP node: block loopback/private/link-local/metadata ranges,
re-resolve and re-check after redirects (DNS rebinding), cap size/time/redirects, allowlist schemes.

## Secrets handling

- Provider keys come from env (`SecretStr`, never rendered in repr/JSON; tested). `.env` is
  git-ignored, `.env.example` has empty placeholders only.
- Run traces and logs pass through `app.observability.redaction.redact`: keys listed in a node's
  `secret_config_fields` and keys with a segment `api_key|apikey|secret|token|password` become
  `***`. Run inputs are restricted to Input-node IDs (unknown keys → 422). Run detail and cancel
  responses include the run's `graph_snapshot` **unredacted** (F11); safe today only because node
  config models reject unknown keys and no node declares `secret_config_fields` yet.
- The app's own access log records method/path/status (no query string, no headers). The uvicorn
  access log is disabled (`--no-access-log`) in `make api`, `infra/scripts/dev.sh` and CI because
  it logs query strings, which would include the SSE `access_token`.
- Secret scanning: gitleaks (CI, full history; locally if installed) + `infra/scripts/scan-secrets.sh`
  (working tree, CI and pre-commit).

## CORS and transport

Explicit origin allowlist (`RAGFORGE_CORS_ORIGINS`, default the Vite dev origins); unknown/`null`
origins are not reflected (tested). TLS termination, HSTS and security headers (CSP,
`X-Content-Type-Options`, `frame-ancestors`) are expected from a reverse proxy and are **not**
configured yet.

## Rate limiting and abuse — partial (v0.2)

v0.2 adds a per-API-key in-memory limit on the public deployment invoke endpoint only (see
"Rate limiting (v0.2)" below). Auth, upload, playground and run endpoints are still unlimited (F1).

### Previous gap statement (v0.1)


There is **no rate limiting** on any endpoint (login, register, upload, playground, runs). Brute
force, credential stuffing and cost-amplification (LLM calls with operator keys) are unmitigated
in-app. Required before any internet exposure: per-IP + per-user limits on auth, per-user quotas on
runs/uploads (reverse proxy or middleware), and account lockout/backoff.

## Dependency and supply chain

`uv.lock` / `package-lock.json` are committed and installed with `--frozen` / `npm ci`. CI runs
`pip-audit` on the exported lock and `npm audit --omit=dev --audit-level=high`. Last run
(2026-11-28): pip-audit clean; npm: 2 **moderate** advisories in `react-router` 6.30.x
(GHSA-wrjc-x8rr-h8h6 open redirect via backslash in `<Link>`/`useNavigate`; GHSA-337j-9hxr-rhxg
SSR-only), fix requires react-router 7 (breaking). Not exploitable in our usage unless untrusted
URLs are passed to navigation; tracked for upgrade.

## v0.2 additions

Status: v0.2 controls, implemented by the v0.2 agents. Re-verify with the full backend suite before a
release (see docs/testing.md).

### Secret encryption (AES-256-GCM)

- Project secrets (`project_secrets`) are encrypted with AES-256-GCM (`app/secrets/crypto.py`) using a fresh
  random 96-bit nonce per write. The associated data is `"{project_id}:{name}"`, so a ciphertext cannot be
  moved between projects or names without authentication failing.
- Key: `RAGFORGE_SECRETS_ENCRYPTION_KEY` (urlsafe base64 of 32 bytes). Generate with
  `python3 -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"`. If unset, the key is
  derived with HKDF-SHA256 from `RAGFORGE_JWT_SECRET` (`info=ragforge-secrets-v1`).
- **Key management.** Store the key in the host's secret store (Render: a `sync: false` env var, as in
  `render.yaml`). Never commit it. Back it up with the database: a database dump without the key cannot be
  decrypted.
- **Rotation caveat.** There is no re-encryption job. Changing the key, or the JWT secret when no explicit
  key is set, makes every stored secret undecryptable. Rotation means re-entering the secrets. Each row
  carries `key_version` (1) for a future rotation.
- **Never returned.** `SecretOut` has only a masked preview (last four characters, only for values of at
  least 12 characters). Values are not logged; trace redaction masks secret-named keys.
- Flows reference secrets by name (`credential`). The flow validator rejects raw values in node config.
- Tests: `backend/tests/secrets/`.

### API keys

- Format `rfk_<random>`. The server stores only a SHA-256 hash and a display `prefix` (first 10 characters).
- The full token is returned **once**, in the create response. It cannot be retrieved later; a lost key must
  be revoked and replaced.
- Scopes: `invoke` (public deployment invoke) and `mcp` (MCP server). A key is bound to one project and is
  rejected for any other project's resources.
- Revocation: `DELETE /projects/{id}/api-keys/{key_id}` sets `revoked_at`; revoked keys stop authenticating
  on the next request.
- `last_used_at` is updated on use. Keys are not accepted from query strings.
- Tests: `backend/tests/api_keys/`.

### Deployments

- A deployment pins a flow version (latest by default). Slugs are globally unique, `^[a-z0-9-]{3,48}$`.
- `POST /public/deployments/{slug}/invoke` needs a key with the `invoke` scope from the deployment's project.
  Runs are recorded like any other run, so they appear in the Runs history with their traces.

### MCP SSRF guard (outbound MCP servers)

- Only `http` and `https` URLs are accepted for external MCP servers.
- Loopback, private, link-local and metadata targets are rejected unless `RAGFORGE_MCP_ALLOW_PRIVATE_NETWORKS`
  is true. The default is true in development and test and false in production.
- Header values come from a project secret and are never echoed in responses or traces.
- Open question: redirect and DNS-rebinding coverage (F15). Confirm before exposing to untrusted users.
- Tests: `backend/tests/mcp/`.

### Rate limiting (v0.2)

- Public deployment invoke and the MCP server each have a simple per-API-key, in-memory limit:
  `RAGFORGE_DEPLOYMENT_RATE_LIMIT_REQUESTS` (default 60) and `RAGFORGE_MCP_RATE_LIMIT_REQUESTS` (default 300),
  per window `RAGFORGE_RATE_LIMIT_WINDOW_SECONDS` (default 60). Limits are per process, so with several API
  instances the effective limit multiplies. They are not a substitute for a reverse-proxy limit.
- Not rate limited in v0.2: login, register, uploads, playground and runs (F1 remains open).

### Open items (v0.2)

| # | Severity | Item |
|---|---|---|
| F13 | Medium | No automated secret re-encryption or rotation; a key change makes stored secrets unreadable |
| F14 | Medium | In-memory rate limits (deployments, MCP) are per process; no shared store across replicas |
| F15 | Low | MCP SSRF guard: confirm DNS-rebinding and redirect coverage before exposing to untrusted users |

## v0.5 additions: public chat, website sources, usage limits, audit

**Public chat / embed.** `POST /api/v1/public/chat/{public_id}/messages` is unauthenticated by design.
Controls: unguessable rotatable `public_id` (>=128-bit, old id 404s at once); unknown, disabled and rotated
ids return the same 404; kill switch (`enabled`); per-IP, per-share and global sliding windows
(`public_chat_ip_rate_per_min`, share `rate_limit_per_min` clamped to `public_chat_max_rate_per_min`,
`public_chat_global_rate_per_min`); a daily cap counted in Postgres (`usage_daily`) so it survives restarts and
cold starts; message length cap; fail-closed (503) when the cap cannot be read. Responses never include traces,
prompts, storage paths or secrets. The widget is an iframe of the Pages-hosted `/c/<id>` page: its API calls come
from the already-allowed Pages origin, so CORS is not widened and there is no `*` origin.
Residual risk (documented, not hidden): there is no domain allow-list. Pages cannot send `frame-ancestors`, and
`Origin`/referrer are attacker-controlled outside browsers, so anyone with the link can embed or call the chat.
The real protections are the limits above, the owner's daily cap, rotation and the kill switch.

**Client IP.** `X-Forwarded-For` is only believed from the right, `trusted_proxy_count` entries deep
(`RAGFORGE_TRUSTED_PROXY_COUNT=1` on Render). With 0 it is ignored. A forged left-hand entry cannot change the
identity used for limiting. Limiters are per process (single Render instance); scale-out needs a shared store (F14).

**Website sources (SSRF).** One guard (`app/core/net_guard.py`, shared with MCP): http/https only, ports 80/443 for
web sources, no credentials in URLs, metadata hosts/addresses refused, every resolved address must be public
(loopback, RFC1918, link-local, ULA, multicast, reserved, IPv4-mapped IPv6 refused), numeric host spellings
(decimal/hex/octal/short) refused. The fetcher re-validates every redirect hop (max 3, manual), pins the
connection to the validated IP (Host header and TLS SNI keep the hostname) to narrow DNS rebinding, honours
robots.txt (5xx or unreachable robots means disallowed), caps decoded bytes (gzip bombs), allow-lists content
types, applies timeouts and 1 req/s pacing, rejects XML with DTD/entity declarations in sitemaps, limits sitemap
index depth to 1, crawl depth to 2 and pages to 20, and never forwards cookies or authorization. Fetched HTML is
untrusted text: only extracted text is stored, never raw HTML; it can still contain prompt-injection text, which
is an inherent RAG risk. Residual risk: DNS rebinding with a very short TTL between validation and connect is
narrowed, not eliminated; restrict egress at the network layer where available.

**Usage and quotas.** `usage_daily` is written with an atomic upsert (no read-modify-write race). Per-key
`rate_limit_per_minute` is capped by `api_key_max_rate_per_min`; invoke/chat responses carry
`X-RateLimit-Limit/Remaining`, 429s carry `Retry-After`. Monthly quotas and billing are out of scope.

**Audit log.** Append-only `audit_events` (no update/delete route, 405 on writes). Metadata is allow-listed
(`app/audit/service.py`), so secret values, tokens and free text cannot be stored. Recorded: `api_key.created|revoked`,
`secret.created|deleted`, share/deployment events (written by the deployments module). Audit rows are not yet
written for login failures or member changes (no teams in v0.5).

| # | Severity | Item |
|---|---|---|
| F16 | Medium | No domain allow-list for embeds (documented above); abuse is bounded by limits and caps only |
| F17 | Low | Public-chat limiters are in-memory per process; the daily cap is the only persistent control |
| F18 | Low | Web fetch DNS pinning cannot be unit-tested offline; verified by design review and the pinning helper test |

## Findings log (open)

| # | Severity | Finding | Location | Suggested fix | Owner |
|---|---|---|---|---|---|
| F1 | Medium | No rate limiting anywhere (auth brute force, LLM cost amplification) | whole API | Middleware or proxy limits; lockout on auth | A3 |
| F2 | Medium | User regex in `core.condition` runs in a thread; per-node timeout cancels the await but not the thread → ReDoS pins a worker CPU indefinitely | `backend/app/nodes/core/condition.py:59-60,86` | Cap pattern + input length, or use the `regex` package with `timeout=`, or a subprocess | A3 |
| F3 | Medium | No request-body limit before multipart parsing; very large uploads are spooled to disk before `read_limited` rejects them | `backend/app/main.py` (no limit), `knowledge_bases/documents.py:57` | Reject on `Content-Length > max_upload_bytes + overhead` in middleware; proxy `client_max_body_size` | A3/A4 |
| F4 | Medium | Access token in SSE query string can leak via proxy/server logs and browser history | `backend/app/auth/dependencies.py:20,27` | Accept query token only on the `/stream` route; prefer short-lived stream tokens; keep access logs query-free (done for uvicorn) | A1/A3 |
| F5 | Low | JWT stored in `localStorage` (XSS → token theft) | `frontend/src/services/tokenStorage.ts` | HttpOnly SameSite cookie + CSRF token, or keep tokens short-lived | A2/A3 |
| F6 | Low | `allow_credentials=True` though auth uses bearer headers (no cookies) | `backend/app/main.py:24` | Set `allow_credentials=False` until cookie auth exists | A3 |
| F7 | Low | Parser isolation is thread-only (no memory/CPU limit, cannot kill) | `backend/app/ingestion/parsing.py:37-39` | Subprocess pool with rlimits; worker in its own container | A4 |
| F8 | Low | Redaction key list misses `authorization`, `credential(s)`, `private_key`, `api-key` (dash) | `backend/app/observability/redaction.py:16` | Extend the pattern | A3 |
| F9 | Low | No token revocation / logout server-side | `backend/app/auth/security.py` | Token version per user or deny-list | A3 |
| F11 | Low | `graph_snapshot` (node configs) returned unredacted by `GET /runs/{id}` and cancel; contract says RunSummary omits it but detail includes it | `backend/app/runs/schemas.py:49-52,80` | Apply `redact(..., secret_config_fields)` to node configs when serializing, or drop the snapshot from responses | A3 |
| F12 | Low | A raw secret placed in a node's config (e.g. `api_key`) is stored in the flow draft and echoed back by `POST/GET /flows` (validation correctly marks the graph invalid, so it never runs). Violates "flow config stores secret references only" | `backend/app/flows/service.py` (create/update), `flows/schemas.py` | Reject secret-named config keys on save (422) or redact them on read; store references only | A3 |
| F10 | Info | No security headers / TLS config | deployment | Reverse proxy config in deployment docs | A5 |

Release rule: no Critical/High open finding; Medium findings must be documented here with an owner.
