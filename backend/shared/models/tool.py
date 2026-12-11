import re
from enum import Enum
from typing import Optional, List, Dict, Any
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import String, Text, ForeignKey, text, Integer, Float, DateTime
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from shared.models.base import BaseEntity
from shared.models.mcp_oauth import MCPOAuthStatus
from shared.models.tool_egress import normalize_allowed_hosts

# Per-tool secrets (API keys and the like). Names become keys in the tool's
# context["secrets"]; values are write-only through the API.
MAX_TOOL_SECRETS = 20
MAX_SECRET_VALUE_LENGTH = 8192
_SECRET_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")


def validate_secret_changes(
    changes: Optional[Dict[str, Optional[str]]],
) -> Optional[Dict[str, Optional[str]]]:
    if changes is None:
        return None
    if not isinstance(changes, dict):
        raise ValueError("secrets must be an object of name -> value")
    if len(changes) > MAX_TOOL_SECRETS:
        raise ValueError(f"At most {MAX_TOOL_SECRETS} secrets per tool")
    for name, value in changes.items():
        if not _SECRET_NAME_RE.match(name):
            raise ValueError(
                f"Secret name {name!r} must be letters, digits and underscores "
                "(for example API_KEY)"
            )
        if value is not None and (
            not isinstance(value, str) or len(value) > MAX_SECRET_VALUE_LENGTH
        ):
            raise ValueError(
                f"Secret {name!r} must be a string of at most "
                f"{MAX_SECRET_VALUE_LENGTH} characters, or null to delete it"
            )
    return changes

class ToolType(str, Enum):
    CUSTOM = "custom"
    MCP_SERVER = "mcp_server"

class ToolStatus(str, Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    INACTIVE = "inactive"
    ERROR = "error"
    ARCHIVED = "archived"

class Tool(BaseEntity):
    __tablename__ = "tools"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    version: Mapped[str] = mapped_column(String(50), default="1.0.0")
    tool_type: Mapped[ToolType] = mapped_column(String(50), default=ToolType.CUSTOM)
    status: Mapped[ToolStatus] = mapped_column(String(50), default=ToolStatus.DRAFT)
    
    # Code execution (Custom tools)
    code: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    entry_point: Mapped[Optional[str]] = mapped_column(String(255), default="execute")
    
    # Schemas
    input_schema: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=text("'{}'::jsonb"))
    output_schema: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=text("'{}'::jsonb"))
    
    # Configuration
    category: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    tags: Mapped[List[str]] = mapped_column(JSONB, default=text("'[]'::jsonb"))
    capabilities: Mapped[List[str]] = mapped_column(JSONB, default=text("'[]'::jsonb"))
    tool_config_metadata: Mapped[Dict[str, Any]] = mapped_column("tool_metadata", JSONB, default=text("'{}'::jsonb"))
    
    # Metrics
    usage_count: Mapped[int] = mapped_column(Integer, default=0)
    last_used_at: Mapped[Optional[DateTime]] = mapped_column(DateTime(timezone=True), nullable=True)
    average_execution_time: Mapped[Optional[int]] = mapped_column(Integer, nullable=True) # ms
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=30)
    
    # Validation
    last_validated_at: Mapped[Optional[DateTime]] = mapped_column(DateTime(timezone=True), nullable=True)
    validation_errors: Mapped[List[str]] = mapped_column(JSONB, default=text("'[]'::jsonb"))

    # Whether a user-written tool may reach the internet when it runs in the
    # tool-runner sandbox. Stored in tool_metadata so no migration is needed.
    # Shipped tools always get network access; the internal network never.
    @property
    def network_access(self) -> bool:
        return (self.tool_config_metadata or {}).get("network_access") is True

    @network_access.setter
    def network_access(self, value: bool) -> None:
        self.tool_config_metadata = {
            **(self.tool_config_metadata or {}),
            "network_access": bool(value),
        }

    # Whether a person has to approve each call an agent makes to this tool
    # (see shared/models/tool_approval.py). Also stored in tool_metadata.
    @property
    def requires_approval(self) -> bool:
        return (self.tool_config_metadata or {}).get("requires_approval") is True

    @requires_approval.setter
    def requires_approval(self, value: bool) -> None:
        self.tool_config_metadata = {
            **(self.tool_config_metadata or {}),
            "requires_approval": bool(value),
        }

    # Hosts a networked tool may reach, enforced by the egress proxy (see
    # shared/models/tool_egress.py). Also stored in tool_metadata.
    @property
    def allowed_hosts(self) -> List[str]:
        hosts = (self.tool_config_metadata or {}).get("allowed_hosts")
        return list(hosts) if isinstance(hosts, list) else []

    # Secrets, encrypted with shared/core/encryption.py and kept in
    # tool_metadata["secrets"] as {name: "enc:v1:..."}. Only names leave the
    # API; values are decrypted for one call and passed in context["secrets"].
    @property
    def secret_names(self) -> List[str]:
        stored = (self.tool_config_metadata or {}).get("secrets")
        return sorted(stored) if isinstance(stored, dict) else []

    def apply_secret_changes(self, changes: Optional[Dict[str, Optional[str]]]) -> None:
        """Set (string), keep (absent) or delete (None or "") secrets by name."""
        if not changes:
            return
        from shared.core.encryption import encrypt_always

        stored = dict((self.tool_config_metadata or {}).get("secrets") or {})
        for name, value in changes.items():
            if value:
                stored[name] = encrypt_always(value)
            else:
                stored.pop(name, None)
        if len(stored) > MAX_TOOL_SECRETS:
            raise ValueError(f"At most {MAX_TOOL_SECRETS} secrets per tool")
        self.tool_config_metadata = {
            **(self.tool_config_metadata or {}),
            "secrets": stored,
        }

    def decrypted_secrets(self) -> Dict[str, str]:
        """Secret values for one tool call. Unreadable ones are left out."""
        from shared.core.encryption import decrypt_secret

        stored = (self.tool_config_metadata or {}).get("secrets")
        if not isinstance(stored, dict):
            return {}
        out = {}
        for name, token in stored.items():
            value = decrypt_secret(token) if isinstance(token, str) else None
            if value:
                out[name] = value
        return out

    @allowed_hosts.setter
    def allowed_hosts(self, value: Optional[List[str]]) -> None:
        self.tool_config_metadata = {
            **(self.tool_config_metadata or {}),
            "allowed_hosts": list(value or []),
        }
    
    # MCP tools: the server they come from and their name on that server.
    # Deleting the server deletes its tools.
    mcp_server_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("mcp_servers.id", ondelete="CASCADE"), nullable=True, index=True
    )
    mcp_tool_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)


