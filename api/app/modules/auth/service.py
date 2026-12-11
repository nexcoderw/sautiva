import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from anyio import CapacityLimiter
from anyio.to_thread import run_sync
from cryptography.fernet import InvalidToken
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import hash_password, verify_password
from app.modules.audit.models import AuditAction
from app.modules.audit.service import record_platform_event
from app.modules.auth.errors import AuthError, unauthorized
from app.modules.auth.models import PlatformTotp
from app.modules.auth.rate_limit import allow_attempts
from app.modules.auth.schemas import TokenPair
from app.modules.auth.sessions import (
    SUPERADMIN_ROLES,
    is_authorized,
    issue_session,
    lock_user,
    revoke_all,
    verified_user,
)
from app.modules.auth.tokens import AccessIdentity, PlatformTokens
from app.modules.auth.totp import TotpSecrets, matching_step
from app.modules.users.models import User


class PlatformAuth:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.tokens = PlatformTokens(settings)
        self.totp = TotpSecrets(settings)
        self.password_workers = CapacityLimiter(4)
        self.dummy_hash = ""

    async def initialize(self) -> None:
        self.dummy_hash = await run_sync(
            hash_password, secrets.token_urlsafe(32), limiter=self.password_workers
        )

    async def consume_totp(
        self, db: AsyncSession, user_id: UUID, code: str, now: datetime
    ) -> bool:
        # The caller holds the user's row lock until the new session is committed.
        factor = await db.get(PlatformTotp, user_id, populate_existing=True)
        if factor is None:
            return False
        try:
            secret = self.totp.decrypt(user_id, factor.encrypted_secret)
        except InvalidToken:
            raise AuthError(503, "Platform authentication unavailable.") from None
        step = matching_step(secret, code, now, after=factor.last_used_step)
        if step is None:
            return False
        factor.last_used_step = step
        return True

    async def check_login_password(
        self,
        db: AsyncSession,
        email: str,
        password: str,
        ip_address: str | None,
    ) -> tuple[UUID | None, str, str | None]:
        async with db.begin():
            allowed = await allow_attempts(
                db,
                self.settings,
                self.tokens.secret,
                [
                    (
                        f"login:ip:{ip_address or 'unknown'}",
                        self.settings.auth_login_ip_limit,
                    ),
                    (f"login:email:{email}", self.settings.auth_login_email_limit),
                ],
            )
        if not allowed:
            raise AuthError(
                429,
                "Too many login attempts.",
                retry_after=self.settings.auth_login_window_seconds,
            )

        async with db.begin():
            candidate = await db.scalar(select(User).where(User.email == email))
            candidate_id = candidate.id if candidate is not None else None
            known_hash = (
                candidate.password_hash if candidate is not None else self.dummy_hash
            )
        valid, rehash = await run_sync(
            verify_password, password, known_hash, limiter=self.password_workers
        )

        return (candidate_id if valid else None), known_hash, rehash

    async def login(
        self,
        db: AsyncSession,
        email: str,
        password: str,
        totp_code: str,
        ip_address: str | None,
        user_agent: str | None,
    ) -> TokenPair:
        # Judge the code when the request arrives, before database and password checks.
        received_at = datetime.now(UTC)
        candidate_id, known_hash, rehash = await self.check_login_password(
            db, email, password, ip_address
        )

        pair = None
        async with db.begin():
            user = (
                await lock_user(db, candidate_id) if candidate_id is not None else None
            )
            now = datetime.now(UTC)
            if (
                user is not None
                and is_authorized(user)
                and user.password_hash == known_hash
                and await self.consume_totp(db, user.id, totp_code, received_at)
            ):
                if rehash is not None:
                    user.password_hash = rehash
                user.last_login_at = now
                session_id, pair = issue_session(
                    db,
                    self.tokens,
                    user.id,
                    uuid4(),
                    now,
                    now + timedelta(days=self.settings.refresh_token_expire_days),
                    ip_address,
                    user_agent,
                )
                await db.flush()
                record_platform_event(
                    db,
                    AuditAction.LOGIN_SUCCEEDED,
                    actor_id=user.id,
                    session_id=session_id,
                )
            else:
                record_platform_event(db, AuditAction.LOGIN_FAILED)
        if pair is None:
            raise unauthorized()
        return pair

    async def change_password(
        self,
        db: AsyncSession,
        identity: AccessIdentity,
        current_password: str,
        new_password: str,
    ) -> None:
        async with db.begin():
            user = await verified_user(db, identity, SUPERADMIN_ROLES)
            known_hash = user.password_hash
            allowed = await allow_attempts(
                db,
                self.settings,
                self.tokens.secret,
                [(f"password:user:{user.id}", self.settings.auth_login_email_limit)],
            )
        if not allowed:
            raise AuthError(
                429,
                "Too many password change attempts.",
                retry_after=self.settings.auth_login_window_seconds,
            )
        valid, _ = await run_sync(
            verify_password, current_password, known_hash, limiter=self.password_workers
        )
        if not valid:
            raise unauthorized()
        if current_password == new_password:
            raise AuthError(422, "Choose a different password.")
        try:
            replacement = await run_sync(
                hash_password, new_password, limiter=self.password_workers
            )
        except ValueError as exc:
            raise AuthError(422, str(exc)) from None
        async with db.begin():
            user = await verified_user(db, identity, SUPERADMIN_ROLES, lock=True)
            if user.password_hash != known_hash:
                raise unauthorized()
            now = datetime.now(UTC)
            user.password_hash = replacement
            user.password_changed_at = now
            await revoke_all(db, user.id, now)
            record_platform_event(
                db,
                AuditAction.PASSWORD_CHANGED,
                actor_id=user.id,
                session_id=identity.session_id,
            )
