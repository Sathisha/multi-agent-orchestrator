# Multi-stage Dockerfile for optimized builds
FROM python:3.13-slim@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534 as base

# Set working directory
WORKDIR /app

# Install system dependencies (this layer rarely changes)
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    postgresql-client \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# Dependencies layer - only rebuilds when pyproject.toml or uv.lock change
FROM base as dependencies

# uv.lock pins every package, direct and transitive, by version and sha256 hash.
# --frozen installs exactly that and fails if the lock is out of date.
# EXTRAS=local-embeddings adds sentence-transformers and PyTorch (several GB),
# needed only when MEMORY_EMBEDDING_PROVIDER=local. The default image leaves it out.
ARG EXTRAS=""
ENV UV_PROJECT_ENVIRONMENT=/usr/local \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv==0.13.13 && \
    uv sync --frozen --no-dev --no-install-project --inexact --no-cache \
        ${EXTRAS:+--extra "$EXTRAS"} && \
    pip uninstall -y uv && \
    pip check

# Application layer - rebuilds when code changes
FROM dependencies as application

# Copy application code
COPY . .

# Non-root user the application runs as. The entrypoint starts as root only to
# fix ownership of the data volumes (older installs created them as root), then
# drops to this user with setpriv before running migrations or the server.
RUN useradd --uid 1000 --create-home --shell /bin/bash app \
    && mkdir -p /app/data/chroma /app/logs \
    && chown -R app:app /app

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \
    CMD python -c "import httpx; httpx.get('http://localhost:8000/health', timeout=5.0)" || exit 1

# Create startup script that initializes database then runs the application
COPY docker-entrypoint.sh /usr/local/bin/
RUN sed -i 's/\r$//' /usr/local/bin/docker-entrypoint.sh && \
    chmod +x /usr/local/bin/docker-entrypoint.sh

# Run the application with database initialization
ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
CMD ["python", "main.py"]