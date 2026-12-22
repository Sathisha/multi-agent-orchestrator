# Third-Party Notices

This deployment package includes the following third-party software components:

## Ollama

- **Source**: https://github.com/ollama/ollama
- **License**: MIT License
- **Copyright**: Copyright (c) Ollama
- **Usage**: We extend the official `ollama/ollama:0.40.21` Docker image with a custom entrypoint script to auto-pull recommended models.
- **License File**: See `LICENSES/OLLAMA-LICENSE`

## LLM Models (Auto-Downloaded)

Ollama downloads the following models on first startup:

### nomic-embed-text
- **Purpose**: Text embeddings for vector database
- **License**: Apache License 2.0
- **Size**: ~274MB
- **Source**: https://ollama.com/library/nomic-embed-text
- **License URL**: https://www.apache.org/licenses/LICENSE-2.0

### llama3.2
- **Purpose**: Default general-purpose local LLM (3B)
- **License**: Llama 3.2 Community License Agreement (Meta)
- **Size**: ~2.0GB
- **Source**: https://ollama.com/library/llama3.2
- **License URL**: https://www.llama.com/llama3_2/license/
- **Notes**: Commercial use is allowed with conditions, including the Acceptable Use Policy and a "Built with Llama" notice.

### llama-guard3:1b
- **Purpose**: Guardrail classifier for agent inputs and outputs (`GUARDRAILS_CLASSIFIER=llama_guard`)
- **License**: Llama 3.2 Community License Agreement (Meta)
- **Size**: ~1.6GB
- **Source**: https://ollama.com/library/llama-guard3
- **License URL**: https://www.llama.com/llama3_2/license/
- **Notes**: Pulled on Ollama start by both the development `docker-compose.yml` and the published Ollama image, unless another guardrail classifier is configured.

## Optional: Prompt Guard

Only with `--profile prompt-guard`:

- **Text Embeddings Inference** (`ghcr.io/huggingface/text-embeddings-inference`), Apache License 2.0, https://github.com/huggingface/text-embeddings-inference
- **Llama Prompt Guard 2** (~1.1GB for the 86M model), Llama 4 Community License (Meta), https://huggingface.co/meta-llama/Llama-Prompt-Guard-2-86M. Gated: you accept the licence with your own Hugging Face account. It includes a "Built with Llama" notice requirement.

## Important Notes on Model Licensing

> **⚠️ User Responsibility**: When you pull additional models using `ollama pull <model>`, you are responsible for reviewing and complying with each model's individual license terms.

### Model License Types

Different models on Ollama have different licenses:

- **Open Source Models** (Apache 2.0, MIT): Can be used commercially without restrictions (e.g., nomic-embed-text)
- **Meta Llama Models** (Community License Agreement): Have specific terms for commercial use, attribution requirements, and usage restrictions (e.g., llama3.2, llama-guard3)
- **Other Proprietary Models**: May have custom license agreements

### Where to Find Model Licenses

1. Visit the model page on https://ollama.com/library/<model-name>
2. Check the model's source repository (usually linked from Ollama page)
3. Review the LICENSE file in the model's repository

### Commercial Use Considerations

If you plan to use this software commercially, ensure:
- All models you use permit commercial use
- You comply with attribution requirements (e.g., Meta Llama requires "Built with Llama X" notices)
- You understand any usage limitations or restrictions

## Other Docker Images

This deployment package uses the following official Docker images, each with their own licenses:

- **PostgreSQL** (postgres:15-alpine) - PostgreSQL License (permissive)
- **Valkey** (valkey/valkey:9.2.1-alpine) - BSD 3-Clause License (Redis-compatible cache)
- **Keycloak** (keycloak/keycloak:22.0) - Apache License 2.0
- **Kong** (kong:3.4) - Apache License 2.0
- **Prometheus** (prom/prometheus:v2.47.0) - Apache License 2.0
- **Apache Superset** (apache/superset:3.0.0) - Apache License 2.0
- **Fluentd** (fluent/fluentd:v1.16-debian-1) - Apache License 2.0
- **nginx** (nginx:alpine) - 2-clause BSD License

## Attribution

This project incorporates or extends the following open-source projects:
- Ollama - https://github.com/ollama/ollama (MIT)

We are grateful to the open-source community for these excellent tools.

---

**Last Updated**: 2026-01-06
