"""Egress events per tool call, handed from the egress proxy to the runner.

The proxy appends one JSON line per connection it allowed or refused to
``<dir>/<call_id>.jsonl``, where ``call_id`` comes from the signed proxy
credentials. When the tool's container has exited, the runner reads the file,
deletes it and puts the events in the call's audit record. The directory is a
volume shared by the two services only; sandbox containers never see it.

Both sides treat the file as untrusted: names are checked against the call id
format, writes stop at a size cap and reads keep only well-formed events.
Standard library only.
"""

from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import Any

from .egress import CALL_ID_RE

logger = logging.getLogger("tool_runner.egress_events")

MAX_FILE_BYTES = 32_768
MAX_EVENTS = 100
STALE_SECONDS = 3600


def _path(directory: Path, call_id: str) -> Path | None:
    if not isinstance(call_id, str) or not CALL_ID_RE.fullmatch(call_id):
        return None
    return directory / f"{call_id}.jsonl"


def record(
    directory: str | Path | None,
    call_id: str | None,
    host: str,
    port: int | None,
    allowed: bool,
    reason: str = "",
) -> None:
    """Append one event for ``call_id``. Never raises: the audit trail must not
    break the proxy, and the proxy's own log line is the fallback."""
    if not directory or not call_id:
        return
    path = _path(Path(directory), call_id)
    if path is None:
        return
    line = (
        json.dumps(
            {
                "ts": round(time.time(), 3),
                "host": str(host)[:255],
                "port": port,
                "allowed": bool(allowed),
                "reason": str(reason)[:200],
            },
            separators=(",", ":"),
        )
        + "\n"
    ).encode()
    flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags, 0o644)
    except OSError as e:
        logger.warning("could not record egress event for call %s: %s", call_id, e)
        return
    try:
        if os.fstat(fd).st_size + len(line) <= MAX_FILE_BYTES:
            os.write(fd, line)
    except OSError as e:
        logger.warning("could not record egress event for call %s: %s", call_id, e)
    finally:
        os.close(fd)


def _clean(event: Any) -> dict[str, Any] | None:
    if not isinstance(event, dict):
        return None
    port = event.get("port")
    if port is not None and (not isinstance(port, int) or isinstance(port, bool)):
        port = None
    return {
        "host": str(event.get("host", ""))[:255],
        "port": port,
        "allowed": event.get("allowed") is True,
        "reason": str(event.get("reason", ""))[:200],
    }


def collect(directory: str | Path | None, call_id: str) -> list[dict[str, Any]]:
    """The events recorded for ``call_id``, oldest first; removes the file."""
    if not directory:
        return []
    path = _path(Path(directory), call_id)
    if path is None:
        return []
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags)
    except FileNotFoundError:
        return []
    except OSError as e:
        logger.warning("could not read egress events for call %s: %s", call_id, e)
        return []
    try:
        with os.fdopen(fd, "rb") as f:
            data = f.read(MAX_FILE_BYTES)
    finally:
        try:
            path.unlink()
        except OSError:
            pass
    events = []
    for raw in data.splitlines():
        try:
            event = _clean(json.loads(raw))
        except (ValueError, UnicodeDecodeError):
            continue
        if event is not None:
            events.append(event)
        if len(events) >= MAX_EVENTS:
            break
    return events


def sweep(directory: str | Path | None, max_age: float = STALE_SECONDS) -> int:
    """Delete event files older than ``max_age`` (left by a runner restart)."""
    if not directory:
        return 0
    removed = 0
    cutoff = time.time() - max_age
    try:
        entries = list(Path(directory).iterdir())
    except OSError:
        return 0
    for entry in entries:
        if not entry.name.endswith(".jsonl"):
            continue
        try:
            if entry.lstat().st_mtime < cutoff:
                entry.unlink()
                removed += 1
        except OSError:
            pass
    return removed
