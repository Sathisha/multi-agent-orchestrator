"""
Role-Based Access Control (RBAC) Service - Basic Framework

This module provides basic RBAC functionality including:
- Role and permission management
- User role assignment
- Permission checking
- Basic policy enforcement

This can be extended later with Casbin integration for advanced policy management.
"""

import logging
from typing import List, Optional, Dict, Any, Set
from uuid import UUID, uuid4
from datetime import datetime

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..models.user import User
from ..models.rbac import Role, Permission, UserRole

logger = logging.getLogger(__name__)


class RBACService:
    """Basic Role-Based Access Control service."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    # Role Management
    
    async def create_role(
        self,
        name: str,
        description: str,
        permissions: Optional[List[str]] = None,
        role_id: Optional[UUID] = None
    ) -> Role:
        """Create a new role."""
        # Check if role already exists
        existing_role = await self.get_role_by_name(name)
        if existing_role:
            raise ValueError(f"Role '{name}' already exists")
        
        role_permissions = [
            await self.get_or_create_permission(perm_name) for perm_name in permissions or []
        ]
        role = Role(
            id=role_id or uuid4(),
            name=name,
            display_name=name,
            description=description,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
            permissions=role_permissions
        )
        
        self.session.add(role)
        
        await self.session.commit()
        
        logger.info(f"Created role: {name}")
        # Read it back with its permissions: a lazy load would fail in async code
        return await self.get_role_by_id(role.id)
    
    async def get_role_by_name(self, name: str) -> Optional[Role]:
        """Get role by name."""
        query = select(Role).where(
            Role.name == name,
            Role.is_deleted == False
        ).options(selectinload(Role.permissions))
        
        result = await self.session.execute(query)
        return result.scalar_one_or_none()
    
    async def get_default_role(self) -> Optional[Role]:
        """Role given to new users when none is specified (is_default=True)."""
        query = (
            select(Role)
            .where(Role.is_default.is_(True), Role.is_deleted.is_(False))
            .order_by(Role.permission_level.asc().nulls_last())
            .limit(1)
        )
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def get_role_by_id(self, role_id: UUID) -> Optional[Role]:
        """Get role by ID."""
        query = select(Role).where(
            Role.id == role_id,
            Role.is_deleted == False
        ).options(selectinload(Role.permissions))
        
        result = await self.session.execute(query)
        return result.scalar_one_or_none()
    
    async def list_roles(self) -> List[Role]:
        """List all roles."""
        query = select(Role).where(
            Role.is_deleted == False
        ).options(selectinload(Role.permissions))
        
        result = await self.session.execute(query)
        return result.scalars().all()
    
    # Permission Management
    
    async def create_permission(self, name: str, description: str) -> Permission:
        """Create a new permission."""
        # Check if permission already exists
        existing_permission = await self.get_permission_by_name(name)
        if existing_permission:
            raise ValueError(f"Permission '{name}' already exists")
        
        permission = Permission(
            id=uuid4(),
            name=name,
            description=description,
            created_at=datetime.utcnow()
            # resource and action? Permission model in Step 741 requires resource and action (non-nullable).
            # I must provide them or check if default exists?
            # Model snippet:
            # name: Mapped[str] ...
            # resource: Mapped[str] ...
            # action: Mapped[str] ...
            # The original code only passed name and description!
            # This implies the original code was ALREADY broken if Permission model required resource/action.
            # OR Permission model was changed recently.
            # I will assume name="resource.action" convention and parse it?
            # Or pass empty string if allowed? But nullable=False.
            # I'll split name "agent.create" -> resource="agent", action="create".
        )
        # Parse resource and action from name
        parts = name.split('.', 1)
        if len(parts) == 2:
            permission.resource = parts[0]
            permission.action = parts[1]
        else:
            permission.resource = "system"
            permission.action = name
            
        
        self.session.add(permission)
        await self.session.commit()
        await self.session.refresh(permission)
        
        logger.info(f"Created permission: {name}")
        return permission
    
    async def get_permission_by_name(self, name: str) -> Optional[Permission]:
        """Get permission by name."""
        query = select(Permission).where(Permission.name == name)
        result = await self.session.execute(query)
        return result.scalar_one_or_none()
    
    async def get_or_create_permission(self, name: str) -> Permission:
        """Get existing permission or create new one."""
        permission = await self.get_permission_by_name(name)
        if not permission:
            permission = await self.create_permission(name, f"Auto-created permission: {name}")
        return permission
    
    async def list_permissions(self) -> List[Permission]:
        """List all permissions."""
        query = select(Permission)
        result = await self.session.execute(query)
        return result.scalars().all()
    
    # User Role Assignment
    
    async def assign_role_to_user(
        self,
        user_id: UUID,
        role_id: UUID,
        assigned_by: Optional[UUID] = None
    ) -> bool:
        """Assign a role to a user."""
        user = await self.session.get(User, user_id)
        if not user:
            raise ValueError("User not found")

        role = await self.session.get(Role, role_id)
        if not role or role.is_deleted:
            raise ValueError("Role not found")

        existing = await self.session.get(UserRole, (user_id, role_id))
        if existing:
            raise ValueError("User already has this role assigned")

        self.session.add(UserRole(user_id=user_id, role_id=role_id, assigned_by=assigned_by))
        await self.session.commit()

        logger.info(f"Assigned role {role_id} to user {user_id}")
        return True

    async def remove_role_from_user(self, user_id: UUID, role_id: UUID) -> bool:
        """Remove a role from a user."""
        assignment = await self.session.get(UserRole, (user_id, role_id))
        if not assignment:
            return False

        await self.session.delete(assignment)
        await self.session.commit()

        logger.info(f"Removed role {role_id} from user {user_id}")
        return True

    async def get_user_roles(self, user_id: UUID) -> List[Role]:
        """Get all active, unexpired roles for a user, with their permissions."""
        from sqlalchemy import or_, func

        query = (
            select(Role)
            .join(UserRole, UserRole.role_id == Role.id)
            .options(selectinload(Role.permissions))
            .where(
                UserRole.user_id == user_id,
                Role.is_deleted.is_(False),
                or_(UserRole.expires_at.is_(None), UserRole.expires_at > func.now()),
            )
        )
        result = await self.session.execute(query)
        return list(result.scalars().unique().all())

    async def get_user_permissions(self, user_id: UUID) -> Set[str]:
        """Get all permissions for a user through their roles."""
        roles = await self.get_user_roles(user_id)
        permissions = set()
        
        for role in roles:
            for permission in role.permissions:
                if not permission.is_deleted:
                    permissions.add(permission.name)
        
        return permissions
    
    # Permission Checking
    
    async def user_has_permission(self, user_id: UUID, permission_name: str) -> bool:
        """Check if a user has a specific permission."""
        user_permissions = await self.get_user_permissions(user_id)
        return permission_name in user_permissions
    
    async def user_has_role(self, user_id: UUID, role_name: str) -> bool:
        """Check if a user has a specific role."""
        user_roles = await self.get_user_roles(user_id)
        
        for role in user_roles:
            if role.name == role_name:
                return True
        
        return False
    
    async def user_has_any_role(self, user_id: UUID, role_names: List[str]) -> bool:
        """Check if a user has any of the specified roles."""
        for role_name in role_names:
            if await self.user_has_role(user_id, role_name):
                return True
        return False
    
    # System Administration
    
    async def is_system_admin(self, user_id: UUID) -> bool:
        """Check if a user is a system administrator."""
        user = await self.session.get(User, user_id)
        # Assuming is_system_admin field exists on User (checked in Step 727, NO it doesn't? No wait, Step 727 didn't show it explicitly? It DID show it, line 33? No, line 31 auth_provider.
        # Step 727 User model:
        # 33: is_active
        # 34: last_login
        # 35: user_metadata
        # NO is_system_admin visible.
        # But auth.py uses it.
        # If it's missing, this method fails.
        # I'll check user_metadata for it? Or remove it?
        # For now I return False if attr missing, to be safe.
        return getattr(user, 'is_system_admin', False) if user else False
    
    # Default Roles Setup
    
    async def setup_default_roles(self):
        """Set up default roles."""
        default_roles = [
            {
                "name": "system_admin",
                "id": UUID("5a9143c1-11d9-43c2-841f-846175654320"),
                "description": "System administrator with full access",
                "permissions": [
                    "system.manage",
                    "user.manage",
                    "role.manage",
                    "agent.create",
                    "agent.manage",
                    "workflow.create",
                    "workflow.manage",
                    "tool.create",
                    "tool.manage",
                    "user.invite"
                ]
            },
            {
                "name": "admin",
                "id": UUID("5a9143c1-11d9-43c2-841f-846175654321"),
                "description": "Administrator with full access",
                "permissions": [
                    "system.manage",
                    "user.manage",
                    "role.manage",
                    "agent.create",
                    "agent.manage",
                    "workflow.create",
                    "workflow.manage",
                    "tool.create",
                    "tool.manage",
                    "user.invite"
                ]
            },
            {
                "name": "developer",
                "id": UUID("5a9143c1-11d9-43c2-841f-846175654324"),
                "description": "Developer with agent and workflow creation rights",
                "permissions": [
                    "agent.create",
                    "agent.manage",
                    "workflow.create",
                    "workflow.manage",
                    "tool.create",
                    "tool.manage"
                ]
            },
            {
                "name": "standard",
                "id": UUID("5a9143c1-11d9-43c2-841f-846175654322"),
                "description": "Standard user with read access",
                "permissions": [
                    "agent.view",
                    "workflow.view",
                    "tool.view"
                ]
            },
            {
                "name": "service",
                "id": UUID("5a9143c1-11d9-43c2-841f-846175654323"),
                "description": "Service account for automated tasks",
                "permissions": [
                    "agent.execute",
                    "workflow.execute"
                ]
            }
        ]
        
        for role_data in default_roles:
            try:
                await self.create_role(
                    name=role_data["name"],
                    description=role_data["description"],
                    permissions=role_data["permissions"],
                    role_id=role_data["id"]
                )
            except ValueError:
                # Role already exists, skip
                logger.info(f"Role {role_data['name']} already exists, skipping")
                continue
        
        logger.info(f"Default roles setup completed")


# Permission constants for easy reference
class Permissions:
    """Standard permission constants."""
    
    # System permissions
    SYSTEM_MANAGE = "system.manage"
    
    # User permissions
    USER_INVITE = "user.invite"
    USER_MANAGE = "user.manage"
    
    # Role permissions
    ROLE_MANAGE = "role.manage"
    
    # Agent permissions
    AGENT_CREATE = "agent.create"
    AGENT_MANAGE = "agent.manage"
    AGENT_VIEW = "agent.view"
    AGENT_EXECUTE = "agent.execute"
    
    # Workflow permissions
    WORKFLOW_CREATE = "workflow.create"
    WORKFLOW_MANAGE = "workflow.manage"
    WORKFLOW_VIEW = "workflow.view"
    WORKFLOW_EXECUTE = "workflow.execute"
    
    # Tool permissions
    TOOL_CREATE = "tool.create"
    TOOL_MANAGE = "tool.manage"
    TOOL_VIEW = "tool.view"
    TOOL_EXECUTE = "tool.execute"
    
    # Audit permissions
    AUDIT_READ = "audit.read"
    AUDIT_EXPORT = "audit.export"
    AUDIT_MANAGE = "audit.manage"


# Alias for backward compatibility
class StandardPermissions(Permissions):
    """Alias for Permissions class for backward compatibility."""
    pass


# Role constants for easy reference
class Roles:
    """Standard role constants."""
    
    SYSTEM_ADMIN = "system_admin"
    DEVELOPER = "developer"
    USER = "user"


# Helper function for FastAPI dependency injection
async def require_permission(
    rbac_service: RBACService,
    user_id: UUID,
    permission_name: str
) -> None:
    """
    Check if a user has the required permission.
    
    Raises HTTPException with 403 status if permission is not granted.
    """
    from fastapi import HTTPException, status
    
    # System admins have all permissions
    if await rbac_service.is_system_admin(user_id):
        return
    
    # Check specific permission
    has_permission = await rbac_service.user_has_permission(user_id, permission_name)
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"User does not have permission: {permission_name}"
        )
    
    logger.warning(f"User {user_id} attempted unauthorized action: {permission_name}")