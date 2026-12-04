import os

import pytest


@pytest.fixture(autouse=True)
def isolate_database_environment(monkeypatch):
    for name in os.environ:
        if name.startswith("DATABASE_"):
            monkeypatch.delenv(name)
