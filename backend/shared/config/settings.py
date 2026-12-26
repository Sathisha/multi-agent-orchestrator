"""Application configuration management using Pydantic Settings."""

import base64
import binascii
import os
from email.utils import parseaddr
from typing import List, Literal, Optional
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    """Database configuration settings."""
    
    url: str = Field(
        default="postgresql://postgres:postgres@localhost:5432/ai_agent_framework",
        description="Database connection URL"
    )
    async_url: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/ai_agent_framework",
        description="Async database connection URL"
    )
    echo: bool = Field(default=False, description="Enable SQL query logging")
    pool_size: int = Field(default=10, description="Connection pool size")
    max_overflow: int = Field(default=20, description="Maximum pool overflow")
    
    model_config = SettingsConfigDict(env_prefix="DATABASE_")


class RedisSettings(BaseSettings):
    """Redis configuration settings."""
    
    url: str = Field(
        default="redis://localhost:6379/0",
        description="Redis connection URL"
    )
    max_connections: int = Field(default=10, description="Maximum Redis connections")
    
    model_config = SettingsConfigDict(env_prefix="REDIS_")


DEFAULT_SECRET_KEY_PLACEHOLDER = "your-secret-key-change-in-production"


class SecuritySettings(BaseSettings):
    """Security and authentication settings."""
    
    secret_key: str = Field(
        default=DEFAULT_SECRET_KEY_PLACEHOLDER,
        description="Secret key for JWT signing (required outside development)"
    )
    algorithm: str = Field(default="HS256", description="JWT algorithm")
    access_token_expire_minutes: int = Field(
        default=30, description="Access token expiration in minutes"
    )
    allow_self_registration: bool = Field(
        default=False,
        description=(
            "Let anyone create an account with POST /auth/register. Off by "
            "default: admins create users with POST /auth/users."
        ),
    )
    encryption_key: Optional[str] = Field(
        default=None,
        description=(
            "Key for encrypting stored provider credentials (LLM API keys). "
            "If unset, a key is derived from secret_key."
        ),
    )
    
    # Keycloak settings
    keycloak_server_url: Optional[str] = Field(
        default=None, description="Keycloak server URL"
    )
    keycloak_realm: str = Field(default="ai-agent-framework", description="Keycloak realm")
    keycloak_client_id: str = Field(default="ai-agent-framework", description="Keycloak client ID")
    keycloak_client_secret: Optional[str] = Field(
        default=None, description="Keycloak client secret"
    )
    
    @field_validator("secret_key", mode="before")
    @classmethod
    def _empty_secret_means_unset(cls, value):
        # `SECURITY_SECRET_KEY=` in a copied .env.example means "not set". In
        # development the placeholder is used with a warning; elsewhere
        # shared.core.startup_checks refuses to start.
        if value is None or (isinstance(value, str) and not value.strip()):
            return DEFAULT_SECRET_KEY_PLACEHOLDER
        return value

    model_config = SettingsConfigDict(env_prefix="SECURITY_")


class LoggingSettings(BaseSettings):
    """Logging configuration settings."""
    
    level: str = Field(default="INFO", description="Log level")
    format: str = Field(default="json", description="Log format (json or console)")
    
    model_config = SettingsConfigDict(env_prefix="LOG_")


class APISettings(BaseSettings):
    """API server configuration settings."""
    
    host: str = Field(default="0.0.0.0", description="API server host")
    port: int = Field(default=8000, description="API server port")
    reload: bool = Field(default=False, description="Enable auto-reload in development")
    workers: int = Field(default=1, description="Number of worker processes")
    
    # CORS settings
    cors_origins: list[str] = Field(
        default=["http://localhost:3000"], description="Allowed CORS origins"
    )
    cors_credentials: bool = Field(default=True, description="Allow CORS credentials")
    cors_methods: list[str] = Field(
        default=["GET", "POST", "PUT", "DELETE"], description="Allowed CORS methods"
    )
    cors_headers: list[str] = Field(
        default=["*"], description="Allowed CORS headers"
    )
    
    model_config = SettingsConfigDict(env_prefix="API_")


class MemorySettings(BaseSettings):
    """Memory system configuration settings."""
    
    embedding_provider: str = Field(
        default="ollama",
        description="Embedding provider to use (openai, ollama, or local)"
    )
    embedding_model: str = Field(
        default="nomic-embed-text",
        description="Embedding model name"
    )
    openai_api_key: Optional[str] = Field(
        default=None,
        description="OpenAI API key for embeddings (uses OPENAI_API_KEY env if not set)"
    )
    ollama_base_url: str = Field(
        default="http://ollama:11434",
        description="Base URL for Ollama API"
    )
    vector_db_path: str = Field(
        default="./data/chroma",
        description="Path to vector database storage"
    )
    
    model_config = SettingsConfigDict(env_prefix="MEMORY_")



class LLMSettings(BaseSettings):
    """LLM configuration settings."""
    
    rate_limit_per_minute: int = Field(
        default=60,
        description="Maximum number of LLM calls per minute"
    )
    
    model_config = SettingsConfigDict(env_prefix="LLM_")


