#!/usr/bin/env bash
# Grep-based working-tree secret scanner (fallback when gitleaks is unavailable; CI also runs gitleaks).
# Exits 1 when a likely credential is found. Usage: infra/scripts/scan-secrets.sh [path]
#
# Detects: private key blocks, AWS access keys, Anthropic/OpenAI/GitHub/Slack/Google tokens,
# JWT-looking strings, and key-like quoted values (>= 20 chars, no spaces/dots/hyphens) assigned
# to *api_key/secret/token/password* names. A line is ignored if it contains the marker
# `secret-scan: allow` (use only for deliberate test fixtures) or an obvious placeholder value
# (example, changeme, dev-insecure...).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TARGET="${1:-$ROOT}"
ALLOW_MARKER='secret-scan: allow'
PLACEHOLDERS='example|placeholder|changeme|change-me|dev-insecure|your[-_]|dummy|<[a-z_-]+>|\*\*\*|xxxx'

PATTERNS=(
  '-----BEGIN ([A-Z]+ )?PRIVATE KEY-----'
  'AKIA[0-9A-Z]{16}'
  'sk-ant-[A-Za-z0-9_-]{20,}'
  'sk-(proj-)?[A-Za-z0-9]{32,}'
  'gh[pousr]_[A-Za-z0-9]{36,}'
  'xox[abprs]-[A-Za-z0-9-]{10,}'
  'AIza[0-9A-Za-z_-]{35}'
  'eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}'
)
# Case-insensitive: credential-named assignments whose quoted value looks like a key
# (>= 20 chars of [A-Za-z0-9+/=_], i.e. no spaces, dots or hyphenated words).
NAMED_PATTERNS=(
  '(api[_-]?key|secret|token|passw(or)?d)[A-Za-z0-9_]*["'"'"']?[[:space:]]*[:=][[:space:]]*["'"'"'][A-Za-z0-9+/=_]{20,}["'"'"']'
)

EXCLUDE_DIRS=(.git node_modules .venv .local var dist build coverage playwright-report test-results
  .mypy_cache .ruff_cache .pytest_cache __pycache__)
EXCLUDE_FILES=('*.lock' 'package-lock.json' '*.min.js' '*.map' '*.png' '*.jpg' '*.pdf' '*.docx'
  '*.ico' '*.woff*' 'scan-secrets.sh')

grep_args=(-rInE)
for d in "${EXCLUDE_DIRS[@]}"; do grep_args+=("--exclude-dir=$d"); done
for f in "${EXCLUDE_FILES[@]}"; do grep_args+=("--exclude=$f"); done

join() { local IFS='|'; echo "$*"; }
# grep exits 1 when nothing matches; that is the success case here.
matches="$(grep "${grep_args[@]}" -e "$(join "${PATTERNS[@]}")" "$TARGET" || [[ $? -eq 1 ]])"
matches+=$'\n'"$(grep "${grep_args[@]}" -i -e "$(join "${NAMED_PATTERNS[@]}")" "$TARGET" \
  || [[ $? -eq 1 ]])"
findings="$(printf '%s\n' "$matches" | grep -v -e "$ALLOW_MARKER" | grep -viE "$PLACEHOLDERS" \
  | grep -v '^$' || [[ $? -eq 1 ]])"

if [[ -n "$findings" ]]; then
  echo "Potential secrets found (values redacted):" >&2
  printf '%s\n' "$findings" | cut -d: -f1,2 | sed 's/^/  /' >&2
  echo "Remove the secret, or mark a deliberate test fixture line with '$ALLOW_MARKER'." >&2
  exit 1
fi
echo "scan-secrets: no likely secrets found in $TARGET"
