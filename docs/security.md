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
| Provider API keys (Anthropic, OpenAI-compatible) | process environment only (`RAGFORGE_*`), never in the DB |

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

No user-supplied URL is fetched today (no URL ingestion, no HTTP node). The only outbound calls go
to provider endpoints configured by the operator (`RAGFORGE_OPENAI_BASE_URL`, Anthropic SDK).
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

## Rate limiting and abuse — gap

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
