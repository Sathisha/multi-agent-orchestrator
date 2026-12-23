"""Alerts for waiting approvals

approval_alerts holds the emails and webhooks to send when a run waits for
approval or input, so they survive a failed send or a restart.

Revision ID: b3d7f1a9c5e2
Revises: e7a2b5c9d4f6
Create Date: 2026-12-23 06:00:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = 'b3d7f1a9c5e2'
down_revision = 'e7a2b5c9d4f6'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'approval_alerts',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('approval_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('tool_approvals.id', ondelete='CASCADE'), nullable=False),
        sa.Column('channel', sa.String(length=20), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('next_attempt_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index('ix_approval_alerts_approval_id', 'approval_alerts', ['approval_id'])
    op.create_index('idx_approval_alerts_due', 'approval_alerts', ['status', 'next_attempt_at'])


def downgrade() -> None:
    op.drop_table('approval_alerts')
