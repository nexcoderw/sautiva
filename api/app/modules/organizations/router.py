from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.dependencies import DatabaseSession, PlatformIdentity
from app.modules.auth.router import AuthRoute
from app.modules.auth.sessions import verified_user
from app.modules.organizations.models import (
    Organization,
    OrganizationStatus,
    OwnerMembership,
)
from app.modules.organizations.schemas import (
    LifecycleUpdate,
    OrganizationCreate,
    OrganizationUpdate,
    OrganizationView,
    Page,
)
from app.modules.organizations.service import (
    LIFECYCLE,
    audit,
    directory_page,
    fail,
    mutation_time,
    organization_by_id,
    require_version,
)
from app.modules.users.models import PlatformRole, User, UserStatus


class OrganizationRoute(AuthRoute):
    resource = "organization service"


async def transaction(
    db: DatabaseSession, identity: PlatformIdentity, request: Request
) -> AsyncIterator[AsyncSession]:
    async with db.begin():
        await verified_user(
            db,
            identity,
            frozenset({PlatformRole.SUPER_ADMIN}),
            lock=request.method != "GET",
        )
        yield db


Transaction = Annotated[AsyncSession, Depends(transaction, scope="function")]
Limit = Annotated[int, Query(ge=1, le=50)]

router = APIRouter(
    prefix="/api/v1/platform/organizations",
    tags=["Platform organizations"],
    route_class=OrganizationRoute,
    responses={
        401: {"description": "An active MFA-verified platform session is required."},
        403: {"description": "The platform role lacks access."},
        404: {"description": "The scoped resource does not exist."},
        409: {"description": "The record conflicts with the requested operation."},
        503: {"description": "Required service or persistence is unavailable."},
    },
)


@router.get("", summary="List platform organizations")
async def list_organizations(
    db: Transaction,
    limit: Limit = 20,
    status: OrganizationStatus | None = None,
    cursor: UUID | None = None,
) -> Page[OrganizationView]:
    """Return a newest-first page. A cursor must belong to the selected status filter."""
    rows, next_cursor = await directory_page(
        db,
        Organization,
        [Organization.status == status] if status else [],
        cursor,
        limit,
    )
    return Page(
        items=[OrganizationView.model_validate(row) for row in rows],
        next_cursor=next_cursor,
    )


@router.get("/{organization_id}", summary="Get an organization")
async def get_organization(organization_id: UUID, db: Transaction) -> OrganizationView:
    """Return the organization profile and its lifecycle timestamps."""
    return OrganizationView.model_validate(
        await organization_by_id(db, organization_id)
    )


@router.post("", status_code=201, summary="Register a pending organization")
async def create_organization(
    body: OrganizationCreate, db: Transaction, identity: PlatformIdentity
) -> OrganizationView:
    """Reserve a unique subdomain and record creation in the same transaction."""
    organization = Organization(
        name=body.name, slug=body.slug, status=OrganizationStatus.PENDING
    )
    db.add(organization)
    try:
        await db.flush()
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise fail(409, "ORGANIZATION_SLUG_UNAVAILABLE") from None
        raise
    audit(
        db,
        organization.id,
        "organization.created",
        actor=identity,
        resulting=organization.status,
    )
    return OrganizationView.model_validate(organization)


@router.patch(
    "/{organization_id}",
    summary="Rename an organization",
    responses={
        412: {"description": "The submitted version is stale."},
        428: {"description": "If-Match is required."},
    },
)
async def update_organization(
    organization_id: UUID,
    body: OrganizationUpdate,
    db: Transaction,
    identity: PlatformIdentity,
    if_match: Annotated[str | None, Header()] = None,
) -> OrganizationView:
    """Update the name only. Send the quoted updatedAt timestamp in If-Match."""
    organization = await organization_by_id(db, organization_id, lock=True)
    version = if_match
    if if_match is not None:
        version = (
            if_match[1:-1]
            if if_match.startswith('"') and if_match.endswith('"')
            else ""
        )
    require_version(organization, version)
    if organization.status == OrganizationStatus.ARCHIVED:
        raise fail(409, "ORGANIZATION_UPDATE_CONFLICT")
    organization.name = body.name
    organization.updated_at = mutation_time(organization.updated_at)
    audit(
        db,
        organization.id,
        "organization.renamed",
        actor=identity,
        changed_field="name",
    )
    return OrganizationView.model_validate(organization)


async def transition(
    db: AsyncSession,
    identity: PlatformIdentity,
    organization_id: UUID,
    body: LifecycleUpdate,
    status: OrganizationStatus,
) -> OrganizationView:
    organization = await organization_by_id(db, organization_id, lock=True)
    require_version(organization, body.expected_updated_at)
    previous = organization.status
    if previous not in LIFECYCLE[status]:
        raise fail(409, "ORGANIZATION_TRANSITION_CONFLICT")
    if status == OrganizationStatus.ACTIVE:
        if previous == OrganizationStatus.SUSPENDED:
            raise fail(503, "SERVICE_UNAVAILABLE")
        verified_owner = await db.scalar(
            select(OwnerMembership.id)
            .join(User, User.id == OwnerMembership.user_id)
            .where(
                OwnerMembership.organization_id == organization.id,
                User.status == UserStatus.ACTIVE,
                User.platform_role.is_(None),
                User.email_verified_at.is_not(None),
            )
            .limit(1)
        )
        if verified_owner is None:
            raise fail(409, "ORGANIZATION_OWNER_ONBOARDING_REQUIRED")
    now = mutation_time(organization.updated_at)
    organization.status = status
    organization.updated_at = now
    if status == OrganizationStatus.ACTIVE:
        organization.activated_at = now
    elif status == OrganizationStatus.SUSPENDED:
        organization.suspended_at = now
    else:
        organization.archived_at = now
    audit(
        db,
        organization.id,
        "organization.lifecycle",
        actor=identity,
        previous=previous,
        resulting=status,
    )
    return OrganizationView.model_validate(organization)


@router.post(
    "/{organization_id}/activation",
    summary="Activate a pending organization with a verified owner",
)
async def activate_organization(
    organization_id: UUID,
    body: LifecycleUpdate,
    db: Transaction,
    identity: PlatformIdentity,
) -> OrganizationView:
    """Activate a pending organization after the invited owner accepts with mailbox proof."""
    return await transition(
        db, identity, organization_id, body, OrganizationStatus.ACTIVE
    )


@router.post("/{organization_id}/suspension", summary="Suspend an active organization")
async def suspend_organization(
    organization_id: UUID,
    body: LifecycleUpdate,
    db: Transaction,
    identity: PlatformIdentity,
) -> OrganizationView:
    """Suspend an active organization using its current updatedAt version."""
    return await transition(
        db, identity, organization_id, body, OrganizationStatus.SUSPENDED
    )


@router.post("/{organization_id}/archival", summary="Archive an organization")
async def archive_organization(
    organization_id: UUID,
    body: LifecycleUpdate,
    db: Transaction,
    identity: PlatformIdentity,
) -> OrganizationView:
    """Permanently archive a non-archived organization using its current version."""
    return await transition(
        db, identity, organization_id, body, OrganizationStatus.ARCHIVED
    )
