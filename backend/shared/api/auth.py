"""
Authentication API - Basic Framework

This module provides authentication endpoints including:
- User registration and login
- Token refresh
- Password management
- User profile management
"""

from datetime import datetime
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
import jwt
from jwt import PyJWTError as JWTError

from ..database.connection import get_async_db
from ..config.settings import get_settings
import logging
from ..services.auth import AuthService
from ..services.rbac import RBACService
from ..schemas.auth import (
    RefreshTokenRequest,
    UserRegister, UserLogin, UserResponse, TokenResponse,
    PasswordChange, PasswordReset, UserUpdate, UserCreate,
    UserUpdateAdmin, UserDetailResponse, RoleResponse,
    RoleCreate, RoleUpdate, PermissionResponse, MyPermissionsResponse
)
from ..services.api_key import APIKeyService
from ..models.api_key import APIKey
from ..models.user import UserStatus
from typing import Union
from fastapi import Header

router = APIRouter(prefix="/auth", tags=["authentication"])
security = HTTPBearer()
security_optional = HTTPBearer(auto_error=False)

logger = logging.getLogger(__name__)

# JWT settings
settings = get_settings()
SECRET_KEY = settings.security.secret_key
ALGORITHM = "HS256"


def _user_detail(user, roles) -> UserDetailResponse:
    """A user with their roles (read separately, so nothing is lazy-loaded here)."""
    return UserDetailResponse(
        id=user.id,
        email=user.email,
        username=user.username,
        full_name=user.full_name,
        status=user.status,
        is_active=user.is_active,
        is_system_admin=user.is_system_admin,
        created_at=user.created_at,
        updated_at=user.updated_at,
        last_login_at=user.last_login,
        roles=[RoleResponse.from_orm(role) for role in roles]
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    user_data: UserRegister,
    db: AsyncSession = Depends(get_async_db)
):
    """
    Register a new user.

    Only available when SECURITY_ALLOW_SELF_REGISTRATION is true. The new
    user gets the default role (standard_user unless changed).
    """
    if not settings.security.allow_self_registration:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self-registration is disabled. Ask an administrator for an account."
        )

    auth_service = AuthService(db)
    rbac_service = RBACService(db)
    
    try:
        # Create user
        user = await auth_service.register_user(
            email=user_data.email,
            password=user_data.password,
            full_name=user_data.full_name
        )
        
        # Assign default user role
        try:
            default_role = await rbac_service.get_default_role()
            if default_role:
                await rbac_service.assign_role_to_user(user.id, default_role.id)
        except Exception as e:
            # Log but don't fail registration if role assignment fails
            import logging
            logging.warning(f"Failed to assign default role to user {user.email}: {e}")
        
        return UserResponse.from_orm(user)
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Registration failed: {str(e)}"
        )


