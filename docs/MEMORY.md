# Agent memory

Agents remember earlier conversations through semantic memory: each exchange is embedded and stored per agent, and the most relevant memories are recalled on the next run.

## Status

| Part | Status |
|---|---|
| Recall and store during agent runs | Works. Runs with memory on (the default) and a `session_id` store the exchange after the output guardrail passes. The agent page's **Context Memory Enabled** switch (`config.capabilities.context_memory_enabled`) turns it off; `config.memory_enabled`, if set, wins. |
| Guardrails | Recalled memories are untrusted data: each one is screened by the `context` guardrail stage and dropped if it fails. See [GUARDRAILS.md](GUARDRAILS.md). |
| API | See [API](#api) below. |
| Management UI | The **Memory** tab on an agent's page lists its memories (newest first, filter by type) and, for users with `agent.manage`, deletes one memory or clears them all. |

## How it works

- `backend/shared/services/memory_manager.py` stores vectors in ChromaDB (embedded client, files under `MEMORY_VECTOR_DB_PATH`) and metadata in PostgreSQL.
- `AgentExecutorService` asks for the closest memories to the (screened) user message, adds them to the system prompt inside an untrusted-data block, and stores the new exchange at the end of the run.
- Each agent has one Chroma collection, `agent_<agent_id>`. Memories stored before multi-tenancy was removed are in `tenant_<t>_agent_<agent_id>`; the backend renames that collection the first time the agent uses memory, or you can rename them all at once with `scripts/migrate_memory_collections.py` (see [UPGRADING.md](UPGRADING.md)).
- Deleting an agent keeps its memories; they are not used unless the agent is restored. Clear them first if they should be erased, or afterwards with `DELETE /{agent_id}/memories`.
- Deleting a memory removes its vector first and then its database row. If the vector store can't be reached, the API answers 503 and nothing is deleted, so a deleted memory can never still be recalled.

## API

All under `/api/v1/agents`. Reading needs `agent.view`, deleting needs `agent.manage` (see [ACCESS_CONTROL.md](ACCESS_CONTROL.md)).

| Route | What it does |
|---|---|
| `GET /{agent_id}/memories?limit=&offset=&memory_type=&session_id=` | `{items, total, limit, offset}`, newest first. `limit` is 1 to 200 (default 50). |
| `POST /{agent_id}/memories` | Store a memory row (needs `agent.execute`). Not embedded, so it isn't recalled by semantic search. |
| `GET /memories/{memory_id}` | One memory; counts as an access. |
| `DELETE /{agent_id}/memories/{memory_id}` | Delete one memory (204, or 404). |
| `DELETE /{agent_id}/memories` | Delete all of the agent's memories and its Chroma collection. Returns `{deleted}`. |

## Embeddings

| Variable | Default | Notes |
|---|---|---|
| `MEMORY_EMBEDDING_PROVIDER` | `ollama` | `ollama`, `openai` or `local` |
| `MEMORY_EMBEDDING_MODEL` | `nomic-embed-text` | For `openai`, for example `text-embedding-3-small` |
| `OLLAMA_BASE_URL` | `http://ollama:11434` | Used by the `ollama` provider |
| `OPENAI_API_KEY` | | Needed for the `openai` provider |
| `MEMORY_VECTOR_DB_PATH` | `./data/chroma` | `/app/data/chroma` in Docker, on the `chroma_data` volume |

`local` uses SentenceTransformers, which is not installed by default. Build the backend image with the `local-embeddings` extra (`docker compose build --build-arg EXTRAS=local-embeddings backend`) to use it. It pulls in PyTorch, so the image grows by several GB.

Changing the provider or model changes the vector size, so memories stored with the old model can't be searched with the new one. Pick one before storing anything you want to keep.
