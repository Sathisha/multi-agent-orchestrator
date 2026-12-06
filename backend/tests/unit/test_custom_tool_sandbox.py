"""Tests for the custom tool execution policy and runner."""

import importlib
import sys
import types
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[2]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


def _load_module():
    try:
        return importlib.import_module("shared.services.custom_tool_sandbox")
    except Exception:  # noqa: BLE001 - any import failure means "use the bare package"
        # shared/services/__init__.py pulls in the database layer; this module
        # does not need it, so load it from a bare package when that fails.
        for name in [
            m
            for m in sys.modules
            if m == "shared.services" or m.startswith("shared.services.")
        ]:
            del sys.modules[name]
        pkg = types.ModuleType("shared.services")
        pkg.__path__ = [str(BACKEND / "shared" / "services")]
        sys.modules["shared.services"] = pkg
        return importlib.import_module("shared.services.custom_tool_sandbox")


sandbox = _load_module()

USER_CODE = "def execute(inputs, context=None):\n    return {'echo': inputs}\n"


@pytest.fixture(autouse=True)
def _flag_off(monkeypatch):
    monkeypatch.delenv(sandbox.ENABLE_ENV_VAR, raising=False)


class TestPolicy:
    def test_user_code_is_blocked_by_default(self):
        assert sandbox.custom_tools_enabled() is False
        with pytest.raises(
            sandbox.CustomToolsDisabledError, match="CUSTOM_TOOLS_ENABLED"
        ):
            sandbox.ensure_execution_allowed(USER_CODE, "my_tool")

    def test_missing_code_is_blocked(self):
        with pytest.raises(sandbox.CustomToolsDisabledError):
            sandbox.ensure_execution_allowed(None, "empty")

    @pytest.mark.parametrize("value", ["true", "1", "YES", "on"])
    def test_flag_allows_user_code(self, monkeypatch, value):
        monkeypatch.setenv(sandbox.ENABLE_ENV_VAR, value)
        sandbox.ensure_execution_allowed(USER_CODE, "my_tool")

    @pytest.mark.parametrize("value", ["false", "0", "", "nope"])
    def test_other_flag_values_keep_it_off(self, monkeypatch, value):
        monkeypatch.setenv(sandbox.ENABLE_ENV_VAR, value)
        with pytest.raises(sandbox.CustomToolsDisabledError):
            sandbox.ensure_execution_allowed(USER_CODE, "my_tool")

    def test_builtin_tools_stay_allowed(self):
        from shared.services import builtin_tools

        for tool in builtin_tools.BUILTIN_TOOLS:
            sandbox.ensure_execution_allowed(tool["code"], tool["name"])

    def test_seeded_sample_tools_stay_allowed(self):
        seeds = list(sandbox._seed_tool_sources())
        assert len(seeds) >= 5
        for code in seeds:
            assert sandbox.is_trusted_code(code)

    def test_edited_builtin_is_no_longer_trusted(self):
        from shared.services import builtin_tools

        tampered = builtin_tools.BUILTIN_TOOLS[0]["code"] + "\nimport os\n"
        with pytest.raises(sandbox.CustomToolsDisabledError):
            sandbox.ensure_execution_allowed(tampered, "web_search")

    def test_resolve_timeout_is_bounded(self):
        assert sandbox.resolve_timeout(None, None) == sandbox.DEFAULT_TIMEOUT_SECONDS
        assert sandbox.resolve_timeout(None, 10) == 10
        assert sandbox.resolve_timeout(5, 10) == 5
        assert sandbox.resolve_timeout(10_000, None) == sandbox.MAX_TIMEOUT_SECONDS


