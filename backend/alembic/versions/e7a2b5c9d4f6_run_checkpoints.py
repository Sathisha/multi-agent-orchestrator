"""Checkpoints of runs in progress

run_checkpoints holds how far each running agent or workflow run got and which
backend process runs it, so another one can carry on after a restart.

Revision ID: e7a2b5c9d4f6
Revises: c5e9f3a7b2d4
Create Date: 2026-12-22 08:00:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = 'e7a2b5c9d4f6'
down_revision = 'c5e9f3a7b2d4'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'run_checkpoints',
        sa.Column('run_id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('chain_execution_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('chain_node_id', sa.String(length=255), nullable=True),
        sa.Column('state', postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column('lease_token', sa.String(length=36), nullable=True),
        sa.Column('heartbeat_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index('idx_run_checkpoints_chain_node', 'run_checkpoints', ['chain_execution_id', 'chain_node_id'])
    op.create_index('idx_run_checkpoints_heartbeat', 'run_checkpoints', ['heartbeat_at'])


def downgrade() -> None:
    op.drop_table('run_checkpoints')
