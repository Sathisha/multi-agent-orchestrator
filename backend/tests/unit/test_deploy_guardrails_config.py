"""Both Compose files must give the backend and Ollama the same guardrail settings.

Guardrails fail closed, so a deploy where the backend expects llama_guard but the
Ollama image never pulls the model blocks every agent run.
"""

from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

REPO = Path(__file__).resolve().parents[3]
COMPOSE_FILES = [REPO / "docker-compose.yml", REPO / "deployment" / "docker-compose.prod.yml"]
GUARDRAIL_VARS = ("GUARDRAILS_CLASSIFIER", "GUARDRAILS_LLAMA_GUARD_MODEL")
RUNTIME_VARS = (
    "AGENT_RUNTIME_NATIVE_TOOLS", "AGENT_RUNTIME_MAX_STEPS", "AGENT_RUNTIME_MAX_TOOL_CALLS",
    "TOOL_APPROVAL_TIMEOUT_HOURS", "TOOL_APPROVAL_ALLOW_SELF_APPROVAL",
)


def _env(service: dict) -> dict:
    env = service.get("environment") or {}
    if isinstance(env, dict):
        return {k: str(v) for k, v in env.items()}
    return dict(item.split("=", 1) for item in env)


def _services(path: Path) -> dict:
    if not path.exists():
        pytest.skip(f"{path} not in this checkout")
    return yaml.safe_load(path.read_text())["services"]


@pytest.mark.parametrize("path", COMPOSE_FILES, ids=lambda p: p.name)
def test_backend_and_ollama_get_same_guardrail_settings(path):
    services = _services(path)
    backend, ollama = _env(services["backend"]), _env(services["ollama"])
    for var in GUARDRAIL_VARS:
        assert var in backend, f"{path.name}: backend lacks {var}"
        assert backend[var] == ollama.get(var), f"{path.name}: backend and ollama disagree on {var}"


def test_prod_backend_gets_agent_runtime_settings():
    backend = _env(_services(COMPOSE_FILES[1])["backend"])
    for var in RUNTIME_VARS:
        assert var in backend, f"prod backend lacks {var}"


def test_prod_refuses_rules_only_guardrails():
    backend = _env(_services(COMPOSE_FILES[1])["backend"])
    assert "GUARDRAILS_ALLOW_RULES_ONLY" not in backend


def test_ollama_entrypoint_pulls_guard_model_first():
    script = (REPO / "infrastructure" / "docker" / "ollama" / "entrypoint.sh").read_text()
    guard = script.index('ollama pull "$GUARDRAILS_LLAMA_GUARD_MODEL"')
    assert guard < script.index("ollama pull llama3.2")
    assert "${GUARDRAILS_LLAMA_GUARD_MODEL:-llama-guard3:1b}" in script


@pytest.mark.parametrize("path", COMPOSE_FILES, ids=lambda p: p.name)
def test_native_tools_default_matches_settings(path):
    from shared.config.settings import AgentRuntimeSettings

    backend = _env(_services(path)["backend"])
    default = str(AgentRuntimeSettings.model_fields["native_tools"].default).lower()
    assert backend["AGENT_RUNTIME_NATIVE_TOOLS"] == "${AGENT_RUNTIME_NATIVE_TOOLS:-%s}" % default
