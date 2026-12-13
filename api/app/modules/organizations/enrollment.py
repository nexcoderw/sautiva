from datetime import UTC, datetime, timedelta
from hmac import compare_digest, digest
from secrets import randbelow, token_urlsafe
from typing import Annotated, Literal
from uuid import UUID

from anyio import CapacityLimiter, to_thread
from fastapi import APIRouter, Request
from pydantic import StringConstraints
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import (
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
    hash_password,
    verify_password,
)
from app.modules.auth.dependencies import DatabaseSession
from app.modules.organizations.delivery import Outcome, otp_delivery_key, send_email
from app.modules.organizations.invitations import InvitationSettings, token_hash
from app.modules.organizations.models import (
    InvitationStatus,
    Organization,
    OwnerEnrollment,
    OwnerInvitation,
    OwnerMembership,
)
from app.modules.organizations.otp_email import render_otp_email
from app.modules.organizations.public_access import check_rate
from app.modules.organizations.router import OrganizationRoute
from app.modules.organizations.schemas import RequestBody, ResponseBody, WireDate
from app.modules.organizations.service import (
    INVITATION_ELIGIBLE,
    audit,
    fail,
    mutation_time,
)
from app.modules.organizations.tenant import PortalTenant
from app.modules.users.models import User, UserStatus

router = APIRouter(
    prefix="/api/v1/owner-enrollment",
    tags=["Owner enrollment"],
    route_class=OrganizationRoute,
    responses={
        401: {"description": "The enrollment, credentials or email code are invalid."},
        409: {"description": "The enrollment state has changed."},
        429: {"description": "Too many enrollment attempts."},
        503: {"description": "Owner enrollment or email delivery is unavailable."},
    },
)
workers = CapacityLimiter(4)
OpaqueToken = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{43}$")]


class StartEnrollment(RequestBody):
    invitation_token: OpaqueToken


class Challenge(RequestBody):
    challenge_token: OpaqueToken


class EnrollmentCredentials(Challenge):
    password: Annotated[
        str, StringConstraints(min_length=1, max_length=MAX_PASSWORD_LENGTH)
    ]


class AcceptEnrollment(Challenge):
    code: Annotated[str, StringConstraints(pattern=r"^[0-9]{6}$")]


class VerifiedCredentials(ResponseBody):
    challenge_token: str
    expires_at: WireDate


class Started(ResponseBody):
    challenge_token: str
    expires_at: WireDate
    organization_name: str
    invited_display_name: str
    next_step: Literal["sign_in", "register"]


class CodeSent(ResponseBody):
    expires_at: WireDate


class Accepted(ResponseBody):
    status: Literal["accepted"] = "accepted"
    organization_id: UUID
    organization_name: str
    organization_slug: str
    organization_status: str
    membership_id: UUID


def enrollment_enabled(settings: Settings) -> None:
    if not (settings.owner_invitation_email_enabled and settings.jwt_secret):
        raise fail(503, "OWNER_ENROLLMENT_UNAVAILABLE")


def invalid_enrollment():
    return fail(401, "OWNER_ENROLLMENT_INVALID")


def otp_digest(settings: Settings, challenge_hash: str, code: str) -> str:
    assert settings.jwt_secret is not None
    return digest(
        settings.jwt_secret.get_secret_value().encode(),
        f"{challenge_hash}:{code}".encode(),
        "sha256",
    ).hex()


async def active_enrollment(
    db: AsyncSession,
    challenge_hash: str,
    now: datetime,
    tenant: str | None = None,
) -> tuple[OwnerEnrollment, OwnerInvitation, Organization]:
    # Lock in organization, invitation, challenge order so administrative changes serialize.
    result = (
        await db.execute(
            select(OwnerEnrollment.invitation_id, OwnerInvitation.organization_id)
            .join(OwnerInvitation)
            .where(OwnerEnrollment.challenge_hash == challenge_hash)
        )
    ).one_or_none()
    if result is None:
        raise invalid_enrollment()
    organization = await db.scalar(
        select(Organization)
        .where(Organization.id == result.organization_id)
        .with_for_update()
    )
    invitation = await db.scalar(
        select(OwnerInvitation)
        .where(OwnerInvitation.id == result.invitation_id)
        .with_for_update()
    )
    challenge = await db.scalar(
        select(OwnerEnrollment)
        .where(
            OwnerEnrollment.invitation_id == result.invitation_id,
            OwnerEnrollment.challenge_hash == challenge_hash,
        )
        .with_for_update()
    )
    if (
        organization is None
        or (tenant is not None and organization.slug != tenant)
        or organization.status not in INVITATION_ELIGIBLE
        or invitation is None
        or invitation.status != InvitationStatus.SENT
        or invitation.expires_at is None
        or invitation.expires_at <= now
        or challenge is None
        or challenge.expires_at <= now
    ):
        raise invalid_enrollment()
    return challenge, invitation, organization


