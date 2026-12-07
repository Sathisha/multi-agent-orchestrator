"""Write the backend's OpenAPI spec to docs/api/openapi.json.

The frontend's typed API client (frontend/src/api/generated/schema.ts) is generated from
this file, and CI fails when either is out of date. Regenerate both with `make api-client`.

Run from backend/ inside its environment:  uv run --frozen python ../scripts/api/export_openapi.py
No database, Redis or model is needed: it only imports the FastAPI app.
"""

from __future__ import annotations

import json
import logging
import sys
import warnings
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = REPO_ROOT / "docs" / "api" / "openapi.json"


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT
    sys.path.insert(0, str(REPO_ROOT / "backend"))
    logging.disable(logging.CRITICAL)
    with warnings.catch_warnings():
        warnings.simplefilter("error", UserWarning)  # duplicate operation ids, etc.
        from main import app  # noqa: PLC0415

        spec = app.openapi()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {out.relative_to(REPO_ROOT)} ({len(spec['paths'])} paths)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
