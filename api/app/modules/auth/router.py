from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from ipaddress import ip_address
from logging import getLogger
from typing import Annotated, Any

from asyncpg import InterfaceError, PostgresError  # type: ignore[import-untyped]
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy.exc import SQLAlchemyError

from app.modules.auth.challenges import begin_login, finish_login
from app.modules.auth.dependencies import (
    AuthDatabase,
    AuthService,
    DatabaseSession,
    PlatformIdentity,
    require_platform_roles,
)
from app.modules.auth.errors import AuthError
from app.modules.auth.schemas import (
    AuthErrorResponse,
    ChangePasswordRequest,
    LoginChallengeResponse,
    LoginCredentials,
    LoginRequest,
    PlatformProfile,
    RefreshRequest,
    TokenPair,
    VerifyLoginRequest,
)
from app.modules.auth.sessions import logout, refresh
from app.modules.users.models import PlatformRole, User

_NO_STORE = {"Cache-Control": "no-store"}
_MAX_BODY_BYTES = 4096
logger = getLogger("uvicorn.error")


async def bounded_request(request: Request) -> Request:
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > _MAX_BODY_BYTES:
            raise HTTPException(413, "Authentication request is too large.")
        body.extend(chunk)

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": bytes(body), "more_body": False}

    return Request(request.scope, receive)


class AuthRoute(APIRoute):
    resource = "authentication"

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        original = super().get_route_handler()

        async def sanitized(request: Request) -> Response:
            try:
                if request.method in {"POST", "PATCH"}:
                    request = await bounded_request(request)
                response = await original(request)
            except RequestValidationError as exc:
                detail = f"Invalid {self.resource} request."
                if any(
                    error["type"] == "password_confirmation_mismatch"
                    for error in exc.errors()
                ):
                    detail = "New passwords must match."
                raise HTTPException(422, detail, headers=_NO_STORE) from None
            except AuthError as exc:
                headers = dict(_NO_STORE)
                if exc.status_code == 401:
                    headers["WWW-Authenticate"] = "Bearer"
                if exc.retry_after is not None:
                    headers["Retry-After"] = str(exc.retry_after)
                raise HTTPException(
                    exc.status_code, exc.detail, headers=headers
                ) from None
            except HTTPException as exc:
                headers = dict(exc.headers or {}) | _NO_STORE
                raise HTTPException(
                    exc.status_code, exc.detail, headers=headers
                ) from None
            except (SQLAlchemyError, PostgresError, InterfaceError, OSError) as exc:
                driver = getattr(exc, "orig", exc)
                logger.warning(
                    "Platform database failure resource=%s operation=%s error=%s sqlstate=%s",
                    self.resource,
                    self.name,
                    type(driver).__name__,
                    getattr(driver, "sqlstate", None),
                )
                raise HTTPException(
                    503, f"Platform {self.resource} unavailable.", headers=_NO_STORE
                ) from None
            response.headers.update(_NO_STORE)
            return response

        return sanitized


router = APIRouter(
    prefix="/api/v1/platform/auth",
    tags=["Platform authentication"],
    route_class=AuthRoute,
    responses={
        401: {
            "model": AuthErrorResponse,
            "description": "Invalid or expired credentials.",
        },
        422: {
            "model": AuthErrorResponse,
            "description": "Invalid authentication request.",
        },
        503: {"model": AuthErrorResponse, "description": "Authentication unavailable."},
    },
)
protected_errors: dict[int | str, dict[str, Any]] = {
    403: {"model": AuthErrorResponse, "description": "Platform role denied."}
}
body_errors: dict[int | str, dict[str, Any]] = {
    413: {"model": AuthErrorResponse, "description": "Request body exceeds 4 KiB."}
}
rate_errors: dict[int | str, dict[str, Any]] = {
    429: {
        "model": AuthErrorResponse,
        "description": "Authentication rate limit exceeded.",
    }
}


def client_info(request: Request) -> tuple[str | None, str | None]:
    # Uvicorn resolves trusted proxy headers before this code sees the ASGI scope.
    try:
        address = str(ip_address(request.client.host)) if request.client else None
    except ValueError:
        address = None
    agent = request.headers.get("user-agent", "")[:256].replace("\x00", "")
    return address, agent or None


