# Testing and quality gates

Owner: Agent 5. Local development is native (no Docker, see ADR 0005): PostgreSQL + pgvector from
conda in `.local/`, backend via `uv`, frontend via Vite/npm. CI runs the same commands, with
PostgreSQL supplied by a `pgvector/pgvector:pg17` service container.

## Prerequisites

| Tool | Version | Notes |
|---|---|---|
| Python | 3.12 | `uv` installs/manages it (`uv python install 3.12`) |
| uv | ≥ 0.5 | backend deps from `backend/uv.lock` (`uv sync --frozen`) |
| Node.js | ≥ 20 (CI: 22) | frontend deps from `frontend/package-lock.json` (`npm ci`) |
| conda | any | only to install local PostgreSQL 17 + pgvector (`make db-install`) |
| GNU make | any | optional wrapper. On macOS without Xcode CLT `/usr/bin/make` is a stub that fails with `xcrun: error`; install one with `conda create -y -p .local/tools -c conda-forge make` and use `.local/tools/bin/make`, or run the commands from the table below directly |
| gitleaks | ≥ 8 | optional locally (history scan); CI always runs it |

## Database setup (once)

```bash
infra/scripts/dev-db.sh install   # conda env with postgresql 17 + pgvector in .local/pg
infra/scripts/dev-db.sh init      # cluster in .local/pgdata on port 5433; roles + DBs ragforge, ragforge_test; CREATE EXTENSION vector
infra/scripts/dev-db.sh start     # later sessions: start / stop / status / psql
cd backend && uv run alembic upgrade head   # migrate the dev database (make migrate)
```

RAGForge uses port **5433** (not 5432) so it never collides with another local PostgreSQL such as
Postgres.app; override with `RAGFORGE_PG_PORT` and adjust `RAGFORGE_DATABASE_URL` to match. CI maps
its service container to the same port (`5433:5432`), so URLs are identical locally and in CI.

The test suite uses `ragforge_test` (override with `RAGFORGE_TEST_DATABASE_URL`). The session
fixture in `backend/tests/conftest.py` runs `alembic downgrade base` + `upgrade head`, so every run
exercises migrations from an empty schema, and every DB test starts from truncated tables.

## Test pyramid

| Layer | Where | Runs against | What it covers |
|---|---|---|---|
| Unit | `backend/tests/<area>/` (no `client`/`db_session` fixture) | nothing external | config validation, chunking, parsers, prompt rendering, node + graph validation, redaction, JWT/password primitives |
| Integration (API ↔ DB) | `backend/tests/<area>/`, marked `integration` | real PostgreSQL + pgvector, in-process ASGI client, jobs drained in-process via `drain_jobs` | auth, tenancy, upload → ingest → index, retrieval, runs + events, playground, deletion/reindex, worker retry |
| Security | `backend/tests/security/` | same as integration (plus DB-free checks) | see "Security suite" below |
| Frontend | `frontend/src/**/*.test.ts(x)` (Vitest) | jsdom | components, API error/loading/empty states, node config forms, graph save/load, event rendering |
| E2E | `e2e/tests/` (Playwright, Chromium) | running API + worker + Vite + DB | critical path from build.md §9 |

Coverage targets critical behaviour and branches, not a percentage. No `|| true`, no blanket
skips: a test that cannot run (e.g. feature not built yet) fails and is reported, it is not hidden.

## Commands

| Purpose | Command (from repo root) | Make target |
|---|---|---|
| Backend lint | `cd backend && uv run ruff check .` | `check-backend` |
| Backend format check | `cd backend && uv run ruff format --check .` | `check-backend` |
| Backend types | `cd backend && uv run mypy app` | `check-backend` |
| Backend tests | `cd backend && uv run pytest` | `check-backend` |
| Frontend | `cd frontend && npm run lint && npm run typecheck && npm run test && npm run build` | `check-frontend` |
| Secrets | `infra/scripts/scan-secrets.sh` (+ `gitleaks detect --source . --redact` if installed) | `secrets` |
| Dependency audit | `infra/scripts/audit.sh` (pip-audit on `uv export` + `npm audit --omit=dev --audit-level=high`) | `audit` |
| Everything local | | `check` |
| Run the stack | `infra/scripts/dev.sh` (api :8000, worker, web :5173; Ctrl-C stops all) | `dev` |
| E2E | `cd e2e && npx playwright test` (stack must be running) | `e2e` |

Each test truncates every table, so **two pytest runs must never share one test database**
(parallel agents/CI shards will see setup errors and timeouts). Give each concurrent runner its own
database, e.g. `createdb -h localhost -p 5433 -U ragforge ragforge_test_a5` (with
`CREATE EXTENSION vector`) and `RAGFORGE_TEST_DATABASE_URL=postgresql+asyncpg://ragforge:ragforge@localhost:5433/ragforge_test_a5`.

### Running a subset

```bash
cd backend
uv run pytest tests/security                          # one suite
uv run pytest tests/security/test_uploads.py -k traversal   # one test by keyword
uv run pytest -m "not integration"                    # DB-free tests only
uv run pytest -x --lf                                 # stop at first failure, rerun last failures
```

## Security suite (`backend/tests/security/`)

