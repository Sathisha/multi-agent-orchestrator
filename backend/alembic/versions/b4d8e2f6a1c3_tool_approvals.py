"""Human approval for side-effecting tools

Adds the tool_approvals table and the tool.approve permission (granted to
service_user and super_admin). Whether a tool needs approval is kept in
tools.tool_metadata["requires_approval"], so the tools table is unchanged.

Revision ID: b4d8e2f6a1c3
Revises: f1a5b6c7d8e9
Create Date: 2026-12-09 16:00:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = 'b4d8e2f6a1c3'
down_revision = 'f1a5b6c7d8e9'
branch_labels = None
depends_on = None

PERMISSION = "tool.approve"
ROLES = ("service_user", "super_admin")


def upgrade() -> None:
    op.create_table(
        'tool_approvals',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('is_deleted', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('status', sa.String(length=20), nullable=False, server_default='pending'),
        sa.Column('tool_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('tools.id', ondelete='SET NULL'), nullable=True),
        sa.Column('tool_name', sa.String(length=255), nullable=False),
        sa.Column('arguments', postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column('arguments_hash', sa.String(length=64), nullable=False),
        sa.Column('agent_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('agent_execution_id', sa.String(length=64), nullable=False),
        sa.Column('chain_execution_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('chain_node_id', sa.String(length=255), nullable=True),
        sa.Column('requested_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('decided_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('decision_reason', sa.Text(), nullable=True),
        sa.Column('resumed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('executed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('result', postgresql.JSONB(), nullable=True),
        sa.Column('resume_state', postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
    )
    for column in ('status', 'tool_id', 'agent_id', 'agent_execution_id', 'chain_execution_id', 'requested_by'):
        op.create_index(f'ix_tool_approvals_{column}', 'tool_approvals', [column])

    conn = op.get_bind()
    conn.execute(
        sa.text(
            """
            INSERT INTO permissions (id, name, resource, action, description, is_deleted)
            VALUES (gen_random_uuid(), :name, 'tool', 'approve',
                    'Approve or reject tool calls that need a person''s approval', false)
            ON CONFLICT (name) DO NOTHING
            """
        ),
        {"name": PERMISSION},
    )
    for role in ROLES:
        conn.execute(
            sa.text(
                """
                INSERT INTO role_permissions (role_id, permission_id)
                SELECT r.id, p.id FROM roles r, permissions p
                WHERE r.name = :role AND p.name = :perm
                ON CONFLICT DO NOTHING
                """
            ),
            {"role": role, "perm": PERMISSION},
        )


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE permission_id IN "
            "(SELECT id FROM permissions WHERE name = :perm)"
        ),
        {"perm": PERMISSION},
    )
    conn.execute(sa.text("DELETE FROM permissions WHERE name = :perm"), {"perm": PERMISSION})
    op.drop_table('tool_approvals')
