from datetime import UTC, datetime
from hashlib import sha256
from secrets import token_urlsafe
from typing import Annotated
from uuid import UUID

from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, Request
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.modules.auth.dependencies import DatabaseSession, PlatformIdentity
from app.modules.organizations.models import (
    DeliveryStatus,
    InvitationStatus,
    Organization,
    OwnerEnrollment,
    OwnerInvitation,
)
from app.modules.organizations.public_access import check_rate
from app.modules.organizations.router import Limit, OrganizationRoute, Transaction
from app.modules.organizations.schemas import (
    DeliveryView,
    EmptyRequest,
    InvitationPreview,
    InvitationToken,
    InvitationView,
    OwnerInvitationCreate,
    Page,
)
from app.modules.organizations.service import (
    INVITATION_ELIGIBLE,
    audit,
    directory_page,
    ensure_eligible,
    fail,
    invitation_by_id,
    mutation_time,
    organization_by_id,
)


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


InvitationSettings = Annotated[Settings, Depends(get_settings)]
router = APIRouter(
    prefix="/api/v1/platform/organizations/{organization_id}/owner-invitations",
    tags=["Platform owner invitations"],
    route_class=OrganizationRoute,
    responses={
        401: {"description": "An active MFA-verified platform session is required."},
        403: {"description": "Platform access is denied."},
        404: {"description": "The organization or scoped invitation does not exist."},
        409: {"description": "The invitation conflicts with the current state."},
        503: {"description": "Invitation persistence or delivery is unavailable."},
    },
)
public = APIRouter(
    prefix="/api/v1/owner-invitations",
    tags=["Owner invitations"],
    route_class=OrganizationRoute,
)


def token_hash(token: str) -> str:
    return sha256(token.encode("ascii")).hexdigest()


@router.get("", summary="List owner invitations")
async def list_invitations(
    organization_id: UUID,
    db: Transaction,
    limit: Limit = 20,
    status: InvitationStatus | None = None,
    cursor: UUID | None = None,
) -> Page[InvitationView]:
    """List invitations for one organization. Recipient data requires platform access."""
    await organization_by_id(db, organization_id)
    filters = [OwnerInvitation.organization_id == organization_id]
    if status:
        filters.append(OwnerInvitation.status == status)
    rows, next_cursor = await directory_page(
        db, OwnerInvitation, filters, cursor, limit
    )
    return Page(
        items=[InvitationView.model_validate(row) for row in rows],
        next_cursor=next_cursor,
    )


@router.post("", status_code=201, summary="Create a pending owner invitation")
async def create_invitation(
    organization_id: UUID,
    body: OwnerInvitationCreate,
    db: Transaction,
    identity: PlatformIdentity,
) -> InvitationView:
    """Reserve an invitation for a pending or active organization. Delivery is a separate action."""
    organization = await organization_by_id(db, organization_id, lock=True)
    ensure_eligible(organization)
    invitation = OwnerInvitation(
        organization_id=organization.id,
        invited_by=identity.user_id,
        display_name=body.display_name,
        email=body.email,
        status=InvitationStatus.PENDING_DELIVERY,
    )
    db.add(invitation)
    try:
        await db.flush()
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise fail(409, "OWNER_INVITATION_OUTSTANDING_CONFLICT") from None
        raise
    audit(
        db,
        organization.id,
        "invitation.created",
        actor=identity,
        invitation_id=invitation.id,
        resulting=invitation.status,
    )
    return InvitationView.model_validate(invitation)


