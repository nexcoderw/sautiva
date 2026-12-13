from datetime import UTC, datetime
from hashlib import sha256
from re import fullmatch
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.organizations.auth.models import OwnerPortalSession
from app.modules.organizations.auth.schemas import OrganizationAccess, SessionView
from app.modules.organizations.models import (
    Organization,
    OrganizationStatus,
    OwnerMembership,
)
from app.modules.organizations.service import fail
from app.modules.users.models import User, UserStatus


def digest_token(token: str) -> str:
    return sha256(token.encode("ascii")).hexdigest()


def session_digest(token: str) -> str:
    if not fullmatch(r"[A-Za-z0-9_-]{43}", token):
        raise fail(401, "OWNER_SESSION_INVALID")
    return digest_token(token)


def live_owner():
    return (
        select(OwnerMembership, Organization, User)
        .join(Organization, Organization.id == OwnerMembership.organization_id)
        .join(User, User.id == OwnerMembership.user_id)
        .where(
            User.status == UserStatus.ACTIVE,
            User.email_verified_at.is_not(None),
            User.platform_role.is_(None),
        )
    )


def organization_access(
    membership: OwnerMembership, organization: Organization
) -> OrganizationAccess:
    return OrganizationAccess(
        organization_id=organization.id,
        name=organization.name,
        slug=organization.slug,
        membership_id=membership.id,
    )


async def current_session(
    db: AsyncSession,
    token: str,
    organization_id: UUID | None = None,
    *,
    organization_slug: str | None = None,
) -> SessionView:
    query = (
        live_owner()
        .add_columns(OwnerPortalSession.expires_at)
        .join(
            OwnerPortalSession, OwnerPortalSession.membership_id == OwnerMembership.id
        )
        .where(
            OwnerPortalSession.token_hash == session_digest(token),
            OwnerPortalSession.expires_at > datetime.now(UTC),
            OwnerPortalSession.password_changed_at == User.password_changed_at,
            Organization.status == OrganizationStatus.ACTIVE,
            Organization.activated_at <= OwnerPortalSession.created_at,
        )
    )
    if organization_id is not None:
        query = query.where(Organization.id == organization_id)
    if organization_slug is not None:
        query = query.where(Organization.slug == organization_slug)
    result = (await db.execute(query)).one_or_none()
    if result is None:
        raise fail(401, "OWNER_SESSION_INVALID")
    membership, organization, user, expiration = result
    return SessionView(
        user_id=user.id,
        display_name=f"{user.first_name} {user.last_name}".strip(),
        email=user.email,
        expires_at=expiration,
        organizations=(organization_access(membership, organization),),
    )
