"""Write the backend's OpenAPI spec to a file without starting the server.

Run from backend/:  uv run --frozen python ../scripts/docs/export_openapi.py ../docs/api/openapi.json
(`make api-docs` does this.) Importing main.py doesn't connect to Postgres or Redis.
"""

import json
import sys
from pathlib import Path


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "../docs/api/openapi.json")
    sys.path.insert(0, str(Path.cwd()))
    from main import app  # noqa: E402  (backend/ must be the working directory)

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(app.openapi(), indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out} ({len(app.openapi()['paths'])} paths)")


if __name__ == "__main__":
    main()
