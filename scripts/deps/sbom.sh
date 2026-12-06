#!/usr/bin/env bash
# Write CycloneDX SBOMs for each lock file to ${1:-sbom/}.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="$(mkdir -p "${1:-$ROOT/sbom}" && cd "${1:-$ROOT/sbom}" && pwd)"

reqs="$(mktemp)"
(cd "$ROOT/backend" && uv export --frozen --no-dev --no-emit-project --no-hashes \
    --format requirements-txt -q > "$reqs")
uvx --from cyclonedx-bom cyclonedx-py requirements "$reqs" \
    --output-format JSON --output-file "$OUT/backend-python.cdx.json"
rm -f "$reqs"

(cd "$ROOT/frontend" && npm sbom --package-lock-only --omit dev --sbom-format cyclonedx > "$OUT/frontend-npm.cdx.json")
(cd "$ROOT/infrastructure/docker/mcp-bridge" && npm sbom --package-lock-only --sbom-format cyclonedx > "$OUT/mcp-bridge-npm.cdx.json")
echo "SBOMs written to $OUT"
