# ADR 0001 — Monorepo layout and ownership

Status: accepted (2026-11-28)

Decision: a single repo with `backend/` (Python 3.12, FastAPI, uv-locked), `frontend/` (Vite + React + TS,
npm lockfile), `infra/`, `.github/`, `docs/`. The backend uses the `app/` package layout from build.md §6.
Deviation: Agent 4 owns the HTTP routes for knowledge bases/documents/providers (vertical ownership of the
ingestion domain) instead of Agent 3 owning every router; Agent 3 owns app wiring (`main.py`) that mounts them.
