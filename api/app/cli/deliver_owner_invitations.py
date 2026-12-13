import argparse
import asyncio
from datetime import UTC, datetime
from logging import basicConfig, getLogger
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.db.models import (
    OwnerEnrollment,
    OwnerInvitation,
    OwnerLoginChallenge,
    OwnerPortalSession,
)
from app.db.session import Database
from app.modules.organizations.delivery import process_next

logger = getLogger(__name__)


async def run(*, development: bool = False, invitation_id: UUID | None = None) -> None:
    settings = Settings()
    if (development or invitation_id is not None) and (
        settings.environment != "development"
        or (
            settings.owner_invitation_email_enabled
            and settings.database_env != "development"
        )
    ):
        raise SystemExit("This command requires the development database.")
    if not settings.owner_invitation_email_enabled:
        if development and invitation_id is None:
            logger.info("Owner invitation email is disabled.")
            return
        raise SystemExit("Owner invitation email is disabled.")
    database = Database.from_settings(settings)
    if database is None:
        raise SystemExit("A configured PostgreSQL database is required.")
    next_cleanup = 0.0
    clock = asyncio.get_running_loop()
    try:
        if invitation_id is not None:
            await process_next(database, settings, invitation_id=invitation_id)
            async with database.sessions() as db:
                record = await db.get(OwnerInvitation, invitation_id)
                if record is None:
                    raise SystemExit("Invitation not found.")
                logger.info(
                    "Invitation %s delivery=%s status=%s",
                    invitation_id,
                    record.delivery_status,
                    record.status,
                )
            return

        logger.info("Owner invitation delivery worker started.")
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
    parser = argparse.ArgumentParser(
        description="Process queued Sautiva owner invitations."
    )
    parser.add_argument(
        "--development",
        action="store_true",
        help="Skip the worker when email is disabled.",
    )
    parser.add_argument(
        "--invitation-id",
        type=UUID,
        help="Process only this development invitation, then exit.",
    )
    args = parser.parse_args()
    basicConfig(level="INFO")
    asyncio.run(run(development=args.development, invitation_id=args.invitation_id))
