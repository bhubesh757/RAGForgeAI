#!/usr/bin/env bash
# Run the API, worker and Vite dev server together for local development.
# Ctrl-C (or any child exiting) stops all of them. Compatible with macOS bash 3.2.
# Usage: infra/scripts/dev.sh   (PostgreSQL must already be running: make db-start)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
API_HOST="${API_HOST:-127.0.0.1}"
API_PORT="${API_PORT:-8000}"
PIDS=""
STOP_GRACE_SECONDS="${STOP_GRACE_SECONDS:-8}"

start_child() {
  local name="$1"
  shift
  ( "$@" 2>&1 | sed -u "s/^/[$name] /" ) &
  PIDS="$PIDS $!"
  echo "[dev] started $name (pid $!)"
}

descendants() {
  local child
  for child in $(pgrep -P "$1" 2>/dev/null); do
    echo "$child"
    descendants "$child"
  done
}

any_alive() {
  local pid
  for pid in "$@"; do kill -0 "$pid" 2>/dev/null && return 0; done
  return 1
}

cleanup() {
  trap - INT TERM EXIT
  set +e  # best effort: some processes may already be gone
  echo "[dev] stopping..."
  local pid all="" waited=0
  for pid in $PIDS; do all="$all $pid $(descendants "$pid")"; done
  kill -TERM $all 2>/dev/null
  # Give processes STOP_GRACE_SECONDS to exit cleanly, then force-kill survivors.
  while [[ $waited -lt $STOP_GRACE_SECONDS ]] && any_alive $all; do
    sleep 1
    waited=$((waited + 1))
  done
  kill -KILL $all 2>/dev/null
  wait 2>/dev/null
  echo "[dev] stopped"
}
trap 'cleanup; exit 130' INT
trap 'cleanup; exit 143' TERM
trap cleanup EXIT

cd "$ROOT"
start_child api bash -c "cd backend && exec uv run uvicorn app.main:app --host $API_HOST --port $API_PORT --reload --no-access-log"
start_child worker bash -c "cd backend && exec uv run python -m app.worker"
start_child web bash -c "cd frontend && exec npm run dev"

# bash 3.2 has no `wait -n`: poll until any child exits, then stop the rest.
while true; do
  for pid in $PIDS; do
    if ! kill -0 "$pid" 2>/dev/null; then
      echo "[dev] a process exited (pid $pid); shutting down the others"
      exit 1
    fi
  done
  sleep 1
done