# Pydantic Models for Request/Response
class ToolRequest(BaseModel):
    name: str
    description: Optional[str] = None
    version: Optional[str] = "1.0.0"
    tool_type: ToolType = ToolType.CUSTOM
    code: Optional[str] = None
    entry_point: Optional[str] = "execute"
    input_schema: Optional[Dict[str, Any]] = {}
    output_schema: Optional[Dict[str, Any]] = {}
    category: Optional[str] = None
    tags: Optional[List[str]] = []
    capabilities: Optional[List[str]] = []
    timeout_seconds: Optional[int] = 30
    # Each call an agent makes waits for a person with tool.approve.
    requires_approval: bool = False
    network_access: bool = False
    # Needed when network_access is true. "*" means any public host.
    allowed_hosts: List[str] = Field(default_factory=list)
    # Write-only. {"API_KEY": "value"} sets, {"API_KEY": null} deletes,
    # names left out are kept. The tool reads them from context["secrets"].
    secrets: Optional[Dict[str, Optional[str]]] = Field(default=None, repr=False)

    @field_validator("secrets")
    @classmethod
    def _check_secrets(cls, value):
        return validate_secret_changes(value)

    @field_validator("allowed_hosts", mode="before")
    @classmethod
    def _normalize_hosts(cls, value):
        return normalize_allowed_hosts(value)

    @model_validator(mode="after")
    def _network_needs_hosts(self):
        if self.network_access and not self.allowed_hosts:
            raise ValueError(
                "allowed_hosts must list the hosts this tool may reach when "
                "network_access is true (use [\"*\"] for any public host)"
            )
        return self

