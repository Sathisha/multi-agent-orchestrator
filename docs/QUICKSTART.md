# Quickstart: your first agent in about 5 minutes

This gets you from `git clone` to a working agent on a local Ollama model, with no paid API key. Timings assume a reasonable internet connection: the first start downloads about 4 GB of models.

You need Docker Desktop or Docker Engine with Compose v2, and about 16 GB of RAM. A GPU is optional.

## 1. Clone and configure

```bash
git clone https://github.com/Sathisha/multi-agent-orchestrator.git
cd multi-agent-orchestrator
cp .env.example .env
```

Open `.env` and fill in two secrets. Each needs at least 32 characters; `openssl rand -hex 32` makes a good one:

```dotenv
SECURITY_SECRET_KEY=<output of openssl rand -hex 32>
TOOL_RUNNER_TOKEN=<another output of openssl rand -hex 32>
```

Optionally set `SEED_ADMIN_PASSWORD` (12 characters or more) to choose the first admin's password. Leave it empty and a random one is generated for you in step 2.

**No NVIDIA GPU?** Delete the two `deploy.resources.reservations.devices` blocks in `docker-compose.yml` (under `backend` and `ollama`), or the containers won't start.

## 2. Start the stack

```bash
docker compose up -d --build
```

The first start builds the images and pulls three Ollama models: `llama-guard3:1b` (the guardrail classifier every run goes through), `nomic-embed-text` (embeddings) and `llama3.2` (the chat model). Follow progress with:

```bash
docker compose logs -f ollama     # wait for "Models pulled. Ready to serve."
```

If you left `SEED_ADMIN_PASSWORD` empty, read the generated admin password from the backend log. It is printed only once:

```bash
docker compose logs backend | grep -A1 "generated password"
```

## 3. Sign in

Open http://localhost:3000 and sign in as `admin@example.com` with that password. Change it from the user menu.

## 4. Import the local model

1. Click **LLM Models** in the left bar.
2. Under **Discovered Ollama Models**, click **Import** next to `llama3.2`.

Optionally click the flask icon on the new model card and send a test prompt.

## 5. Create an agent and run a prompt

1. Click **Agents**, then the **+** (Create New Agent) button.
2. Give it a name, for example "Helper", and pick `llama3.2` as the **LLM Model**.
3. Write a short **System Prompt**, for example: `You are a concise assistant. Answer in three sentences or fewer.`
4. Click **Create Agent**, open the new agent, and go to the **Chat & Test** tab.
5. Ask it something, for example `What is a multi-agent system?`

The first answer can take a little longer while Ollama loads the model into memory.

## Troubleshooting

- **Every run is blocked by guardrails**: the guardrail model is still downloading. Check `docker compose logs ollama` and try again once it says "Ready to serve".
- **`docker compose up` stops with "Set SECURITY_SECRET_KEY in .env"**, or the backend exits with "Refusing to start": the key is missing, a placeholder, or shorter than 32 characters.
- **Lost the generated admin password**: run `docker compose exec backend python -m shared.cli.create_superuser --email you@example.com --password '<password>'` to make a new admin.

## Where to go next

- [User Guide](USER_GUIDE.md): cloud models, tools, knowledge base (RAG), memory, workflows.
- [Workflow Usage](workflow_usage.md): chain agents into a workflow and call it through the API.
- [Tools Quickstart](TOOLS_QUICKSTART.md) and [MCP servers](MCP_SERVERS.md): give agents tools.
- [Configuration](CONFIGURATION.md): every environment variable.
