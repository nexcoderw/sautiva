import ssl
from collections.abc import AsyncIterator, Callable
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from logging import getLogger
from uuid import uuid4

from asyncpg import PostgresConnectionError  # type: ignore[import-untyped]
from fastapi import HTTPException, Request
from sqlalchemy.engine import URL
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import Settings, is_neon_pooler

logger = getLogger(__name__)


def connection_interrupted(error: Exception) -> bool:
    if isinstance(error, DBAPIError):
        return error.connection_invalidated or getattr(
            error.orig, "sqlstate", None
        ) in {"08000", "08001", "08003", "08006", "57P01", "57P03"}
    return isinstance(error, (ConnectionError, TimeoutError, PostgresConnectionError))


def create_database_engine(
    settings: Settings, url: URL, *, migration: bool = False
) -> AsyncEngine:
    connect_args: dict[str, float | ssl.SSLContext | bool | Callable[[], str]] = {
        "timeout": settings.database_connect_timeout,
        "ssl": ssl.create_default_context()
        if settings.database_ssl_mode == "verify-full"
        else False,
    }
    if migration:
        return create_async_engine(
            url, connect_args=connect_args, poolclass=NullPool, hide_parameters=True
        )

    if url.host and is_neon_pooler(url.host):
        # Neon tracks protocol-level prepared statements across transaction pooling.
        connect_args.update(
            statement_cache_size=0,
            prepared_statement_cache_size=0,
            prepared_statement_name_func=lambda: f"__sautiva_{uuid4().hex}__",
        )
        return create_async_engine(
            url, connect_args=connect_args, poolclass=NullPool, hide_parameters=True
        )

    return create_async_engine(
        url,
        connect_args=connect_args,
        hide_parameters=True,
        pool_pre_ping=True,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        pool_timeout=settings.database_pool_timeout,
        pool_recycle=settings.database_pool_recycle,
    )


@dataclass
class Database:
    engine: AsyncEngine
    sessions: async_sessionmaker[AsyncSession]
    ready_timeout: float

    @asynccontextmanager
    async def login_session(self) -> AsyncIterator[AsyncSession]:
        # Keep the checkout across login's separate transactions. Only retry a
        # failed checkout, before rate limiting, MFA consumption or session writes.
        async with AsyncExitStack() as stack:
            try:
                connection = await stack.enter_async_context(self.engine.connect())
            except (
                ConnectionError,
                TimeoutError,
                PostgresConnectionError,
                DBAPIError,
            ) as error:
                if not connection_interrupted(error):
                    raise
                logger.warning(
                    "Retrying interrupted platform login database checkout (%s)",
                    type(error).__name__,
                )
                connection = await stack.enter_async_context(self.engine.connect())
            async with self.sessions(bind=connection) as session:
                yield session

    @classmethod
    def from_settings(cls, settings: Settings) -> "Database | None":
        url = settings.database_connection_url()
        if url is None:
            return None
        engine = create_database_engine(settings, url)
        return cls(
            engine,
            async_sessionmaker(engine, expire_on_commit=False),
            settings.database_ready_timeout,
        )


def get_database(request: Request) -> Database:
    database: Database | None = request.app.state.database
    if database is None:
        raise HTTPException(status_code=503, detail="Database unavailable.")
    return database


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield one session and let the caller manage transaction boundaries."""
    database = get_database(request)

    # Closing an AsyncSession releases the connection and rolls back unfinished work.
    async with database.sessions() as session:
        yield session
