# AI Agent Framework - Simplified Makefile
# Essential commands for building, deploying, and testing

# ============================================================================
# VARIABLES
# ============================================================================
GITHUB_REPOSITORY_OWNER ?= sathisha

# Docker Compose v2 plugin. Override with `make COMPOSE=docker-compose ...` for v1.
COMPOSE ?= docker compose

# Recipes here must work in both cmd.exe (GNU make on Windows) and sh: no
# PowerShell, no `if exist`, no single-quoted arguments.

.PHONY: help build deploy stop clean pull update test test-quick test-unit test-tools test-e2e lint \
	logs shell setup-tools docker-publish diagrams api-docs api-client api-docs-serve lock audit sbom soup

# ============================================================================
# HELP
# ============================================================================
help:
	@echo "AI Agent Framework - Essential Commands"
	@echo "========================================="
	@echo ""
	@echo "🏗️  Build & Deploy:"
	@echo "  build            - Build all Docker images locally"
	@echo "  deploy           - Deploy application (pull images from GHCR or build locally)"
	@echo "  stop             - Stop all running services"
	@echo "  clean            - Stop and remove all containers/volumes"
	@echo ""
	@echo "🧪 Testing:"
	@echo "  test             - Run all tests with coverage"
	@echo "  test-quick       - Run quick tests (no slow or live-model tests)"
	@echo "  test-unit        - Run backend unit tests locally (no Docker needed)"
	@echo "  test-tools       - Run tool integration tests"
	@echo "  test-e2e         - Run end-to-end tests"
	@echo "  lint             - Run ruff (backend) and ESLint (frontend)"
	@echo ""
	@echo "📚 Documentation:"
	@echo "  diagrams         - Generate PlantUML diagrams"
	@echo "  api-docs         - Export OpenAPI specification (docs/api/openapi.json)"
	@echo "  api-client       - Export the spec and regenerate the frontend's typed API client"
	@echo "  api-docs-serve   - Serve API docs locally"
	@echo ""
	@echo "🔧 Utilities:"
	@echo "  logs             - View backend logs"
	@echo "  shell            - Open shell in backend container"
	@echo ""
	@echo "🔒 Dependencies:"
	@echo "  lock             - Re-lock backend deps after editing backend/pyproject.toml"
	@echo "  audit            - Check all lock files for known vulnerabilities"
	@echo "  sbom             - Write CycloneDX SBOMs to sbom/"
	@echo "  soup             - Regenerate docs/SOUP.md from the lock files"
	@echo ""
	@echo "📦 CI/CD:"
	@echo "  docker-publish   - Build and push images to GHCR (manual trigger)"
	@echo ""

# ============================================================================
# BUILD & DEPLOY
# ============================================================================

# Build all Docker images locally
build:
	@echo "🔨 Building all Docker images..."
	@$(COMPOSE) build
	@echo "✅ Build complete!"

# Deploy application
deploy:
	@echo "🚀 Starting all services..."
	@$(COMPOSE) up -d
	@echo "✅ Deployment complete!"
	@echo ""
	@echo "📍 Access points:"
	@echo "  - Frontend:   http://localhost:3000"
	@echo "  - Backend:    http://localhost:8001"
	@echo "  - API Docs:   http://localhost:8001/docs"
	@echo "  - Superset:   http://localhost:8088 (admin/admin)"
	@echo "  - Prometheus: http://localhost:9090"
	@echo ""

# Stop all services
stop:
	@echo "🛑 Stopping all services..."
	@$(COMPOSE) down

# Clean up everything
clean:
	@echo "🧹 Cleaning up..."
	@$(COMPOSE) down -v
	@docker system prune -f
	@uv run --no-project python -c "import pathlib; [f.unlink() for f in pathlib.Path('logs').rglob('*.log')]"
	@echo "✅ Cleanup complete!"

# Pull latest images from GHCR
pull:
	@echo "🚀 Pulling latest images from GHCR..."
	@$(COMPOSE) pull
	@echo "✅ Images pulled!"

# Update to latest images and restart
update: pull
	@echo "🔄 Updating to latest images..."
	@$(COMPOSE) up -d
	@echo "✅ Update complete!"

# ============================================================================
# TESTING - Full Test Suite
# ============================================================================

# Run all tests with coverage
test:
	@echo "🧪 Running full test suite..."
	@$(COMPOSE) exec -T backend bash -c "export PYTHONPATH=/app:/app/backend && mkdir -p reports htmlcov && pytest tests/ -v --cov=shared --cov-report=html --cov-report=term-missing --junit-xml=reports/junit.xml"
	@echo ""
	@echo "✅ Tests completed!"
	@echo "📊 Coverage: htmlcov/index.html"
	@echo "📋 JUnit: reports/junit.xml"

