from datetime import UTC, datetime, timedelta
from hmac import compare_digest
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditAction
from app.modules.audit.service import record_platform_event
from app.modules.auth.errors import AuthError, unauthorized
from app.modules.auth.models import AuthSession, PlatformTotp
from app.modules.auth.schemas import TokenPair
from app.modules.auth.tokens import (
    AccessIdentity,
    PlatformTokens,
    create_refresh_token,
    digest_refresh_token,
    refresh_session_id,
)
from app.modules.users.models import PlatformRole, User, UserStatus

SUPERADMIN_ROLES = frozenset({PlatformRole.SUPER_ADMIN})


def is_authorized(
    user: User | None, roles: frozenset[PlatformRole] = SUPERADMIN_ROLES
) -> bool:
    return (
        user is not None
        and user.status == UserStatus.ACTIVE
        and user.platform_role in roles
    )


async def lock_user(db: AsyncSession, user_id: UUID) -> User | None:
    return await db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def verified_user(
    db: AsyncSession,
    identity: AccessIdentity,
    roles: frozenset[PlatformRole],
    *,
    lock: bool = False,
) -> User:
    if lock:
        await lock_user(db, identity.user_id)
    user = await db.scalar(
        select(User)
        .join(AuthSession, AuthSession.user_id == User.id)
        .join(PlatformTotp, PlatformTotp.user_id == User.id)
        .where(
            User.id == identity.user_id,
            AuthSession.id == identity.session_id,
            AuthSession.mfa_verified.is_(True),
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > datetime.now(UTC),
        )
        .execution_options(populate_existing=True)
    )
    if user is None or user.status != UserStatus.ACTIVE:
        raise unauthorized()
    if user.platform_role not in roles:
        raise AuthError(403, "Access denied.")
    return user


def issue_session(
    db: AsyncSession,
    tokens: PlatformTokens,
    user_id: UUID,
    family_id: UUID,
    now: datetime,
    expires_at: datetime,
    ip_address: str | None,
    user_agent: str | None,
) -> tuple[UUID, TokenPair]:
    session_id = uuid4()
    raw = create_refresh_token(session_id)
    db.add(
        AuthSession(
            id=session_id,
            user_id=user_id,
            family_id=family_id,
            mfa_verified=True,
            refresh_token_hash=digest_refresh_token(raw),
            ip_address=ip_address,
            user_agent=user_agent,
            expires_at=expires_at,
            last_used_at=now,
        )
    )
    return session_id, TokenPair(
        access_token=tokens.issue(user_id, session_id, now, expires_at),
        refresh_token=raw,
        expires_in=int(min(tokens.access_lifetime, expires_at - now).total_seconds()),
    )


async def refresh(
    db: AsyncSession,
    tokens: PlatformTokens,
    raw: str,
    ip_address: str | None,
    user_agent: str | None,
) -> TokenPair:
    session_id = refresh_session_id(raw)
    if session_id is None:
        raise unauthorized()
    pair = None
    async with db.begin():
        initial = await db.get(AuthSession, session_id)
        if initial is None or not compare_digest(
            initial.refresh_token_hash, digest_refresh_token(raw)
        ):
            raise unauthorized()
        # All session mutations acquire the user's row lock first.
        user = await lock_user(db, initial.user_id)
        stored = await db.get(AuthSession, session_id, populate_existing=True)
        now = datetime.now(UTC)
        if (
            user is None
            or not is_authorized(user)
            or stored is None
            or not stored.mfa_verified
            or stored.expires_at <= now
            or await db.get(PlatformTotp, user.id) is None
        ):
            raise unauthorized()
        if stored.rotated_at is not None:
            await db.execute(
                update(AuthSession)
                .where(
                    AuthSession.family_id == stored.family_id,
                    AuthSession.user_id == user.id,
                    AuthSession.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            record_platform_event(
                db, AuditAction.REFRESH_REUSE, actor_id=user.id, session_id=stored.id
            )
        elif stored.revoked_at is None and stored.expires_at - now > timedelta(
            seconds=1
        ):
            stored.rotated_at = stored.revoked_at = stored.last_used_at = now
            _, pair = issue_session(
                db,
                tokens,
                user.id,
                stored.family_id,
                now,
                stored.expires_at,
                ip_address,
                user_agent,
            )
    # Commit detected replay and the family revocation before returning 401.
    if pair is None:
        raise unauthorized()
    return pair


async def revoke_all(db: AsyncSession, user_id: UUID, now: datetime) -> None:
    await db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def logout(
    db: AsyncSession, identity: AccessIdentity, *, all_sessions: bool
) -> None:
    async with db.begin():
        user = await verified_user(db, identity, SUPERADMIN_ROLES, lock=True)
        now = datetime.now(UTC)
        if all_sessions:
            await revoke_all(db, user.id, now)
        else:
            await db.execute(
                update(AuthSession)
                .where(AuthSession.id == identity.session_id)
                .values(revoked_at=now)
            )
        action = AuditAction.LOGOUT_ALL if all_sessions else AuditAction.LOGOUT
        record_platform_event(
            db, action, actor_id=user.id, session_id=identity.session_id
        )
