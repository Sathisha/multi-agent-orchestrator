"""Cost budget for a whole workflow run (chains.max_cost_usd)

Revision ID: d6f1a4b8c3e5
Revises: c5e9f3a7b2d4
Create Date: 2026-12-22
"""
from alembic import op
import sqlalchemy as sa


revision = "d6f1a4b8c3e5"
down_revision = "c5e9f3a7b2d4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chains", sa.Column("max_cost_usd", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("chains", "max_cost_usd")