@router.post(
    "/challenges", status_code=201, summary="Start invitation-bound owner enrollment"
)
async def start_enrollment(
    body: StartEnrollment,
    db: DatabaseSession,
    settings: InvitationSettings,
    request: Request,
    tenant: PortalTenant = None,
) -> Started:
    """Exchange a sent invitation link for a short-lived, enrollment-only challenge."""
    enrollment_enabled(settings)
    digest_value = token_hash(body.invitation_token)
    await check_rate(db, settings, request, "start", 10, digest_value)
    now = datetime.now(UTC)
    async with db.begin():
        query = (
            select(OwnerInvitation)
            .join(Organization)
            .where(
                OwnerInvitation.token_hash == digest_value,
                OwnerInvitation.status == InvitationStatus.SENT,
                OwnerInvitation.expires_at > now,
                Organization.status.in_(INVITATION_ELIGIBLE),
            )
        )
        if tenant is not None:
            query = query.where(Organization.slug == tenant)
        invitation = await db.scalar(query.with_for_update(of=OwnerInvitation))
        if invitation is None or invitation.expires_at is None:
            raise invalid_enrollment()
        organization = await db.get(Organization, invitation.organization_id)
        assert organization is not None
        existing = await db.scalar(
            select(User.id).where(User.email == invitation.email)
        )
        challenge = await db.scalar(
            select(OwnerEnrollment)
            .where(
                OwnerEnrollment.invitation_id == invitation.id,
            )
            .with_for_update()
        )
        if challenge and challenge.otp_expires_at and challenge.otp_expires_at > now:
            raise fail(409, "OWNER_ENROLLMENT_IN_PROGRESS")
        raw = token_urlsafe(32)
        expires = min(invitation.expires_at, now + timedelta(minutes=15))
        if challenge is None:
            db.add(
                OwnerEnrollment(
                    invitation_id=invitation.id,
                    challenge_hash=token_hash(raw),
                    expires_at=expires,
                )
            )
        else:
            challenge.challenge_hash = token_hash(raw)
            challenge.expires_at = expires
            challenge.otp_hash = challenge.otp_sent_at = challenge.otp_expires_at = None
            challenge.attempts = 0
            challenge.credential_digest = None
            challenge.proposed_password_hash = None
        return Started(
            challenge_token=raw,
            expires_at=expires,
            organization_name=organization.name,
            invited_display_name=invitation.display_name,
            next_step="sign_in" if existing else "register",
        )


@router.post("/credentials", summary="Verify the invited owner's account credentials")
async def verify_enrollment_credentials(
    body: EnrollmentCredentials,
    db: DatabaseSession,
    settings: InvitationSettings,
    request: Request,
    tenant: PortalTenant = None,
) -> VerifiedCredentials:
    """Verify the existing account or stage a new password before requesting email verification."""
    enrollment_enabled(settings)
    challenge_hash = token_hash(body.challenge_token)
    await check_rate(db, settings, request, "credentials", 5, challenge_hash)
    async with db.begin():
        challenge, invitation, _ = await active_enrollment(
            db, challenge_hash, datetime.now(UTC), tenant
        )
        if challenge.credential_digest or challenge.proposed_password_hash:
            raise invalid_enrollment()
        user = await db.scalar(select(User).where(User.email == invitation.email))
        known_hash = user.password_hash if user is not None else None
        if user is not None and (
            user.status != UserStatus.ACTIVE or user.platform_role is not None
        ):
            raise invalid_enrollment()
    proposed = None
    if known_hash is None:
        if len(body.password) < MIN_PASSWORD_LENGTH or not body.password.strip():
            raise fail(422, "OWNER_PASSWORD_POLICY")
        proposed = await to_thread.run_sync(
            hash_password, body.password, limiter=workers
        )
    else:
        valid, _ = await to_thread.run_sync(
            verify_password, body.password, known_hash, limiter=workers
        )
        if not valid:
            raise invalid_enrollment()
    rotated = token_urlsafe(32)
    async with db.begin():
        challenge, _, _ = await active_enrollment(
            db, challenge_hash, datetime.now(UTC), tenant
        )
        challenge.challenge_hash = token_hash(rotated)
        challenge.credential_digest = token_hash(known_hash) if known_hash else None
        challenge.proposed_password_hash = proposed
        return VerifiedCredentials(
            challenge_token=rotated, expires_at=challenge.expires_at
        )


