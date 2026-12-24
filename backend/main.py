"""Main FastAPI application entry point for AI Agent Framework."""

import logging
import uvicorn
from contextlib import AsyncExitStack, asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import make_asgi_app

from shared.config.settings import get_settings
from shared.logging.structured_logging import setup_structured_logging, get_logger
from shared.api import api_router
from shared.middleware.audit import AuditMiddleware
from shared.middleware.security import SecurityConfig, create_security_middleware_stack
from shared.services.monitoring import monitoring_service

# Initialize structured logging
setup_structured_logging()
# logging.basicConfig(level=logging.INFO)
logger = get_logger(__name__)

# Get settings
settings = get_settings()

# Refuse to start outside development with a placeholder or weak JWT secret.
# Raising at import also fails the entrypoint's pre-flight `import main`.
from shared.core.startup_checks import check_security_settings
check_security_settings(settings)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan event handler."""
    # Startup
    logger.info(
        f"Starting AI Agent Framework API version={settings.version} environment={settings.environment} service={settings.service_name}"
    )
    
    # OpenTelemetry (off unless TRACING_ENABLED=true)
    from shared.core.tracing import setup_tracing
    setup_tracing(settings)

    # Initialize database tables
    from shared.database.connection import init_database_on_startup
    await init_database_on_startup()
    logger.info("Database initialized")

    from shared.database.connection import AsyncSessionLocal
    from shared.services.model_retirement import log_model_retirements
    try:
        async with AsyncSessionLocal() as session:
            await log_model_retirements(session)
    except Exception as e:
        logger.warning(f"Could not check for models that are being shut down: {e}")
    
    # Start monitoring service
    await monitoring_service.start()
    logger.info("Monitoring service started")
    
    # Start agent lifecycle monitoring
    from shared.services.agent_executor import lifecycle_manager
    
    await lifecycle_manager.start_monitoring()
    logger.info("Agent lifecycle monitoring started")

    async with AsyncExitStack() as stack:
        if mcp_server is not None:
            await stack.enter_async_context(mcp_server.session_manager.run())
            logger.info("MCP server enabled at /mcp")
        yield
    
    # Shutdown
    logger.info("Shutting down AI Agent Framework API")
    
    # Stop monitoring service
    await monitoring_service.stop()
    logger.info("Monitoring service stopped")
    
    # Stop agent lifecycle monitoring
    await lifecycle_manager.stop_monitoring()
    logger.info("Agent lifecycle monitoring stopped")

    from shared.core.tracing import shutdown_tracing
    shutdown_tracing()


# Create FastAPI application
app = FastAPI(
    title="AI Agent Framework API",
    description="A comprehensive platform for creating, orchestrating, and deploying AI agents",
    version=settings.version,
    debug=settings.debug,
    lifespan=lifespan,
)

# Configure security middleware
security_config = SecurityConfig()
security_config.enable_rate_limiting = True
security_config.enable_input_validation = False
security_config.enable_security_headers = False  # Disabled to allow Swagger UI assets
security_config.enable_request_logging = True
security_config.rate_limit_per_minute = 600
security_config.rate_limit_per_hour = 10000
security_config.burst_limit = 100

# Apply security middleware stack
app = create_security_middleware_stack(app, security_config)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.api.cors_origins,
    allow_credentials=settings.api.cors_credentials,
    allow_methods=settings.api.cors_methods,
    allow_headers=settings.api.cors_headers,
)

# Add audit middleware
app.add_middleware(AuditMiddleware)

# Include API routers
app.include_router(api_router, prefix="/api/v1")

# MCP server: agents and chains as MCP tools (off unless MCP_SERVER_ENABLED=true).
# Not an OpenAPI route; it authenticates with API keys itself.
mcp_server = None
if settings.mcp.server_enabled:
    from shared.services.mcp_server import create_app as create_mcp_app

    mcp_asgi_app, mcp_server = create_mcp_app(settings.version)
    app.mount("/mcp", mcp_asgi_app)


# Add Prometheus metrics endpoint (use monitoring service metrics)
@app.get("/metrics")
async def get_prometheus_metrics():
    """Get Prometheus metrics"""
    from fastapi import Response
    metrics_data = monitoring_service.get_metrics_data()
    return Response(content=metrics_data, media_type="text/plain")


@app.get("/")
async def root():
    """Root endpoint for health check."""
    return {
        "message": "AI Agent Framework API",
        "version": settings.version,
        "environment": settings.environment,
        "status": "healthy"
    }


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": settings.service_name,
        "version": settings.version,
        "environment": settings.environment
    }


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.api.host,
        port=settings.api.port,
        reload=settings.api.reload,
        workers=settings.api.workers if not settings.api.reload else 1,
        log_config=None,  # Use our custom logging configuration
    )