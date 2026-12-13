from datetime import UTC, datetime, timedelta
from hmac import compare_digest, digest
from secrets import randbelow, token_urlsafe

from anyio import CapacityLimiter
from anyio.to_thread import run_sync
from fastapi import Request
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import hash_password, verify_password
from app.modules.organizations.auth.models import (
    OwnerLoginChallenge,
    OwnerPortalSession,
)
from app.modules.organizations.auth.schemas import (
    IssuedSession,
    Login,
    LoginChallenge,
    Verify,
)
from app.modules.organizations.auth.session import digest_token, live_owner
from app.modules.organizations.delivery import Outcome, send_email
from app.modules.organizations.models import (
    Organization,
    OrganizationStatus,
    OwnerMembership,
)
from app.modules.organizations.otp_email import render_otp_email
from app.modules.organizations.public_access import check_rate
from app.modules.organizations.service import audit, fail
from app.modules.users.models import User

OTP_LIFETIME = timedelta(minutes=5)
SESSION_LIFETIME = timedelta(days=7)


class OwnerLogin:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.workers = CapacityLimiter(4)
        self.dummy_hash = ""

    async def initialize(self):
        self.dummy_hash = await run_sync(
            hash_password, token_urlsafe(32), limiter=self.workers
        )

    def code_hash(self, challenge_hash: str, code: str) -> str:
        key = self.settings.jwt_secret
        assert key is not None
        return digest(
            key.get_secret_value().encode(),
            f"owner-sign-in:{challenge_hash}:{code}".encode("ascii"),
            "sha256",
        ).hex()

    async def start(
        self,
        db: AsyncSession,
        request: Request,
        body: Login,
        organization_slug: str | None = None,
    ) -> LoginChallenge:
        await check_rate(db, self.settings, request, "login-password", 5, body.email)
        async with db.begin():
            user = await db.scalar(select(User).where(User.email == body.email))
            known_hash = user.password_hash if user else self.dummy_hash
        valid, _ = await run_sync(
            verify_password, body.password, known_hash, limiter=self.workers
        )
        if not valid or user is None:
            raise fail(401, "OWNER_CREDENTIALS_INVALID")

        query = live_owner().where(
            User.id == user.id,
            User.password_hash == known_hash,
            Organization.status.in_(
                (OrganizationStatus.PENDING, OrganizationStatus.ACTIVE)
            ),
        )
        slug = organization_slug or body.organization_slug
        if slug is not None:
            query = query.where(Organization.slug == slug)
        token = token_urlsafe(32)
        challenge_hash = digest_token(token)
        code = f"{randbelow(1_000_000):06d}"
        now = datetime.now(UTC)
        expiration = now + OTP_LIFETIME
        async with db.begin():
            active = (
                await db.execute(
                    query.where(Organization.status == OrganizationStatus.ACTIVE)
                    .order_by(OwnerMembership.id)
                    .limit(2)
                    .with_for_update(of=OwnerMembership)
                )
            ).all()
            if not active:
                pending = (await db.execute(query.limit(1))).first()
                if (
                    pending is not None
                    and pending[1].status == OrganizationStatus.PENDING
                ):
                    raise fail(409, "OWNER_ORGANIZATION_PENDING")
                raise fail(401, "OWNER_CREDENTIALS_INVALID")
            if len(active) != 1:
                raise fail(409, "OWNER_ORGANIZATION_REQUIRED")
            membership, organization, candidate = active[0]
            previous = await db.scalar(
                select(OwnerLoginChallenge).where(
                    OwnerLoginChallenge.membership_id == membership.id
                )
            )
            if (
                previous is not None
                and previous.expires_at > now
                and previous.created_at > now - timedelta(seconds=30)
            ):
                raise fail(429, "OWNER_CODE_ALREADY_REQUESTED")
            if previous:
                await db.delete(previous)
                await db.flush()
            db.add(
                OwnerLoginChallenge(
                    membership_id=membership.id,
                    token_hash=challenge_hash,
                    code_hash=self.code_hash(challenge_hash, code),
                    password_changed_at=candidate.password_changed_at,
                    expires_at=expiration,
                    created_at=now,
                )
            )
            organization_name = organization.name
            recipient = candidate.email
            organization_id, actor_id = organization.id, candidate.id
            audit(
                db,
                organization_id,
                "owner.login.email.requested",
                owner_actor_id=actor_id,
            )

        email = render_otp_email(code, "sign_in", organization=organization_name)
        outcome = await send_email(
            self.settings,
            recipient,
            email.subject,
            email.text,
            f"owner-sign-in/{challenge_hash}",
            html=email.html,
        )
        proof = None
        async with db.begin():
            audit(
                db,
                organization_id,
                "owner.login.email.result",
                owner_actor_id=actor_id,
                resulting=outcome,
            )
            if outcome == Outcome.CONFIRMED:
                proof = await db.scalar(
                    select(OwnerLoginChallenge)
                    .where(
                        OwnerLoginChallenge.token_hash == challenge_hash,
                        OwnerLoginChallenge.expires_at > datetime.now(UTC),
                    )
                    .with_for_update()
                )
                if proof is not None:
                    proof.sent_at = datetime.now(UTC)
            elif outcome == Outcome.FAILED:
                await db.execute(
                    delete(OwnerLoginChallenge).where(
                        OwnerLoginChallenge.token_hash == challenge_hash
                    )
                )
        if outcome != Outcome.CONFIRMED:
            raise fail(503, "OWNER_EMAIL_CODE_UNAVAILABLE")
        if proof is None:
            raise fail(409, "OWNER_EMAIL_CODE_REPLACED")
        return LoginChallenge(token=token, expires_at=expiration)

    async def verify(
        self,
        db: AsyncSession,
        request: Request,
        body: Verify,
        organization_slug: str | None = None,
    ) -> IssuedSession:
        challenge_hash = digest_token(body.token)
        await check_rate(db, self.settings, request, "login-code", 10, challenge_hash)
        now = datetime.now(UTC)
        async with db.begin():
            membership_id = await db.scalar(
                select(OwnerLoginChallenge.membership_id).where(
                    OwnerLoginChallenge.token_hash == challenge_hash,
                    OwnerLoginChallenge.expires_at > now,
                )
            )
            if membership_id is None:
                raise fail(401, "OWNER_EMAIL_CODE_INVALID")
            owner = (
                await db.execute(
                    live_owner()
                    .where(
                        OwnerMembership.id == membership_id,
                        Organization.status == OrganizationStatus.ACTIVE,
                    )
                    .with_for_update(of=OwnerMembership)
                )
            ).one_or_none()
            challenge = await db.scalar(
                select(OwnerLoginChallenge)
                .where(
                    OwnerLoginChallenge.token_hash == challenge_hash,
                    OwnerLoginChallenge.expires_at > now,
                    OwnerLoginChallenge.sent_at.is_not(None),
                )
                .with_for_update()
            )
            if owner is None or challenge is None or challenge.attempts >= 5:
                raise fail(401, "OWNER_EMAIL_CODE_INVALID")
            membership, organization, user = owner
            if (
                (
                    organization_slug is not None
                    and organization.slug != organization_slug
                )
                or organization.activated_at is None
                or organization.activated_at > challenge.created_at
                or user.password_changed_at != challenge.password_changed_at
            ):
                raise fail(401, "OWNER_EMAIL_CODE_INVALID")
            if not compare_digest(
                challenge.code_hash, self.code_hash(challenge_hash, body.code)
            ):
                challenge.attempts += 1
                audit(
                    db,
                    organization.id,
                    "owner.login.code.rejected",
                    owner_actor_id=user.id,
                )
            else:
                raw = token_urlsafe(32)
                session = OwnerPortalSession(
                    membership_id=membership.id,
                    token_hash=digest_token(raw),
                    password_changed_at=user.password_changed_at,
                    expires_at=now + SESSION_LIFETIME,
                    created_at=now,
                )
                db.add(session)
                await db.delete(challenge)
                audit(
                    db, organization.id, "owner.session.created", owner_actor_id=user.id
                )
                return IssuedSession(token=raw, expires_at=session.expires_at)
        raise fail(401, "OWNER_EMAIL_CODE_INVALID")
