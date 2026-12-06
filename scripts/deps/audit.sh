#!/usr/bin/env bash
# Audit every lock file in the repo for known vulnerabilities.
# Python: pip-audit over the packages pinned in backend/uv.lock (runtime, extras and dev).
# npm:    npm audit over frontend/ and the MCP bridge, failing on high or critical.
# Accepted Python advisories live in backend/.pip-audit-ignore with a reason each.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
NPM_LEVEL="${NPM_AUDIT_LEVEL:-high}"
status=0

echo "== Python (backend/uv.lock)"
reqs="$(mktemp)"
(cd "$ROOT/backend" && uv export --frozen --all-extras --all-groups --no-emit-project \
    --no-hashes --format requirements-txt -q > "$reqs")
ignores=()
while read -r id _; do
    [[ -z "$id" || "$id" == \#* ]] && continue
    ignores+=(--ignore-vuln "$id")
done < "$ROOT/backend/.pip-audit-ignore"
uvx pip-audit -r "$reqs" --no-deps --disable-pip --progress-spinner off "${ignores[@]}" || status=1
rm -f "$reqs"

for dir in frontend infrastructure/docker/mcp-bridge; do
    echo "== npm ($dir)"
    (cd "$ROOT/$dir" && npm audit --package-lock-only --audit-level="$NPM_LEVEL") || status=1
done
exit $status