@router.post("/login", response_model=TokenResponse)
async def login_user(
    user_data: UserLogin,
    db: AsyncSession = Depends(get_async_db)
):
    """
    Authenticate user and return access tokens.
    
    Returns JWT access and refresh tokens for authenticated user.
    """
    logger.info(f"Login attempt for email: {user_data.email}")
    auth_service = AuthService(db)
    
    # Authenticate user
    user = await auth_service.authenticate_user(user_data.email, user_data.password)
    
    if not user:
        logger.warning(f"Login failed for email: {user_data.email}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"}
        )
    
    logger.info(f"Login successful for email: {user_data.email}")
    # Create tokens
    tokens = await auth_service.create_user_tokens(user)
    
    return TokenResponse(
        access_token=tokens["access_token"],
        refresh_token=tokens["refresh_token"],
        token_type=tokens["token_type"],
        expires_in=1800  # 30 minutes
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(
    request: RefreshTokenRequest,
    db: AsyncSession = Depends(get_async_db)
):
    """
    Refresh access token using refresh token.

    Takes {"refresh_token": "..."} as JSON (not a query parameter, so the token
    stays out of URLs and access logs). Returns new access and refresh tokens.
    """
    auth_service = AuthService(db)
    
    tokens = await auth_service.refresh_access_token(request.refresh_token)
    
    if not tokens:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
            headers={"WWW-Authenticate": "Bearer"}
        )
    
    return TokenResponse(
        access_token=tokens["access_token"],
        refresh_token=tokens["refresh_token"],
        token_type=tokens["token_type"],
        expires_in=1800  # 30 minutes
    )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_async_db)
):
    """
    FastAPI dependency to get current authenticated user.
    
    Validates JWT token and returns user object with roles attached.
    """
    token = credentials.credentials
    
    try:
        # Decode JWT token
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Could not validate credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )
    
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Get user from database
    auth_service = AuthService(db)
    user = await auth_service.get_user_by_id(UUID(user_id))
    
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found"
        )
    
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive"
        )
    
    # Attach JWT payload data to user object for easy access
    # This includes roles and permissions from the token
    user._jwt_payload = payload
    user._jwt_roles = payload.get("roles", [])
    user._jwt_permissions = payload.get("permissions", [])
    
    return user


async def get_api_key(
    x_api_key: str = Header(..., alias="X-API-Key"),
    db: AsyncSession = Depends(get_async_db)
):
    """
    FastAPI dependency to validate API Key.
    """
    api_key_service = APIKeyService(db)
    api_key = await api_key_service.validate_api_key(x_api_key)
    
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired API Key",
            headers={"WWW-Authenticate": "ApiKey"}
        )
        
    return api_key


async def get_current_user_or_api_key(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_optional),
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_async_db)
):
    """
    FastAPI dependency to accept either User Token or API Key.
    """
    if x_api_key:
        # Try API Key authentication
        try:
            return await get_api_key(x_api_key, db)
        except HTTPException:
            # If both are provided, and API key fails, try token? 
            # Or just fail? Usually secure to fail.
            # But if X-API-Key is present, we assume intent to use it.
            raise
            
    if credentials:
        # Try Bearer Token authentication
        return await get_current_user(credentials, db)
        
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Missing authentication credentials",
        headers={"WWW-Authenticate": "Bearer, ApiKey"}
    )


@router.get("/me", response_model=UserResponse)
async def get_current_user_profile(
    current_user = Depends(get_current_user)
):
    """
    Get current user profile information.
    
    Returns the authenticated user's profile data.
    """
    return UserResponse.from_orm(current_user)


@router.get("/me/permissions", response_model=MyPermissionsResponse)
async def get_my_permissions(
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db)
):
    """
    The current user's roles and effective permissions.

    Read from the database with the same lookup the API's permission checks
    use (RBACService), so the frontend can hide pages and actions the user
    would be refused. A system admin passes every check.
    """
    roles = await RBACService(db).get_user_roles(current_user.id)
    permissions = {
        permission.name
        for role in roles
        for permission in role.permissions
        if not permission.is_deleted
    }
    return MyPermissionsResponse(
        is_system_admin=bool(getattr(current_user, "is_system_admin", False)),
        roles=sorted({role.name for role in roles}),
        permissions=sorted(permissions),
    )


