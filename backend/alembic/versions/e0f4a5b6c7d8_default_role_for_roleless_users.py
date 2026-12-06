"""Give the default role to users who have no role

Registration used to look up a role named "user", which the seeded roles
do not include, so self-registered users ended up with no role. Role checks
are now enforced on every API route, which would lock those users out.
This gives each active, non-superuser account with no role the default role
(standard_user: view and execute agents and workflows).

Revision ID: e0f4a5b6c7d8
Revises: d9e3f4a5b6c7
Create Date: 2026-12-06 09:35:00

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'e0f4a5b6c7d8'
down_revision = 'd9e3f4a5b6c7'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.get_bind().execute(
        sa.text(
            """
            INSERT INTO user_roles (user_id, role_id)
            SELECT u.id, r.id
            FROM users u
            CROSS JOIN LATERAL (
                SELECT id FROM roles
                WHERE is_default = true AND is_deleted = false
                ORDER BY permission_level NULLS LAST
                LIMIT 1
            ) r
            WHERE u.is_deleted = false
              AND u.is_superuser = false
              AND NOT EXISTS (SELECT 1 FROM user_roles ur WHERE ur.user_id = u.id)
            """
        )
    )


def downgrade() -> None:
    # Role assignments may have been changed since; leave them in place.
    pass
