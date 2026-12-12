from datetime import datetime

from fastapi import Request
from sqlalchemy import delete, func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.modules.auth.models import LoginRateBucket
from app.modules.auth.rate_limit import consume_attempt
from app.modules.organizations.service import fail


async def check_rate(
    db: AsyncSession,
    settings: Settings,
    request: Request,
    scope: str,
    limit: int,
    subject: str | None = None,
) -> None:
    key = settings.jwt_secret
    if key is None:
        raise fail(503, "OWNER_ENROLLMENT_UNAVAILABLE")
    ip = request.client.host if request.client else "unknown"
    async with db.begin():
        now: datetime | None = await db.scalar(select(func.now()))
        assert now is not None
        expired = (
            select(LoginRateBucket.bucket_key, LoginRateBucket.window_start)
            .where(LoginRateBucket.expires_at <= now)
            .order_by(LoginRateBucket.expires_at)
            .limit(20)
            .with_for_update(skip_locked=True)
        )
        await db.execute(
            delete(LoginRateBucket).where(
                tuple_(LoginRateBucket.bucket_key, LoginRateBucket.window_start).in_(
                    expired
                )
            )
        )
        allowed = await consume_attempt(
            db, key.get_secret_value(), f"owner:{scope}:ip:{ip}", 10 * limit, now, 60
        )
        if allowed and subject is not None:
            allowed = await consume_attempt(
                db,
                key.get_secret_value(),
                f"owner:{scope}:subject:{subject}",
                limit,
                now,
                60,
            )
    if not allowed:
        raise fail(429, "OWNER_RATE_LIMITED")
