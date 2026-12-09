"""Check native tool calling against live models.

Runs the agent runtime's tool loop through each provider adapter for which
credentials are set, with one made-up tool, and reports whether the model
called it, got the results back and answered with them. Costs a few cents at
most per provider.

    cd backend
    OPENAI_API_KEY=... ANTHROPIC_API_KEY=... GEMINI_API_KEY=... \\
    OLLAMA_BASE_URL=http://localhost:11434 \\
        uv run --frozen python scripts/check_native_tools.py

Environment (a provider is skipped when its variables are missing):

    OPENAI_API_KEY                                  OPENAI_MODEL (gpt-4o-mini)
    AZURE_OPENAI_API_KEY, AZURE_OPENAI_ENDPOINT,    AZURE_OPENAI_DEPLOYMENT
    AZURE_OPENAI_API_VERSION (optional)
    ANTHROPIC_API_KEY                               ANTHROPIC_MODEL (claude-haiku-4-5)
    GEMINI_API_KEY or GOOGLE_API_KEY                GEMINI_MODEL (gemini-2.5-flash)
    OLLAMA_BASE_URL                                 OLLAMA_MODEL (llama3.2)

Set OLLAMA_NO_TOOLS_MODEL (for example gemma3) to also check that a model
without tool support is reported as such, which is what makes agent runs fall
back to prompt-based tool selection.

Exit code 0 when every provider that ran passed.
"""

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.services.agent_runtime import AgentRuntime  # noqa: E402
from shared.services.llm_providers.base import (  # noqa: E402
    LLMMessage,
    LLMRequest,
    LLMToolsNotSupportedError,
)
from shared.services.llm_providers.tools import ToolDefinition  # noqa: E402

WEATHER = ToolDefinition(
    name="get_weather",
    description="Current weather for one city. Call it once per city.",
    input_schema={"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]},
)
# Values a model can't guess, so the answer shows that the results reached it.
WEATHER_BY_CITY = {"paris": "17C, light rain", "pune": "29C, clear"}


def _providers():
    env = os.environ.get
    if env("OPENAI_API_KEY"):
        from shared.services.llm_providers.openai_provider import OpenAIConfig, OpenAIProvider

        creds = {"api_key": env("OPENAI_API_KEY")}
        if env("OPENAI_BASE_URL"):
            creds["base_url"] = env("OPENAI_BASE_URL")
        yield "openai", OpenAIProvider(OpenAIConfig(), creds), env("OPENAI_MODEL", "gpt-4o-mini")
    if env("AZURE_OPENAI_API_KEY") and env("AZURE_OPENAI_ENDPOINT") and env("AZURE_OPENAI_DEPLOYMENT"):
        from shared.services.llm_providers.azure_openai_provider import AzureOpenAIConfig, AzureOpenAIProvider

        creds = {"api_key": env("AZURE_OPENAI_API_KEY"), "endpoint": env("AZURE_OPENAI_ENDPOINT")}
        if env("AZURE_OPENAI_API_VERSION"):
            creds["api_version"] = env("AZURE_OPENAI_API_VERSION")
        yield "azure-openai", AzureOpenAIProvider(AzureOpenAIConfig(), creds), env("AZURE_OPENAI_DEPLOYMENT")
    if env("ANTHROPIC_API_KEY"):
        from shared.services.llm_providers.anthropic_provider import AnthropicConfig, AnthropicProvider

        yield "anthropic", AnthropicProvider(AnthropicConfig(), {"api_key": env("ANTHROPIC_API_KEY")}), \
            env("ANTHROPIC_MODEL", "claude-haiku-4-5")
    if env("GEMINI_API_KEY") or env("GOOGLE_API_KEY"):
        from shared.services.llm_providers.google_provider import GoogleConfig, GoogleProvider

        key = env("GEMINI_API_KEY") or env("GOOGLE_API_KEY")
        yield "google", GoogleProvider(GoogleConfig(), {"api_key": key}), env("GEMINI_MODEL", "gemini-2.5-flash")
    if env("OLLAMA_BASE_URL"):
        from shared.services.llm_providers.ollama_provider import OllamaConfig, OllamaProvider

        yield "ollama", OllamaProvider(OllamaConfig(), {"base_url": env("OLLAMA_BASE_URL")}), \
            env("OLLAMA_MODEL", "llama3.2")


async def check(provider, model):
    """Returns a list of problems; empty means it passed."""
    calls = []

    async def call_model(messages, tools, tool_choice):
        return await provider.generate_response(
            LLMRequest(messages=messages, model=model, tools=tools, tool_choice=tool_choice,
                       temperature=0, max_tokens=400)
        )

    async def run_tool(name, arguments):
        calls.append(arguments)
        city = str(arguments.get("city", "")).strip().lower()
        if city not in WEATHER_BY_CITY:
            return {"status": "error", "error": f"unknown city {arguments.get('city')!r}"}
        return {"status": "success", "output": WEATHER_BY_CITY[city]}

    async def screen(text, call):
        return text

    result = await AgentRuntime(max_steps=4, max_tool_calls=6).run_tool_loop(
        [
            LLMMessage(role="system", content="Use the tools for facts. Answer in one sentence."),
            LLMMessage(role="user", content="What is the weather in Paris and in Pune right now?"),
        ],
        [WEATHER], call_model, run_tool, screen,
    )
    answer = result.response.content or ""
    problems = []
    cities = {str(c.get("city", "")).lower() for c in calls}
    if not {"paris", "pune"} <= cities:
        problems.append(f"expected calls for Paris and Pune, got {calls}")
    for value in ("17", "29"):
        if value not in answer:
            problems.append(f"answer lacks the tool result {value!r}: {answer[:200]!r}")
    print(f"    {result.steps} model call(s), tools: {calls}, tokens: {result.usage.total_tokens}")
    print(f"    answer: {answer[:200]!r}")
    return problems


async def check_rejects_tools(provider, model):
    try:
        await provider.generate_response(
            LLMRequest(messages=[LLMMessage(role="user", content="hi")], model=model, tools=[WEATHER], max_tokens=20)
        )
    except LLMToolsNotSupportedError:
        return []
    except Exception as exc:  # noqa: BLE001
        return [f"expected LLMToolsNotSupportedError, got {type(exc).__name__}: {exc}"]
    return ["the model accepted tools; pick a model without tool support"]


async def main() -> int:
    results = {}
    for name, provider, model in _providers():
        label = f"{name} / {model}"
        print(f"{label}")
        try:
            problems = await check(provider, model)
        except Exception as exc:  # noqa: BLE001
            problems = [f"{type(exc).__name__}: {exc}"]
        results[label] = problems
        if name == "ollama" and os.environ.get("OLLAMA_NO_TOOLS_MODEL"):
            no_tools = os.environ["OLLAMA_NO_TOOLS_MODEL"]
            label = f"ollama / {no_tools} (no tool support)"
            print(label)
            results[label] = await check_rejects_tools(provider, no_tools)

    if not results:
        print("No provider credentials set; see the top of this file.")
        return 2
    print()
    for label, problems in results.items():
        print(f"{'PASS' if not problems else 'FAIL'}  {label}")
        for problem in problems:
            print(f"      {problem}")
    return 0 if all(not p for p in results.values()) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
