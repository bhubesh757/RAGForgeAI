#!/usr/bin/env bash
# Local PostgreSQL + pgvector for development without Docker (see ADR 0005).
# Usage: infra/scripts/dev-db.sh install|init|start|stop|status|psql
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PREFIX="${RAGFORGE_PG_PREFIX:-$ROOT/.local/pg}"
DATA="${RAGFORGE_PG_DATA:-$ROOT/.local/pgdata}"
PORT="${RAGFORGE_PG_PORT:-5433}"
DB_USER="${RAGFORGE_PG_USER:-ragforge}"
DB_PASS="${RAGFORGE_PG_PASSWORD:-ragforge}"
DATABASES=(ragforge ragforge_test)
BIN="$PREFIX/bin"

install() {
  if [[ -x "$BIN/postgres" ]]; then echo "PostgreSQL already installed at $PREFIX"; return; fi
  local conda_bin="${CONDA_EXE:-$(command -v conda || true)}"
  [[ -n "$conda_bin" ]] || { echo "conda is required to install PostgreSQL locally" >&2; exit 1; }
  "$conda_bin" create -y -q -p "$PREFIX" -c conda-forge --override-channels "postgresql>=16,<18" pgvector
}

init() {
  [[ -x "$BIN/initdb" ]] || { echo "Run '$0 install' first" >&2; exit 1; }
  if [[ ! -f "$DATA/PG_VERSION" ]]; then
    "$BIN/initdb" -D "$DATA" -U postgres --auth=trust --encoding=UTF8 >/dev/null
  fi
  start
  for db in "${DATABASES[@]}"; do
    "$BIN/psql" -h localhost -p "$PORT" -U postgres -d postgres -v ON_ERROR_STOP=1 -q <<SQL
DO \$\$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '$DB_USER') THEN
    CREATE ROLE $DB_USER LOGIN PASSWORD '$DB_PASS';
  END IF;
END \$\$;
SELECT 'CREATE DATABASE $db OWNER $DB_USER' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '$db')\gexec
SQL
    "$BIN/psql" -h localhost -p "$PORT" -U postgres -d "$db" -q -c "CREATE EXTENSION IF NOT EXISTS vector;"
  done
  echo "Databases ready: ${DATABASES[*]} on port $PORT"
}

start() {
  if "$BIN/pg_ctl" -D "$DATA" status >/dev/null 2>&1; then echo "PostgreSQL already running"; return; fi
  "$BIN/pg_ctl" -D "$DATA" -l "$DATA/server.log" -o "-p $PORT -h localhost" -w start >/dev/null
  echo "PostgreSQL started on port $PORT"
}

stop() { require_install; "$BIN/pg_ctl" -D "$DATA" -m fast stop; }
require_install() { [[ -x "$BIN/pg_ctl" ]] || { echo "PostgreSQL not installed at $PREFIX; run '$0 install'" >&2; exit 1; }; }
status() { require_install; "$BIN/pg_ctl" -D "$DATA" status; }
psql_shell() { "$BIN/psql" -h localhost -p "$PORT" -U "$DB_USER" -d ragforge; }

case "${1:-}" in
  install) install ;;
  init) init ;;
  start) start ;;
  stop) stop ;;
  status) status ;;
  psql) psql_shell ;;
  *) echo "Usage: $0 install|init|start|stop|status|psql" >&2; exit 2 ;;
esac
