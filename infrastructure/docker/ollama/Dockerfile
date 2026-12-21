FROM ollama/ollama:0.40.21@sha256:8079c3b9ed3c128e1eb2f5f59157f5ad895b7050eb8a9fcd4c06f496b282c3fd

# Basic metadata
LABEL org.opencontainers.image.source=https://github.com/sathisha/multi-agent-orchestrator
LABEL org.opencontainers.image.description="Ollama with auto-model-pulling for Multi-Agent Orchestrator"

# Copy entrypoint script
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

# Expose port
EXPOSE 11434

ENTRYPOINT ["/entrypoint.sh"]
