import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.mark.parametrize(
    ("app_env", "docs_enabled", "expected_status"),
    [
        (None, "true", 404),
        ("production", "false", 404),
        ("Production", "true", 404),
        ("staging", "true", 404),
        ("development", "false", 404),
        ("development", "true", 200),
        ("local", "true", 200),
    ],
)
def test_docs_availability(
    monkeypatch, app_env, docs_enabled, expected_status, signing_secret
):
    monkeypatch.delenv("APP_ENV", raising=False)
    if app_env is not None:
        monkeypatch.setenv("APP_ENV", app_env)
    monkeypatch.setenv("API_DOCS_ENABLED", docs_enabled)
    if app_env and app_env.lower() == "production":
        monkeypatch.setenv("JWT_SECRET", signing_secret)

    with TestClient(create_app(Settings())) as client:
        for path in ("/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"):
            assert client.get(path).status_code == expected_status

        assert client.get("/").json() == {
            "name": "Sautiva API",
            "version": "0.1.0",
            "status": "running",
        }
        assert client.get("/health").json() == {"status": "healthy"}


def test_service_endpoints_are_documented():
    with TestClient(
        create_app(Settings(app_env="development", api_docs_enabled=True))
    ) as client:
        schema = client.get("/openapi.json").json()

    for path in ("/", "/health"):
        operation = schema["paths"][path]["get"]
        assert operation["summary"]
        assert operation["description"]
        assert operation["responses"]["200"]["content"]["application/json"]["schema"]