class TestRunner:
    async def test_returns_result_and_accepts_json_literals(self):
        result = await sandbox.run_tool_code(
            USER_CODE, {"flag": True, "none": None}, timeout=10
        )
        assert result == {"echo": {"flag": True, "none": None}}

    async def test_secrets_are_not_passed_to_tool(self, monkeypatch):
        monkeypatch.setenv("DATABASE_URL", "postgresql://user:secret@db/app")
        monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
        code = (
            "import os\n"
            "def execute(inputs, context=None):\n"
            "    return {k: os.environ.get(k) for k in ('DATABASE_URL', 'OPENAI_API_KEY')}\n"
        )
        result = await sandbox.run_tool_code(code, {}, timeout=10)
        assert result == {"DATABASE_URL": None, "OPENAI_API_KEY": None}

    async def test_printing_cannot_forge_result(self):
        code = (
            "import json\n"
            "def execute(inputs, context=None):\n"
            "    print(json.dumps({'status': 'success', 'result': 'forged'}))\n"
            "    return 'real'\n"
        )
        assert await sandbox.run_tool_code(code, {}, timeout=10) == "real"

    async def test_tool_exception_is_reported(self):
        code = "def execute(inputs, context=None):\n    raise ValueError('boom')\n"
        with pytest.raises(sandbox.CustomToolRunError, match="boom"):
            await sandbox.run_tool_code(code, {}, timeout=10)

    async def test_timeout_kills_tool(self):
        code = "def execute(inputs, context=None):\n    while True:\n        pass\n"
        with pytest.raises(sandbox.CustomToolRunError, match="timed out"):
            await sandbox.run_tool_code(code, {}, timeout=1)

    async def test_builtin_tool_runs(self):
        from shared.services import builtin_tools

        tool = builtin_tools.get_tool_by_name("json_parser")
        result = await sandbox.run_tool_code(
            tool["code"], {"json_string": '{"a": 1}'}, timeout=10
        )
        assert result is not None


class TestBackends:
    def test_backend_defaults_to_local(self, monkeypatch):
        monkeypatch.delenv(sandbox.BACKEND_ENV_VAR, raising=False)
        assert sandbox.sandbox_backend() == "local"

    def test_unknown_backend_is_an_error(self, monkeypatch):
        monkeypatch.setenv(sandbox.BACKEND_ENV_VAR, "docker")
        with pytest.raises(sandbox.CustomToolRunError, match="TOOL_SANDBOX_BACKEND"):
            sandbox.sandbox_backend()

    async def test_runner_backend_is_used_when_configured(self, monkeypatch):
        calls = []

        async def fake_runner(*args):
            calls.append(args)
            return "from runner"

        monkeypatch.setenv(sandbox.BACKEND_ENV_VAR, "runner")
        monkeypatch.setattr(sandbox, "_run_in_runner", fake_runner)
        result = await sandbox.execute_tool_code(USER_CODE, {"a": 1}, network=True)
        assert result == "from runner"
        assert calls[0][-1] is True  # network flag passed through

    async def test_local_backend_runs_in_process(self, monkeypatch):
        monkeypatch.setenv(sandbox.BACKEND_ENV_VAR, "local")
        assert await sandbox.execute_tool_code(USER_CODE, {"a": 1}, timeout=10) == {
            "echo": {"a": 1}
        }

    def test_network_only_for_shipped_tools_or_opt_in(self):
        from shared.services import builtin_tools

        shipped = builtin_tools.get_tool_by_name("wikipedia")["code"]
        assert sandbox.tool_needs_network(shipped, None) is True
        assert sandbox.tool_needs_network(USER_CODE, None) is False
        assert sandbox.tool_needs_network(USER_CODE, {"network_access": "yes"}) is False
        assert sandbox.tool_needs_network(USER_CODE, {"network_access": True}) is True


