"""Rename legacy agent memory collections in ChromaDB.

Before multi-tenancy was removed, each agent's memories were stored in a
Chroma collection named tenant_<tenant>_agent_<agent_id>. They now live in
agent_<agent_id>. The backend renames an agent's collection the first time
the agent recalls or stores a memory, so running this is optional; it
renames every collection at once, for example before a backup, and lists
any it had to leave alone.

    docker compose exec backend python scripts/migrate_memory_collections.py --dry-run
    docker compose exec backend python scripts/migrate_memory_collections.py

Uses MEMORY_VECTOR_DB_PATH, like the backend. Needs no embedding model.
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from shared.services.memory_manager import get_memory_store  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="show what would change")
    args = parser.parse_args()

    store = get_memory_store()
    report = store.migrate_legacy_collections(dry_run=args.dry_run)

    verb = "Would rename" if args.dry_run else "Renamed"
    for old, new in report["renamed"]:
        print(f"{verb} {old} -> {new}")
    for name in report["skipped"]:
        print(f"Left in place (agent already has a collection, or a non-default tenant): {name}")
    if not report["renamed"] and not report["skipped"]:
        print("No legacy memory collections found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
