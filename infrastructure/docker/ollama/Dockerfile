FROM ollama/ollama:0.40.24@sha256:f9a92abdf334d4b28a0f4549ba42b155382ed8cfb154e9a88411daa61fad8c60

# Basic metadata
LABEL org.opencontainers.image.source=https://github.com/sathisha/multi-agent-orchestrator
LABEL org.opencontainers.image.description="Ollama with auto-model-pulling for Multi-Agent Orchestrator"

# Copy entrypoint script
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

# Expose port
EXPOSE 11434

ENTRYPOINT ["/entrypoint.sh"]
