FROM ollama/ollama:0.40.25@sha256:d77166071334b4e4f1047054cbf9492e444b2d34dcd4b4dea571ef3aeeed896d

# Basic metadata
LABEL org.opencontainers.image.source=https://github.com/sathisha/multi-agent-orchestrator
LABEL org.opencontainers.image.description="Ollama with auto-model-pulling for Multi-Agent Orchestrator"

# Copy entrypoint script
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

# Expose port
EXPOSE 11434

ENTRYPOINT ["/entrypoint.sh"]
