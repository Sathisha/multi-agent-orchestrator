"""Egress tests against real containers and the real egress proxy.

Skipped unless TOOL_SANDBOX_LIVE_TESTS=1 and the sandbox image is built. The
fixture creates the networks (if missing) and starts the proxy from the sandbox
image with ``runner/`` mounted, so nothing else needs to be running:

    docker build -f Dockerfile.sandbox -t multi-agent-orchestrator-tool-sandbox:local .
    TOOL_SANDBOX_LIVE_TESTS=1 python -m pytest tests/test_egress_live.py -q

Tests that fetch a real public site also need CI=true (GitHub Actions sets it).
"""

import os
import secrets
import subprocess
import time
from pathlib import Path

import pytest

from runner.sandbox import SandboxConfig, SandboxError, run_tool

pytestmark = pytest.mark.skipif(
    os.getenv("TOOL_SANDBOX_LIVE_TESTS") != "1",
    reason="needs Docker and the sandbox image",
)
needs_internet = pytest.mark.skipif(
    os.getenv("CI") != "true", reason="needs direct internet access (CI)"
)

PROXY = "tool-egress-proxy-test"
KEY = secrets.token_hex(32)
RUNNER_DIR = Path(__file__).resolve().parents[1] / "runner"


def _docker(*args, check=True):
    return subprocess.run(
        ["docker", *args], capture_output=True, text=True, check=check
    )


@pytest.fixture(scope="module")
def cfg(tmp_path_factory):
    events_dir = tmp_path_factory.mktemp("egress-events")
    events_dir.chmod(0o777)  # the proxy runs as 65534
    base = SandboxConfig.from_env()
    inspect = _docker(
        "network", "inspect", "-f", "{{.Internal}}", base.egress_network, check=False
    )
    if inspect.returncode != 0:
        _docker("network", "create", "--internal", base.egress_network)
    else:
        assert inspect.stdout.strip() == "true", (
            f"{base.egress_network} must be an internal network"
        )
    _docker("network", "create", "tool-egress-out-test", check=False)
    _docker("rm", "-f", PROXY, check=False)
    _docker(
        "run", "-d", "--name", PROXY,
        "--network", "tool-egress-out-test",
        "--read-only", "--cap-drop", "ALL", "--user", "65534:65534",
        "-e", f"TOOL_EGRESS_PROXY_KEY={KEY}",
        "-e", "TOOL_EGRESS_EVENTS_DIR=/var/lib/tool-egress",
        "-v", f"{events_dir}:/var/lib/tool-egress",
        "-v", f"{RUNNER_DIR}:/srv/runner:ro", "-w", "/srv",
        base.image, "python", "-m", "runner.egress_proxy",
    )  # fmt: skip
    _docker("network", "connect", base.egress_network, PROXY)
    time.sleep(1)
    yield SandboxConfig(
        image=base.image,
        runtime=base.runtime,
        egress_network=base.egress_network,
        egress_proxy_url=f"http://{PROXY}:3128",
        egress_key=KEY.encode(),
        events_dir=str(events_dir),
    )
    logs = _docker("logs", PROXY, check=False)
    print(logs.stdout, logs.stderr)
    _docker("rm", "-f", PROXY, check=False)
    _docker("network", "rm", "tool-egress-out-test", check=False)


def fetch(cfg, url, hosts, lib="requests"):
    return fetch_run(cfg, url, hosts, lib).result


def fetch_run(cfg, url, hosts, lib="requests"):
    if lib == "requests":
        body = "import requests\n    r = requests.get(i['url'], timeout=10)\n    return r.status_code"
    else:
        body = "import urllib.request\n    return urllib.request.urlopen(i['url'], timeout=10).status"
    code = f"def execute(i, c=None):\n    {body}\n"
    return run_tool(
        cfg, code, {"url": url}, {}, network=True, allowed_hosts=hosts, timeout=30
    )


def _gateway(network):
    return _docker(
        "network", "inspect", "-f", "{{(index .IPAM.Config 0).Gateway}}", network
    ).stdout.strip()


