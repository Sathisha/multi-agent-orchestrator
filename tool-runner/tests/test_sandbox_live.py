"""Escape tests against a real container engine.

Skipped unless TOOL_SANDBOX_LIVE_TESTS=1 and the sandbox image is built:
    docker build -f Dockerfile.sandbox -t multi-agent-orchestrator-tool-sandbox:local .
    docker network create --internal tool-egress
    TOOL_SANDBOX_LIVE_TESTS=1 python -m pytest tests -q
"""

import os

import pytest

from runner.sandbox import SandboxConfig, SandboxError, run_tool

pytestmark = pytest.mark.skipif(
    os.getenv("TOOL_SANDBOX_LIVE_TESTS") != "1",
    reason="needs Docker and the sandbox image",
)

CFG = SandboxConfig.from_env({**os.environ, "TOOL_EGRESS_PROXY_KEY": "k" * 32})


def run(code, **kw):
    return run_tool(CFG, code, kw.pop("inputs", {}), {}, **kw).result


def test_returns_result():
    assert run("def execute(i, c=None):\n    return i", inputs={"a": True}) == {
        "a": True
    }


def test_runs_as_nobody_without_secrets():
    uid, env = run(
        "import os\ndef execute(i, c=None):\n    return [os.getuid(), sorted(os.environ)]"
    )
    assert uid == 65534
    assert not any(
        k.startswith(("DATABASE", "SECURITY", "OPENAI", "TOOL_RUNNER")) for k in env
    )


def test_no_network_by_default():
    code = (
        "import socket\n"
        "def execute(i, c=None):\n"
        "    socket.create_connection(('1.1.1.1', 53), timeout=3)\n"
        "    return 'connected'\n"
    )
    with pytest.raises(SandboxError, match="unreachable|Errno"):
        run(code)


def test_cannot_resolve_internal_services():
    code = "import socket\ndef execute(i, c=None):\n    return socket.gethostbyname('postgres')"
    with pytest.raises(SandboxError):
        run(code, network=True, allowed_hosts=["*"])


def test_root_filesystem_is_read_only():
    with pytest.raises(SandboxError, match="Read-only"):
        run("def execute(i, c=None):\n    open('/opt/x', 'w').write('x')")


def test_fork_bomb_is_contained():
    code = (
        "import os, time\n"
        "def execute(i, c=None):\n"
        "    n = 0\n"
        "    try:\n"
        "        while True:\n"
        "            if os.fork() == 0:\n"
        "                time.sleep(30); os._exit(0)\n"
        "            n += 1\n"
        "    except OSError:\n"
        "        return n\n"
    )
    assert run(code, timeout=5) < CFG.pids_limit


def test_memory_limit():
    with pytest.raises(SandboxError):
        run("def execute(i, c=None):\n    return len(bytearray(2 * 1024 ** 3))")


def test_timeout():
    with pytest.raises(SandboxError, match="timed out"):
        run("def execute(i, c=None):\n    while True:\n        pass", timeout=2)


def test_output_cap():
    with pytest.raises(SandboxError, match="too large"):
        run("import os\ndef execute(i, c=None):\n    os.write(1, b'x' * 5_000_000)")


def test_warm_pool_containers_share_no_state():
    from runner.warm_pool import WarmPool

    pool = WarmPool(CFG, size=2, network_size=0)
    try:
        pool.fill()
        assert pool.ready_count(False) == 2
        write = (
            "import os\n"
            "def execute(i, c=None):\n"
            "    open('/tmp/marker', 'w').write('left behind')\n"
            "    os.environ['LEAK'] = '1'\n"
            "    return os.uname().nodename\n"
        )
        read = (
            "import os\n"
            "def execute(i, c=None):\n"
            "    return [os.path.exists('/tmp/marker'), os.environ.get('LEAK'),\n"
            "            os.uname().nodename]\n"
        )
        first = run_tool(CFG, write, {}, {}, pool=pool).result
        exists, leak, second = run_tool(CFG, read, {}, {}, pool=pool).result
        assert pool.hits == 2
        assert first != second and not exists and leak is None
    finally:
        pool.stop()