@router.post(
    "/login",
    summary="Sign in as a platform superadmin",
    description="Exchange email, password, and a fresh authenticator code for a platform token pair.",
    responses=body_errors | rate_errors,
)
async def login_endpoint(
    payload: LoginRequest, request: Request, auth: AuthService, database: AuthDatabase
) -> TokenPair:
    async with database.login_session() as db:
        return await auth.login(
            db,
            payload.email,
            payload.password.get_secret_value(),
            payload.totp_code,
            *client_info(request),
        )


@router.post(
    "/login/start",
    summary="Verify platform login credentials",
    description="Exchange valid superadmin credentials for a five-minute authenticator challenge. No access or refresh tokens are issued.",
    responses=body_errors
    | rate_errors
    | {
        403: {
            "model": AuthErrorResponse,
            "description": "Authenticator enrollment required.",
        },
    },
)
async def start_login_endpoint(
    payload: LoginCredentials,
    request: Request,
    auth: AuthService,
    database: AuthDatabase,
) -> LoginChallengeResponse:
    async with database.login_session() as db:
        return await begin_login(
            db,
            auth,
            payload.email,
            payload.password.get_secret_value(),
            client_info(request)[0],
        )


@router.post(
    "/login/verify",
    summary="Verify a platform authenticator code",
    description="Consume a valid login challenge and a fresh authenticator code to issue a platform token pair.",
    responses=body_errors
    | rate_errors
    | {
        410: {
            "model": AuthErrorResponse,
            "description": "Sign-in challenge is expired, replaced, or consumed.",
        },
    },
)
async def verify_login_endpoint(
    payload: VerifyLoginRequest,
    request: Request,
    auth: AuthService,
    database: AuthDatabase,
) -> TokenPair:
    received_at = datetime.now(UTC)
    async with database.login_session() as db:
        return await finish_login(
            db,
            auth,
            payload.challenge.get_secret_value(),
            payload.totp_code,
            received_at,
            *client_info(request),
        )


@router.post(
    "/refresh",
    summary="Rotate a platform refresh token",
    description="Replace the current session token pair. Reusing a rotated refresh token revokes its token family.",
    responses=body_errors,
)
async def refresh_endpoint(
    payload: RefreshRequest, request: Request, auth: AuthService, db: DatabaseSession
) -> TokenPair:
    return await refresh(
        db, auth.tokens, payload.refresh_token.get_secret_value(), *client_info(request)
    )


@router.post(
    "/logout",
    status_code=204,
    summary="Revoke the current platform session",
    responses=protected_errors | body_errors,
)
async def logout_endpoint(db: DatabaseSession, identity: PlatformIdentity) -> None:
    await logout(db, identity, all_sessions=False)


@router.post(
    "/logout-all",
    status_code=204,
    summary="Revoke all of the current user's sessions",
    responses=protected_errors | body_errors,
)
async def logout_all_endpoint(db: DatabaseSession, identity: PlatformIdentity) -> None:
    await logout(db, identity, all_sessions=True)


@router.get(
    "/me",
    summary="Read the current platform superadmin profile",
    responses=protected_errors,
)
async def me_endpoint(
    user: Annotated[User, Depends(require_platform_roles(PlatformRole.SUPER_ADMIN))],
) -> PlatformProfile:
    return PlatformProfile.model_validate(user)


@router.post(
    "/change-password",
    status_code=204,
    summary="Change your platform superadmin password",
    description="Requires an authenticated superadmin session, the current password, "
    "and matching new and confirmation passwords of 8–128 characters. "
    "A successful change revokes all sessions and requires signing in again.",
    responses=protected_errors
    | body_errors
    | rate_errors
    | {
        422: {
            "model": AuthErrorResponse,
            "description": "Invalid password entries, mismatched confirmation, or unchanged password.",
        },
    },
)
async def change_password_endpoint(
    payload: ChangePasswordRequest,
    db: DatabaseSession,
    identity: PlatformIdentity,
    auth: AuthService,
) -> None:
    await auth.change_password(
        db,
        identity,
        payload.current_password.get_secret_value(),
        payload.new_password.get_secret_value(),
    )
