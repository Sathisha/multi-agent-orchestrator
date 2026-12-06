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
