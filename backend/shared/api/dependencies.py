"""
Router-wide authentication.

Every route mounted on the protected router requires a logged-in user
(JWT bearer token). A route can also accept an API key (X-API-Key header)
by marking its endpoint with ``@accepts_api_key``; the route then does its
own check with ``get_current_user_or_api_key``.

On top of that, each router is mounted with a ``permission_policy``: reads
(GET/HEAD) need one permission and writes need another. An endpoint that
needs something else declares it with ``@requires_permission("...")``.
System admins (``is_superuser`` or the ``super_admin`` role) pass every
check. The policy for each router is in ``shared/api/__init__.py``.

Routes that must stay public (login, register, token refresh, password
reset) live on the auth router, which is mounted outside the protected
router in ``shared/api/__init__.py``.
"""

from typing import Callable, Optional, TypeVar

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from ..database.connection import get_async_db
from .auth import get_api_key, get_current_user, security_optional

F = TypeVar("F", bound=Callable)

_API_KEY_FLAG = "__accepts_api_key__"


def accepts_api_key(endpoint: F) -> F:
    """Mark an endpoint as callable with an API key instead of a user token.

    Place it below the ``@router.<method>`` decorator so the flag is set
    before the route is registered.
    """
    setattr(endpoint, _API_KEY_FLAG, True)
    return endpoint


async def require_authentication(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_optional),
    db: AsyncSession = Depends(get_async_db),
):
    """Reject the request unless it carries a valid user token, or a valid
    API key for an endpoint marked with ``@accepts_api_key``."""
    endpoint = request.scope.get("endpoint")
    api_key = request.headers.get("X-API-Key")

    if api_key and getattr(endpoint, _API_KEY_FLAG, False):
        return await get_api_key(api_key, db)

    if credentials:
        return await get_current_user(credentials, db)

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


_PERMISSION_ATTR = "__required_permission__"
_READ_METHODS = {"GET", "HEAD", "OPTIONS"}


def requires_permission(permission: str) -> Callable[[F], F]:
    """Override the router's permission policy for one endpoint.

    Place it below the ``@router.<method>`` decorator.
    """
    def mark(endpoint: F) -> F:
        setattr(endpoint, _PERMISSION_ATTR, permission)
        return endpoint
    return mark


async def _user_for(principal, db: AsyncSession):
    """The user whose permissions apply: the caller, or an API key's owner."""
    from ..models.api_key import APIKey
    from ..services.auth import AuthService

    if not isinstance(principal, APIKey):
        return principal
    owner = await AuthService(db).get_user_by_id(principal.user_id)
    if owner is None or not owner.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key owner is not active",
        )
    return owner


async def has_permission(user, permission: str, db: AsyncSession) -> bool:
    """Whether the user holds the permission. System admins hold every one."""
    from ..services.rbac import RBACService

    if getattr(user, "is_system_admin", False):
        return True
    return await RBACService(db).user_has_permission(user.id, permission)


def permission_policy(read: Optional[str], write: Optional[str]):
    """Router dependency: ``read`` for GET/HEAD, ``write`` for other methods.

    ``None`` means any authenticated caller.
    """
    async def check_permission(
        request: Request,
        principal=Depends(require_authentication),
        db: AsyncSession = Depends(get_async_db),
    ):
        endpoint = request.scope.get("endpoint")
        needed = getattr(endpoint, _PERMISSION_ATTR, None)
        if needed is None:
            needed = read if request.method in _READ_METHODS else write
        if needed is None:
            return principal

        if await has_permission(await _user_for(principal, db), needed, db):
            return principal

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Permission denied: requires '{needed}'",
        )

    check_permission.read_permission = read
    check_permission.write_permission = write
    return check_permission
