from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Header

from app.core.config import Settings
from app.modules.organizations.schemas import (
    OrganizationSlug,
    validate_organization_slug,
)

PortalTenant = Annotated[
    OrganizationSlug | None, Header(alias="X-Sautiva-Organization")
]


def organization_origin(settings: Settings, slug: str) -> str:
    """Build a tenant origin from configuration and the persisted organization slug."""
    validate_organization_slug(slug)
    base = urlsplit(settings.owner_invitation_portal_origin)
    assert base.hostname is not None
    port = f":{base.port}" if base.port is not None else ""
    return f"{base.scheme}://{slug}.{base.hostname}{port}"
