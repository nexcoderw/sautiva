import re
import secrets
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditAction
from app.modules.audit.service import record_platform_event
from app.modules.auth.errors import AuthError, unauthorized
from app.modules.auth.models import PlatformLoginChallenge, PlatformTotp
from app.modules.auth.rate_limit import consume_attempt
from app.modules.auth.schemas import LoginChallengeResponse, TokenPair
from app.modules.auth.sessions import is_authorized, issue_session, lock_user
from app.modules.users.models import User

if TYPE_CHECKING:
    from app.modules.auth.service import PlatformAuth

_CHALLENGE_SECONDS = 300


def expired_challenge() -> AuthError:
    return AuthError(410, "Sign-in verification expired. Sign in again.")


async def begin_login(
    db: AsyncSession,
    auth: "PlatformAuth",
    email: str,
    password: str,
    ip_address: str | None,
) -> LoginChallengeResponse:
    user_id, known_hash, replacement = await auth.check_login_password(
        db, email, password, ip_address
    )
    async with db.begin():
        user = await lock_user(db, user_id) if user_id is not None else None
        if (
            user is not None
            and is_authorized(user)
            and user.password_hash == known_hash
        ):
            if await db.get(PlatformTotp, user.id) is None:
                raise AuthError(403, "Enroll an authenticator before signing in.")

            if replacement is not None:
                user.password_hash = replacement
            challenge = secrets.token_urlsafe(32)
            values = {
                "token_hash": sha256(challenge.encode("ascii")).hexdigest(),
                "password_changed_at": user.password_changed_at,
                "expires_at": datetime.now(UTC) + timedelta(seconds=_CHALLENGE_SECONDS),
            }
            await db.execute(
                insert(PlatformLoginChallenge)
                .values(user_id=user.id, **values)
                .on_conflict_do_update(
                    index_elements=[PlatformLoginChallenge.user_id], set_=values
                )
            )
            return LoginChallengeResponse(
                challenge=challenge, expires_in=_CHALLENGE_SECONDS
            )
        record_platform_event(db, AuditAction.LOGIN_FAILED)
    raise unauthorized()


async def finish_login(
    db: AsyncSession,
    auth: "PlatformAuth",
    challenge: str,
    code: str,
    received_at: datetime,
    ip_address: str | None,
    user_agent: str | None,
) -> TokenPair:
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", challenge):
        raise expired_challenge()
    token_hash = sha256(challenge.encode("ascii")).hexdigest()
    async with db.begin():
        # Start and verify serialize on the user. Re-read the challenge after
        # locking so a concurrently replaced or consumed token stays invalid.
        user = await db.scalar(
            select(User)
            .join(PlatformLoginChallenge, PlatformLoginChallenge.user_id == User.id)
            .where(PlatformLoginChallenge.token_hash == token_hash)
            .with_for_update(of=User)
        )
        if user is None or not is_authorized(user):
            raise expired_challenge()
        pending = await db.get(PlatformLoginChallenge, user.id, populate_existing=True)
        if (
            pending is None
            or pending.token_hash != token_hash
            or pending.expires_at <= received_at
            or pending.password_changed_at != user.password_changed_at
        ):
            raise expired_challenge()

        window = auth.settings.auth_login_window_seconds
        if not await consume_attempt(
            db,
            auth.tokens.secret,
            f"verify:user:{user.id}",
            auth.settings.auth_login_email_limit,
            datetime.now(UTC),
            window,
        ):
            raise AuthError(429, "Too many authenticator attempts.", retry_after=window)

        if await auth.consume_totp(db, user.id, code, received_at):
            now = datetime.now(UTC)
            user.last_login_at = now
            await db.delete(pending)
            session_id, pair = issue_session(
                db,
                auth.tokens,
                user.id,
                uuid4(),
                now,
                now + timedelta(days=auth.settings.refresh_token_expire_days),
                ip_address,
                user_agent,
            )
            await db.flush()
            record_platform_event(
                db, AuditAction.LOGIN_SUCCEEDED, actor_id=user.id, session_id=session_id
            )
            return pair
        record_platform_event(db, AuditAction.LOGIN_FAILED)
    raise AuthError(401, "Invalid or expired authenticator code.")