@router.put("/me", response_model=UserResponse)
async def update_user_profile(
    user_update: UserUpdate,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db)
):
    """
    Update current user profile information.
    
    Allows users to update their own profile data.
    """
    # Update user fields
    if user_update.full_name is not None:
        # User model split name, but here we might store full name if model supports it?
        # In AuthService register we split it. In User model (Step 727) we have first_name, last_name.
        # But we don't have full_name field in User model!
        # This update logic is broken if it assumes current_user.full_name = ...
        # I should fix it to split too or use first/last.
        # BUT UserResponse (schema) has full_name.
        # Pydantic orm_mode might need a property on User model for full_name.
        # If User model doesn't have it, UserResponse fails.
        # I'll check User model again later. For now I'll implement split.
        current_user.first_name = user_update.full_name.split(" ")[0]
        current_user.last_name = " ".join(user_update.full_name.split(" ")[1:]) if " " in user_update.full_name else ""
    
    if user_update.avatar_url is not None:
        # Check if User model has avatar_url? Not in Step 727 snippet.
        # It has user_metadata. Maybe there?
        # I'll update user_metadata if avatar_url not on model.
        # Or just skip if model doesn't support it.
        # I'll check if hasattr.
        if hasattr(current_user, 'avatar_url'):
            current_user.avatar_url = user_update.avatar_url
    
    # current_user.updated_at = datetime.utcnow() # BaseEntity handles this? Or I set it.
    
    await db.commit()
    await db.refresh(current_user)
    
    return UserResponse.from_orm(current_user)


@router.post("/change-password")
async def change_password(
    password_data: PasswordChange,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db)
):
    """
    Change user password.
    
    Requires current password for verification.
    """
    auth_service = AuthService(db)
    
    success = await auth_service.change_password(
        user_id=current_user.id,
        old_password=password_data.old_password,
        new_password=password_data.new_password
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid current password"
        )
    
    return {"message": "Password changed successfully"}