# Quick tests (skip slow tests)
test-quick:
	@echo "🧪 Running quick tests..."
	@$(COMPOSE) exec -T backend pytest tests/ -v -m "not slow and not llm" --cov=shared --cov-report=term-missing
	@echo "✅ Quick tests completed!"

# Backend unit tests on the host (needs uv; no Docker, database or models)
test-unit:
	cd backend && uv run --frozen pytest tests/unit -q

# Lint backend (ruff) and frontend (ESLint)
lint:
	cd backend && uv run --frozen ruff check .
	cd frontend && npm run lint

# Run tool-specific tests
test-tools:
	@echo "🧪 Running tool integration tests..."
	@$(COMPOSE) exec -T backend bash -c "export PYTHONPATH=/app:/app/backend && pytest tests/integration/test_tool_execution.py tests/integration/test_agent_with_tools.py -v"
	@echo "✅ Tool tests completed!"

# Run end-to-end tests
test-e2e:
	@echo "🧪 Running end-to-end tests..."
	@$(COMPOSE) exec -T backend bash -c "export PYTHONPATH=/app:/app/backend && pytest tests/e2e/ -v"
	@echo "✅ E2E tests completed!"

# ============================================================================
# DOCUMENTATION
# ============================================================================

# Generate PlantUML diagrams
diagrams:
	@echo "📊 Generating PlantUML diagrams..."
	docker run --rm -v "$(CURDIR)/docs/diagrams:/data" plantuml/plantuml:latest -tpng "/data/*.puml"
	@echo "✅ Diagrams generated in docs/diagrams/"

# ============================================================================
# API DOCUMENTATION
# ============================================================================

# Export OpenAPI specification (no running stack needed: it imports the app)
api-docs:
	cd backend && uv run --frozen python ../scripts/api/export_openapi.py

# Regenerate frontend/src/api/generated/schema.ts from the spec. CI fails when
# either file is stale, so run this after changing any route or schema.
api-client: api-docs
	cd frontend && npm run gen:api

# Serve API docs locally
api-docs-serve:
	@echo "📚 Starting local documentation server..."
	@echo "📍 Open http://localhost:8080 in your browser"
	@echo "📍 Swagger UI: http://localhost:8080/api/swagger-ui.html"
	@cd docs && python -m http.server 8080

# ============================================================================
# CI/CD - Docker Publishing
# ============================================================================

# Manually trigger Docker image build and push to GHCR
# Note: normally done by GitHub Actions on every push to master (docker-publish.yml)
docker-publish:
	@echo "📦 Building Docker images for publishing..."
	@docker build -t ghcr.io/$(GITHUB_REPOSITORY_OWNER)/multi-agent-orchestrator-backend:latest ./backend
	@docker build -t ghcr.io/$(GITHUB_REPOSITORY_OWNER)/multi-agent-orchestrator-frontend:latest ./frontend
	@echo "📤 Pushing images to GitHub Container Registry..."
	@docker push ghcr.io/$(GITHUB_REPOSITORY_OWNER)/multi-agent-orchestrator-backend:latest
	@docker push ghcr.io/$(GITHUB_REPOSITORY_OWNER)/multi-agent-orchestrator-frontend:latest
	@echo "✅ Images published!"

# ============================================================================
# UTILITIES
# ============================================================================

# View backend logs
logs:
	@$(COMPOSE) logs -f backend

# Open shell in backend container
shell:
	@$(COMPOSE) exec backend /bin/bash
# Register built-in tools (web search, Wikipedia, etc.)
setup-tools:
	@echo "🔧 Registering built-in tools..."
	@$(COMPOSE) exec -T backend bash -c "export PYTHONPATH=/app && python scripts/register_builtin_tools.py"
	@echo "✅ Tools registered! Use 'curl http://localhost:8001/api/v1/tools' to see them"

# ============================================================================
# DEPENDENCIES (lock files, audits, SBOMs)
# ============================================================================
# Python deps are declared in backend/pyproject.toml and locked in backend/uv.lock,
# which the Docker images install from directly (`uv sync --frozen`).
lock:
	cd backend && uv lock

audit:
	@scripts/deps/audit.sh

sbom:
	@scripts/deps/sbom.sh sbom

soup:
	cd backend && uv run --frozen --no-dev python ../scripts/deps/soup_register.py
