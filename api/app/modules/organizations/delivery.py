from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from hashlib import sha256
from urllib.parse import quote
from uuid import UUID

import httpx
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select

from app.core.config import Settings
from app.db.session import Database
from app.modules.organizations.models import (
    DeliveryStatus,
    InvitationStatus,
    Organization,
    OwnerInvitation,
)
from app.modules.organizations.service import INVITATION_ELIGIBLE, audit, mutation_time

LEASE = timedelta(minutes=2)
TOKEN_TTL = timedelta(days=7)


class Outcome(StrEnum):
    CONFIRMED = "CONFIRMED"
    FAILED = "FAILED"
    UNCERTAIN = "UNCERTAIN"


@dataclass(frozen=True)
class Delivery:
    id: UUID
    recipient: str
    organization_name: str
    envelope: bytes
    claimed_at: datetime


async def send_email(
    settings: Settings,
    recipient: str,
    subject: str,
    message: str,
    key: str,
) -> Outcome:
    secret = settings.owner_invitation_resend_key
    if secret is None or not settings.owner_invitation_email_enabled:
        return Outcome.FAILED
    try:
        async with httpx.AsyncClient(timeout=8, follow_redirects=False) as client:
            response = await client.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {secret.get_secret_value()}",
                    "Idempotency-Key": key,
                },
                json={
                    "from": settings.owner_invitation_sender,
                    "to": [recipient],
                    "subject": subject,
                    "text": message,
                },
            )
    except httpx.HTTPError:
        return Outcome.UNCERTAIN

    if response.status_code in {400, 401, 403, 404, 422, 429}:
        return Outcome.FAILED
    if response.is_success:
        try:
            body = response.json()
        except ValueError:
            return Outcome.UNCERTAIN
        if isinstance(body, dict) and isinstance(body.get("id"), str) and body["id"]:
            return Outcome.CONFIRMED
    return Outcome.UNCERTAIN


async def claim(database: Database) -> tuple[bool, Delivery | None]:
    async with database.sessions.begin() as db:
        current = datetime.now(UTC)
        row = (
            await db.execute(
                select(OwnerInvitation, Organization)
                .join(Organization, Organization.id == OwnerInvitation.organization_id)
                .where(
                    (OwnerInvitation.delivery_status == DeliveryStatus.QUEUED)
                    | (
                        (OwnerInvitation.delivery_status == DeliveryStatus.PROCESSING)
                        & (OwnerInvitation.delivery_updated_at <= current - LEASE)
                    )
                )
                .order_by(OwnerInvitation.delivery_updated_at, OwnerInvitation.id)
                .limit(1)
                .with_for_update(of=OwnerInvitation, skip_locked=True)
            )
        ).one_or_none()
        if row is None:
            return False, None
        invitation, organization = row
        if invitation.delivery_status == DeliveryStatus.PROCESSING:
            finish_delivery(db, invitation, Outcome.UNCERTAIN, current)
            return True, None
        if (
            organization.status not in INVITATION_ELIGIBLE
            or invitation.status != InvitationStatus.PENDING_DELIVERY
            or not invitation.token_envelope
            or invitation.delivery_updated_at is None
            or invitation.delivery_updated_at < current - TOKEN_TTL
        ):
            finish_delivery(db, invitation, Outcome.FAILED, current)
            return True, None
        invitation.delivery_status = DeliveryStatus.PROCESSING
        invitation.updated_at = invitation.delivery_updated_at = mutation_time(
            invitation.updated_at
        )
        return True, Delivery(
            invitation.id,
            invitation.email,
            organization.name,
            invitation.token_envelope,
            invitation.delivery_updated_at,
        )


def finish_delivery(
    db, invitation: OwnerInvitation, outcome: Outcome, now: datetime
) -> None:
    previous = invitation.delivery_status
    invitation.delivery_status = outcome
    invitation.updated_at = invitation.delivery_updated_at = mutation_time(
        invitation.updated_at
    )
    invitation.token_envelope = None
    if outcome == Outcome.CONFIRMED:
        invitation.status = InvitationStatus.SENT
        invitation.sent_at = now
        invitation.expires_at = now + TOKEN_TTL
    else:
        invitation.token_hash = None
    audit(
        db,
        invitation.organization_id,
        "invitation.delivery.completed",
        invitation_id=invitation.id,
        previous=previous,
        resulting=outcome,
    )


async def process_next(database: Database, settings: Settings) -> bool:
    key = settings.owner_invitation_encryption_key
    if not settings.owner_invitation_email_enabled or key is None:
        return False
    processed, delivery = await claim(database)
    if delivery is None:
        return processed
    try:
        token = (
            Fernet(key.get_secret_value()).decrypt(delivery.envelope).decode("ascii")
        )
    except (InvalidToken, UnicodeDecodeError):
        outcome = Outcome.FAILED
    else:
        link = (
            f"{settings.owner_invitation_portal_origin.rstrip('/')}/owner-invitation"
            f"#token={quote(token, safe='')}"
        )
        outcome = await send_email(
            settings,
            delivery.recipient,
            "Your Sautiva owner invitation",
            f"You are invited to manage {delivery.organization_name} on Sautiva.\n\n"
            f"Open this link to verify your email and become an owner:\n{link}\n\n"
            "The link expires after seven days.",
            f"owner-invitation/{delivery.id}",
        )

    async with database.sessions.begin() as db:
        invitation = await db.scalar(
            select(OwnerInvitation)
            .where(OwnerInvitation.id == delivery.id)
            .with_for_update()
        )
        if (
            invitation is not None
            and invitation.delivery_status == DeliveryStatus.PROCESSING
            and invitation.delivery_updated_at == delivery.claimed_at
        ):
            finish_delivery(db, invitation, outcome, datetime.now(UTC))
    return True


def otp_delivery_key(challenge_hash: str, code: str) -> str:
    return "owner-otp/" + sha256(f"{challenge_hash}:{code}".encode()).hexdigest()
