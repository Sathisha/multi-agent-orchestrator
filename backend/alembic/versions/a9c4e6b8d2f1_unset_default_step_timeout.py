"""Remove the unused 30 second timeout the workflow editor stored on every step

The editor wrote "timeout": 30 whenever a step was saved, but nothing read it.
Now that step timeouts work, it would cut off steps nobody meant to limit.
Any other value was typed in by someone and is kept.

Revision ID: a9c4e6b8d2f1
Revises: e7a2b5c9d4f6
Create Date: 2026-12-22
"""
from alembic import op


revision = "a9c4e6b8d2f1"
down_revision = "e7a2b5c9d4f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE chain_nodes SET config = config - 'timeout' WHERE config ->> 'timeout' = '30'")


def downgrade() -> None:
    pass  # the value had no effect
