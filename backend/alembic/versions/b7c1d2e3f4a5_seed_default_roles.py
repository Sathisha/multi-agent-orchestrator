"""Seed default roles and permissions

Replaces the ad-hoc seeders (seed_roles.py, seed_roles_v2.py,
seed_roles_psycopg2.py, scripts/seed_roles.sql, scripts/db/seed_rbac.sql).
Idempotent: existing roles, permissions and mappings are left untouched.

Revision ID: b7c1d2e3f4a5
Revises: new_rag_rbac
Create Date: 2026-12-06 08:00:00

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'b7c1d2e3f4a5'
down_revision = 'new_rag_rbac'
branch_labels = None
depends_on = None


# name, display_name, description, permission_level, is_default
ROLES = [
    ("view_user", "View User", "Read-only access to view agents and workflows", 1, False),
    ("standard_user", "Standard User", "Can execute agents and workflows", 2, True),
    ("service_user", "Service User", "Full CRUD access to agents and workflows", 3, False),
    ("super_admin", "Super Administrator", "Full system administration access", 4, False),
]

# name, description, roles that hold it
PERMISSIONS = [
    ("agent.view", "View agents", ["view_user", "standard_user", "service_user", "super_admin"]),
    ("workflow.view", "View workflows", ["view_user", "standard_user", "service_user", "super_admin"]),
    ("agent.execute", "Execute agents", ["standard_user", "service_user", "super_admin"]),
    ("workflow.execute", "Execute workflows", ["standard_user", "service_user", "super_admin"]),
    ("agent.create", "Create agents", ["service_user", "super_admin"]),
    ("agent.manage", "Modify/delete agents", ["service_user", "super_admin"]),
    ("workflow.create", "Create workflows", ["service_user", "super_admin"]),
    ("workflow.manage", "Modify/delete workflows", ["service_user", "super_admin"]),
    ("user.manage", "Manage users", ["super_admin"]),
    ("role.manage", "Manage roles and permissions", ["super_admin"]),
    ("system.configure", "Configure system settings", ["super_admin"]),
]


def upgrade() -> None:
    conn = op.get_bind()

    for name, display_name, description, level, is_default in ROLES:
        conn.execute(
            sa.text(
                """
                INSERT INTO roles (id, name, display_name, description, permission_level,
                                   is_system_role, is_default, is_deleted)
                SELECT gen_random_uuid(), :name, :display_name, :description, :level,
                       true, :is_default, false
                WHERE NOT EXISTS (SELECT 1 FROM roles WHERE name = :name)
                """
            ),
            {"name": name, "display_name": display_name, "description": description,
             "level": level, "is_default": is_default},
        )

    for name, description, role_names in PERMISSIONS:
        resource, action = name.split(".", 1)
        conn.execute(
            sa.text(
                """
                INSERT INTO permissions (id, name, resource, action, description, is_deleted)
                VALUES (gen_random_uuid(), :name, :resource, :action, :description, false)
                ON CONFLICT (name) DO NOTHING
                """
            ),
            {"name": name, "resource": resource, "action": action, "description": description},
        )
        for role_name in role_names:
            conn.execute(
                sa.text(
                    """
                    INSERT INTO role_permissions (role_id, permission_id)
                    SELECT r.id, p.id FROM roles r, permissions p
                    WHERE r.name = :role AND p.name = :perm
                    ON CONFLICT DO NOTHING
                    """
                ),
                {"role": role_name, "perm": name},
            )


def downgrade() -> None:
    # Seed data may be referenced by users and resources; leave it in place.
    pass
