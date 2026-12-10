import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from asyncpg import ConnectionDoesNotExistError  # type: ignore[import-untyped]
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db import session as database_session
from app.db.session import Database, get_db_session
from app.main import create_app


@pytest.mark.parametrize("failure", [None, OSError("private credential"), "timeout"])
def test_readiness_is_bounded_and_redacted(monkeypatch, caplog, failure):
    engine = SimpleNamespace(dispose=AsyncMock())
    connection = SimpleNamespace(execute=AsyncMock())

    if isinstance(failure, OSError):
        connection.execute.side_effect = failure
    if failure == "timeout":

        async def slow_query(_):
            await asyncio.sleep(10)

        connection.execute.side_effect = slow_query

    @asynccontextmanager
    async def connect():
        yield connection

    engine.connect = connect
    database = Database(engine, AsyncMock(), 0.01)
    monkeypatch.setattr(Database, "from_settings", lambda _: database)

    with TestClient(create_app(Settings())) as client:
        connection.execute.assert_not_awaited()
        assert client.get("/health").json() == {"status": "healthy"}
        connection.execute.assert_not_awaited()
        response = client.get("/ready")
        assert response.status_code == (200 if failure is None else 503)
        assert response.json() == {
            "status": "ready" if failure is None else "unavailable"
        }
        assert str(connection.execute.await_args.args[0]) == "SELECT 1"
    assert "private credential" not in response.text
    assert "private credential" not in caplog.text
    engine.dispose.assert_awaited_once()


def test_readiness_without_database_settings():
    with TestClient(create_app(Settings())) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 503
        assert client.get("/ready").json() == {"status": "unavailable"}


@pytest.mark.asyncio
async def test_login_retries_checkout_without_replaying_transactions(monkeypatch):
    checkouts = 0
    connection = object()
    session = object()
    warning = Mock()
    monkeypatch.setattr(database_session.logger, "warning", warning)

    @asynccontextmanager
    async def connect():
        nonlocal checkouts
        checkouts += 1
        if checkouts == 1:
            raise ConnectionDoesNotExistError("private connection details")
        yield connection

    @asynccontextmanager
    async def sessions(*, bind):
        assert bind is connection
        yield session

    database = Database(SimpleNamespace(connect=connect), sessions, 2)
    with pytest.raises(ConnectionDoesNotExistError, match="after checkout"):
        async with database.login_session() as opened:
            assert opened is session
            raise ConnectionDoesNotExistError("after checkout")

    assert checkouts == 2
    warning.assert_called_once_with(
        "Retrying interrupted platform login database checkout (%s)",
        "ConnectionDoesNotExistError",
    )


@pytest.mark.asyncio
async def test_request_session_releases_on_error_without_committing():
    released = []
    session = SimpleNamespace(commit=AsyncMock())

    @asynccontextmanager
    async def sessions():
        try:
            yield session
        finally:
            released.append(session)

    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(database=SimpleNamespace(sessions=sessions))
        )
    )
    with pytest.raises(RuntimeError, match="request failed"):
        async with asynccontextmanager(get_db_session)(request) as opened:
            assert opened is session
            raise RuntimeError("request failed")
    assert released == [session]
    session.commit.assert_not_awaited()
