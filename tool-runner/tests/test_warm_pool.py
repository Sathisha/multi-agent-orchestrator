"""Warm pool: pre-started containers, one call each, never reused."""

import json
import os
import subprocess
import sys
import textwrap

import pytest

from runner.sandbox import HARNESS_PATH, SandboxConfig, build_run_command, run_tool
from runner.server import warm_pool_from_env
from runner.warm_pool import WarmPool

KEY = b"k" * 40
RUNNER_DIR = os.path.join(os.path.dirname(__file__), "..", "runner")

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell wrapper")

FAKE_DOCKER = textwrap.dedent(
    """\
    import json, os, sys
    args = sys.argv[1:]
    if args[0] != "run":
        sys.exit(0)
    if os.environ.get("FAKE_DOCKER_BROKEN"):
        sys.exit(125)
    warm = "--warm" in args
    if warm:
        sys.stdout.write("READY\\n")
        sys.stdout.flush()
    payload = json.load(sys.stdin)
    argv_env = [a for a in args if a.startswith("HTTPS_PROXY=")]
    print(json.dumps({"status": "success", "result": {
        "warm": warm,
        "payload_env": sorted(payload.get("env", {})),
        "argv_env": bool(argv_env),
        "name": args[args.index("--name") + 1],
    }}))
    """
)


@pytest.fixture
def cfg(tmp_path):
    script = tmp_path / "fake_docker.py"
    script.write_text(FAKE_DOCKER)
    wrapper = tmp_path / "docker"
    wrapper.write_text(f"#!/bin/sh\nexec {sys.executable} {script} \"$@\"\n")
    wrapper.chmod(0o755)
    return SandboxConfig(docker_bin=str(wrapper), egress_key=KEY)


@pytest.fixture
def pool(cfg):
    p = WarmPool(cfg, size=2, network_size=1, ready_timeout=10)
    yield p
    p.stop()


class TestCommand:
    def test_warm_container_has_the_same_flags(self):
        cfg = SandboxConfig()
        cold = build_run_command(cfg, "n", network=False)
        warm = build_run_command(cfg, "n", network=False, warm=True)
        assert warm[-1] == "--warm"
        assert warm[:-1] == cold[: cold.index(cfg.image)] + [
            "--label", "tool-runner-pool=warm", cfg.image, "python", "-I", HARNESS_PATH,
        ]  # fmt: skip

    def test_warm_container_never_gets_proxy_credentials_up_front(self):
        cmd = build_run_command(SandboxConfig(), "n", network=True, warm=True)
        assert not any("PROXY" in part for part in cmd)
        assert "tool-egress" in cmd


