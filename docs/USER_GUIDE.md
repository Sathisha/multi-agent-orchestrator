# 📘 Multi-Agent Orchestrator - User Guide

Welcome to the Multi-Agent Orchestrator User Guide! This document will walk you through the core features of the platform, from setting up AI models to creating complex agent workflows.

---

## 📚 Table of Contents
0. [Signing In and Roles](#0-signing-in-and-roles)
1. [Managing AI Models](#1-managing-ai-models)
2. [Creating Agents](#2-creating-agents)
3. [Knowledge Base (RAG)](#3-knowledge-base-rag)
4. [Building Workflows](#4-building-workflows)
5. [API Usage](#5-api-usage)

---

## 0. Signing In and Roles

Open http://localhost:3000 and sign in. A fresh install has the admin account `admin@example.com`, with the password from `SEED_ADMIN_PASSWORD` or, if that was empty, a random one printed once in the backend log; change it first (user menu). New to the platform? Start with the [Quickstart](QUICKSTART.md). Admins add other people on the **Users** page; there is no public sign-up unless `SECURITY_ALLOW_SELF_REGISTRATION=true`.

What you see depends on your role:

| Role | Can |
|---|---|
| View User | Look at agents and workflows |
| Standard User (default) | Also run agents and workflows, and chat |
| Service User | Also create, change and delete agents, workflows and knowledge sources |
| Super Admin | Everything, including models, tools, MCP servers, users, roles, audit logs and monitoring |

Pages and buttons you can't use are hidden. Details in [ACCESS_CONTROL.md](ACCESS_CONTROL.md).

---

## 1. Managing AI Models

The platform supports a variety of LLM providers including OpenAI, Anthropic, Gemini, Azure, and local Ollama models.

Adding, changing and deleting models needs the Super Admin role. API keys are stored encrypted and are never shown again after you save them.

### ☁️ Cloud Providers
To use a cloud model:
1. Navigate to the **Models** workspace.
2. Click **Add Model**.
3. Select the provider (e.g., `OpenAI`).
4. Enter your **API Key** and the **Model Name** (e.g., `gpt-6-luna`).
5. Click **Save**.

### 🦙 Local Models (Ollama)
The platform automatically discovers models running in your local Ollama instance.
Docker Compose runs Ollama and pulls `llama3.2` on first start.
1. To add another model, pull it into the Ollama container:
   ```bash
   docker compose exec ollama ollama pull qwen3:8b
   ```
2. In the platform, go to **Models** > **Discovered Models**.
3. Click **Import** next to the model to make it available for agents.

Check each model's licence before you use it.

### ⏳ Models OpenAI Is Shutting Down
OpenAI retires its models on fixed dates, and every call to a model fails from that date on. Models, agents and workflow steps that still use one are flagged:

- The **LLM Models**, **Agents** and **Workflows** pages show a warning with the shutdown date, the model OpenAI recommends instead, and links to the agents and workflows that use the old one. The agent's own page shows it too.
- The backend logs the same at startup.

To switch, add the recommended model on the LLM Models page, then select it under **Configuration** > **Model Engine** (and **Fallback Model**) of each agent. Nothing is switched for you, because answers and costs differ between models. Models served from your own **API Base** are not flagged.

### 🧪 Model Playground
Test any configured model before using it:
1. Go to the **Models** workspace.
2. Click the **Test** (flask) icon on a model card.
3. Enter a prompt and verify the response.

---

## 2. Creating Agents

Agents are the autonomous workers that execute tasks.

![Agent Creation Flow](diagrams/user-flow-agent-creation.png)

1. Navigate to the **Agents** workspace.
2. Click **+ New Agent**.
3. **Identity**: Give your agent a Name and Description (e.g., "Python Helper").
4. **Model**: Select the LLM that powers this agent (e.g., `gpt-6-luna` or `llama3.2`).
5. **System Prompt**: Define the agent's persona and rules.
   > *Example: "You are an expert Python developer. Always provide code with type hints."*
6. **Capabilities**:
   - Toggle **Knowledge Base Retrieval** to allow RAG access.
   - Toggle **Code Interpreter** for executing Python code.
7. **Tools**: Select tools the agent can use (e.g., `web_search`, `calculator`). Built-in tools always work; tools you write yourself only run when an admin has enabled custom tools (see [TOOLS.md](TOOLS.md)).
8. Click **Create Agent**.

### 🔁 Fallback Model, Token Budget and Cost Budget
On the agent's **Configuration** tab:

- **Fallback Model**: if the main model fails with a provider error (unreachable, rate limited, credentials refused, server error), the call is repeated on this model and the rest of the run stays on it. Requests the model rejects as invalid are not retried. The run result says so under `model_fallback` (`from`, `to`, `reason`). The fallback model's API key comes from its entry under **Models**.
- **Token Budget per Run**: every model call of one run counts (tool selection, each tool-calling step and the answer). Once the budget is used up, the next call doesn't start and the run fails with "Token budget exceeded". A call already running finishes, so a run can end slightly over budget.
- **Cost Budget per Run (USD)**: the same rule for money. Each call is priced from the providers' published prices, and once the total reaches the budget the next call doesn't start and the run fails with "Cost budget exceeded". Keep some margin: the call that crosses the budget still finishes, and costs are estimates of the standard rate. Models without a known price (Azure OpenAI deployments, OpenAI-compatible local servers, models missing from `backend/shared/services/llm_providers/pricing.py`) can't be used with a cost budget, neither as the main model nor as the fallback; set a token budget for them. Ollama models cost nothing.

Both budgets apply to one agent run, so in a workflow each step has its own; to limit the whole workflow, see "Cost Budget for a Whole Workflow" below. Calls made before a run paused for a tool approval count.

In config these are `fallback_model: {"llm_provider": "...", "model_name": "..."}`, `max_total_tokens` and `max_cost_usd`. A workflow node's config can set any of them to override the agent's for that step, as it can for `model_name`. Whoever starts a run can choose its model (`model_override`), but can't change the budgets.

### ✋ Approval Steps in Workflows
To have a person check a workflow before it goes on, open the workflow, click **Add Node**, choose **Approval step**, connect it and save. Click the step to set instructions for the reviewer, how long it waits, and what a rejection does: stop the workflow (default) or continue, so that edges can route on `approval.decision`. When a run reaches the step it shows **awaiting_approval**, and the request appears on the **Approvals** page with the data it covers. Reviewers see the number of waiting requests on the **Approvals** icon in the navigation bar. Details: [CONFIGURATION.md](CONFIGURATION.md#approval-steps-in-workflows).

### 📝 Input Steps in Workflows
To have a person add or edit something halfway through a workflow, choose **Input step** under **Add Node** and list its fields: short or long text, a number, yes or no, or a choice from a list. When a run reaches the step, someone with permission to approve clicks **Answer** on the **Approvals** page, fills in the form, and the run continues with the answers.

To let them edit what the step before produced, name a field after that value: `content` for an agent's answer, `message` for the message the workflow started with. The form then starts with the current text. Declining works like a rejection. Details: [CONFIGURATION.md](CONFIGURATION.md#input-steps-in-workflows).

### 💵 Cost Budget for a Whole Workflow
To limit what one run of a workflow can spend, open the workflow, click **Edit Info** and set **Cost budget per run (USD)** (`max_cost_usd` on the workflow in the API; `null` removes it). All agent steps share it, on top of any budget of their own:

- Once the run's total reaches the budget, the next model call doesn't start and the whole run fails with "Workflow cost budget exceeded". Steps without a model still run, so a run whose last model call reaches the budget completes.
- Calls already running finish, so a run can end over budget, by up to one call for each step running in parallel. Keep some margin.
- What a run spent before it paused for an approval counts when it continues. It then follows the workflow's current budget, so raising the budget lets a paused run go further.
- Every agent step needs a model with a known price, and so does its fallback model. Otherwise the run is refused before it starts; **Validate** shows which step is the problem.

### 🧠 Memory
Agents remember earlier conversations in the same session. Open an agent and choose the **Memory** tab to see what it has stored. Users who can manage agents can delete a single memory or **Clear all**. To stop an agent storing memories, turn off **Context Memory Enabled** on the **Configuration** tab. See [MEMORY.md](MEMORY.md).

### 🧾 Structured Output
To get data instead of prose, paste a JSON Schema into **Output schema** on the agent's **Prompt Engineering** tab. The root must be `"type": "object"`. The agent then answers with JSON that matches it:

- The schema goes to the model provider's own structured output mode: `response_format` for OpenAI and Azure OpenAI, `output_config.format` for Anthropic, `response_json_schema` for Gemini, and `format` for Ollama. It is also described in the system prompt, for OpenAI-compatible servers that ignore the mode.
- The answer is checked against the schema. If it doesn't match, the model is asked once more; if the second answer doesn't match either, the run fails rather than pass bad data on.
- The run result has the parsed value under `structured` (as well as the text under `content`), so the next workflow step can use its fields.
- For OpenAI's strict mode, list every property in `required` and set `"additionalProperties": false` on every object; other schemas are sent non-strict. Anthropic needs closed objects, so objects that don't say are sent with `"additionalProperties": false`.
- The schema replaces the Standard Agent Communication Protocol envelope for that agent.
- A workflow node's `output_schema` (set through the API) works the same way and wins over the agent's. A node schema that isn't an object schema is only added to the prompt, as before.

### 🛡️ Guardrails
Every run is checked: your message before the model sees it, any documents, memories and tool results it retrieves, and the answer before it is shown. If something is unsafe the run stops with a **Blocked** notice saying which check stopped it. The **Guardrails** line under an answer in the test chat, and in a workflow's test view and run history, opens into every check of that run and what it decided. Guardrails can't be turned off, but an agent can relax PII handling or add blocked topics. See [GUARDRAILS.md](GUARDRAILS.md).

---

## 3. Knowledge Base (RAG)

Give your agents access to custom data (PDFs, websites) using Retrieval-Augmented Generation (RAG).

### 📥 Adding Sources
1. Go to the **Knowledge Base** workspace.
2. **Websites**:
   - Click the **Website** tab.
   - Enter a name and URL (e.g., "Company Docs", `https://docs.example.com`).
   - Click **Add Source**.
3. **PDFs**:
   - Click the **PDF** tab.
   - Drag and drop a PDF file.
   - Click **Upload**.

The system will automatically scrape, chunk, and embed the content.

### 🔗 Assigning Sources to Agents
By default, an agent with RAG enabled searches **all** your sources. To restrict access:
1. Go to the **Agents** workspace and select an agent.
2. Click the **Knowledge Base** tab (book icon).
3. Check the specific sources this agent should access.
4. Unchecked sources will be ignored during that agent's execution.

---

## 4. Building Workflows

Orchestrate multiple agents to solve complex problems.

![Workflow Orchestration](diagrams/flow-workflow-orchestration.png)

1. Navigate to the **Chains** workspace.
2. Click **+ New Chain**.
3. **Visual Editor**:
   - Drag **Agent Nodes** from the sidebar onto the canvas.
   - Select an agent for each node.
   - Connect nodes by dragging wires between handles.
4. **Logic**:
   - Use **Router Nodes** for conditional logic (e.g., "If sentiment is negative, route to Support Agent").
   - Use **Parallel Nodes** to run agents simultaneously.
5. **Testing**:
   - Click the **Play** button.
   - Enter an initial input.
   - Watch the execution flow in real-time.

### ♻️ Restoring Deleted Workflows and Agents
Deleting keeps the runs, and you can undo it. Choose **Deleted** at the top of the Workflows or Agents page:

- **View runs** shows the past runs of a deleted workflow and what each step did.
- **Restore** brings a workflow or agent back as it was. If a workflow uses agents that are deleted too, you are asked to restore them with it. An agent whose name is taken by now gets "(restored)" added to its name.

Restoring needs the same rights as deleting. A workflow that was active is active again.

---

## 5. API Usage

Execute workflows programmatically from your own applications.

### 🔑 API key
1. Open the workflow and click **Use as API**.
2. On the **API Key** tab, enter a name, click **Generate Key** and copy it; it is shown only once.

The key acts with your permissions. It can start workflows and read the status and results of runs you started; other endpoints need a user token, which the **JWT Token** tab of the same dialog generates from your email and password (see [API.md](../API.md)).

### 🚀 Triggering a Workflow
**Endpoint**: `POST /api/v1/chains/{chain_id}/execute`

```bash
curl -X POST http://localhost:8001/api/v1/chains/<YOUR_CHAIN_ID>/execute \
  -H "X-API-Key: <YOUR_API_KEY>" \
  -H "Content-Type: application/json" \
  -d '{
    "input_data": {
      "message": "Analyze this quarterly report..."
    }
  }'
```

The response (`202 Accepted`) has the execution `id`.

### 📡 Polling Status
**Endpoint**: `GET /api/v1/chains/executions/{execution_id}/status`, with the same API key:

```bash
curl http://localhost:8001/api/v1/chains/executions/<EXECUTION_ID>/status \
  -H "X-API-Key: <YOUR_API_KEY>"
```

The result is at `GET /api/v1/chains/executions/{execution_id}` (add `?view=simple` for just the output).

Status ends as `completed`, `failed`, `cancelled` or `blocked` (stopped by a guardrail). More in [workflow_usage.md](workflow_usage.md).

---

_Need more help? Check the [README](../README.md) for deployment instructions._