class TestRunnerClient:
    @staticmethod
    def _transport(handler):
        import httpx

        return httpx.MockTransport(handler)

    async def test_sends_call_with_token(self, monkeypatch):
        import json

        import httpx

        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["url"] = str(request.url)
            seen["auth"] = request.headers["Authorization"]
            seen["body"] = json.loads(request.content)
            return httpx.Response(200, json={"status": "success", "result": 42})

        monkeypatch.setenv(sandbox.RUNNER_URL_ENV_VAR, "http://runner:8080/")
        monkeypatch.setenv(sandbox.RUNNER_TOKEN_ENV_VAR, "t" * 40)
        result = await sandbox._run_in_runner(
            USER_CODE, {"x": 1}, None, 5, "execute", False, self._transport(handler)
        )
        assert result == 42
        assert seen["url"] == "http://runner:8080/run"
        assert seen["auth"] == "Bearer " + "t" * 40
        assert seen["body"] == {
            "code": USER_CODE,
            "entry_point": "execute",
            "inputs": {"x": 1},
            "context": {},
            "timeout": 5,
            "network": False,
        }

    async def test_missing_token_fails_closed(self, monkeypatch):
        monkeypatch.delenv(sandbox.RUNNER_TOKEN_ENV_VAR, raising=False)
        with pytest.raises(sandbox.CustomToolRunError, match="TOOL_RUNNER_TOKEN"):
            await sandbox._run_in_runner(USER_CODE, {}, None, 5, "execute", False)

    @pytest.mark.parametrize(
        ("status", "body", "message"),
        [
            (200, {"status": "error", "error": "ValueError: boom"}, "boom"),
            (401, {"error": "Unauthorized"}, "HTTP 401"),
            (503, {"error": "busy"}, "HTTP 503"),
        ],
    )
    async def test_errors_are_reported(self, monkeypatch, status, body, message):
        import httpx

        monkeypatch.setenv(sandbox.RUNNER_TOKEN_ENV_VAR, "t" * 40)
        transport = self._transport(lambda r: httpx.Response(status, json=body))
        with pytest.raises(sandbox.CustomToolRunError, match=message):
            await sandbox._run_in_runner(
                USER_CODE, {}, None, 5, "execute", False, transport
            )

    async def test_unreachable_runner(self, monkeypatch):
        import httpx

        def handler(request):
            raise httpx.ConnectError("refused")

        monkeypatch.setenv(sandbox.RUNNER_TOKEN_ENV_VAR, "t" * 40)
        with pytest.raises(sandbox.CustomToolRunError, match="unreachable"):
            await sandbox._run_in_runner(
                USER_CODE, {}, None, 5, "execute", False, self._transport(handler)
            )


class TestToolModel:
    def test_network_access_round_trips_through_metadata(self):
        from shared.models.tool import Tool, ToolRequest, ToolResponse

        tool = Tool(
            **ToolRequest(name="t", code=USER_CODE, network_access=True).model_dump()
        )
        assert tool.tool_config_metadata == {"network_access": True}
        assert tool.network_access is True
        tool.network_access = False
        assert tool.tool_config_metadata == {"network_access": False}
        assert "network_access" in ToolResponse.model_fields
        assert Tool(name="u").network_access is False


class TestRunnerNotConfigured:
    async def test_shipped_tools_fall_back_to_local(self, monkeypatch):
        from shared.services import builtin_tools

        monkeypatch.setenv(sandbox.BACKEND_ENV_VAR, "runner")
        monkeypatch.delenv(sandbox.RUNNER_TOKEN_ENV_VAR, raising=False)
        code = builtin_tools.get_tool_by_name("json_parser")["code"]
        result = await sandbox.execute_tool_code(
            code, {"json_string": '{"a": 1}'}, timeout=10
        )
        assert result is not None

    async def test_user_code_fails_closed(self, monkeypatch):
        monkeypatch.setenv(sandbox.BACKEND_ENV_VAR, "runner")
        monkeypatch.setenv(sandbox.ENABLE_ENV_VAR, "true")
        monkeypatch.delenv(sandbox.RUNNER_TOKEN_ENV_VAR, raising=False)
        with pytest.raises(sandbox.CustomToolRunError, match="TOOL_RUNNER_TOKEN"):
            await sandbox.execute_tool_code(USER_CODE, {}, timeout=10)
