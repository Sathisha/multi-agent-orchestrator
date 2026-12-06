# Agent memory

Agents remember earlier conversations through semantic memory: each exchange is embedded and stored per agent, and the most relevant memories are recalled on the next run.

## Status

| Part | Status |
|---|---|
| Recall and store during agent runs | Works. Runs with `memory_enabled` (the default) and a `session_id` store the exchange after the output guardrail passes. |
| Guardrails | Recalled memories are untrusted data: each one is screened by the `context` guardrail stage and dropped if it fails. See [GUARDRAILS.md](GUARDRAILS.md). |
| API | `POST /api/v1/agents/{agent_id}/memories`, `GET /api/v1/agents/{agent_id}/memories`, `GET /api/v1/agents/memories/{memory_id}`. |
| Management UI | Not built yet. There is no screen to browse or delete memories. |

## How it works

- `backend/shared/services/memory_manager.py` stores vectors in ChromaDB (embedded client, files under `MEMORY_VECTOR_DB_PATH`) and metadata in PostgreSQL.
- `AgentExecutorService` asks for the closest memories to the (screened) user message, adds them to the system prompt inside an untrusted-data block, and stores the new exchange at the end of the run.
- Chroma collections are still named `tenant_<id>_agent_<agent_id>`, a leftover of the removed multi-tenancy. A one-off rename to `agent_<agent_id>` is planned together with removing `tenant_id` from the memory manager, so existing memories are kept.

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