class ToolUpdateRequest(BaseModel):
    """Partial update: only the fields sent are changed."""
    name: Optional[str] = None
    description: Optional[str] = None
    version: Optional[str] = None
    tool_type: Optional[ToolType] = None
    status: Optional[ToolStatus] = None
    code: Optional[str] = None
    entry_point: Optional[str] = None
    input_schema: Optional[Dict[str, Any]] = None
    output_schema: Optional[Dict[str, Any]] = None
    category: Optional[str] = None
    tags: Optional[List[str]] = None
    capabilities: Optional[List[str]] = None
    timeout_seconds: Optional[int] = None
    requires_approval: Optional[bool] = None
    network_access: Optional[bool] = None
    allowed_hosts: Optional[List[str]] = None
    # Write-only, as in ToolRequest.
    secrets: Optional[Dict[str, Optional[str]]] = Field(default=None, repr=False)

    @field_validator("secrets")
    @classmethod
    def _check_secrets(cls, value):
        return validate_secret_changes(value)

    @field_validator("allowed_hosts", mode="before")
    @classmethod
    def _normalize_hosts(cls, value):
        return None if value is None else normalize_allowed_hosts(value)


class ToolResponse(BaseModel):
    id: UUID
    name: str
    description: Optional[str]
    version: str
    tool_type: ToolType
    status: ToolStatus
    code: Optional[str] = None
    entry_point: Optional[str] = None
    timeout_seconds: Optional[int] = None
    input_schema: Dict[str, Any]
    output_schema: Dict[str, Any]
    category: Optional[str]
    tags: List[str]
    capabilities: List[str]
    usage_count: int
    last_used_at: Optional[datetime]
    average_execution_time: Optional[int]
    last_validated_at: Optional[datetime]
    validation_errors: List[str]
    requires_approval: bool = False
    network_access: bool = False
    allowed_hosts: List[str] = []
    # Names only; values are never returned.
    secret_names: List[str] = []
    # Set for tools discovered on an MCP server.
    mcp_server_id: Optional[UUID] = None
    mcp_tool_name: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class ToolDiscoveryResponse(BaseModel):
    available_tools: List[ToolResponse]
    categories: List[str]
    capabilities: List[str]

class ToolExecutionRequest(BaseModel):
    # Optional and ignored by POST /tools/{tool_id}/execute, which uses the path's id.
    tool_id: Optional[UUID] = None
    inputs: Dict[str, Any]
    context: Optional[Dict[str, Any]] = None
    timeout_override: Optional[int] = None

class ToolExecutionResponse(BaseModel):
    tool_id: str
    execution_id: str
    status: str
    outputs: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    execution_time: Optional[int] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None

class MCPServerStatus(str, Enum):
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    ERROR = "error"
    MAINTENANCE = "maintenance"
    # OAuth server without a usable grant: someone has to authorize it.
    AUTHORIZATION_REQUIRED = "authorization_required"

