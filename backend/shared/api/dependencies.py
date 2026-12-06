"""
Router-wide authentication.

Every route mounted on the protected router requires a logged-in user
(JWT bearer token). A route can also accept an API key (X-API-Key header)
by marking its endpoint with ``@accepts_api_key``; the route then does its
own check with ``get_current_user_or_api_key``.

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
