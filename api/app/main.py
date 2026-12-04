from typing import Literal

from fastapi import APIRouter, FastAPI
from pydantic import BaseModel, Field

from app.core.config import Settings

API_NAME = "Sautiva API"
API_VERSION = "0.1.0"
router = APIRouter(tags=["Service"])


class ServiceInfo(BaseModel):
    name: str = Field(description="The API service name.")
    version: str = Field(description="The current API version.")
    status: Literal["running"] = Field(description="The API is serving requests.")


class HealthStatus(BaseModel):
    status: Literal["healthy"] = Field(description="The API process is responsive.")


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


def create_app(settings: Settings) -> FastAPI:
    app = FastAPI(
        title=API_NAME,
        description="AI-powered customer service platform",
        version=API_VERSION,
        openapi_url="/openapi.json" if settings.expose_api_docs else None,
    )
    app.include_router(router)
    return app


app = create_app(Settings())
