import asyncio
from logging.config import fileConfig

from alembic.util import CommandError
from asyncpg import InterfaceError, PostgresError  # type: ignore[import-untyped]
from pydantic import ValidationError
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError

from alembic import context
from app.core.config import Settings, is_neon_pooler
from app.db.models import target_metadata
from app.db.session import create_database_engine

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name)


def run_migrations_offline() -> None:
    context.configure(
        dialect_name="postgresql",
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations() -> None:
    try:
        settings = Settings()
    except ValidationError as exc:
        raise CommandError(str(exc)) from None

    selected = context.get_x_argument(as_dictionary=True).get("environment")
    if (
        not selected
        or selected != settings.environment
        or selected != settings.database_env
    ):
        raise CommandError(
            "Set -x environment to the exact value of APP_ENV and DATABASE_ENV "
            "(development, production, or test)."
        )

    url = (
        settings.database_connection_url(direct=True)
        or settings.database_connection_url()
    )
    if url is None:
        raise CommandError("Set DATABASE_URL before running Alembic.")
    if url.host and is_neon_pooler(url.host):
        raise CommandError(
            "Set DATABASE_DIRECT_URL to the direct Neon endpoint for Alembic."
        )

    if context.is_offline_mode():
        run_migrations_offline()
        return

    engine = create_database_engine(settings, url, migration=True)
    try:
        async with engine.connect() as connection:
            await connection.run_sync(do_run_migrations)
    except (OSError, SQLAlchemyError, PostgresError, InterfaceError):
        raise CommandError(
            "Database migration failed. Check the connection and revision safely."
        ) from None
    finally:
        await engine.dispose()


asyncio.run(run_migrations())
