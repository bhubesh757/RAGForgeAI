# v0.5 proposal — A (Product & Experience)

**Product read.** RAGForge is a strong *engineering workbench* (flows, LangGraph pipelines, eval, monitoring) but
it stops one step short of value for a buyer: there is no way to put an answer *in front of an end user* without
writing code against `POST /public/deployments/{slug}/invoke`, and a new user lands on an empty "Projects" page
with nothing to try. The story that sells is: **"Point RAGForge at your docs, get a cited, trustworthy assistant on
your website in 5 minutes — and measure it."** Every feature below serves that story. All must work in local demo
mode (no Gemini key on Render) and fit one 512 MB process with no new paid services.

Ranked by product value. Recommended release = **#1 + #2 + #3**, with the cheap slice of #4 (grounded badge).

---

## 1. Share & embed: hosted chat page + website widget — effort M/L
**Who / why pay.** Teams with a docs site, help centre or internal handbook. This is the feature people pay for in
Chatbase/Mendable-type products; today we'd ask them to build their own UI.
**Flow.** Deployments → a deployment → new "Share" tab: toggle *Public chat* → set title, welcome message, starter
questions, accent colour, allowed embed sites, daily message cap → get (a) a link
`…/RAGForgeAI/c/<public_id>` and (b) a copy-paste `<script src=".../RAGForgeAI/widget.js" data-chat="<public_id>">`
snippet with a live preview. End user sees a clean chat with numbered citations (expand to source snippet + doc
name), 👍/👎, "Powered by RAGForge", and an honest "Demo model" label when no LLM key is configured.
**Design.**
- Backend: `deployment_share` config (1:1 with deployment: `public_id` (random, not the slug), enabled, branding
  JSON, allowed_origins, daily_cap). Unauthenticated `GET /public/chat/{public_id}` (branding only) and
  `POST /public/chat/{public_id}/messages` (runs the deployment's pinned version, returns answer + citations +
  run id; no traces/prompt exposed). Feedback `POST …/feedback`. Runs recorded with source `deployment`
  (channel `share`) so Monitoring/Evaluation already see them.
- Abuse controls (C): per-IP + per-public_id sliding window (reuse `api_keys/rate_limit.py`), daily cap counted in
  Postgres (survives restarts), max question length, kill switch, audit log on enable/disable.
