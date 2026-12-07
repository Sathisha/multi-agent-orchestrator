"""Link MCP tools to their server

Tools discovered on an MCP server record the server and the tool's name on
that server, so agents can call them. Deleting a server deletes its tools.
Servers saved with the old "websocket" default that point at an http(s) URL
move to Streamable HTTP.

Revision ID: f1a5b6c7d8e9
Revises: e0f4a5b6c7d8
Create Date: 2026-12-06 14:00:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = 'f1a5b6c7d8e9'
down_revision = 'e0f4a5b6c7d8'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('tools', sa.Column('mcp_server_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column('tools', sa.Column('mcp_tool_name', sa.String(length=255), nullable=True))
    op.create_index('ix_tools_mcp_server_id', 'tools', ['mcp_server_id'])
    op.create_foreign_key(
        'fk_tools_mcp_server_id', 'tools', 'mcp_servers', ['mcp_server_id'], ['id'], ondelete='CASCADE'
    )
    op.execute(
        "UPDATE mcp_servers SET protocol = 'streamable-http' "
        "WHERE protocol = 'websocket' AND base_url ~* '^https?://'"
    )


def downgrade() -> None:
    op.drop_constraint('fk_tools_mcp_server_id', 'tools', type_='foreignkey')
    op.drop_index('ix_tools_mcp_server_id', table_name='tools')
    op.drop_column('tools', 'mcp_tool_name')
    op.drop_column('tools', 'mcp_server_id')
