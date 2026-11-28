# ADR 0005 — Native local development (Docker deferred)

Status: accepted (2026-11-28)

Context: the user asked to build and run without Docker for now; Homebrew Postgres is unavailable (no Xcode CLT).
Decision: local PostgreSQL + pgvector from conda-forge in a project-local prefix (`.local/pg`, git-ignored),
managed by `infra/scripts/dev-db.sh`. API and worker run via `uv`, frontend via Vite. Docker Compose is a
later deliverable and is not claimed as verified.
