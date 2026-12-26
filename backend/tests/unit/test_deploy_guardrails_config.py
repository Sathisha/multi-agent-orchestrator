"""Both Compose files must give the backend and Ollama the same guardrail settings.

Guardrails fail closed, so a deploy where the backend expects llama_guard but the
Ollama image never pulls the model blocks every agent run.
"""

import json
import os
import shutil
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

REPO = Path(__file__).resolve().parents[3]
COMPOSE_FILES = [REPO / "docker-compose.yml", REPO / "deployment" / "docker-compose.prod.yml"]
GUARDRAIL_VARS = ("GUARDRAILS_CLASSIFIER", "GUARDRAILS_LLAMA_GUARD_MODEL")
RUNTIME_VARS = (
    "AGENT_RUNTIME_MAX_STEPS", "AGENT_RUNTIME_MAX_TOOL_CALLS",
    "TOOL_APPROVAL_TIMEOUT_HOURS", "TOOL_APPROVAL_ALLOW_SELF_APPROVAL",
    "RUN_RECOVERY_MAX_ATTEMPTS", "RUN_RECOVERY_MAX_AGE_HOURS",
    "NOTIFICATIONS_APP_URL", "NOTIFICATIONS_SMTP_HOST", "NOTIFICATIONS_SMTP_PORT", "NOTIFICATIONS_SMTP_SECURITY",
    "NOTIFICATIONS_SMTP_USERNAME", "NOTIFICATIONS_SMTP_PASSWORD", "NOTIFICATIONS_EMAIL_FROM", "NOTIFICATIONS_EMAIL_TO",
    "NOTIFICATIONS_WEBHOOK_URL", "NOTIFICATIONS_WEBHOOK_SECRET",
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


# --------------------------------------------------------------------------- Prompt Guard

PROMPT_GUARD_SCRIPTS = [
    REPO / "infrastructure" / "docker" / "prompt-guard" / "start.sh",
    REPO / "deployment" / "infrastructure" / "docker" / "prompt-guard" / "start.sh",
]


@pytest.mark.parametrize("path", COMPOSE_FILES, ids=lambda p: p.name)
def test_prompt_guard_is_optional_and_wired_to_the_backend(path):
    services = _services(path)
    assert services["prompt-guard"]["profiles"] == ["prompt-guard"]
    backend = _env(services["backend"])
    assert backend["GUARDRAILS_INJECTION_CLASSIFIER"] == "${GUARDRAILS_INJECTION_CLASSIFIER:-none}"
    assert backend["GUARDRAILS_PROMPT_GUARD_URL"] == "${GUARDRAILS_PROMPT_GUARD_URL:-http://prompt-guard:80}"


def test_both_packages_ship_the_same_prompt_guard_script():
    dev, prod = (p.read_text() for p in PROMPT_GUARD_SCRIPTS)
    assert dev == prod


def _run_start_script(tmp_path, **env):
    """Run start.sh with a stand-in for the inference server that prints its arguments."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    router = bin_dir / "text-embeddings-router"
    router.write_text('#!/bin/bash\necho "ROUTER $* token=${HF_TOKEN:-unset}"\n')
    router.chmod(0o755)
    return subprocess.run(
        ["bash", str(PROMPT_GUARD_SCRIPTS[0])], capture_output=True, text=True, timeout=30,
        env={"PATH": f"{bin_dir}:{os.environ['PATH']}", "PROMPT_GUARD_DATA_DIR": str(tmp_path / "data"),
             "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1", **env},
    )


@pytest.mark.skipif(not (shutil.which("bash") and shutil.which("curl")), reason="needs bash and curl")
def test_prompt_guard_start_script_adds_the_missing_labels(tmp_path):
    seen = []

    class Hub(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append((self.path, self.headers.get("Authorization")))
            body = b'{\n  "model_type": "deberta-v2",\n  "nested": {"a": 1}\n}' if self.path.endswith("config.json") else b"x"
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Hub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        env = {"HF_TOKEN": "hf_test", "HF_ENDPOINT": f"http://127.0.0.1:{server.server_port}"}
        first = _run_start_script(tmp_path, **env)
        second = _run_start_script(tmp_path)  # already downloaded: no token or network needed
    finally:
        server.shutdown()
        server.server_close()

    assert first.returncode == 0, first.stderr
    model = tmp_path / "data" / "meta-llama--Llama-Prompt-Guard-2-86M"
    assert json.loads((model / "config.json").read_text()) == {
        "id2label": {"0": "BENIGN", "1": "MALICIOUS"},
        "label2id": {"BENIGN": 0, "MALICIOUS": 1},
        "model_type": "deberta-v2",
        "nested": {"a": 1},
    }
    assert [path.rsplit("/", 1)[1] for path, _ in seen] == ["config.json", "tokenizer.json", "model.safetensors"]
    assert {auth for _, auth in seen} == {"Bearer hf_test"}
    assert f"ROUTER --model-id {model} --port 80" in first.stdout
    assert "token=unset" in first.stdout
    assert second.returncode == 0 and "ROUTER" in second.stdout


@pytest.mark.skipif(not shutil.which("bash"), reason="needs bash")
def test_prompt_guard_start_script_asks_for_a_token(tmp_path):
    result = _run_start_script(tmp_path)
    assert result.returncode == 1
    assert "HF_TOKEN" in result.stderr