| File | Checks |
|---|---|
| `test_tokens_and_settings.py` (DB-free) | production refuses default/short JWT secret and wildcard CORS; secrets hidden in settings repr; JWT round trip; `alg=none`, foreign-secret, expired, wrong `typ`, missing `sub`/`iat` rejected; Argon2id salted hashing |
| `test_authentication.py` | every protected route family → 401 envelope without/with garbage token; forged tokens rejected at the API; login errors don't reveal which field was wrong; password hash never returned |
| `test_tenant_isolation.py` | user B gets 404 on every route addressing user A's project/KB/document/flow/run/session/message (read **and** write), mixed-ID IDOR via B's own project, SSE `?access_token=` is tenant-checked, B cannot reference A's KB from a flow node or playground question, A's data unchanged afterwards |
| `test_uploads.py` | oversize → 413 and nothing stored; spoofed PDF/DOCX, executables, HTML, extension-less → 415; binary renamed `.txt` never indexed; path-traversal filenames never escape `storage_root` and are reduced to a safe display name |
| `test_secret_redaction.py` | secret-named run inputs never returned by run/run list/events; raw secret in node config is rejected or never echoed |
| `test_error_hygiene.py` | 404/405/422 use the envelope with `request_id` = `X-Request-ID`; no tracebacks/driver names; validation errors don't echo submitted passwords; invalid UUID → 422 not 500; health/ready minimal |
| `test_cors.py` | unknown and `null` origins never reflected (no `*`), configured origin allowed |

## E2E (Playwright)

```bash
make dev                                   # or start api, worker and web separately
cd e2e && npm ci && npx playwright install chromium   # first time only (downloads a browser)
npx playwright test                        # E2E_BASE_URL defaults to http://127.0.0.1:5173
npx playwright show-report                 # after a failure (traces/videos kept on failure)
```

The test registers a fresh, uniquely named user each run, so it can be repeated against the same
dev database. Fixtures: `e2e/fixtures/ragforge-handbook.txt` (KB document; the playground asks
"What is the name of the RAGForge mascot?" and expects "Ember" with the document cited) and
`e2e/fixtures/uppercase.ragforge-flow.json` (Input → Text Transform(uppercase) → Output, imported
into the builder; running it with `hello ragforge` must output `HELLO RAGFORGE`).

### E2E selector contract (frontend ↔ e2e)

The suite uses accessible roles/names only, so the UI must expose these (Agent 2). Changing one
means updating `e2e/tests/critical-path.spec.ts` in the same change.

| Screen | Element | Locator used |
|---|---|---|
| Register (`/register`) | inputs | labels `Display name`, `Email`, `Password` (exact) |
| | submit | button `Create account` → lands on page with `h1` `Projects` |
| Projects | create | button `New project` → dialog named `New project` with label `Name` + button `Create`; then a heading with the project name |
| Project shell | section nav | `navigation` landmark containing links `Knowledge bases`, `Playground`, `Flows`; each section page has an `h1` with the same text |
| Knowledge bases | create | button `New knowledge base` → dialog `New knowledge base` (`Name`, `Create`); KB listed as a link with its name; KB page heading = KB name |
| KB detail | upload | file input labelled `Upload document` |
| | documents table | `row` per document containing the filename and status text exactly `indexed` |
| Playground | KB picker | `combobox` named `Knowledge base`, `option` per KB name |
| | ask | textbox labelled `Question`, button `Ask` |
| | answer | `article` named `Assistant answer` containing the answer text, a `region` named `Sources` listing cited filenames, and a link `Inspect run` |
| Run inspector | page | `h1` `Run`; status text `succeeded`; node list items (`listitem`) containing the node type id (e.g. `rag.retriever`) |
| Flows | create | button `New flow` → dialog `New flow` (`Name`, `Create`); builder heading = flow name |
| Builder | import | file input labelled `Import flow` accepting the exported graph JSON (`FlowGraph` shape) |
| | canvas | React Flow nodes (`.react-flow__node`) |
| | actions | buttons `Save`, `Validate`, `Run`; feedback in a `status` live region containing `Saved` / `Flow is valid` |
| | run dialog | dialog `Run flow` with one textbox per Input node labelled by the Input node's `name` config (`question`), button `Start run` |
| | trace | `region` named `Run trace` with status text `succeeded`, output text, and a `listitem` per node containing its type id |
| Playground inspector | run link | after `Inspect`, tab `Trace` → link `Open full run page` |
| Pipelines | page | `h1` `Pipeline Studio`; preset buttons named by preset (e.g. `Corrective RAG (CRAG)`); `group` `Pipeline stages` with a button per LangGraph stage |
| | run | textbox labelled `Question` (exact), button `Run`; text `Pipeline finished.` when done |
| | save / deploy | button `Save` → dialog `Save new pipeline` (`Save`); `region` `Saved pipelines`; button `Deploy` → dialog `Deploy pipeline` (`Deploy`) → text `Deployed` |
| Evaluation | datasets / cases | `h1` `Evaluation`; button `New dataset` → dialog `New dataset` (`Name`, `Create`); button `Add case` → dialog `Add case` (`Question`, `Expected answer`, `Expected sources`, `Add case`); `table` `Cases` |
| | run / report | button `Run evaluation` → dialog `Run evaluation` (radio text `Code pipeline`, `combobox` `Pipeline`, button `Start evaluation`); `region` `Run report` with status text `succeeded` and `list` `Metrics` |
| Monitoring | page | `h1` `Monitoring`; `combobox` `Time window` (`24h`/`7d`/`30d`), `combobox` `Filter by source`; empty text `No runs in this window` |

The selectors are a proposal written before the UI existed; they are finalized at integration
(Agent 1/2/5). Until then the E2E job is expected to fail at the first missing element.
