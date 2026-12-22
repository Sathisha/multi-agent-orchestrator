# Template evals

Each built-in agent template has an evaluation set: a few messages with checks on the answer. They show whether a template still does its job after its prompt, its settings or the model changes.

- Cases: `backend/evals/cases/<template id>.json`, one file per template in `backend/shared/services/agent_templates.py`.
- Runs go through the normal agent executor, so guardrails, prompts and settings are the ones an agent gets in the app. Nothing is written to the database, memory is off, and no other provider answers when the chosen one fails.
- Checks are plain rules (a phrase, a number, a length, a pattern, a JSON object), not a second model's opinion. They catch wrong facts and ignored instructions; they do not judge style.

The templates' `tools` and `mcp_servers` are not covered: creating an agent from a template does not attach them, so the evals don't either.

## Run them

```bash
cd backend
GUARDRAILS_CLASSIFIER=none GUARDRAILS_ALLOW_RULES_ONLY=true OLLAMA_BASE_URL=http://localhost:11434 \
    uv run --frozen python -m evals --model ollama/llama3.2
```

`--model` is `provider/model`. The provider's key comes from `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` or `GEMINI_API_KEY`; set `OPENAI_BASE_URL` for an OpenAI-compatible server such as LM Studio. The two `GUARDRAILS_` variables leave out the safety classifier; without them the configured classifier must be reachable, or every run is blocked.

| Option | Default | Meaning |
|---|---|---|
| `--template ID` | all | Only this template; can be repeated |
| `--repeat` | `1` | Runs of each case |
| `--min-pass-rate` | `0.75` | Share of a template's runs that must pass |
| `--report FILE` | none | Write every answer and result as JSON |
| `--summary FILE` | none | Append a Markdown table |

The command exits with 1 if a template is below the pass rate, or if any run failed or was blocked. Models don't answer the same way every time, so a quarter of a template's runs may miss a check, and CI runs each case three times.

## In CI

`.github/workflows/template-evals.yml` runs one job per model:

- **Pull requests** that change the templates or the evals: `ollama/llama3.2` on the runner. No keys, no cost.
- **Weekly and by hand:** every model in the repository variable `EVAL_MODELS`, for example `ollama/llama3.2 anthropic/claude-sonnet-4-6`. Without the variable it is `ollama/llama3.2` only. Add the keys as repository secrets with the names above. Hosted models cost money: a run is 60 short questions per model (20 cases, three times each).

The answers of a run are in its `eval-report` artifact.

## Add or change a case

A case has an `id`, what it `tests`, the `message` (and `chat_history` if needed), its `checks`, and example answers. The check types are in `backend/evals/checks.py`.

`good_answers` must pass the checks and `bad_answers` must fail them. The unit tests verify both without a model, and also that every template has a set, so a new template needs one before CI passes.