@router.post(
    "/{invitation_id}/revocation", summary="Revoke an outstanding owner invitation"
)
async def revoke_invitation(
    organization_id: UUID,
    invitation_id: UUID,
    db: Transaction,
    identity: PlatformIdentity,
    body: EmptyRequest,
) -> InvitationView:
    """Revoke an unsent or sent invitation and invalidate its enrollment token."""
    await organization_by_id(db, organization_id, lock=True)
    invitation = await invitation_by_id(db, organization_id, invitation_id)
    previous = invitation.status
    if previous not in {InvitationStatus.PENDING_DELIVERY, InvitationStatus.SENT}:
        raise fail(409, "OWNER_INVITATION_TRANSITION_CONFLICT")
    invitation.status = InvitationStatus.REVOKED
    invitation.updated_at = invitation.revoked_at = mutation_time(invitation.updated_at)
    invitation.token_hash = None
    invitation.token_envelope = None
    await db.execute(
        delete(OwnerEnrollment).where(OwnerEnrollment.invitation_id == invitation.id)
    )
    if invitation.delivery_status in {DeliveryStatus.QUEUED, DeliveryStatus.PROCESSING}:
        invitation.delivery_status = (
            DeliveryStatus.UNCERTAIN
            if invitation.delivery_status == DeliveryStatus.PROCESSING
            else DeliveryStatus.FAILED
        )
        invitation.delivery_updated_at = invitation.updated_at
    audit(
        db,
        organization_id,
        "invitation.revoked",
        actor=identity,
        invitation_id=invitation.id,
        previous=previous,
        resulting=invitation.status,
    )
    return InvitationView.model_validate(invitation)


@router.post(
    "/{invitation_id}/delivery", status_code=202, summary="Queue an invitation email"
)
async def queue_invitation_delivery(
    organization_id: UUID,
    invitation_id: UUID,
    db: Transaction,
    identity: PlatformIdentity,
    settings: InvitationSettings,
    body: EmptyRequest,
) -> DeliveryView:
    """Queue delivery exactly once. The provider outcome is recorded independently."""
    organization = await organization_by_id(db, organization_id, lock=True)
    ensure_eligible(organization)
    invitation = await invitation_by_id(db, organization_id, invitation_id)
    key = settings.owner_invitation_encryption_key
    if not settings.owner_invitation_email_enabled or key is None:
        raise fail(503, "OWNER_INVITATION_DELIVERY_UNAVAILABLE")
    if invitation.status == InvitationStatus.REVOKED:
        raise fail(409, "OWNER_INVITATION_DELIVERY_CONFLICT")
    if invitation.delivery_status is not None:
        return DeliveryView(status=DeliveryStatus(invitation.delivery_status))
    if invitation.status != InvitationStatus.PENDING_DELIVERY:
        raise fail(409, "OWNER_INVITATION_DELIVERY_CONFLICT")
    token = token_urlsafe(32)
    invitation.token_hash = token_hash(token)
    invitation.token_envelope = Fernet(key.get_secret_value()).encrypt(
        token.encode("ascii")
    )
    invitation.delivery_status = DeliveryStatus.QUEUED
    invitation.updated_at = invitation.delivery_updated_at = mutation_time(
        invitation.updated_at
    )
    audit(
        db,
        organization_id,
        "invitation.delivery.queued",
        actor=identity,
        invitation_id=invitation.id,
        resulting=DeliveryStatus.QUEUED,
    )
    return DeliveryView(status=DeliveryStatus.QUEUED)


@public.post("/preview", summary="Preview an eligible owner invitation")
async def preview_invitation(
    body: InvitationToken,
    db: DatabaseSession,
    settings: InvitationSettings,
    request: Request,
) -> InvitationPreview:
    """Validate an opaque email-link token and return only the invited organization name."""
    if not settings.owner_invitation_preview_enabled:
        raise fail(503, "OWNER_INVITATION_PREVIEW_UNAVAILABLE")
    await check_rate(db, settings, request, "preview", 10, token_hash(body.token))
    organization_name = await db.scalar(
        select(Organization.name)
        .join(OwnerInvitation)
        .where(
            OwnerInvitation.token_hash == token_hash(body.token),
            OwnerInvitation.status == InvitationStatus.SENT,
            OwnerInvitation.expires_at > datetime.now(UTC),
            Organization.status.in_(INVITATION_ELIGIBLE),
        )
    )
    if organization_name is None:
        raise fail(401, "OWNER_INVITATION_INVALID")
    return InvitationPreview(organization_name=organization_name)
