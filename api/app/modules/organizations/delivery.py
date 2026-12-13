from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from hashlib import sha256
from re import fullmatch
from time import monotonic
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
from app.modules.organizations.tenant import organization_origin

LEASE = timedelta(minutes=2)
TOKEN_TTL = timedelta(days=7)


class Outcome(StrEnum):
    CONFIRMED = "CONFIRMED"
    FAILED = "FAILED"
    UNCERTAIN = "UNCERTAIN"


@dataclass(frozen=True)
class EmailReceipt:
    outcome: Outcome
    elapsed_ms: int
    http_status: int | None = None
    provider_id: UUID | None = None
    provider_error: str | None = None


@dataclass(frozen=True)
class Delivery:
    id: UUID
    recipient: str
    organization_name: str
    organization_slug: str
    envelope: bytes
    claimed_at: datetime


async def send_email(
    settings: Settings,
    recipient: str,
    subject: str,
    message: str,
    key: str,
    *,
    html: str | None = None,
) -> Outcome:
    return (
        await send_email_receipt(settings, recipient, subject, message, key, html=html)
    ).outcome


async def send_email_receipt(
    settings: Settings,
    recipient: str,
    subject: str,
    message: str,
    key: str,
    *,
    html: str | None = None,
) -> EmailReceipt:
    started = monotonic()

    def elapsed() -> int:
        return round((monotonic() - started) * 1000)

    secret = settings.owner_invitation_resend_key
    if secret is None or not settings.owner_invitation_email_enabled:
        return EmailReceipt(Outcome.FAILED, elapsed(), provider_error="email_disabled")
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
                    **({"html": html} if html is not None else {}),
                },
            )
    except httpx.HTTPError:
        return EmailReceipt(
            Outcome.UNCERTAIN, elapsed(), provider_error="transport_error"
        )

    try:
        body = response.json()
    except ValueError:
        body = None
    status = response.status_code
    if status in {400, 401, 403, 404, 422, 429}:
        error = body.get("name") if isinstance(body, dict) else None
        safe_error = (
            error
            if isinstance(error, str) and fullmatch(r"[a-z0-9_]{1,64}", error)
            else None
        )
        return EmailReceipt(
            Outcome.FAILED, elapsed(), status, provider_error=safe_error
        )
    if (
        response.is_success
        and isinstance(body, dict)
        and isinstance(body.get("id"), str)
    ):
        try:
            identifier = UUID(body["id"])
        except ValueError:
            pass
        else:
            return EmailReceipt(Outcome.CONFIRMED, elapsed(), status, identifier)
    return EmailReceipt(Outcome.UNCERTAIN, elapsed(), status)


async def claim(
    database: Database, invitation_id: UUID | None = None
) -> tuple[bool, Delivery | None]:
    async with database.sessions.begin() as db:
        current = datetime.now(UTC)
        query = (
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
        if invitation_id is not None:
            query = query.where(OwnerInvitation.id == invitation_id)
        row = (await db.execute(query)).one_or_none()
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
            organization.slug,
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


async def process_next(
    database: Database, settings: Settings, *, invitation_id: UUID | None = None
) -> bool:
    key = settings.owner_invitation_encryption_key
    if not settings.owner_invitation_email_enabled or key is None:
        return False
    processed, delivery = await claim(database, invitation_id)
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
            f"{organization_origin(settings, delivery.organization_slug)}/owner-invitation"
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
