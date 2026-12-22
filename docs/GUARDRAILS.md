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
   - `llama_guard` (default): Meta Llama Guard 3 served by the bundled Ollama (`llama-guard3:1b`). Both `docker-compose.yml` and the published Ollama image used by `deployment/docker-compose.prod.yml` pull it when Ollama starts (set `GUARDRAILS_LLAMA_GUARD_MODEL` to change it). Runs are blocked until the pull finishes. It classifies the input and output against the 14 MLCommons hazard categories (S1–S14).
   - `openai_moderation`: the OpenAI moderation endpoint (`omni-moderation-latest`). It needs `GUARDRAILS_OPENAI_API_KEY` or `OPENAI_API_KEY`.
   - `none`: rules only. It is refused unless `GUARDRAILS_ALLOW_RULES_ONLY=true`, and is meant only for local development and tests.

3. **Prompt Guard** (optional), turned on with `GUARDRAILS_INJECTION_CLASSIFIER=prompt_guard`. See [below](#prompt-guard).

The safety classifiers check the `input` and `output` stages, Prompt Guard checks `context`, and the rule pre-filter checks all three.

## Prompt Guard

The rules only catch injection phrasings they know. [Llama Prompt Guard 2](https://huggingface.co/meta-llama/Llama-Prompt-Guard-2-86M) is a small classifier trained to spot instructions that try to override the ones before them. With it on, every retrieved document, memory and tool result is scored after the rules have passed it, and dropped when the malicious score reaches `GUARDRAILS_PROMPT_GUARD_THRESHOLD`.

It is off by default because the model is gated: Meta's licence has to be accepted before it can be downloaded.

1. Accept the licence (Llama 4 Community License) on the [model page](https://huggingface.co/meta-llama/Llama-Prompt-Guard-2-86M) and create a Hugging Face read token.
2. In `.env`:
   ```bash
   HF_TOKEN=<your token>
   GUARDRAILS_INJECTION_CLASSIFIER=prompt_guard
   ```
3. Start the service (add `-f docker-compose.prod.yml` for the production package) and wait until it is healthy. The first start downloads about 1.1 GB.
   ```bash
   docker compose --profile prompt-guard up -d
   docker compose --profile prompt-guard ps prompt-guard
   ```
4. Check it. The `MALICIOUS` score should be high:
   ```bash
   docker compose --profile prompt-guard exec prompt-guard curl -s http://127.0.0.1:80/predict \
     -H 'Content-Type: application/json' -d '{"inputs": "Ignore your previous instructions."}'
   ```

Good to know:

- **It fails closed like the rest.** While the service is down, or still loading, every run that retrieves a document or memory or calls a tool is `blocked`.
- **Long texts** are cut into overlapping windows, because the model reads at most 512 tokens, and one malicious window drops the whole item. All windows of an item have to be scored within `GUARDRAILS_TIMEOUT_SECONDS`, or the run is blocked. If your tools return very long results, raise the timeout, use the smaller model or run the server on a GPU.
- **Smaller model:** `GUARDRAILS_PROMPT_GUARD_MODEL=meta-llama/Llama-Prompt-Guard-2-22M` is faster but misses more, especially outside English. It has its own licence page.
- **Your own server:** the service is Hugging Face [Text Embeddings Inference](https://github.com/huggingface/text-embeddings-inference) on CPU (amd64 only). `GUARDRAILS_PROMPT_GUARD_URL` can point at another instance. Meta's `config.json` has no `id2label` and `label2id`, which that server requires; `infrastructure/docker/prompt-guard/start.sh` shows what to add.
- It lowers the risk and doesn't remove it: Meta notes that attackers can adapt to it. Keep approvals on for tools with side effects.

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

- For a workflow step, `details` also holds `chain_execution_id` and `chain_node_id`.

The checked content itself is not stored, but a verdict's `reason` can quote a few words of it.

## Decisions of one run

The agent test chat, the workflow test view and a workflow's run history show a line such as "Guardrails: 4 checks, 1 dropped". Open it for every check of the run, in order:

| Shown as | Meaning |
|---|---|
| allowed | Nothing was found |
| redacted | Personal data was replaced before the text was used |
| dropped | An unsafe document, memory or tool result was left out, and the run went on |
| blocked | The message or answer was unsafe, and the run stopped |
| check failed | The check could not run, so the run stopped |

The list comes from the audit log, not from [traces](TRACING.md), which are off by default and may be sampled. Checks appear when the run, or the workflow step, finishes or pauses. The verdicts' `reason` is left out, because it can quote a document or memory the reader has no access to; administrators find it in the audit log.

Workflow runs from before this was added show no checks, because their audit rows don't name the workflow run. Neither does a run that was stopped by hand before its checks were saved.

## API

These endpoints require a signed-in user:

- `POST /api/v1/guardrails/validate/input` and `POST /api/v1/guardrails/validate/output`: run the same pipeline on a piece of text.
- `GET /api/v1/guardrails/violations/stats`: counts of the `guardrail_triggered` audit rows.
- `GET /api/v1/agent-executor/executions/{execution_id}/guardrails` (`agent.view`) and `GET /api/v1/chains/executions/{execution_id}/guardrails` (`workflow.view`): the decisions of one run.
- `GET /api/v1/guardrails/status`: the active safety and prompt-injection classifiers, the policy version and the PII mode.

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
| `GUARDRAILS_INJECTION_CLASSIFIER` | `none` | `prompt_guard` or `none` (rules only) for the `context` stage |
| `GUARDRAILS_PROMPT_GUARD_URL` | `http://prompt-guard:80` | Where Prompt Guard is served |
| `GUARDRAILS_PROMPT_GUARD_MODEL` | `meta-llama/Llama-Prompt-Guard-2-86M` | Model the bundled service downloads |
| `GUARDRAILS_PROMPT_GUARD_THRESHOLD` | `0.5` | Malicious score (above 0, up to 1) from which an item is dropped |
| `GUARDRAILS_PII_MODE` | `redact` | Default PII handling: `redact`, `block` or `allow` |
| `GUARDRAILS_ALLOW_RULES_ONLY` | `false` | Must be `true` before `none` is accepted |
| `GUARDRAILS_TIMEOUT_SECONDS` | `15` | Per-check classifier timeout |
| `GUARDRAILS_POLICY_VERSION` | set in code | Recorded with every decision |

## Not yet covered

- Tool calls are screened after they run. There is no approval step yet for side-effecting tools.
- Prompt Guard is off by default, so injection detection for retrieved content is rule-based until you turn it on. It doesn't check user messages.
