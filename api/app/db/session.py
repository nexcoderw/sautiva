import ssl
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from uuid import uuid4

from fastapi import HTTPException, Request
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import Settings, is_neon_pooler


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


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield one session and let the caller manage transaction boundaries."""
    database: Database | None = request.app.state.database
    if database is None:
        raise HTTPException(status_code=503, detail="Database unavailable.")

    # Closing an AsyncSession releases the connection and rolls back unfinished work.
    async with database.sessions() as session:
        yield session