class GuardrailsSettings(BaseSettings):
    """Guardrails configuration.

    Guardrails are mandatory for every agent run. They fail closed: if the
    configured classifier cannot be reached, the run is blocked.
    """

    classifier: str = Field(
        default="llama_guard",
        description="Safety classifier: llama_guard (Ollama), openai_moderation, or none",
    )
    allow_rules_only: bool = Field(
        default=False,
        description="Must be true to run with classifier=none (rule pre-filter only). For local development.",
    )
    llama_guard_model: str = Field(default="llama-guard3:1b", description="Ollama model tag for Llama Guard")
    ollama_base_url: Optional[str] = Field(
        default=None,
        description="Ollama URL for the classifier (falls back to OLLAMA_BASE_URL, then http://ollama:11434)",
    )
    openai_api_key: Optional[str] = Field(
        default=None,
        description="API key for the OpenAI moderation endpoint (falls back to OPENAI_API_KEY)",
    )
    openai_moderation_model: str = Field(default="omni-moderation-latest")
    openai_base_url: str = Field(default="https://api.openai.com/v1")
    injection_classifier: str = Field(
        default="none",
        description="Prompt-injection classifier for retrieved documents, memories and tool results: "
        "prompt_guard or none (rule pre-filter only)",
    )
    prompt_guard_url: str = Field(
        default="http://prompt-guard:80",
        description="Text Embeddings Inference server that serves Llama Prompt Guard 2",
    )
    prompt_guard_threshold: float = Field(
        default=0.5, gt=0, le=1, description="Malicious score from which a text counts as prompt injection"
    )
    timeout_seconds: float = Field(default=15.0, description="Per-check classifier timeout")
    pii_mode: str = Field(default="redact", description="Default PII handling: redact, block or allow")
    policy_version: str = Field(default="2026-12-06.1", description="Recorded with every guardrail decision")

    model_config = SettingsConfigDict(env_prefix="GUARDRAILS_")


class AgentRuntimeSettings(BaseSettings):
    """Agent runtime settings.

    Agents call tools through the provider's own tool calling (OpenAI, Azure
    OpenAI, Anthropic, Google Gemini, Ollama). A run of an agent with tools on
    any other provider, or on a model that rejects tools, fails.
    """

    max_steps: int = Field(default=5, ge=1, le=20, description="Model calls per run before tools are switched off")
    max_tool_calls: int = Field(default=10, ge=1, le=50, description="Tool executions per run")

    model_config = SettingsConfigDict(env_prefix="AGENT_RUNTIME_")


class ToolApprovalSettings(BaseSettings):
    """Human approval for tools marked requires_approval.

    A run that calls such a tool pauses until a user with tool.approve
    decides. Calls nobody decides on within timeout_hours are treated as
    rejected and the run continues; 0 means they wait forever.
    """

    timeout_hours: float = Field(default=24.0, ge=0, le=24 * 90, description="Hours before an undecided call counts as rejected (0 = never)")
    allow_self_approval: bool = Field(default=True, description="Let the user who started the run approve its calls")

    model_config = SettingsConfigDict(env_prefix="TOOL_APPROVAL_")


class NotificationSettings(BaseSettings):
    """Alerts outside the app when a run waits for approval or input
    (shared/services/approval_alerts.py).

    Off by default: email is on once smtp_host is set, the webhook once
    webhook_url is.
    """

    app_url: str = Field(default="http://localhost:3000", description="Address of the frontend as users reach it, for links in alerts")

    smtp_host: str = Field(default="", description="Mail server; empty turns email alerts off")
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_security: Literal["starttls", "tls", "none"] = Field(
        default="starttls", description="starttls (usually port 587), tls (usually port 465) or none",
    )
    smtp_username: str = Field(default="", description="Empty means no login")
    smtp_password: SecretStr = Field(default=SecretStr(""))
    email_from: str = Field(default="", description="Sender, for example 'Orchestrator <alerts@example.com>'")
    email_to: str = Field(
        default="",
        description="Comma-separated recipients; empty means every active user who may decide (tool.approve)",
    )

    # Secret: chat services put a token in the URL.
    webhook_url: SecretStr = Field(default=SecretStr(""), description="URL that gets a JSON POST; empty turns the webhook off")
    webhook_secret: SecretStr = Field(
        default=SecretStr(""), description="Base64 key, optionally with whsec_ in front, to sign webhooks with",
    )

    @property
    def email_enabled(self) -> bool:
        return bool(self.smtp_host.strip())

    @property
    def webhook_enabled(self) -> bool:
        return bool(self.webhook_url.get_secret_value().strip())

    @property
    def email_recipients(self) -> List[str]:
        return [a.strip() for a in self.email_to.split(",") if a.strip()]

    @property
    def webhook_key(self) -> bytes:
        return base64.b64decode(self.webhook_secret.get_secret_value().strip().removeprefix("whsec_"), validate=True)

    @model_validator(mode="after")
    def _usable(self):
        """Say at startup what would otherwise only show when the first alert fails."""
        if self.email_enabled:
            if "@" not in parseaddr(self.email_from)[1]:
                raise ValueError("NOTIFICATIONS_EMAIL_FROM must be an email address when NOTIFICATIONS_SMTP_HOST is set")
            if any("@" not in a or " " in a for a in self.email_recipients):
                raise ValueError("NOTIFICATIONS_EMAIL_TO must be plain email addresses separated by commas")
        if self.webhook_enabled:
            parts = urlsplit(self.webhook_url.get_secret_value().strip())
            if parts.scheme not in ("http", "https") or not parts.hostname:
                raise ValueError("NOTIFICATIONS_WEBHOOK_URL must be an http or https URL")
        try:
            self.webhook_key
        except (binascii.Error, ValueError):
            raise ValueError("NOTIFICATIONS_WEBHOOK_SECRET must be base64, for example from `openssl rand -base64 32`") from None
        return self

    # Validation errors end up in the log; keep passwords out of them.
    model_config = SettingsConfigDict(env_prefix="NOTIFICATIONS_", hide_input_in_errors=True)


