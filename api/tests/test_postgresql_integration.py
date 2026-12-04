import os
from argparse import Namespace
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from alembic import command
from app.core.config import Settings
from app.db.session import Database
from app.main import create_app


@pytest.fixture
def disposable_database():
    raw_url = os.getenv("SAUTIVA_TEST_DATABASE_URL")
    if not raw_url:
        pytest.skip(
            "Set SAUTIVA_TEST_DATABASE_URL to a disposable loopback PostgreSQL database."
        )
    try:
        url = make_url(raw_url)
    except (ArgumentError, ValueError):
        pytest.fail(
            "SAUTIVA_TEST_DATABASE_URL must be a PostgreSQL URL.", pytrace=False
        )
    return Settings(
        app_env="test",
        database_env="test",
        database_url=SecretStr(raw_url),
        database_expected_host=url.host or "",
        database_expected_name=url.database or "",
        database_ssl_mode="disable",
        database_pool_size=1,
        database_max_overflow=0,
    )


@pytest.mark.asyncio
async def test_session_rolls_back_open_work_and_explicit_transaction(
    disposable_database,
):
    database = Database.from_settings(disposable_database)
    try:
        async with database.engine.begin() as connection:
            await connection.execute(
                text("CREATE TEMP TABLE phase_31_probe (id integer PRIMARY KEY)")
            )

        async with database.sessions() as session:
            await session.execute(text("INSERT INTO phase_31_probe VALUES (1)"))

        async with database.sessions() as session:
            with pytest.raises(RuntimeError, match="abort transaction"):
                async with session.begin():
                    await session.execute(text("INSERT INTO phase_31_probe VALUES (2)"))
                    raise RuntimeError("abort transaction")
            assert (
                await session.scalar(text("SELECT count(*) FROM phase_31_probe")) == 0
            )
            await session.rollback()
            async with session.begin():
                await session.execute(text("INSERT INTO phase_31_probe VALUES (3)"))
            assert (
                await session.scalar(text("SELECT count(*) FROM phase_31_probe")) == 1
            )
    finally:
        await database.engine.dispose()


def test_live_readiness_and_alembic_current(disposable_database, monkeypatch):
    with TestClient(create_app(disposable_database)) as client:
        assert client.get("/ready").json() == {"status": "ready"}

    settings = disposable_database
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", settings.database_url.get_secret_value())
    monkeypatch.setenv("DATABASE_EXPECTED_HOST", settings.database_expected_host)
    monkeypatch.setenv("DATABASE_EXPECTED_NAME", settings.database_expected_name)
    monkeypatch.setenv("DATABASE_SSL_MODE", "disable")
    config = Config(
        Path(__file__).resolve().parents[1] / "alembic.ini",
        cmd_opts=Namespace(x=["environment=test"]),
    )
    command.current(config)
