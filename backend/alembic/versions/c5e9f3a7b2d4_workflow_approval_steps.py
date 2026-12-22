"""Approval steps in workflows

tool_approvals also holds workflow approval steps: kind says which one a row
is, instructions what the reviewer should check, and agent_execution_id is
empty for a step because no agent run is involved.

Revision ID: c5e9f3a7b2d4
Revises: a2b6c7d8e9f0
Create Date: 2026-12-22 06:00:00

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'c5e9f3a7b2d4'
down_revision = 'a2b6c7d8e9f0'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('tool_approvals', sa.Column('kind', sa.String(length=20), nullable=False, server_default='tool_call'))
    op.add_column('tool_approvals', sa.Column('instructions', sa.Text(), nullable=True))
    op.alter_column('tool_approvals', 'agent_execution_id', existing_type=sa.String(length=64), nullable=True)


def downgrade() -> None:
    op.execute("DELETE FROM tool_approvals WHERE kind = 'workflow_step'")
    op.alter_column('tool_approvals', 'agent_execution_id', existing_type=sa.String(length=64), nullable=False)
    op.drop_column('tool_approvals', 'instructions')
    op.drop_column('tool_approvals', 'kind')
