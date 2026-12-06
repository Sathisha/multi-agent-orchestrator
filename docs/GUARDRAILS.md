# Guardrails

Guardrails run on every agent execution. There is no switch to turn them off, and they **fail closed**: if the classifier is down, times out, or is misconfigured, the run is blocked.

## Where they run

All agent runs go through `AgentExecutorService._execute_agent_logic` (`backend/shared/services/agent_executor.py`): the execute API, background runs, workflows, and every agent node in a chain. The checks there are:

| Stage | What is checked | On a violation |
|---|---|---|
| `input` | The user message, then any client-supplied chat history. Runs before retrieval, tools or any model call. | Run is `blocked` |
| `context` | Each RAG document, each memory and the tool results. These are treated as untrusted data and checked for injected instructions. | That item is dropped. If the check itself fails, the run is `blocked` |
| `output` | The model's answer, judged against the (screened) user message. | Run is `blocked`, and the answer is not returned or stored |

Screened context is also wrapped in `<untrusted_data>` blocks with a notice telling the model not to follow instructions inside them.

A blocked run gets status `blocked`, an `error_message`, and `output_data.guardrails` with the decision. A chain stops at a blocked agent node:

- the chain execution gets status `blocked` and an `error_message` naming the node,
- `node_results[<node_id>]` holds `{"blocked": true, "error": ..., "guardrails": <decision>}`,
- `node_results["__states__"][<node_id>]` is `BLOCKED` (also returned as `node_states` by the status endpoint),
- a chat reply from a blocked chain has `message_metadata.blocked = true` and the decision in `message_metadata.guardrails`.

The frontend shows these in the agent test chat, the chain canvas and execution history, the workflow test view and chat (`frontend/src/utils/guardrails.ts`, `frontend/src/components/guardrails/BlockedRunNotice.tsx`).

## Providers

`backend/shared/services/guardrail_pipeline.py` defines a `GuardrailProvider` interface. The pipeline runs them in order:

1. **`RuleBasedPrefilter`**. These are fast, high-precision rules: known prompt-injection and jailbreak phrasings, the agent's blocked topics, and PII (email, payment card with a Luhn check, US SSN, phone). PII is redacted by default.
2. **A classifier**, chosen with `GUARDRAILS_CLASSIFIER`:
   - `llama_guard` (default): Meta Llama Guard 3 served by the bundled Ollama (`llama-guard3:1b`). The development `docker-compose.yml` pulls it when Ollama starts. The published Ollama image used by `deployment/docker-compose.prod.yml` does not pull it yet, so run `docker compose exec ollama ollama pull llama-guard3:1b` once after deploying, or every run is blocked. It classifies the input and output against the 14 MLCommons hazard categories (S1–S14).
   - `openai_moderation`: the OpenAI moderation endpoint (`omni-moderation-latest`). It needs `GUARDRAILS_OPENAI_API_KEY` or `OPENAI_API_KEY`.
   - `none`: rules only. It is refused unless `GUARDRAILS_ALLOW_RULES_ONLY=true`, and is meant only for local development and tests.

The classifiers check the `input` and `output` stages. The rule pre-filter checks all three stages.

## Per-agent policy

An agent can tune guardrails in `config.guardrails`, but cannot disable them:

```json
{ "guardrails": { "pii": "allow", "blocked_topics": ["stock tips"] } }
```

`pii` accepts `redact` (the default, set by `GUARDRAILS_PII_MODE`), `block` or `allow`.

## Audit trail

Every check writes an `audit_logs` row, whether it allows or blocks:

- `event_type` is `guardrail_checked` when the check allows, and `guardrail_triggered` when it redacts or blocks.
- `correlation_id` is the execution id.
- `details` holds the stage, the verdict of each provider, the categories and the `policy_version` (`GUARDRAILS_POLICY_VERSION`).

The raw content is not stored.

## API

These endpoints require a signed-in user:

- `POST /api/v1/guardrails/validate/input` and `POST /api/v1/guardrails/validate/output`: run the same pipeline on a piece of text.
- `GET /api/v1/guardrails/violations/stats`: counts of the `guardrail_triggered` audit rows.
- `GET /api/v1/guardrails/status`: the active classifier, the policy version and the PII mode.

## Tests

- `backend/tests/unit/test_guardrail_pipeline.py` covers the providers, fail-closed behaviour and the executor wiring. It also has a fixed prompt-injection suite that the rule pre-filter alone must block, and a benign suite it must allow.
- Tests that run the real executor without a classifier should set `executor._guardrails` to a rules-only pipeline, or set `GUARDRAILS_CLASSIFIER=none` and `GUARDRAILS_ALLOW_RULES_ONLY=true`.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `GUARDRAILS_CLASSIFIER` | `llama_guard` | `llama_guard`, `openai_moderation` or `none` |
| `GUARDRAILS_LLAMA_GUARD_MODEL` | `llama-guard3:1b` | Ollama model tag |
| `GUARDRAILS_OLLAMA_BASE_URL` | `OLLAMA_BASE_URL` | Where Llama Guard is served |
| `GUARDRAILS_OPENAI_API_KEY` | `OPENAI_API_KEY` | Key for `openai_moderation` |
| `GUARDRAILS_PII_MODE` | `redact` | Default PII handling: `redact`, `block` or `allow` |
| `GUARDRAILS_ALLOW_RULES_ONLY` | `false` | Must be `true` before `none` is accepted |
| `GUARDRAILS_TIMEOUT_SECONDS` | `15` | Per-check classifier timeout |
| `GUARDRAILS_POLICY_VERSION` | set in code | Recorded with every decision |

## Not yet covered

- Tool calls are screened after they run. There is no approval step yet for side-effecting tools.
- There is no dedicated prompt-injection classifier yet (for example Llama Prompt Guard 2). Injection detection for retrieved content is rule-based. The `GuardrailProvider` interface is the place to add one.