class MCPServer(BaseEntity):
    __tablename__ = "mcp_servers"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    base_url: Mapped[str] = mapped_column(String(255), nullable=False)
    version: Mapped[str] = mapped_column(String(50), default="1.0.0")
    status: Mapped[MCPServerStatus] = mapped_column(String(50), default=MCPServerStatus.DISCONNECTED)
    
    # Configuration
    auth_config: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=text("'{}'::jsonb"))
    env_vars: Mapped[Dict[str, str]] = mapped_column(JSONB, default=text("'{}'::jsonb"))
    # streamable-http (default), sse, stdio, or websocket (mcp-bridge only).
    # See shared/services/mcp_client.py.
    protocol: Mapped[str] = mapped_column(String(50), default="streamable-http")
    
    # Discovery
    capabilities: Mapped[List[str]] = mapped_column(JSONB, default=text("'[]'::jsonb"))
    resources: Mapped[List[Dict[str, Any]]] = mapped_column(JSONB, default=text("'[]'::jsonb"))
    prompts: Mapped[List[Dict[str, Any]]] = mapped_column(JSONB, default=text("'[]'::jsonb"))
    server_info: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=text("'{}'::jsonb"))
    
    last_connected_at: Mapped[Optional[DateTime]] = mapped_column(DateTime(timezone=True), nullable=True)
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    last_health_check_at: Mapped[Optional[DateTime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    success_rate: Mapped[float] = mapped_column(Float, default=100.0)
    total_requests: Mapped[int] = mapped_column(Integer, default=0)
    successful_requests: Mapped[int] = mapped_column(Integer, default=0)
    failed_requests: Mapped[int] = mapped_column(Integer, default=0)
    average_response_time: Mapped[float] = mapped_column(Float, default=0.0)


# Returned in place of stored secrets. Sending it back in an update keeps
# the stored value.
SECRET_MASK = "********"
# auth_config keys that are not secret and are returned (and stored) as is.
AUTH_CONFIG_PUBLIC_KEYS = {
    "type", "key_name", "header_name", "username",
    "client_id", "scope", "token_endpoint_auth_method",
}
MCP_AUTH_TYPES = {"none", "bearer", "api_key", "basic", "oauth"}


def _seal_value(value: Any) -> Any:
    from shared.core.encryption import encrypt_always, is_encrypted

    if isinstance(value, str) and value and not is_encrypted(value):
        return encrypt_always(value)
    if isinstance(value, dict):
        return {k: _seal_value(v) for k, v in value.items()}
    return value


def seal_secrets(
    stored: Optional[Dict[str, Any]],
    incoming: Optional[Dict[str, Any]],
    public_keys: frozenset = frozenset(),
) -> Dict[str, Any]:
    """Merge an update into a stored auth_config or env_vars dict and encrypt
    the secret values (SECURITY_ENCRYPTION_KEY) for storage.

    Values sent as SECRET_MASK keep the stored value. New values are always
    encrypted, so a typed ``enc:v1:...`` string is stored as text and never
    decrypted as someone else's secret. Keys in ``public_keys`` stay plain.
    """
    from shared.core.encryption import encrypt_always

    stored = stored or {}
    sealed: Dict[str, Any] = {}
    for key, value in (incoming or {}).items():
        if key in public_keys:
            sealed[key] = value
        elif value == SECRET_MASK:
            if key in stored:
                sealed[key] = _seal_value(stored[key])  # legacy plaintext gets encrypted too
        elif isinstance(value, str):
            sealed[key] = encrypt_always(value) if value else value
        elif isinstance(value, dict):
            sealed[key] = {k: (encrypt_always(v) if isinstance(v, str) and v else v) for k, v in value.items()}
        else:
            sealed[key] = value
    return sealed


def open_secrets_deep(values: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Decrypt a sealed dict (nested dicts too), for comparisons."""
    from shared.core.encryption import decrypt_secret

    def _open(value):
        if isinstance(value, str):
            return decrypt_secret(value)
        if isinstance(value, dict):
            return {k: _open(v) for k, v in value.items()}
        return value

    return {k: _open(v) for k, v in (values or {}).items()}


class MCPServerRequest(BaseModel):
    name: str
    description: Optional[str] = None
    base_url: str
    version: Optional[str] = "1.0.0"
    # {"type": "none" | "bearer" | "api_key" | "basic" | "oauth", ...}; see
    # shared/services/mcp_client.py. For "oauth": optional client_id,
    # client_secret (pre-registered client) and scope.
    auth_config: Optional[Dict[str, Any]] = {}
    env_vars: Optional[Dict[str, str]] = {}
    protocol: Optional[str] = "streamable-http"

    @field_validator("auth_config", mode="after")
    @classmethod
    def _check_auth_type(cls, value: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        auth_type = ((value or {}).get("type") or "none").lower()
        if auth_type not in MCP_AUTH_TYPES:
            raise ValueError(f"auth_config.type must be one of: {', '.join(sorted(MCP_AUTH_TYPES))}")
        return value

class MCPServerUpdateRequest(MCPServerRequest):
    """PUT body: every field optional; omitted fields keep their value."""

    name: Optional[str] = None
    base_url: Optional[str] = None

class MCPServerResponse(BaseModel):
    id: UUID
    name: str
    description: Optional[str]
    base_url: str
    version: str
    status: MCPServerStatus
    protocol: str
    capabilities: List[str]
    resources: List[Dict[str, Any]] = []
    prompts: List[Dict[str, Any]] = []
    server_info: Dict[str, Any] = {}
    # Secrets are write-only: values are replaced with SECRET_MASK.
    env_vars: Dict[str, str] = {}
    auth_config: Dict[str, Any] = {}

    @field_validator("env_vars", mode="after")
    @classmethod
    def _mask_env_vars(cls, value: Dict[str, str]) -> Dict[str, str]:
        return {key: SECRET_MASK for key in (value or {})}

    @field_validator("auth_config", mode="after")
    @classmethod
    def _mask_auth_config(cls, value: Dict[str, Any]) -> Dict[str, Any]:
        return {
            key: (val if key in AUTH_CONFIG_PUBLIC_KEYS else SECRET_MASK)
            for key, val in (value or {}).items()
        }
    
    last_connected_at: Optional[datetime]
    last_error: Optional[str] = None
    error_count: int
    tool_count: Optional[int] = 0
    # Filled for auth_config type "oauth"; never contains tokens.
    oauth: Optional[MCPOAuthStatus] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True
