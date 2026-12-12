from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.tokens import AccessIdentity
from app.modules.organizations.models import (
    Organization,
    OrganizationAudit,
    OrganizationStatus,
    OwnerInvitation,
)
from app.modules.organizations.schemas import timestamp

type DirectoryRow = Organization | OwnerInvitation
INVITATION_ELIGIBLE = {OrganizationStatus.PENDING, OrganizationStatus.ACTIVE}
LIFECYCLE = {
    OrganizationStatus.ACTIVE: {
        OrganizationStatus.PENDING,
        OrganizationStatus.SUSPENDED,
    },
    OrganizationStatus.SUSPENDED: {OrganizationStatus.ACTIVE},
    OrganizationStatus.ARCHIVED: {
        OrganizationStatus.PENDING,
        OrganizationStatus.ACTIVE,
        OrganizationStatus.SUSPENDED,
    },
}


def mutation_time(previous: datetime) -> datetime:
    """Advance the wire-visible version even when two writes share a millisecond."""
    return max(datetime.now(UTC), previous + timedelta(milliseconds=1))


def fail(status: int, code: str) -> HTTPException:
    return HTTPException(status, {"code": code})


async def directory_page[Row: DirectoryRow](
    db: AsyncSession,
    model: type[Row],
    filters: list,
    cursor: UUID | None,
    limit: int,
) -> tuple[list[Row], UUID | None]:
    query = select(model).where(*filters)
    if cursor:
        anchor = (
            await db.execute(
                select(model.created_at, model.id).where(*filters, model.id == cursor)
            )
        ).one_or_none()
        if anchor is None:
            code = (
                "OWNER_INVITATION_CURSOR_INVALID"
                if model is OwnerInvitation
                else "ORGANIZATION_CURSOR_INVALID"
            )
            raise fail(400, code)
        query = query.where(
            or_(
                model.created_at < anchor.created_at,
                and_(model.created_at == anchor.created_at, model.id > anchor.id),
            )
        )
    records = list(
        await db.scalars(
            query.order_by(model.created_at.desc(), model.id).limit(limit + 1)
        )
    )
    return records[:limit], records[limit - 1].id if len(records) > limit else None


async def organization_by_id(
    db: AsyncSession, identifier: UUID, *, lock: bool = False
) -> Organization:
    query = select(Organization).where(Organization.id == identifier)
    organization = await db.scalar(query.with_for_update() if lock else query)
    if organization is None:
        raise fail(404, "ORGANIZATION_NOT_FOUND")
    return organization


async def invitation_by_id(
    db: AsyncSession,
    organization_id: UUID,
    identifier: UUID,
) -> OwnerInvitation:
    invitation = await db.scalar(
        select(OwnerInvitation)
        .where(
            OwnerInvitation.id == identifier,
            OwnerInvitation.organization_id == organization_id,
        )
        .with_for_update()
    )
    if invitation is None:
        raise fail(404, "OWNER_INVITATION_NOT_FOUND")
    return invitation


def ensure_eligible(organization: Organization) -> None:
    if organization.status not in INVITATION_ELIGIBLE:
        raise fail(409, "OWNER_INVITATION_ORGANIZATION_UNAVAILABLE")


def require_version(organization: Organization, expected: str | None) -> None:
    if expected is None:
        raise fail(428, "ORGANIZATION_PRECONDITION_REQUIRED")
    if expected != timestamp(organization.updated_at):
        raise fail(412, "ORGANIZATION_VERSION_CONFLICT")


def audit(
    db: AsyncSession,
    organization_id: UUID,
    action: str,
    *,
    actor: AccessIdentity | None = None,
    owner_actor_id: UUID | None = None,
    invitation_id: UUID | None = None,
    previous: str | None = None,
    resulting: str | None = None,
    changed_field: str | None = None,
) -> None:
    db.add(
        OrganizationAudit(
            organization_id=organization_id,
            actor_id=actor.user_id if actor else owner_actor_id,
            session_id=actor.session_id if actor else None,
            invitation_id=invitation_id,
            action=action,
            previous_status=previous,
            resulting_status=resulting,
            changed_field=changed_field,
        )
    )
