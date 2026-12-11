"""OAuth state for MCP servers that use the MCP authorization spec.

One row per server, deleted with it. Tokens, the client registration and the
pending PKCE verifier are Fernet-encrypted (SECURITY_ENCRYPTION_KEY) and never
returned by the API; the metadata discovered from the server and its
authorization server is public and stored as JSON.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, ConfigDict
from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from shared.core.encryption import EncryptedString
from shared.database.connection import Base


class MCPServerOAuth(Base):
    __tablename__ = "mcp_server_oauth"

    server_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("mcp_servers.id", ondelete="CASCADE"), primary_key=True
    )

    # Discovery (RFC 9728 protected resource metadata, RFC 8414 / OIDC
    # authorization server metadata). Kept so token refresh after a restart
    # goes to the right token endpoint.
    protected_resource_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    oauth_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    auth_server_url: Mapped[Optional[str]] = mapped_column(String(2048), nullable=True)
    protocol_version: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)

    # How the client got its client_id: pre-registered, client-id-metadata or dynamic.
    registration: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    # OAuthClientInformationFull as JSON (may hold a client_secret).
    client_info: Mapped[Optional[str]] = mapped_column(EncryptedString, nullable=True)
    # OAuthToken as JSON (access and refresh token).
    tokens: Mapped[Optional[str]] = mapped_column(EncryptedString, nullable=True)
    token_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    scope: Mapped[Optional[str]] = mapped_column(String(2048), nullable=True)
    authorized_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    authorized_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)

    # An authorization in progress: SHA-256 of the state parameter (to find
    # the row on callback), who started it, when it expires, and the PKCE
    # verifier and requested scope (encrypted JSON).
    pending_state_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, unique=True)
    pending_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    pending_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    pending: Mapped[Optional[str]] = mapped_column(EncryptedString, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class MCPOAuthStatus(BaseModel):
    """What the API says about a server's OAuth state. No secrets."""

    model_config = ConfigDict(from_attributes=True)

    authorized: bool = False
    authorized_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    refreshable: bool = False
    scope: Optional[str] = None
    issuer: Optional[str] = None
    registration: Optional[str] = None


class MCPOAuthAuthorizeResponse(BaseModel):
    authorization_url: str
    expires_at: datetime


class MCPOAuthCallbackRequest(BaseModel):
    """The query parameters the authorization server sent to the redirect URI."""

    state: str
    code: Optional[str] = None
    iss: Optional[str] = None
    error: Optional[str] = None
    error_description: Optional[str] = None
