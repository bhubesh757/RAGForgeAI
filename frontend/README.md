# RAGForge frontend

React 18 + TypeScript + Vite 8, Tailwind CSS 4, Radix primitives (shadcn-style), React Flow 12 (`@xyflow/react`), Zustand 5, TanStack Query 5, React Router 7.

## Commands

Requires Node `^22.22.2 || >=24.15.0` (jsdom 31 / Vite 8).

```bash
npm ci
npm run dev           # http://localhost:5173, proxies /api to VITE_DEV_API_ORIGIN (default http://localhost:8000)
npm run lint          # eslint, zero warnings allowed
npm run format:check  # prettier
npm run typecheck     # tsc -b --noEmit
npm run test          # vitest (jsdom + Testing Library)
npm run build         # typecheck + production build to dist/
```

Configuration (`.env.example`): `VITE_API_BASE_URL`, `VITE_DEV_API_ORIGIN`, `VITE_MAX_UPLOAD_BYTES`.
All other tunables live in `src/config/constants.ts`.

## Layout

| Path               | Responsibility                                                                                             |
| ------------------ | ---------------------------------------------------------------------------------------------------------- |
| `src/types/api.ts` | TypeScript mirror of `docs/contracts.md` and the backend contract modules                                  |
| `src/services/`    | HTTP client (`http.ts`, error envelope → `ApiError`), one API module per domain, SSE parser and run stream |
| `src/hooks/`       | TanStack Query hooks (data fetching, mutations, cache invalidation, live run trace)                        |
| `src/stores/`      | Zustand stores: session (`authStore`), flow editor working copy + undo/redo (`flowEditorStore`)            |
| `src/features/`    | Feature logic and components: `flow-builder/`, `knowledge/`, `playground/`, `runs/`                        |
| `src/routes/`      | Route pages (compose features; no API calls directly)                                                      |
| `src/app/`         | Router, providers, auth gate, shell and project layout                                                     |
| `src/components/`  | Shared presentational components and `ui/` primitives                                                      |

## Behavior notes

- **Auth**: JWT from `/auth/login` or `/auth/register` is kept in `localStorage` (falls back to memory when storage is blocked). Any 401 clears the session and returns to the login page. Storing a bearer token in `localStorage` is readable by injected scripts; the CSP/XSS posture is tracked in `docs/security.md`.
- **Run streaming**: `services/runStream.ts` reads the SSE stream with `fetch` so the token is sent in the `Authorization` header (not `?access_token=`). It resumes with `after=` / `Last-Event-ID`, de-duplicates by sequence, retries with capped exponential backoff, and shows "Live updates interrupted" when it gives up. When the run finishes the run detail is refetched for per-node inputs/outputs.
- **Flow builder**: node palette, ports and config forms are generated from `GET /node-types` (`config_schema` JSON Schema), so frontend and backend node types cannot drift. Client-side checks (port type compatibility, one edge per input port, no self-loops/cycles, schema constraints) give instant feedback; the server validator is authoritative and its issues are pinned to nodes/fields. Layout (`position`, `label`, `ui`, `viewport`) is saved separately from execution semantics. Ctrl/Cmd+S saves, Ctrl/Cmd+Z / Shift+Z undo/redo, Delete removes the selection. Unsaved changes block navigation. Runs execute the saved draft (the editor saves first).
- **Secrets**: config fields listed in a node's `secret_config_fields` never render an input; provider credentials are only shown as configured / not configured.
- **Honest scope**: Evaluation, Deployments and Monitoring appear in the project navigation as disabled "Planned" items because the backend has no endpoints for them yet. Configuration comparison and experiment export (Milestone 5) are not implemented. Unknown metrics render as "—", never as zero.

## Tests

`src/**/*.test.ts(x)`: unit tests for the HTTP client, SSE parser, stream reconnection, trace reducer, graph conversion, connection rules, schema forms, flow import/export, editor store (undo/redo), upload and filter validation, playground config; component and route tests for login, dashboard empty/error states and project creation, documents (status, retry, client and server upload rejections), node palette and config panel, playground ask → cited answer, flow builder load/add/save/validate/undo, and run detail. API calls are mocked with `src/test/utils.tsx` using fixtures shaped like the backend contracts; nothing here substitutes for the backend E2E suite.