class RunRecoverySettings(BaseSettings):
    """Resuming agent and workflow runs interrupted by a backend restart."""

    max_attempts: int = Field(default=5, ge=0, le=100, description="Times one run is resumed before it fails (0 = never resume, fail it)")
    max_age_hours: float = Field(default=24.0, ge=0, description="Interrupted runs older than this fail instead of resuming (0 = no limit)")

    model_config = SettingsConfigDict(env_prefix="RUN_RECOVERY_")


class MCPSettings(BaseSettings):
    """MCP client settings.

    stdio servers run as child processes of the backend, so they are off
    unless an operator turns them on.
    """

    stdio_enabled: bool = Field(default=False, description="Allow MCP servers that run as local commands (stdio)")
    timeout_seconds: float = Field(default=30.0, gt=0, le=600, description="Connect and per-request timeout for MCP servers")
    server_enabled: bool = Field(default=False, description="Serve agents and chains as MCP tools at /mcp (API key required)")
    oauth_redirect_url: str = Field(
        default="http://localhost:3000/mcp/oauth/callback",
        description="Where authorization servers send the browser back after an MCP OAuth sign-in: "
        "the frontend's /mcp/oauth/callback page as users reach it",
    )
    oauth_client_metadata_url: Optional[str] = Field(
        default=None,
        description="Public HTTPS URL of this install's OAuth Client ID Metadata Document "
        "(<public URL>/api/v1/mcp-oauth/client-metadata.json). Used as the client_id with "
        "authorization servers that support it; unset means dynamic client registration",
    )
    oauth_client_name: str = Field(default="Multi-Agent Orchestrator", description="Client name shown on consent screens")

    model_config = SettingsConfigDict(env_prefix="MCP_")


class TracingSettings(BaseSettings):
    """OpenTelemetry tracing (see shared/core/tracing.py).

    The OTLP endpoint and headers come from the standard OTEL_EXPORTER_OTLP_*
    variables.
    """

    enabled: bool = Field(default=False, description="Export OpenTelemetry traces")
    exporter: Literal["otlp", "console"] = Field(default="otlp", description="otlp (gRPC) or console")
    sample_ratio: float = Field(default=1.0, ge=0.0, le=1.0, description="Share of new traces to keep")

    model_config = SettingsConfigDict(env_prefix="TRACING_")


class Settings(BaseSettings):
    """Main application settings."""
    
    # Environment
    environment: str = Field(default="development", description="Environment name")
    debug: bool = Field(default=False, description="Enable debug mode")
    
    # Service identification
    service_name: str = Field(default="ai-agent-framework", description="Service name")
    version: str = Field(default="0.1.0", description="Service version")
    
    # Component settings
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    redis: RedisSettings = Field(default_factory=RedisSettings)
    security: SecuritySettings = Field(default_factory=SecuritySettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    api: APISettings = Field(default_factory=APISettings)
    memory: MemorySettings = Field(default_factory=MemorySettings)
    llm: LLMSettings = Field(default_factory=LLMSettings)
    guardrails: GuardrailsSettings = Field(default_factory=GuardrailsSettings)
    agent_runtime: AgentRuntimeSettings = Field(default_factory=AgentRuntimeSettings)
    tool_approval: ToolApprovalSettings = Field(default_factory=ToolApprovalSettings)
    notifications: NotificationSettings = Field(default_factory=NotificationSettings)
    run_recovery: RunRecoverySettings = Field(default_factory=RunRecoverySettings)
    mcp: MCPSettings = Field(default_factory=MCPSettings)
    tracing: TracingSettings = Field(default_factory=TracingSettings)

    # Zeebe settings
    zeebe_gateway_host: str = Field(default="zeebe", description="Zeebe gateway host")
    zeebe_gateway_port: int = Field(default=26500, description="Zeebe gateway port")
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False
    )


# Global settings instance
settings = Settings()


def get_settings() -> Settings:
    """Get the global settings instance."""
    return settings