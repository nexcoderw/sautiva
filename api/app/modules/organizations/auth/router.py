from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import delete

from app.modules.auth.dependencies import DatabaseSession
from app.modules.organizations.auth.login import OwnerLogin
from app.modules.organizations.auth.models import OwnerPortalSession
from app.modules.organizations.auth.schemas import (
    IssuedSession,
    Login,
    LoginChallenge,
    OrganizationAccess,
    SessionView,
    Verify,
)
from app.modules.organizations.auth.session import current_session, session_digest
from app.modules.organizations.router import OrganizationRoute
from app.modules.organizations.service import fail

router = APIRouter(
    prefix="/api/v1/owner",
    tags=["Organization owner access"],
    route_class=OrganizationRoute,
    responses={
        401: {
            "description": "Credentials, email code or owner session could not be verified."
        },
        503: {"description": "Required email or database services are unavailable."},
    },
)
bearer = HTTPBearer(auto_error=False, scheme_name="OrganizationOwnerSession")


def owner_login(request: Request) -> OwnerLogin:
    service: OwnerLogin | None = request.app.state.owner_login
    if service is None:
        raise fail(503, "OWNER_LOGIN_UNAVAILABLE")
    return service


def owner_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)],
) -> str:
    if credentials is None:
        raise fail(401, "OWNER_SESSION_INVALID")
    return credentials.credentials


LoginService = Annotated[OwnerLogin, Depends(owner_login)]
SessionToken = Annotated[str, Depends(owner_token)]


@router.post(
    "/auth/login",
    summary="Verify the owner password and send an email code",
    responses={
        409: {
            "description": "The organization is pending or the owner must select an organization."
        },
        429: {"description": "Too many sign-in or code delivery attempts."},
    },
)
async def login(
    body: Login, db: DatabaseSession, service: LoginService, request: Request
) -> LoginChallenge:
    """For owners with multiple active memberships, supply organizationSlug to select one."""
    return await service.start(db, request, body)


@router.post(
    "/auth/email-otp/verify",
    summary="Exchange a valid email code for an organization owner session",
    responses={429: {"description": "Too many email code attempts."}},
)
async def verify(
    body: Verify, db: DatabaseSession, service: LoginService, request: Request
) -> IssuedSession:
    """Consume the single-use code and return an opaque bearer bound to one verified membership."""
    return await service.verify(db, request, body)


@router.get("/auth/session", summary="Read the current owner session")
async def session(db: DatabaseSession, token: SessionToken) -> SessionView:
    """Check the live identity, credential version, membership, organization state and expiry."""
    return await current_session(db, token)


@router.get(
    "/organizations/{organization_id}/dashboard", summary="Read the owner dashboard"
)
async def dashboard(
    organization_id: UUID, db: DatabaseSession, token: SessionToken
) -> OrganizationAccess:
    """Return the selected workspace only when the session is bound to that organization."""
    return (await current_session(db, token, organization_id)).organizations[0]


@router.post(
    "/auth/logout", status_code=204, summary="Revoke the current owner session"
)
async def logout(db: DatabaseSession, token: SessionToken) -> None:
    """Revoke the supplied session even when its organization has since been suspended."""
    async with db.begin():
        await db.execute(
            delete(OwnerPortalSession).where(
                OwnerPortalSession.token_hash == session_digest(token)
            )
        )
