#!/usr/bin/env bash
# Dependency vulnerability audit for backend (pip-audit on the uv lockfile) and frontend
# (npm audit, production deps, high+ severity). Exits non-zero if either audit fails.
# Usage: infra/scripts/audit.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
REQS="$(mktemp -t ragforge-reqs.XXXXXX)"
trap 'rm -f "$REQS"' EXIT

echo "== pip-audit (backend, locked runtime + dev dependencies) =="
cd "$ROOT/backend"
uv export --frozen --format requirements-txt --no-emit-project --quiet --output-file "$REQS"
# Hash-pinned requirements let pip-audit resolve without installing anything.
uv run pip-audit --strict --disable-pip --requirement "$REQS"

echo "== npm audit (frontend, production dependencies) =="
cd "$ROOT/frontend"
npm audit --omit=dev --audit-level=high