class TestPool:
    def test_fill_and_take(self, pool):
        pool.fill()
        assert pool.ready_count(False) == 2 and pool.ready_count(True) == 1
        a, b = pool.take(False), pool.take(False)
        assert a and b and a.name != b.name
        assert pool.take(False) is None  # empty until the next fill
        assert pool.hits == 2 and pool.misses == 1
        for c in (a, b):
            pool._discard(c)

    def test_calls_use_warm_containers_once(self, pool, cfg):
        pool.fill()
        first = run_tool(cfg, "x", {}, {}, pool=pool).result
        second = run_tool(cfg, "x", {}, {}, pool=pool).result
        third = run_tool(cfg, "x", {}, {}, pool=pool).result
        assert first["warm"] and second["warm"]
        assert first["name"] != second["name"]
        assert third["warm"] is False  # pool empty: cold start, same result
        assert pool.ready_count(False) == 0  # used containers never come back

    def test_network_call_brings_its_own_proxy_settings(self, pool, cfg):
        pool.fill()
        warm = run_tool(cfg, "x", {}, {}, network=True, allowed_hosts=["a.com"],
                        pool=pool).result  # fmt: skip
        assert warm["warm"] and not warm["argv_env"]
        assert "HTTPS_PROXY" in warm["payload_env"]
        cold = run_tool(cfg, "x", {}, {}, network=True, allowed_hosts=["a.com"],
                        pool=pool).result  # fmt: skip
        assert not cold["warm"] and cold["argv_env"] and cold["payload_env"] == []

    def test_no_network_call_never_takes_a_network_container(self, cfg):
        p = WarmPool(cfg, size=0, network_size=1, ready_timeout=10)
        try:
            p.fill()
            assert run_tool(cfg, "x", {}, {}, pool=p).result["warm"] is False
            assert p.ready_count(True) == 1
        finally:
            p.stop()

    def test_old_containers_are_replaced(self, cfg):
        now = [0.0]
        p = WarmPool(cfg, size=1, network_size=0, max_age=60, clock=lambda: now[0])
        try:
            p.fill()
            old = p._ready[False][0]
            now[0] = 61
            assert p.take(False) is None
            assert old.proc.poll() is not None  # stopped, not handed out
            p.fill()
            assert p.ready_count(False) == 1 and p._ready[False][0] is not old
        finally:
            p.stop()

    def test_failed_start_backs_off_and_calls_still_run(self, cfg, monkeypatch):
        monkeypatch.setenv("FAKE_DOCKER_BROKEN", "1")
        p = WarmPool(cfg, size=1, network_size=0, ready_timeout=5)
        p.fill()
        assert p.ready_count(False) == 0 and p._backoff_until > 0
        monkeypatch.delenv("FAKE_DOCKER_BROKEN")
        assert run_tool(cfg, "x", {}, {}, pool=p).result["warm"] is False
        p.stop()

    def test_no_network_pool_without_proxy_key(self, cfg):
        p = WarmPool(SandboxConfig(docker_bin=cfg.docker_bin), size=2)
        assert p.sizes == {False: 2, True: 0}

    def test_stop_ends_idle_containers(self, cfg):
        p = WarmPool(cfg, size=2, network_size=0, ready_timeout=10)
        p.fill()
        procs = [c.proc for c in p._ready[False]]
        p.stop()
        assert all(proc.poll() is not None for proc in procs)


class TestConfig:
    def test_defaults_off(self):
        assert warm_pool_from_env(SandboxConfig(egress_key=KEY), {}).enabled is False

    def test_sizes(self):
        p = warm_pool_from_env(
            SandboxConfig(egress_key=KEY),
            {"TOOL_SANDBOX_WARM_POOL": "3", "TOOL_SANDBOX_WARM_POOL_NETWORK": "1"},
        )
        assert p.sizes == {False: 3, True: 1}

    @pytest.mark.parametrize(
        "env",
        [{"TOOL_SANDBOX_WARM_POOL": "-1"}, {"TOOL_SANDBOX_WARM_POOL": "99"},
         {"TOOL_SANDBOX_WARM_MAX_AGE": "1"}],
    )  # fmt: skip
    def test_bad_values(self, env):
        with pytest.raises(ValueError):
            warm_pool_from_env(SandboxConfig(), env)


class TestHarnessWarmMode:
    def _run(self, payload, warm=True):
        args = [sys.executable, "-I", os.path.join(RUNNER_DIR, "harness.py")]
        if warm:
            args.append("--warm")
        out = subprocess.run(
            args, input=json.dumps(payload).encode(), capture_output=True,
            timeout=20, env={"PATH": os.environ.get("PATH", "")},
        )  # fmt: skip
        return out.stdout

    def test_ready_then_result(self):
        code = "def execute(i, c=None):\n    return i['a'] + 1\n"
        out = self._run({"code": code, "inputs": {"a": 1}})
        assert out.startswith(b"READY\n")
        assert json.loads(out[len(b"READY\n"):]) == {"status": "success", "result": 2}

    def test_only_proxy_settings_come_in_through_the_payload(self):
        code = (
            "import os\n"
            "def execute(i, c=None):\n"
            "    return {k: os.environ.get(k) for k in ('HTTPS_PROXY', 'LD_PRELOAD', 'PATH')}\n"
        )
        env = {"HTTPS_PROXY": "http://u:p@proxy:3128", "LD_PRELOAD": "/tmp/x.so",
               "PATH": "/evil"}  # fmt: skip
        out = self._run({"code": code, "env": env})
        result = json.loads(out[len(b"READY\n"):])["result"]
        assert result["HTTPS_PROXY"] == "http://u:p@proxy:3128"
        assert result["LD_PRELOAD"] is None
        assert result["PATH"] != "/evil"

    def test_cold_mode_prints_no_ready_line(self):
        code = "def execute(i, c=None):\n    return 1\n"
        assert json.loads(self._run({"code": code}, warm=False))["result"] == 1
