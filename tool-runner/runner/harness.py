"""Runs one tool call inside the sandbox container.

Reads {"code", "entry_point", "inputs", "context"} as JSON on stdin and writes
one JSON object to stdout. Anything the tool prints goes to stderr, so it
cannot forge the result. Standard library only.
"""

import json
import signal
import sys
import types


class ToolTimeout(BaseException):
    pass


def _on_alarm(signum, frame):
    raise ToolTimeout()


def main() -> None:
    real_stdout = sys.stdout
    sys.stdout = sys.stderr

    def emit(obj):
        real_stdout.write(json.dumps(obj, default=str))
        real_stdout.flush()

    try:
        payload = json.load(sys.stdin)
        # The runner also kills the container from outside; this alarm just
        # makes a normal timeout fast and gives it a clear message.
        signal.signal(signal.SIGALRM, _on_alarm)
        signal.alarm(int(payload.get("timeout") or 30))
        module = types.ModuleType("tool_module")
        exec(compile(payload["code"], "<tool>", "exec"), module.__dict__)  # noqa: S102
        entry = getattr(module, payload.get("entry_point") or "execute", None)
        if not callable(entry):
            emit({"status": "error", "error": "Tool does not define its entry point"})
            return
        result = entry(payload.get("inputs") or {}, payload.get("context") or {})
        emit({"status": "success", "result": result})
    except ToolTimeout:
        emit({"status": "error", "error": "Tool timed out"})
    except BaseException as e:  # noqa: BLE001 - report every failure as a result
        emit({"status": "error", "error": f"{type(e).__name__}: {e}"})


if __name__ == "__main__":
    main()
