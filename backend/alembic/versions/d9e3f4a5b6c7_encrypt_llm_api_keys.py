"""Encrypt stored LLM API keys

Widens llm_models.api_key to TEXT (ciphertext is longer than 255 chars)
and encrypts every plaintext key with the key from SECURITY_ENCRYPTION_KEY
(or one derived from SECURITY_SECRET_KEY). Set the key before running this.

Revision ID: d9e3f4a5b6c7
Revises: c8d2e3f4a5b6
Create Date: 2026-12-06 09:30:00

"""
from alembic import op
import sqlalchemy as sa

from shared.core.encryption import decrypt_secret, encrypt_secret, is_encrypted


# revision identifiers, used by Alembic.
revision = 'd9e3f4a5b6c7'
down_revision = 'c8d2e3f4a5b6'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        'llm_models', 'api_key',
        existing_type=sa.String(length=255), type_=sa.Text(), existing_nullable=True,
    )
    conn = op.get_bind()
    rows = conn.execute(
        sa.text("SELECT id, api_key FROM llm_models WHERE api_key IS NOT NULL AND api_key <> ''")
    ).fetchall()
    for row_id, api_key in rows:
        if is_encrypted(api_key):
            continue
        conn.execute(
            sa.text("UPDATE llm_models SET api_key = :key WHERE id = :id"),
            {"key": encrypt_secret(api_key), "id": row_id},
        )


def downgrade() -> None:
    conn = op.get_bind()
    rows = conn.execute(
        sa.text("SELECT id, api_key FROM llm_models WHERE api_key LIKE 'enc:v1:%'")
    ).fetchall()
    for row_id, api_key in rows:
        conn.execute(
            sa.text("UPDATE llm_models SET api_key = :key WHERE id = :id"),
            {"key": decrypt_secret(api_key), "id": row_id},
        )
    op.alter_column(
        'llm_models', 'api_key',
        existing_type=sa.Text(), type_=sa.String(length=255), existing_nullable=True,
    )
