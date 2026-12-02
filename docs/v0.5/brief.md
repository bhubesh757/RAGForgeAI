# RAGForge v0.5 — team brief (from the lead)

**Goal from the user:** turn RAGForge into a real *product* — add more features people would pay for,
then ship (deploy) it. Three agents (A, B, C) decide the feature set together, write one plan,
and then each builds their part.

## What exists today (v0.4.0, live)
Frontend https://bhubesh757.github.io/RAGForgeAI/ (GitHub Pages) · API https://ragforge-api-62iu.onrender.com
(Render free plan, ONE service running API + worker, Postgres+pgvector). Repo: this working tree.

- Auth (JWT, register/login), organizations → projects (no team members / roles yet).
- Knowledge bases: upload TXT/MD/PDF etc., chunking, embeddings (local-hash demo or Gemini), pgvector search.
- Playground chat with citations, sessions, 👍/👎 feedback, run inspector.
- Visual flow builder (React Flow) on a real graph runtime: input/output, KB, retriever, prompt, LLM, agent,
  router, MCP tool, code pipeline nodes; versions; run traces.
- Code pipelines (LangGraph): presets, Pipeline Studio with live graph, Python export, deploy as flow.
- AI builder + Copilot (Gemini; local demo heuristics without a key).
- Deployments: flow version → public `POST /public/deployments/{slug}/invoke` with project API keys
  (`backend/app/api_keys/*`, scopes, a rate_limit module exists); MCP server for Claude Code.
- Secrets (encrypted), personal BYO LLM keys.
- Evaluation studio (datasets, worker-run evaluations, metrics, compare) and Monitoring dashboard (v0.4).
- Specs/plans: `build.md` (full product spec — see Milestones 7–8 and §5 for unbuilt items), `docs/v0.3-plan.md`,
  `docs/v0.4-plan.md`, `docs/testing.md`, README, CHANGELOG.

## Hard constraints
- Render free plan: single web service (API + worker in one process group), ephemeral disk
  (`/tmp/ragforge-storage`), cold starts, ~512 MB RAM, no extra paid services (no Redis, no S3, no email
  provider, no new hosted DB). GitHub Pages serves a static SPA (base path `/RAGForgeAI/`).
- No Gemini key on Render today → every feature must work (honestly labelled) in local demo mode.
- Security rules from `build.md` (SSRF protection, no arbitrary code execution in the API process, secrets
  never logged/returned, rate limits, audit sensitive actions).
- Must keep CI green: backend ruff/format/mypy/pytest + alembic up/down/up; frontend eslint/tsc/vitest/build;
  Playwright e2e; gitleaks/pip-audit/npm audit. Never fake features or claim untested results.
- One release built in parallel by **you three**, each owning separate files (shared working tree; tests
  TRUNCATE tables, so each of you gets your own test DB). Size it so each of you can finish your part in
  one focused build session (think ~2–4 coherent features total, done well, not 10 half-done ones).

## Roles
- **A — Product & Experience lead (opus):** user value, scope, prioritisation, UX/frontend. A has the final
  say on the feature list and writes the final plan.
- **B — Backend & Data lead (opus):** data model, APIs, runtime/worker, retrieval quality, feasibility.
- **C — Platform, Security & Integrations lead (sonnet):** security, rate limits, auth/RBAC, external
  integrations (SSRF-safe fetching, connectors, embeds), deployability on Render, tests/CI.

## Process (files are the shared channel; the lead relays messages between you)
1. **Propose** → `docs/v0.5/proposals/<A|B|C>.md`: 3–5 candidate features ranked, each with user value,
   rough design, files/areas touched, risks, effort (S/M/L), and how to demo it on the live site.
2. **Review** → read the other two proposals, write `docs/v0.5/reviews/<you>.md`: agree / object /
   merge ideas, feasibility concerns, your top-3 for the release.
3. **Decide** (A) → `docs/v0.5-plan.md`: final features, API/UI contracts (exact shapes like
   `docs/v0.4-plan.md`), file ownership per agent (A frontend, B backend, C platform/security/integrations —
   adjust if better), migration ids/chain (current head `b0a7c0000006`), test DBs, demo script, gate.
4. **Build** → each agent implements their owned files; no git commits (the lead integrates, runs CI,
   merges, deploys and demos).
