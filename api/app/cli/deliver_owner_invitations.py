import asyncio
from datetime import UTC, datetime
from logging import getLogger

from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.db.session import Database
from app.modules.organizations.auth.models import (
    OwnerLoginChallenge,
    OwnerPortalSession,
)
from app.modules.organizations.delivery import process_next
from app.modules.organizations.models import OwnerEnrollment

logger = getLogger(__name__)


async def run() -> None:
    settings = Settings()
    if not settings.owner_invitation_email_enabled:
        raise SystemExit("Owner invitation email is disabled.")
    database = Database.from_settings(settings)
    if database is None:
        raise SystemExit("A configured PostgreSQL database is required.")
    next_cleanup = 0.0
    clock = asyncio.get_running_loop()
    try:
        while True:
            try:
                if clock.time() >= next_cleanup:
                    await prune_expired_owner_records(database)
                    next_cleanup = clock.time() + 60
                if await process_next(database, settings):
                    continue
            except (SQLAlchemyError, OSError):
                logger.warning("Owner invitation delivery persistence unavailable.")
            await asyncio.sleep(2)
    finally:
        await database.engine.dispose()


async def prune_expired_owner_records(database: Database) -> None:
    async with database.sessions.begin() as db:
        for model in (OwnerEnrollment, OwnerLoginChallenge, OwnerPortalSession):
            expired = (
                select(model.id)
                .where(model.expires_at <= datetime.now(UTC))
                .order_by(model.expires_at)
                .limit(100)
                .with_for_update(skip_locked=True)
            )
            await db.execute(delete(model).where(model.id.in_(expired)))


if __name__ == "__main__":
    asyncio.run(run())
