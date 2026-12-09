from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import Database, get_database, get_db_session
from app.modules.auth.errors import AuthError, unauthorized
from app.modules.auth.service import PlatformAuth
from app.modules.auth.sessions import verified_user
from app.modules.auth.tokens import AccessIdentity
from app.modules.users.models import PlatformRole, User

DatabaseSession = Annotated[AsyncSession, Depends(get_db_session, scope="function")]
AuthDatabase = Annotated[Database, Depends(get_database)]
_bearer = HTTPBearer(
    auto_error=False, bearerFormat="JWT", scheme_name="PlatformAccessToken"
)


def get_platform_auth(request: Request) -> PlatformAuth:
    auth: PlatformAuth | None = request.app.state.platform_auth
    if auth is None:
        raise AuthError(503, "Platform authentication unavailable.")
    return auth


AuthService = Annotated[PlatformAuth, Depends(get_platform_auth)]


def get_platform_identity(
    auth: AuthService,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(_bearer)],
) -> AccessIdentity:
    if credentials is not None:
        identity = auth.tokens.decode(credentials.credentials)
        if identity is not None:
            return identity
    raise unauthorized()


PlatformIdentity = Annotated[AccessIdentity, Depends(get_platform_identity)]


def require_platform_roles(*roles: PlatformRole) -> Callable[..., Awaitable[User]]:
    allowed = frozenset(roles)

    async def current_user(db: DatabaseSession, identity: PlatformIdentity) -> User:
        async with db.begin():
            return await verified_user(db, identity, allowed)

    return current_user