- Embedding without widening CORS: the widget script injects an **iframe** of the Pages-hosted `/c/<id>` route, so
  API calls still come from the already-allowed Pages origin. `allowed_origins` is checked against the parent
  origin passed by the loader (soft control — documented honestly; Pages can't send `frame-ancestors`).
- Frontend: `routes/PublicChatPage.tsx` (no app shell, no auth), `features/share/*` (ShareSettings form, snippet,
  preview iframe), `public/widget.js` (tiny vanilla loader, no build deps), route in `app/routes.tsx`.
**Files.** `backend/app/deployments/` (new `share_*` modules + router), migration after `b0a7c0000006`,
`frontend/src/routes`, `frontend/src/features/share`, `frontend/public/widget.js`, `DeploymentsPage.tsx`.
**Risks.** Public unauthenticated endpoint on a free instance (cost/abuse → caps + rate limits + kill switch);
cold start makes first widget answer slow (show "waking up…" state); referrer-based origin check is spoofable.
**Demo.** Publish the sample project's deployment, open `/c/<id>` in a private window, ask a question, click a
citation; paste the snippet into a plain HTML page (or a test page in `frontend/public/embed-demo.html`) and chat.

## 2. Website import: build a KB from a URL / sitemap — effort M
**Who / why pay.** Same buyer as #1: their knowledge already lives on a website; uploading files is friction.
**Flow.** Knowledge base → "Add source" → *Website*: paste URL or sitemap.xml, choose "this page" / "pages under this
path" (max N pages, default 25), preview discovered URLs, Import. Documents appear with source URL, status, and a
"Re-sync" action that re-fetches and re-chunks only changed pages (content hash).
**Design.** Backend job in the existing worker: SSRF-safe fetch (reuse `mcp/ssrf.py`: block private ranges, re-check
on redirect, https/http only), robots.txt respect, per-page size cap (~2 MB) and timeout, HTML→text (existing
parser stack or a small readability-style extractor), store as documents with `source_url`; then normal chunk/embed.
`POST /knowledge-bases/{id}/sources/web` (discover → confirm), `POST …/documents/{doc}/resync`.
**Files.** `backend/app/ingestion/` (new `web_fetch.py`, `html_extract.py`), knowledge_bases router/service, migration
(document `source_url`, `content_hash`), `KnowledgeBaseDetailPage.tsx` + `features/knowledge/AddWebSource*`.
**Risks.** SSRF (C owns review), memory with many pages (sequential, capped), sites blocking bots, legal (robots +
user-owned-content notice). JS-rendered sites won't extract — say so in the UI.
**Demo.** Import `https://bhubesh757.github.io/RAGForgeAI/`-adjacent docs or a public docs page (e.g. the repo's
GitHub README raw URL), watch documents index, ask in Playground, then publish via #1.

## 3. First-run experience: sample workspace + "Getting started" checklist — effort S/M
**Who / why.** Every evaluator. Today a visitor to the live site sees an empty dashboard and must invent content;
most will bounce before seeing the flow builder, eval or monitoring — the things that differentiate us.
**Flow.** Empty dashboard offers **"Explore a sample project"** (one click) next to "New project". It creates
"RAGForge Handbook": a KB pre-loaded with bundled Markdown docs (indexed with local-hash embeddings, so it works
without a key), a RAG Q&A flow + published version, a deployment, an eval dataset with 8 cases and one completed
eval run. Project Overview gets a **Getting started checklist** derived from real data (not stored flags): add a
document ✓, ask a question, build/run a flow, run an evaluation, deploy, share (#1). Each item deep-links.
Playground shows starter questions when a session is empty. A dismissible banner states which LLM is active
("Local demo model — add a Gemini key for real answers" → link to Account → My API keys).
**Design.** Move the seeding logic from `infra/scripts/seed_demo.py` into `backend/app/projects/sample.py` (Rule 3:
no logic in scripts; the script then calls the service). `POST /projects/sample` (idempotent per user, rate
limited). Overview endpoint gains `onboarding` booleans computed from counts. Sample docs packaged under
`backend/app/projects/sample_data/` (small, < 200 KB).
**Files.** `backend/app/projects/*`, `infra/scripts/seed_demo.py`, `DashboardPage.tsx`, `ProjectOverviewPage.tsx`,
`PlaygroundPage.tsx`, new `features/onboarding/*`.
**Risks.** Worker must finish indexing before the eval run (create eval after KB ready, or show "running");
ephemeral disk is fine because chunks live in Postgres. Low risk overall.
**Demo.** Register a fresh account on the live site → one click → full project with an eval report and monitoring
data in < 1 minute.

## 4. Trust layer: grounded answers you can verify — effort M (badge slice S)
**Who / why pay.** Buyers' #1 objection to RAG is "will it make things up?". Visible trust signals convert.
**Flow.** Each answer (Playground, share page) shows a **Grounded / Partly grounded / Not grounded** badge
(reuse v0.4 groundedness evaluator — lexical, works without a key), citation hover-cards with the exact chunk
text highlighted, and a deployment-level **guardrail** panel: no-answer threshold (min retrieval score → reply
with the configured "I don't know" text, already supported by `NoAnswerBehavior.REFUSE`), blocked topics list,
PII masking of emails/phone numbers in answers. 👎 on any answer → "Add to evaluation dataset" with one click.
**Design.** Per-answer `grounding` object in playground + share responses; guardrails as a small post-processing
step on deployment execution; frontend `features/trust/*` shared by Playground and PublicChatPage.
**Risks.** Lexical groundedness is crude — label it as a heuristic; false "Not grounded" badges hurt trust, so show
score tooltip. **Demo.** Ask an off-topic question on the share page → polite refusal; ask an on-topic one →
"Grounded" badge, hover a citation; 👎 → appears in Evaluation dataset.

## 5. Teams: members, roles, invite links — effort L
**Who / why pay.** The step from single user to paying team ("seats"). build.md M7/M8 list RBAC + collaboration.
**Flow.** Settings → Members: owner / editor / viewer; "Create invite link" (copyable token, expires in 7 days — no
email provider needed); accept page after register/login; audit log of sensitive actions.
**Design.** `org_memberships`, `invites`, role checks folded into `projects/access.py` for every write route.
**Risks.** Touches authorization on every router — highest regression/security risk, large test surface, hard to
build in parallel with #1–#3. **Recommend v0.6**, unless B/C judge the access layer already centralised enough.
**Demo.** Invite a second account as viewer; it can chat and read runs but "Deploy" is disabled.

---

## Suggested split (for discussion in step 2)
A: share/embed UI + widget loader, onboarding checklist + dashboard, trust badges (frontend).
B: share config + public chat API + daily cap, sample-project service, grounding in responses.
C: website import (SSRF-safe fetch, robots, limits), public endpoint rate limiting/abuse controls, security tests, e2e.
Gate demo: fresh account → sample project → import a website page → publish → chat in embedded widget with a
cited, grounded answer → see that conversation in Monitoring.
