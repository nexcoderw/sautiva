from asyncio import timeout
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from asyncpg import InterfaceError, PostgresError  # type: ignore[import-untyped]
from fastapi import APIRouter, FastAPI, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, select, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.db.models import target_metadata
from app.db.session import Database
from app.modules.auth.router import router as platform_auth_router
from app.modules.auth.service import PlatformAuth
from app.modules.organizations.auth.login import OwnerLogin
from app.modules.organizations.auth.router import router as owner_auth_router
from app.modules.organizations.enrollment import router as owner_enrollment_router
from app.modules.organizations.invitations import (
    public as owner_invitation_preview_router,
)
from app.modules.organizations.invitations import router as owner_invitations_router
from app.modules.organizations.router import router as organizations_router

API_NAME = "Sautiva API"
API_VERSION = "0.1.0"
router = APIRouter(tags=["Service"])
auth_schema_ready = select(
    and_(
        *(
            func.to_regclass(table.fullname).is_not(None)
            for table in target_metadata.tables.values()
        )
    )
)


class ServiceInfo(BaseModel):
    name: str = Field(description="The API service name.")
    version: str = Field(description="The current API version.")
    status: Literal["running"] = Field(description="The API is serving requests.")


class HealthStatus(BaseModel):
    status: Literal["healthy"] = Field(description="The API process is responsive.")


class ReadinessStatus(BaseModel):
    status: Literal["ready", "unavailable"] = Field(
        description="Whether PostgreSQL and the configured platform schema are ready."
    )


@router.get(
    "/",
    summary="Get API information",
    description="Return the public service name, version, and running status.",
    response_description="Public API service information.",
)
async def root() -> ServiceInfo:
    return ServiceInfo(name=API_NAME, version=API_VERSION, status="running")


@router.get(
    "/health",
    summary="Check API liveness",
    description="Check whether the API process responds to HTTP requests.",
    response_description="The API process is responsive.",
)
async def health() -> HealthStatus:
    return HealthStatus(status="healthy")


@router.get(
    "/ready",
    summary="Check API readiness",
    description="Verify PostgreSQL connectivity and check for the required tables when platform authentication is configured.",
    response_description="PostgreSQL and the configured schema are ready.",
    responses={
        503: {
            "model": ReadinessStatus,
            "description": "Database or schema unavailable.",
        }
    },
)
async def readiness(request: Request, response: Response) -> ReadinessStatus:
    database: Database | None = request.app.state.database
    if database is not None:
        try:
            async with (
                timeout(database.ready_timeout),
                database.engine.connect() as connection,
            ):
                if request.app.state.platform_auth is not None:
                    ready = await connection.scalar(auth_schema_ready)
                else:
                    await connection.execute(text("SELECT 1"))
                    ready = True
        except (OSError, SQLAlchemyError, PostgresError, InterfaceError):
            # Probes can be public and frequent. Avoid logging driver error details.
            pass
        else:
            if ready:
                return ReadinessStatus(status="ready")

    response.status_code = 503
    return ReadinessStatus(status="unavailable")


def create_app(settings: Settings) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database = Database.from_settings(settings)
        app.state.database = database
        try:
            auth = (
                PlatformAuth(settings)
                if settings.jwt_secret and settings.auth_mfa_encryption_key and database
                else None
            )
            if auth is not None:
                await auth.initialize()
            app.state.platform_auth = auth
            owner_login = (
                OwnerLogin(settings)
                if settings.owner_invitation_email_enabled
                and settings.jwt_secret
                and database
                else None
            )
            if owner_login is not None:
                await owner_login.initialize()
            app.state.owner_login = owner_login
            yield
        finally:
            if database is not None:
                await database.engine.dispose()

    app = FastAPI(
        title=API_NAME,
        description="AI-powered customer service platform",
        version=API_VERSION,
        openapi_url="/openapi.json" if settings.expose_api_docs else None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.include_router(organizations_router)
    app.include_router(owner_invitations_router)
    app.include_router(owner_invitation_preview_router)
    app.include_router(owner_enrollment_router)
    app.include_router(owner_auth_router)
    app.include_router(router)
    app.include_router(platform_auth_router)
    return app


app = create_app(Settings())