@router.post("/email-otp", summary="Send a mailbox verification code")
async def send_code(
    body: Challenge,
    db: DatabaseSession,
    settings: InvitationSettings,
    request: Request,
    tenant: PortalTenant = None,
) -> CodeSent:
    """Send a short-lived code exclusively to the recipient on the invitation."""
    enrollment_enabled(settings)
    digest_value = token_hash(body.challenge_token)
    await check_rate(db, settings, request, "code", 3, digest_value)
    now = datetime.now(UTC)
    code = f"{randbelow(1_000_000):06d}"
    async with db.begin():
        challenge, invitation, organization = await active_enrollment(
            db, digest_value, now, tenant
        )
        organization_name = organization.name
        if not (challenge.credential_digest or challenge.proposed_password_hash):
            raise invalid_enrollment()
        if challenge.otp_expires_at and challenge.otp_expires_at > now:
            raise fail(429, "OWNER_EMAIL_CODE_ALREADY_REQUESTED")
        expires = min(challenge.expires_at, now + timedelta(minutes=5))
        code_hash = otp_digest(settings, digest_value, code)
        email = invitation.email
        organization_id, invitation_id = invitation.organization_id, invitation.id
        audit(
            db,
            organization_id,
            "owner.enroll.email.requested",
            invitation_id=invitation_id,
        )
        challenge.otp_hash = code_hash
        challenge.otp_expires_at = expires
        challenge.otp_sent_at = None
        challenge.attempts = 0
    template = render_otp_email(code, "enrollment", organization=organization_name)
    outcome = await send_email(
        settings,
        email,
        template.subject,
        template.text,
        otp_delivery_key(digest_value, code),
        html=template.html,
    )
    async with db.begin():
        audit(
            db,
            organization_id,
            "owner.enroll.email.result",
            invitation_id=invitation_id,
            resulting=outcome,
        )
    if outcome != Outcome.CONFIRMED:
        raise fail(503, "OWNER_EMAIL_CODE_UNAVAILABLE")
    async with db.begin():
        challenge, _, _ = await active_enrollment(
            db, digest_value, datetime.now(UTC), tenant
        )
        if challenge.otp_hash != code_hash:
            raise invalid_enrollment()
        challenge.otp_sent_at = datetime.now(UTC)
    return CodeSent(expires_at=expires)


@router.post("/acceptances", summary="Accept an invitation with mailbox proof")
async def accept_enrollment(
    body: AcceptEnrollment,
    db: DatabaseSession,
    settings: InvitationSettings,
    request: Request,
    tenant: PortalTenant = None,
) -> Accepted:
    """Consume the email proof and atomically bind the authenticated owner to the organization."""
    enrollment_enabled(settings)
    digest_value = token_hash(body.challenge_token)
    await check_rate(db, settings, request, "accept", 8, digest_value)
    now = datetime.now(UTC)
    supplied = otp_digest(settings, digest_value, body.code)
    async with db.begin():
        challenge, invitation, organization = await active_enrollment(
            db, digest_value, now, tenant
        )
        valid = (
            challenge.attempts < 5
            and challenge.otp_sent_at is not None
            and challenge.otp_expires_at is not None
            and challenge.otp_expires_at > now
            and challenge.otp_hash is not None
            and compare_digest(challenge.otp_hash, supplied)
        )
        if challenge.attempts < 5:
            challenge.attempts += 1
        if valid:
            return await finish_acceptance(db, challenge, invitation, organization, now)
        audit(
            db,
            organization.id,
            "owner.enroll.code.rejected",
            invitation_id=invitation.id,
        )
    raise invalid_enrollment()


async def finish_acceptance(
    db: AsyncSession,
    challenge: OwnerEnrollment,
    invitation: OwnerInvitation,
    organization: Organization,
    now: datetime,
) -> Accepted:
    user = await db.scalar(
        select(User).where(User.email == invitation.email).with_for_update()
    )
    proposed = challenge.proposed_password_hash
    if user is None and proposed is not None:
        names = invitation.display_name.split(maxsplit=1)
        user = User(
            email=invitation.email,
            first_name=names[0][:100],
            last_name=names[1][:100] if len(names) > 1 else "",
            password_hash=proposed,
            password_changed_at=now,
            status=UserStatus.ACTIVE,
        )
        db.add(user)
        try:
            await db.flush()
        except IntegrityError as exc:
            if getattr(exc.orig, "sqlstate", None) == "23505":
                raise fail(409, "OWNER_IDENTITY_CHANGED") from None
            raise
    elif (
        user is None
        or user.status != UserStatus.ACTIVE
        or user.platform_role is not None
        or challenge.credential_digest is None
        or not compare_digest(
            token_hash(user.password_hash), challenge.credential_digest
        )
    ):
        raise invalid_enrollment()
    user.email_verified_at = user.email_verified_at or now
    membership = await db.scalar(
        select(OwnerMembership).where(
            OwnerMembership.organization_id == organization.id,
            OwnerMembership.user_id == user.id,
        )
    )
    if membership is None:
        membership = OwnerMembership(organization_id=organization.id, user_id=user.id)
        db.add(membership)
        await db.flush()
    invitation.status = InvitationStatus.ACCEPTED
    invitation.token_hash = None
    invitation.token_envelope = None
    invitation.accepted_at = invitation.updated_at = mutation_time(
        invitation.updated_at
    )
    await db.execute(delete(OwnerEnrollment).where(OwnerEnrollment.id == challenge.id))
    audit(
        db,
        organization.id,
        "invitation.accepted",
        invitation_id=invitation.id,
        owner_actor_id=user.id,
        previous=InvitationStatus.SENT,
        resulting=invitation.status,
    )
    return Accepted(
        organization_id=organization.id,
        organization_name=organization.name,
        organization_slug=organization.slug,
        organization_status=organization.status,
        membership_id=membership.id,
    )
