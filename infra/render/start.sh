#!/usr/bin/env bash
# Render entrypoint: migrate, then run the job worker and the API in one service so they
# share the upload storage directory (Render free plans have no shared/persistent disks).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../../backend"

uv run --frozen --no-dev alembic upgrade head

uv run --frozen --no-dev python -m app.worker &
WORKER_PID=$!
trap 'kill -TERM "$WORKER_PID" 2>/dev/null || true' EXIT INT TERM

uv run --frozen --no-dev uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --no-access-log
