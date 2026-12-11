from datetime import UTC, datetime, timedelta
from hmac import digest

from sqlalchemy import delete, func, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.modules.auth.models import LoginRateBucket


async def allow_attempts(
    db: AsyncSession, settings: Settings, key: str, budgets: list[tuple[str, int]]
) -> bool:
    now = await db.scalar(select(func.now()))
    assert now is not None
    duration = settings.auth_login_window_seconds

    expired = (
        select(LoginRateBucket.bucket_key, LoginRateBucket.window_start)
        .where(LoginRateBucket.expires_at <= now)
        .order_by(LoginRateBucket.expires_at)
        .limit(100)
        .with_for_update(skip_locked=True)
    )
    await db.execute(
        delete(LoginRateBucket).where(
            tuple_(LoginRateBucket.bucket_key, LoginRateBucket.window_start).in_(
                expired
            )
        )
    )

    for value, limit in budgets:
        if not await consume_attempt(db, key, value, limit, now, duration):
            return False
    return True


async def consume_attempt(
    db: AsyncSession,
    key: str,
    value: str,
    limit: int,
    now: datetime,
    duration: int,
) -> bool:
    window = datetime.fromtimestamp(int(now.timestamp()) // duration * duration, tz=UTC)
    bucket_key = digest(key.encode(), value.encode(), "sha256").hex()
    statement = (
        insert(LoginRateBucket)
        .values(
            bucket_key=bucket_key,
            window_start=window,
            expires_at=window + timedelta(seconds=duration),
            attempts=1,
        )
        .on_conflict_do_update(
            index_elements=[LoginRateBucket.bucket_key, LoginRateBucket.window_start],
            set_={"attempts": LoginRateBucket.attempts + 1},
            where=LoginRateBucket.attempts < limit,
        )
        .returning(LoginRateBucket.attempts)
    )
    return await db.scalar(statement) is not None
