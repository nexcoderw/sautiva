import ssl

import pytest
from pydantic import SecretStr, ValidationError
from sqlalchemy.pool import AsyncAdaptedQueuePool, NullPool

from app.core.config import Settings
from app.db.session import create_database_engine

TEST_PASSWORD = "fixture-password"
RUNTIME_HOST = "ep-sautiva-pooler.us-east-2.aws.neon.tech"
DIRECT_HOST = "ep-sautiva.us-east-2.aws.neon.tech"


def neon_settings(signing_secret, **changes):
    values = {
        "app_env": "production",
        "jwt_secret": SecretStr(signing_secret),
        "database_env": "production",
        "database_expected_host": DIRECT_HOST,
        "database_expected_name": "sautiva",
        "database_url": SecretStr(
            f"postgres://runtime:{TEST_PASSWORD}@{RUNTIME_HOST}/sautiva?sslmode=require"
        ),
        "database_direct_url": SecretStr(
            f"postgresql://migrator:{TEST_PASSWORD}@{DIRECT_HOST}/sautiva"
        ),
    }
    return Settings(**(values | changes))


def test_missing_urls_allow_liveness_but_not_a_database_connection(signing_secret):
    settings = Settings(app_env="production", jwt_secret=SecretStr(signing_secret))
    assert settings.database_connection_url() is None
    assert settings.database_connection_url(direct=True) is None
    assert not settings.expose_api_docs


def test_neon_urls_use_asyncpg_and_do_not_expose_secrets(signing_secret):
    settings = neon_settings(signing_secret)
    runtime = settings.database_connection_url()
    direct = settings.database_connection_url(direct=True)
    assert runtime.drivername == direct.drivername == "postgresql+asyncpg"
    assert runtime.host == RUNTIME_HOST
    assert direct.host == DIRECT_HOST
    assert not runtime.query
    assert TEST_PASSWORD not in repr(settings)
    assert TEST_PASSWORD not in str(runtime)


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"database_url": None}, "requires DATABASE_URL"),
        ({"database_env": None}, "DATABASE_ENV is required"),
        ({"app_env": "development"}, "DATABASE_ENV must match APP_ENV"),
        ({"database_expected_host": "other.neon.tech"}, "expected database target"),
        ({"database_expected_name": "other"}, "expected database target"),
        ({"database_ssl_mode": "disable"}, "TLS can be disabled only"),
        ({"database_pool_size": 0}, "greater than or equal to 1"),
        ({"database_ready_timeout": 0}, "Input should be greater than 0"),
        (
            {"database_url": SecretStr(f"bad-url-{TEST_PASSWORD}")},
            "valid PostgreSQL URL",
        ),
        ({"database_url": SecretStr("sqlite:///local")}, "requires a PostgreSQL host"),
        (
            {
                "database_url": SecretStr(
                    f"postgresql://u:{TEST_PASSWORD}@{RUNTIME_HOST}/sautiva?host=localhost"
                )
            },
            "only supports the sslmode",
        ),
        (
            {
                "database_url": SecretStr(
                    f"postgresql://u:{TEST_PASSWORD}@{RUNTIME_HOST}/sautiva?sslmode=disable"
                )
            },
            "incompatible with DATABASE_SSL_MODE",
        ),
        (
            {
                "database_direct_url": SecretStr(
                    f"postgresql://u:{TEST_PASSWORD}@{RUNTIME_HOST}/sautiva"
                )
            },
            "must use a direct endpoint",
        ),
    ],
)
def test_invalid_settings_are_rejected_without_credentials(
    overrides, message, signing_secret
):
    with pytest.raises(ValidationError, match=message) as caught:
        neon_settings(signing_secret, **overrides)
    assert TEST_PASSWORD not in str(caught.value)


@pytest.mark.parametrize(
    ("host", "name"),
    [("127.0.0.1", "sautiva"), ("shared.example.com", "sautiva_test_infra")],
)
def test_tests_require_a_disposable_loopback_database(host, name):
    with pytest.raises(ValidationError, match="loopback database"):
        Settings(
            app_env="test",
            database_env="test",
            database_expected_host=host,
            database_expected_name=name,
            database_url=SecretStr(f"postgresql://test@{host}/{name}"),
        )


@pytest.mark.asyncio
async def test_engines_use_verified_tls_and_appropriate_pools(
    monkeypatch, signing_secret
):
    settings = neon_settings(signing_secret)
    pooled = settings.database_connection_url()
    direct = settings.database_connection_url(direct=True)
    from app.db import session

    real_create = session.create_async_engine
    options = []

    def record(url, **kwargs):
        options.append(kwargs)
        return real_create(url, **kwargs)

    monkeypatch.setattr(session, "create_async_engine", record)
    engines = [
        create_database_engine(settings, pooled),
        create_database_engine(settings, direct),
        create_database_engine(settings, direct, migration=True),
    ]
    try:
        assert isinstance(engines[0].pool, NullPool)
        assert isinstance(engines[1].pool, AsyncAdaptedQueuePool)
        assert isinstance(engines[2].pool, NullPool)
        assert options[0]["connect_args"]["prepared_statement_cache_size"] == 0
        get_name = options[0]["connect_args"]["prepared_statement_name_func"]
        assert get_name() != get_name()
        for item in options:
            transport = item["connect_args"]["ssl"]
            assert transport.check_hostname
            assert transport.verify_mode == ssl.CERT_REQUIRED
            assert item["hide_parameters"] is True
    finally:
        for engine in engines:
            await engine.dispose()
