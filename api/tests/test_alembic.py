from argparse import Namespace
from io import StringIO
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.runtime.environment import EnvironmentContext
from alembic.util import CommandError

from alembic import command
from app.db.base import Base

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
DIRECT_HOST = "ep-sautiva.us-east-2.aws.neon.tech"
POOLER_HOST = "ep-sautiva-pooler.us-east-2.aws.neon.tech"


def setup_alembic(monkeypatch, target="development", *, pooled=False, direct=False):
    host = POOLER_HOST if pooled else DIRECT_HOST
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DATABASE_ENV", "development")
    monkeypatch.setenv("DATABASE_EXPECTED_HOST", DIRECT_HOST)
    monkeypatch.setenv("DATABASE_EXPECTED_NAME", "sautiva")
    monkeypatch.setenv(
        "DATABASE_URL", f"postgresql://user:only-a-fixture@{host}/sautiva"
    )
    if direct:
        monkeypatch.setenv(
            "DATABASE_DIRECT_URL",
            f"postgresql://migrator:only-a-fixture@{DIRECT_HOST}/sautiva",
        )
    output = StringIO()
    return Config(
        ALEMBIC_INI,
        output_buffer=output,
        cmd_opts=Namespace(x=[f"environment={target}"] if target else []),
    ), output


@pytest.mark.parametrize("target", [None, "production"])
def test_alembic_requires_exact_environment(monkeypatch, target):
    config, _ = setup_alembic(monkeypatch, target)
    with pytest.raises(CommandError, match="exact value") as caught:
        command.upgrade(config, "head", sql=True)
    assert "only-a-fixture" not in str(caught.value)


def test_pooled_neon_requires_a_direct_migration_url(monkeypatch):
    config, _ = setup_alembic(monkeypatch, pooled=True)
    with pytest.raises(CommandError, match="direct Neon endpoint"):
        command.upgrade(config, "head", sql=True)


def test_offline_alembic_uses_registered_metadata_without_a_connection(monkeypatch):
    config, output = setup_alembic(monkeypatch, pooled=True, direct=True)
    options = {}
    original = EnvironmentContext.configure

    def record(context, **kwargs):
        options.update(kwargs)
        return original(context, **kwargs)

    monkeypatch.setattr(EnvironmentContext, "configure", record)

    def unexpected_connection(*args, **kwargs):
        pytest.fail("Offline Alembic must never create an engine")

    monkeypatch.setattr("app.db.session.create_database_engine", unexpected_connection)
    command.upgrade(config, "head", sql=True)
    assert options["target_metadata"] is Base.metadata
    assert options["dialect_name"] == "postgresql"
    assert "only-a-fixture" not in output.getvalue()
