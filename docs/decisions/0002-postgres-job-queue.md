# ADR 0002 — PostgreSQL-backed job queue instead of Redis

Status: accepted (2026-11-28)

Context: build.md requires a real worker for ingestion/runs; Redis is optional "only if required".
Decision: a `jobs` table claimed with `SELECT … FOR UPDATE SKIP LOCKED`, processed by a separate worker
process (`python -m app.worker`). Jobs are enqueued in the same transaction as the domain row (no lost jobs),
retry with backoff up to `job_max_attempts`, and stale locks are reclaimed after `job_lock_timeout_seconds`.
Consequences: one fewer service; throughput adequate for MVP; can swap to a broker later behind `jobs/queue.py`.
