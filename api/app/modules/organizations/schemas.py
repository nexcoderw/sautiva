import re
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    PlainSerializer,
    StringConstraints,
)
from pydantic.alias_generators import to_camel

from app.modules.organizations.models import (
    DeliveryStatus,
    InvitationStatus,
    OrganizationStatus,
)
from app.modules.users.validation import NormalizedEmail

RESERVED_SLUGS = frozenset(
    [
        "admin",
        "api",
        "app",
        "www",
        "auth",
        "login",
        "member",
        "members",
        "portal",
        "dashboard",
        "billing",
        "support",
        "status",
        "static",
        "assets",
        "cdn",
        "mail",
        "notify",
        "dev",
        "staging",
        "test",
        "localhost",
        "account",
        "accounts",
        "oauth",
        "console",
        "internal",
        "health",
        "metrics",
        "production",
        "development",
        "bootstrap",
    ]
)


def timestamp(value: datetime) -> str:
    return (
        value.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    )


def validate_name(value: str) -> str:
    if "\x00" in value or len(value.encode("utf-16-le")) > 320:
        raise ValueError("Enter a valid name of up to 160 characters.")
    return value


Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=160),
    AfterValidator(validate_name),
]
WireDate = Annotated[datetime, PlainSerializer(timestamp, return_type=str)]


class RequestBody(BaseModel):
    model_config = ConfigDict(
        extra="forbid", alias_generator=to_camel, hide_input_in_errors=True
    )


class ResponseBody(BaseModel):
    model_config = ConfigDict(
        from_attributes=True, alias_generator=to_camel, populate_by_name=True
    )


class OrganizationUpdate(RequestBody):
    name: Name


def validate_organization_slug(value: str) -> str:
    if value in RESERVED_SLUGS or not re.fullmatch(
        r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", value
    ):
        raise ValueError("Enter a valid, non-reserved subdomain.")
    return value


OrganizationSlug = Annotated[
    str,
    StringConstraints(min_length=3, max_length=63),
    AfterValidator(validate_organization_slug),
]


class OrganizationCreate(OrganizationUpdate):
    slug: OrganizationSlug


class LifecycleUpdate(RequestBody):
    expected_updated_at: Annotated[str, StringConstraints(min_length=24, max_length=40)]


class OrganizationView(ResponseBody):
    id: UUID
    name: str
    slug: str
    status: OrganizationStatus
    created_at: WireDate
    updated_at: WireDate
    activated_at: WireDate | None
    suspended_at: WireDate | None
    archived_at: WireDate | None


class OwnerInvitationCreate(RequestBody):
    display_name: Name
    email: NormalizedEmail


class InvitationView(ResponseBody):
    id: UUID
    organization_id: UUID
    display_name: str
    email: str
    status: InvitationStatus
    delivery_status: DeliveryStatus | None
    created_at: WireDate
    updated_at: WireDate
    sent_at: WireDate | None
    expires_at: WireDate | None
    accepted_at: WireDate | None
    revoked_at: WireDate | None


class Page[T](ResponseBody):
    items: list[T]
    next_cursor: UUID | None


class DeliveryView(ResponseBody):
    status: DeliveryStatus


class InvitationToken(RequestBody):
    token: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{43}$")]


class InvitationPreview(ResponseBody):
    valid: Literal[True] = True
    organization_name: str


class EmptyRequest(RequestBody):
    pass
