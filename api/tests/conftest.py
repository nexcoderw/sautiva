import os
import secrets

import pytest


@pytest.fixture(autouse=True)
def isolate_database_environment(monkeypatch):
    for name in os.environ:
        if name == "AUTH_MFA_ENCRYPTION_KEY" or name.startswith(
            ("DATABASE_", "JWT_", "AUTH_LOGIN_", "ACCESS_TOKEN_", "REFRESH_TOKEN_")
        ):
            monkeypatch.delenv(name)


@pytest.fixture
def signing_secret():
    return secrets.token_urlsafe(48)
