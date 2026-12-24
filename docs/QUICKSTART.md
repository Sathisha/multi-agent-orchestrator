# Quickstart: your first agent in about 5 minutes

This gets you from `git clone` to a working agent on a local Ollama model, with no paid API key. Timings assume a reasonable internet connection: the first start downloads about 4 GB of models.

You need Docker Desktop or Docker Engine with Compose v2, and about 16 GB of RAM. A GPU is optional.

## 1. Clone and configure

```bash
git clone https://github.com/Sathisha/multi-agent-orchestrator.git
cd multi-agent-orchestrator
cp .env.example .env
```

Open `.env` and fill in three secrets. Use a different output of `openssl rand -hex 32` for each:

```dotenv
POSTGRES_PASSWORD=<output of openssl rand -hex 32>
SECURITY_SECRET_KEY=<another output>
TOOL_RUNNER_TOKEN=<another output>
```

Optionally set `SEED_ADMIN_PASSWORD` (12 characters or more) to choose the first admin's password. Leave it empty and a random one is generated for you in step 2.

**No NVIDIA GPU?** Add these two lines to `.env` as well, or the containers won't start (needs Compose 2.24 or later, check with `docker compose version`):

```dotenv
COMPOSE_PATH_SEPARATOR=:
COMPOSE_FILE=docker-compose.yml:docker-compose.cpu.yml
```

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

## 6. Run a workflow (optional)

A workflow chains several agents. This script creates one in which three agents review a proposal at the same time and a fourth sums up, runs it and prints the answers:

```bash
pip install requests
export MAO_PASSWORD='<your password>'     # PowerShell: $env:MAO_PASSWORD = '<your password>'
python docs/examples/review_panel.py "Move our weekly newsletter to a daily one"
```

Open **Workflows > Review panel** to see it in the editor. [More examples](examples/README.md) show routing, human approval and a cost budget.

## Troubleshooting

- **Every run is blocked by guardrails**: the guardrail model is still downloading. Check `docker compose logs ollama` and try again once it says "Ready to serve".
- **`docker compose up` stops with "Set POSTGRES_PASSWORD in .env"**: fill it in as in step 1. If you started the stack before with another password, see [UPGRADING.md](UPGRADING.md#set-the-database-password).
- **`docker compose up` stops with "Set SECURITY_SECRET_KEY in .env"**, or the backend exits with "Refusing to start": the key is missing, a placeholder, or shorter than 32 characters.
- **Lost the generated admin password**: run `docker compose exec backend python -m shared.cli.create_superuser --email you@example.com --password '<password>'` to make a new admin.

## Where to go next

- [User Guide](USER_GUIDE.md): cloud models, tools, knowledge base (RAG), memory, workflows.
- [Workflow examples](examples/README.md): routing, parallel steps, human approval, each with a script.
- [Workflow Usage](workflow_usage.md): chain agents into a workflow and call it through the API.
- [Tools Quickstart](TOOLS_QUICKSTART.md) and [MCP servers](MCP_SERVERS.md): give agents tools.
- [Configuration](CONFIGURATION.md): every environment variable.
