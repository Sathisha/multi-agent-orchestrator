"""MCP OAuth state, and encrypted MCP server secrets

Adds mcp_server_oauth (one row per server: discovered metadata, the client
registration, tokens and any authorization in progress; secrets encrypted).
Encrypts the secret values already stored in mcp_servers.auth_config and
env_vars with the key from SECURITY_ENCRYPTION_KEY (or one derived from
SECURITY_SECRET_KEY). Set the key before running this.

Revision ID: a2b6c7d8e9f0
Revises: b4d8e2f6a1c3
Create Date: 2026-12-09 16:00:00

"""
import json

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from shared.core.encryption import decrypt_secret, encrypt_secret


# revision identifiers, used by Alembic.
revision = 'a2b6c7d8e9f0'
down_revision = 'b4d8e2f6a1c3'
branch_labels = None
depends_on = None

# Keep in step with AUTH_CONFIG_PUBLIC_KEYS in shared/models/tool.py.
PUBLIC_AUTH_KEYS = {
    "type", "key_name", "header_name", "username",
    "client_id", "scope", "token_endpoint_auth_method",
}


def _map(values, fn, public=frozenset()):
    out = {}
    for key, value in (values or {}).items():
        if key in public:
            out[key] = value
        elif isinstance(value, str):
            out[key] = fn(value) if value else value
        elif isinstance(value, dict):
            out[key] = {k: (fn(v) if isinstance(v, str) and v else v) for k, v in value.items()}
        else:
            out[key] = value
    return out


def _rewrite(fn):
    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, auth_config, env_vars FROM mcp_servers")).fetchall()
    for row_id, auth_config, env_vars in rows:
        new_auth = _map(auth_config, fn, PUBLIC_AUTH_KEYS)
        new_env = _map(env_vars, fn)
        if new_auth == (auth_config or {}) and new_env == (env_vars or {}):
            continue
        conn.execute(
            sa.text(
                "UPDATE mcp_servers SET auth_config = CAST(:auth AS jsonb), env_vars = CAST(:env AS jsonb) "
                "WHERE id = :id"
            ),
            {"auth": json.dumps(new_auth), "env": json.dumps(new_env), "id": row_id},
        )


def upgrade() -> None:
    op.create_table(
        'mcp_server_oauth',
        sa.Column('server_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('mcp_servers.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('protected_resource_metadata', postgresql.JSONB(), nullable=True),
        sa.Column('oauth_metadata', postgresql.JSONB(), nullable=True),
        sa.Column('auth_server_url', sa.String(length=2048), nullable=True),
        sa.Column('protocol_version', sa.String(length=32), nullable=True),
        sa.Column('registration', sa.String(length=32), nullable=True),
        sa.Column('client_info', sa.Text(), nullable=True),
        sa.Column('tokens', sa.Text(), nullable=True),
        sa.Column('token_expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('scope', sa.String(length=2048), nullable=True),
        sa.Column('authorized_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('authorized_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('pending_state_hash', sa.String(length=64), nullable=True, unique=True),
        sa.Column('pending_user_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('pending_expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('pending', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    _rewrite(encrypt_secret)  # skips values that are already encrypted


def downgrade() -> None:
    _rewrite(lambda value: decrypt_secret(value) or "")
    op.drop_table('mcp_server_oauth')
