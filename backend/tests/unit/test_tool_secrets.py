"""Per-tool secrets: stored encrypted, write-only through the API, passed to
one call in context["secrets"], and redacted from results and errors."""

import pytest
from pydantic import ValidationError

from shared.core import encryption
from shared.models.tool import Tool, ToolRequest, ToolResponse
from shared.services import custom_tool_sandbox as sandbox
from shared.services.tool_registry import ToolExecutionError, ToolRegistryService

ECHO_CODE = "def execute(inputs, context=None):\n    return {'seen': context.get('secrets')}\n"


@pytest.fixture
def fernet_key(monkeypatch):
    from cryptography.fernet import Fernet

    from shared.config.settings import get_settings

    monkeypatch.setattr(
        get_settings().security, "encryption_key", Fernet.generate_key().decode()
    )
    encryption._fernet.cache_clear()
    yield
    encryption._fernet.cache_clear()


class TestRequest:
    def test_names_are_checked(self):
        for bad in ({"bad-name": "x"}, {"1KEY": "x"}, {"": "x"}):
            with pytest.raises(ValidationError):
                ToolRequest(name="t", secrets=bad)
        with pytest.raises(ValidationError):
            ToolRequest(name="t", secrets={"K": "x" * 9000})
        with pytest.raises(ValidationError):
            ToolRequest(name="t", secrets={f"K{i}": "v" for i in range(21)})
        assert ToolRequest(name="t", secrets={"API_KEY": "v", "OLD": None})

    def test_values_never_in_repr_or_response(self):
        req = ToolRequest(name="t", secrets={"API_KEY": "sk-123456"})
        assert "sk-123456" not in repr(req)
        assert "secrets" not in ToolResponse.model_fields
        assert "secret_names" in ToolResponse.model_fields


class TestModel:
    def test_stored_encrypted_and_names_exposed(self, fernet_key):
        tool = Tool(name="t")
        tool.apply_secret_changes({"API_KEY": "sk-123456", "OTHER": "v2v2v2"})
        stored = tool.tool_config_metadata["secrets"]
        assert all(v.startswith(encryption.PREFIX) for v in stored.values())
        assert "sk-123456" not in str(tool.tool_config_metadata)
        assert tool.secret_names == ["API_KEY", "OTHER"]
        assert tool.decrypted_secrets() == {"API_KEY": "sk-123456", "OTHER": "v2v2v2"}

    def test_update_semantics(self, fernet_key):
        tool = Tool(name="t")
        tool.apply_secret_changes({"A": "1111", "B": "2222"})
        tool.apply_secret_changes({"A": None, "C": "3333"})
        tool.apply_secret_changes({"B": ""})
        tool.apply_secret_changes(None)
        assert tool.decrypted_secrets() == {"C": "3333"}

    def test_pasted_ciphertext_is_not_decrypted(self, fernet_key):
        other = Tool(name="o")
        other.apply_secret_changes({"K": "stolen-value"})
        token = other.tool_config_metadata["secrets"]["K"]
        tool = Tool(name="t")
        tool.apply_secret_changes({"K": token})
        assert tool.decrypted_secrets() == {"K": token}

    def test_other_metadata_kept(self, fernet_key):
        tool = Tool(name="t")
        tool.network_access = True
        tool.apply_secret_changes({"A": "1111"})
        assert tool.network_access is True
        assert tool.secret_names == ["A"]


class TestRedaction:
    def test_redacts_nested_values(self):
        secrets = {"API_KEY": "sk-123456"}
        out = sandbox.redact_secrets_in(
            {"a": ["x sk-123456 y", {"sk-123456": 1}], "n": 5}, secrets
        )
        assert out == {"a": ["x [secret API_KEY] y", {"[secret API_KEY]": 1}], "n": 5}

    def test_short_values_left_alone(self):
        assert sandbox.redact_secrets("abc", {"K": "abc"}) == "abc"


class TestExecution:
    @pytest.fixture
    def service(self, monkeypatch):
        monkeypatch.setenv(sandbox.ENABLE_ENV_VAR, "true")
        monkeypatch.setenv(sandbox.BACKEND_ENV_VAR, "local")
        return ToolRegistryService.__new__(ToolRegistryService)

    async def test_secrets_reach_the_tool_and_are_redacted(self, service, fernet_key):
        tool = Tool(name="t", code=ECHO_CODE)
        tool.apply_secret_changes({"API_KEY": "sk-123456"})
        out = await service._execute_custom_tool(
            tool, {}, {"secrets": {"API_KEY": "injected"}, "user": "u"}, 10
        )
        # The tool saw the real value (it came back), and it was redacted.
        assert out == {"seen": {"API_KEY": "[secret API_KEY]"}}

    async def test_caller_cannot_inject_secrets(self, service, fernet_key):
        tool = Tool(name="t", code=ECHO_CODE)
        out = await service._execute_custom_tool(
            tool, {}, {"secrets": {"API_KEY": "injected"}}, 10
        )
        assert out == {"seen": {}}

    async def test_errors_are_redacted(self, service, fernet_key):
        code = "def execute(inputs, context=None):\n    raise ValueError(context['secrets']['K'])\n"
        tool = Tool(name="t", code=code)
        tool.apply_secret_changes({"K": "sk-123456"})
        with pytest.raises(ToolExecutionError) as e:
            await service._execute_custom_tool(tool, {}, None, 10)
        assert "sk-123456" not in str(e.value)
        assert "[secret K]" in str(e.value)
