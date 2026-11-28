# Release checklist

Owner: Agent 5. Every box is checked with the **exact command output** recorded in the release
report (build.md §15). A release is not called production-ready while docs/security.md lists an
open Critical/High finding, and known limitations are always listed.

## 1. Clean environment

- [ ] Fresh clone; `cp .env.example .env`; no extra local state (`.local/pgdata` re-initialized or a new `RAGFORGE_PG_DATA`).
- [ ] `infra/scripts/dev-db.sh install && infra/scripts/dev-db.sh init` succeed.
- [ ] `cd backend && uv sync --frozen` and `cd frontend && npm ci` succeed with no lockfile changes (`git status` clean).
- [ ] `cd backend && uv run alembic upgrade head` on the empty `ragforge` DB; `alembic downgrade base && alembic upgrade head` also succeeds.

## 2. Quality gates (all must pass, no skips added)

- [ ] `make check-backend` (ruff check, ruff format --check, mypy app, pytest) — record pass/fail counts.
- [ ] `make check-frontend` (lint, typecheck, test, build).
- [ ] `make secrets` — no findings; gitleaks history scan clean (CI job `security`).
- [ ] `make audit` — no high/critical advisories; moderates listed in docs/security.md with rationale.
- [ ] CI green on the release commit (backend, frontend, security, e2e jobs).
- [ ] `git grep -nE "\|\| true|pytest.mark.skip|it\.skip|test\.skip|xfail"` reviewed: every hit has a written reason.

## 3. Functional smoke (local, native stack)

- [ ] `make dev` starts api, worker and web; `curl -fsS http://127.0.0.1:8000/api/v1/health` → `{"status":"ok"}`; `/api/v1/ready` → `ready` with database + pgvector `ok`.
- [ ] `make e2e` passes the critical path (register → project → KB → upload → indexed → ask → citations → run inspector → flow import/validate/run/trace → reload persistence).
- [ ] Manual: upload a PDF and a DOCX, both reach `indexed`; a corrupt PDF ends `failed` with a readable message.
- [ ] Manual: with `RAGFORGE_ANTHROPIC_API_KEY` set, a playground answer comes from Claude and shows token metrics; without it, local demo providers are labelled as such in the UI.
- [ ] Ctrl-C on `make dev` stops all three processes (`pgrep -f "uvicorn app.main|app.worker|vite"` empty).

## 4. Security review

- [ ] `backend/tests/security` fully green (no feature-gap failures left).
- [ ] Production config check: `RAGFORGE_ENVIRONMENT=production` refuses the default JWT secret and wildcard CORS (unit tests) and starts with a strong secret + explicit origins.
- [ ] Re-review new code since last release for: tenant filters on every query, upload limits, secret redaction in traces/logs, error sanitization, outbound URLs (SSRF).
- [ ] docs/security.md findings log updated (new findings, fixed ones moved out with the fixing commit).

## 5. Documentation and release

- [ ] README quickstart commands re-run verbatim on the clean clone.
- [ ] docs/testing.md commands and E2E selector contract match reality.
- [ ] CHANGELOG / release notes list features, known limitations (Docker not provided/verified per ADR 0005, no rate limiting, thread-only parser isolation, …) and open security findings.
- [ ] Version bumped (`backend/pyproject.toml`, `frontend/package.json`), tag created from the CI-green commit.
