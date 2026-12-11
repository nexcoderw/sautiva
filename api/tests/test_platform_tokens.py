from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from asyncpg import InsufficientPrivilegeError, UndefinedTableError
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy.exc import DBAPIError

from app.cli.create_superadmin import prompt, provisioning_error_message
from app.core.config import Settings
from app.core.security import hash_password, verify_password
from app.db.session import get_database, get_db_session
from app.main import create_app
from app.modules.auth.dependencies import get_platform_auth, get_platform_identity
from app.modules.auth.schemas import ChangePasswordRequest
from app.modules.auth.tokens import AccessIdentity, PlatformTokens
from app.modules.users.validation import normalize_email


def test_production_requires_a_strong_jwt_secret():
    with pytest.raises(ValidationError, match="required in production"):
        Settings(app_env="production")
    insecure = "a" * 44
    with pytest.raises(ValidationError, match="randomly generated") as caught:
        Settings(app_env="production", jwt_secret=SecretStr(insecure))
    assert insecure not in str(caught.value)
    with pytest.raises(ValidationError):
        Settings(jwt_algorithm="none")


def test_access_token_claims_and_expiry(signing_secret):
    tokens = PlatformTokens(Settings(jwt_secret=SecretStr(signing_secret)))
    user_id, session_id = uuid4(), uuid4()
    now = datetime.now(UTC)
    expires_at = now + timedelta(days=7)
    value = tokens.issue(user_id, session_id, now, expires_at)
    assert tokens.decode(value) == AccessIdentity(user_id, session_id)
    header, payload, signature = value.split(".")
    tampered = ("A" if signature[0] != "A" else "B") + signature[1:]
    assert tokens.decode(f"{header}.{payload}.{tampered}") is None
    assert tokens.decode("malformed") is None
    assert (
        tokens.decode(
            tokens.issue(user_id, session_id, now - timedelta(hours=1), expires_at)
        )
        is None
    )
    claims = jwt.decode(value, options={"verify_signature": False})
    assert set(claims) == {"sub", "sid", "typ", "iss", "aud", "iat", "exp"}
    for overrides in ({"aud": "organization"}, {"iss": "other"}, {"typ": "refresh"}):
        forged = jwt.encode(
            claims | overrides,
            signing_secret,
            algorithm="HS256",
            headers={"typ": "sautiva-platform+jwt"},
        )
        assert tokens.decode(forged) is None


def test_registration_input_and_production_confirmation(monkeypatch):
    assert normalize_email("  STAFF@Example.COM  ") == "staff@example.com"
    values = iter(["First", "Last", "staff@example.com", "cancel"])
    monkeypatch.setattr("builtins.input", lambda _: next(values))
    monkeypatch.setattr(
        "app.cli.create_superadmin.getpass", lambda _: "sample long test password"
    )
    with pytest.raises(ValueError, match="was not confirmed"):
        prompt("production")


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (InsufficientPrivilegeError, "SQLSTATE 42501"),
        (UndefinedTableError, "SQLSTATE 42P01"),
        (TimeoutError, "timed out"),
    ],
)
def test_provisioning_diagnostics_hide_driver_details(error, expected):
    failure = DBAPIError(
        "private statement", {"credential": "private value"}, error("private message")
    )
    message = provisioning_error_message(failure)
    assert expected in message
    assert "private" not in message


@pytest.mark.parametrize(
    ("length", "allowed"),
    [(7, False), (8, True), (12, True), (128, True), (129, False)],
)
def test_new_password_length_is_shared_by_provisioning_and_password_changes(
    monkeypatch, length, allowed
):
    password = ("Example9!" * 15)[:length]
    values = iter(["First", "Last", "staff@example.com"])
    monkeypatch.setattr("builtins.input", lambda _: next(values))
    monkeypatch.setattr("app.cli.create_superadmin.getpass", lambda _: password)

    if allowed:
        assert prompt("development").password.get_secret_value() == password
        payload = ChangePasswordRequest.model_validate(
            {
                "current_password": "previous password",
                "new_password": password,
                "confirm_password": password,
            }
        )
        assert payload.new_password.get_secret_value() == password
        assert verify_password(password, hash_password(password))[0]
    else:
        with pytest.raises(ValidationError):
            prompt("development")
        with pytest.raises(ValidationError):
            ChangePasswordRequest.model_validate(
                {
                    "current_password": "previous password",
                    "new_password": password,
                    "confirm_password": password,
                }
            )
        with pytest.raises(ValueError, match="8–128 characters"):
            hash_password(password)


def test_validation_and_body_limits_never_echo_secrets():
    app = create_app(Settings(app_env="development"))
    app.dependency_overrides[get_platform_auth] = lambda: None
    app.dependency_overrides[get_database] = lambda: None
    with TestClient(app) as client:
        for body in (
            {"email": "wrong", "password": "never show this", "totp_code": "123456"},
            {
                "email": "staff@example.com",
                "password": "s" * 129,
                "totp_code": "123456",
            },
        ):
            response = client.post("/api/v1/platform/auth/login", json=body)
            assert response.status_code == 422
            assert response.json() == {"detail": "Invalid authentication request."}
            assert response.headers["Cache-Control"] == "no-store"
        large = client.post("/api/v1/platform/auth/login", content="x" * 4097)
        assert large.status_code == 413
        schema = client.get("/openapi.json").json()
        assert schema["paths"]["/api/v1/platform/auth/me"]["get"]["security"]
        assert (
            "password_hash"
            not in schema["components"]["schemas"]["PlatformProfile"]["properties"]
        )


@pytest.mark.parametrize(
    ("confirmation", "detail"),
    [
        (None, "Invalid authentication request."),
        ("different private password", "New passwords must match."),
    ],
)
def test_change_password_requires_matching_confirmation(confirmation, detail):
    app = create_app(Settings(app_env="development"))
    app.dependency_overrides[get_platform_auth] = lambda: None
    app.dependency_overrides[get_platform_identity] = lambda: None
    app.dependency_overrides[get_db_session] = lambda: None
    body = {
        "current_password": "private current password",
        "new_password": "private new password",
    }
    if confirmation is not None:
        body["confirm_password"] = confirmation
    with TestClient(app) as client:
        response = client.post("/api/v1/platform/auth/change-password", json=body)
        assert response.status_code == 422
        assert response.json() == {"detail": detail}
        assert response.headers["Cache-Control"] == "no-store"