@needs_internet
@pytest.mark.parametrize("lib", ["requests", "urllib"])
def test_allowed_host_is_reachable(cfg, lib):
    assert fetch(cfg, "https://example.com/", ["example.com"], lib) == 200


@needs_internet
def test_star_allows_public_hosts(cfg):
    assert fetch(cfg, "https://example.com/", ["*"]) == 200


def test_host_not_in_list_is_refused(cfg):
    with pytest.raises(SandboxError, match="403|ProxyError|Tunnel"):
        fetch(cfg, "https://example.org/", ["example.com"])


@pytest.mark.parametrize(
    "url",
    [
        "http://169.254.169.254/latest/meta-data/",
        "http://127.0.0.1/",
        "http://localhost/",
        "http://10.0.0.1/",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
    ],
)
def test_private_and_metadata_addresses_are_refused(cfg, url):
    # Plain HTTP through a proxy: the proxy's refusal is the response. "*"
    # allows any host name, but never a non-public address.
    assert fetch(cfg, url, ["*"]) == 403


def test_host_gateway_is_refused(cfg):
    """The Docker host, and so its published ports, is not reachable."""
    gateway = _gateway("tool-egress-out-test")
    assert fetch(cfg, f"http://{gateway}/", ["*"]) == 403


def test_port_outside_allow_list_is_refused(cfg):
    assert fetch(cfg, "http://example.com:5432/", ["example.com"]) == 403


def test_raw_sockets_have_no_route_out(cfg):
    code = (
        "import socket\n"
        "def execute(i, c=None):\n"
        "    socket.create_connection(('1.1.1.1', 443), timeout=3)\n"
        "    return 'connected'\n"
    )
    with pytest.raises(SandboxError, match="unreachable|Errno|timed out"):
        run_tool(cfg, code, {}, {}, network=True, allowed_hosts=["*"], timeout=15)


def test_internal_names_do_not_resolve_via_proxy(cfg):
    # The proxy is not on the application network, so these names do not
    # resolve there either.
    assert fetch(cfg, "http://postgres/", ["*"]) == 502


def test_proxy_refuses_calls_without_credentials(cfg):
    code = (
        "import socket\n"
        f"def execute(i, c=None):\n"
        f"    s = socket.create_connection(('{PROXY}', 3128), timeout=5)\n"
        "    s.sendall(b'CONNECT example.com:443 HTTP/1.1\\r\\n\\r\\n')\n"
        "    return s.recv(100).decode()\n"
    )
    out = run_tool(cfg, code, {}, {}, network=True, allowed_hosts=["example.com"])
    assert out.result.startswith("HTTP/1.1 407")
    assert out.egress == []  # no valid credentials, so no call to file it under


def test_refused_host_is_in_the_calls_audit_record(cfg):
    code = (
        "import requests\n"
        "def execute(i, c=None):\n"
        "    try:\n"
        "        requests.get('https://not-allowed.example.org/?k=SECRET', timeout=10)\n"
        "    except Exception as e:\n"
        "        return type(e).__name__\n"
    )
    run = run_tool(cfg, code, {}, {}, network=True, allowed_hosts=["example.com"])
    assert run.result == "ProxyError"
    assert run.egress == [
        {"host": "not-allowed.example.org", "port": 443, "allowed": False,
         "reason": "not in the tool's allowed hosts"}  # fmt: skip
    ]


def test_warm_network_container_gets_this_calls_credentials(cfg):
    from runner.warm_pool import WarmPool

    pool = WarmPool(cfg, size=0, network_size=1)
    try:
        pool.fill()
        code = (
            "import os, requests\n"
            "def execute(i, c=None):\n"
            "    try:\n"
            "        requests.get('https://not-allowed.example.org/', timeout=10)\n"
            "    except Exception as e:\n"
            "        return [type(e).__name__, 'HTTPS_PROXY' in os.environ]\n"
        )
        run = run_tool(cfg, code, {}, {}, network=True,
                       allowed_hosts=["example.com"], pool=pool)  # fmt: skip
        assert pool.hits == 1
        assert run.result == ["ProxyError", True]
        assert [e["host"] for e in run.egress] == ["not-allowed.example.org"]
    finally:
        pool.stop()