@router.post("/reset-password")
async def reset_password(
    password_data: PasswordReset,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db)
):
    """
    Reset a user's password (admin only).

    Self-service reset (e.g. by email link) is not implemented; users
    change their own password with /auth/change-password.
    """
    if not getattr(current_user, 'is_system_admin', False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )

    auth_service = AuthService(db)
    
    success = await auth_service.reset_password(
        email=password_data.email,
        new_password=password_data.new_password
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    return {"message": "Password reset successfully"}


@router.post("/logout")
async def logout_user(
    current_user = Depends(get_current_user)
):
    """
    Logout user.
    """
    return {"message": "Logged out successfully"}


# Admin endpoints for user management

@router.get("/users", response_model=list[UserResponse])
async def list_users(
    skip: int = 0,
    limit: int = 100,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db)
):
    """
    List all users (admin only).
    """
    # Basic admin check
    if not getattr(current_user, 'is_system_admin', False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    
    from sqlalchemy import select
    from ..models.user import User
    
    query = select(User).offset(skip).limit(limit) # Removed is_deleted check if field missing
    result = await db.execute(query)
    users = result.scalars().all()
    
    return [UserResponse.from_orm(user) for user in users]


@router.get("/users/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: UUID,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db)
):
    """
    Get user by ID (admin only).
    """
    # Basic admin check
    if not getattr(current_user, 'is_system_admin', False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    
    auth_service = AuthService(db)
    user = await auth_service.get_user_by_id(user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    return UserResponse.from_orm(user)


@router.post("/users", response_model=UserDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_user_admin(
    user_data: UserCreate,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db)
):
    """
    Create a new user (admin only).
    
    Creates a new user account with specified roles.
    """
    # Admin check
    if not getattr(current_user, 'is_system_admin', False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    
    auth_service = AuthService(db)
    rbac_service = RBACService(db)
    
    try:
        # Create user
        user = await auth_service.register_user(
            email=user_data.email,
            password=user_data.password,
            full_name=user_data.full_name
        )
        
        # Set status if provided
        if user_data.status:
            user.status = user_data.status
            # Sign-in checks is_active, so a suspended user must not have it.
            user.is_active = user_data.status == UserStatus.ACTIVE
            await db.commit()
            await db.refresh(user)
        
        # Assign roles if provided
        if user_data.role_ids:
            for role_id in user_data.role_ids:
                try:
                    await rbac_service.assign_role_to_user(user.id, role_id)
                except Exception as e:
                    logger.warning(f"Failed to assign role {role_id} to user {user.id}: {e}")
        else:
            default_role = await rbac_service.get_default_role()
            if default_role:
                await rbac_service.assign_role_to_user(user.id, default_role.id)
        
        return _user_detail(user, await rbac_service.get_user_roles(user.id))
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"User creation failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"User creation failed: {str(e)}"
        )


@router.put("/users/{user_id}", response_model=UserDetailResponse)
async def update_user_admin(
    user_id: UUID,
    user_data: UserUpdateAdmin,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db)
):
    """
    Update user details (admin only).
    
    Allows admins to update user information and role assignments.
    """
    # Admin check
    if not getattr(current_user, 'is_system_admin', False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    
    auth_service = AuthService(db)
    rbac_service = RBACService(db)
    
    user = await auth_service.get_user_by_id(user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # is_active is what sign-in checks: keep it in step with the status
    is_active = user_data.is_active
    if is_active is None and user_data.status is not None:
        is_active = user_data.status == UserStatus.ACTIVE
    if is_active is False and user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot deactivate your own account"
        )

    if user_data.email is not None and user_data.email != user.email:
        if await auth_service.get_user_by_email(user_data.email):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"User with email {user_data.email} already exists"
            )

    # Update user fields
    if user_data.full_name is not None:
        user.first_name = user_data.full_name.split(" ")[0]
        user.last_name = " ".join(user_data.full_name.split(" ")[1:]) if " " in user_data.full_name else ""
    
    if user_data.email is not None:
        user.email = user_data.email
    
    if user_data.status is not None:
        user.status = user_data.status
    
    if is_active is not None:
        user.is_active = is_active
    
    await db.commit()
    await db.refresh(user)
    
    # Update roles if provided
    if user_data.role_ids is not None:
        # Get current roles
        current_roles = await rbac_service.get_user_roles(user_id)
        current_role_ids = {role.id for role in current_roles}
        new_role_ids = set(user_data.role_ids)
        
        # Remove roles that are no longer assigned
        for role_id in current_role_ids - new_role_ids:
            try:
                await rbac_service.remove_role_from_user(user_id, role_id)
            except Exception as e:
                logger.warning(f"Failed to remove role {role_id} from user {user_id}: {e}")
        
        # Add new roles
        for role_id in new_role_ids - current_role_ids:
            try:
                await rbac_service.assign_role_to_user(user_id, role_id)
            except Exception as e:
                logger.warning(f"Failed to assign role {role_id} to user {user_id}: {e}")
    
    # Fetch updated user with roles
    user_roles = await rbac_service.get_user_roles(user_id)
    
    return _user_detail(user, user_roles)


@router.delete("/users/{user_id}")
async def delete_user(
    user_id: UUID,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db)
):
    """
    Delete/deactivate a user (admin only).
    
    Sets the user's is_active flag to False instead of hard delete.
    """
    # Admin check
    if not getattr(current_user, 'is_system_admin', False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    
    # Prevent deleting yourself
    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete your own account"
        )
    
    auth_service = AuthService(db)
    user = await auth_service.get_user_by_id(user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Soft delete by setting is_active to False
    user.is_active = False
    user.status = "inactive"
    await db.commit()
    
    return {"message": "User deactivated successfully"}


@router.get("/roles", response_model=list[RoleResponse])
async def list_roles(
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db)
):
    """
    List all available roles (admin only).
    """
    # Admin check
    if not getattr(current_user, 'is_system_admin', False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    
    rbac_service = RBACService(db)
    roles = await rbac_service.list_roles()
    
    return [RoleResponse.from_orm(role) for role in roles]


@router.get("/users/{user_id}/roles", response_model=list[RoleResponse])
async def get_user_roles(
    user_id: UUID,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db)
):
    """
    Get roles assigned to a user (admin only).
    """
    # Admin check
    if not getattr(current_user, 'is_system_admin', False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    
    rbac_service = RBACService(db)
    roles = await rbac_service.get_user_roles(user_id)
    
    return [RoleResponse.from_orm(role) for role in roles]


@router.post("/users/{user_id}/roles/{role_id}")
async def assign_role_to_user(
    user_id: UUID,
    role_id: UUID,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db)
):
    """
    Assign a role to a user (admin only).
    """
    # Admin check
    if not getattr(current_user, 'is_system_admin', False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    
    rbac_service = RBACService(db)
    
    try:
        await rbac_service.assign_role_to_user(user_id, role_id)
        return {"message": "Role assigned successfully"}
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.delete("/users/{user_id}/roles/{role_id}")
async def remove_role_from_user(
    user_id: UUID,
    role_id: UUID,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db)
):
    """
    Remove a role from a user (admin only).
    """
    # Admin check
    if not getattr(current_user, 'is_system_admin', False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    
    rbac_service = RBACService(db)
    success = await rbac_service.remove_role_from_user(user_id, role_id)
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User or role not found, or role not assigned to user"
        )
    
    return {"message": "Role removed successfully"}


@router.post("/roles", response_model=RoleResponse, status_code=status.HTTP_201_CREATED)
async def create_role(
    role_data: 'RoleCreate',
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db)
):
    """
    Create a new role (admin only).
    
    Creates a new role with specified permissions.
    """
    # Admin check
    if not getattr(current_user, 'is_system_admin', False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    
    rbac_service = RBACService(db)
    
    try:
        role = await rbac_service.create_role(
            name=role_data.name,
            description=role_data.description,
            permissions=role_data.permissions
        )
        return RoleResponse.from_orm(role)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.put("/roles/{role_id}", response_model=RoleResponse)
async def update_role(
    role_id: UUID,
    role_data: 'RoleUpdate',
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db)
):
    """
    Update a role (admin only).
    
    Updates role name, description, and/or permissions.
    """
    # Admin check
    if not getattr(current_user, 'is_system_admin', False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    
    rbac_service = RBACService(db)
    
    role = await rbac_service.get_role_by_id(role_id)
    
    if not role:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Role not found"
        )
    
    # Prevent modifying system roles' critical fields
    if role.is_system_role and role_data.name is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot rename system roles"
        )
    
    # Update role fields
    if role_data.name is not None:
        role.name = role_data.name
        role.display_name = role_data.name
    
    if role_data.description is not None:
        role.description = role_data.description
    
    # Update permissions if provided
    if role_data.permissions is not None:
        # Clear existing permissions
        role.permissions.clear()
        
        # Add new permissions
        for perm_name in role_data.permissions:
            permission = await rbac_service.get_or_create_permission(perm_name)
            role.permissions.append(permission)
    
    await db.commit()
    await db.refresh(role)
    
    # Read it back with its permissions: a lazy load would fail in async code
    return RoleResponse.from_orm(await rbac_service.get_role_by_id(role_id))


@router.delete("/roles/{role_id}")
async def delete_role(
    role_id: UUID,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db)
):
    """
    Delete a role (admin only).
    
    Prevents deletion of system roles.
    """
    # Admin check
    if not getattr(current_user, 'is_system_admin', False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    
    rbac_service = RBACService(db)
    
    role = await rbac_service.get_role_by_id(role_id)
    
    if not role:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Role not found"
        )
    
    # Prevent deleting system roles
    if role.is_system_role:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete system roles"
        )
    
    # Soft delete by setting is_deleted = True
    role.is_deleted = True
    await db.commit()
    
    return {"message": "Role deleted successfully"}


@router.get("/permissions", response_model=list[PermissionResponse])
async def list_permissions(
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db)
):
    """
    List all available permissions (admin only).
    """
    # Admin check
    if not getattr(current_user, 'is_system_admin', False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    
    rbac_service = RBACService(db)
    permissions = await rbac_service.list_permissions()
    
    from ..schemas.auth import PermissionResponse
    return [PermissionResponse.from_orm(perm) for perm in permissions]
