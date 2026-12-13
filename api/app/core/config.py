from ipaddress import ip_address
from re import fullmatch
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError


def neon_endpoint(host: str) -> str:
    label, _, domain = host.lower().partition(".")
    if domain.endswith(".neon.tech") or domain == "neon.tech":
        return f"{label.removesuffix('-pooler')}.{domain}"
    return host.lower()


def is_neon_pooler(host: str) -> bool:
    return neon_endpoint(host) != host.lower()


def is_loopback(host: str) -> bool:
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


def _parse_database_url(secret: SecretStr, variable: str) -> URL:
    try:
        url = make_url(secret.get_secret_value())
    except (ArgumentError, ValueError):
        raise ValueError(f"{variable} must be a valid PostgreSQL URL.") from None

    if (
        url.drivername not in {"postgres", "postgresql", "postgresql+asyncpg"}
        or not url.username
        or not url.host
        or not url.database
        or (url.port is not None and not 1 <= url.port <= 65535)
    ):
        raise ValueError(f"{variable} requires a PostgreSQL host, database, and user.")
    if url.query.keys() - {"sslmode"}:
        raise ValueError(
            f"{variable} only supports the sslmode query option. "
            "Use an asyncpg-compatible connection URL."
        )
    return url.set(drivername="postgresql+asyncpg")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(hide_input_in_errors=True)

    app_env: str = "unconfigured"
    api_docs_enabled: bool = True
    jwt_secret: SecretStr | None = None
    auth_mfa_encryption_key: SecretStr | None = None
    jwt_algorithm: Literal["HS256"] = "HS256"
    jwt_issuer: Annotated[str, Field(min_length=1, max_length=256)] = "sautiva-api"
    jwt_audience: Annotated[str, Field(min_length=1, max_length=256)] = (
        "sautiva-platform"
    )
    access_token_expire_minutes: Annotated[int, Field(ge=1, le=30)] = 15
    refresh_token_expire_days: Annotated[int, Field(ge=1, le=30)] = 7
    auth_login_window_seconds: Annotated[int, Field(ge=30, le=3600)] = 300
    auth_login_ip_limit: Annotated[int, Field(ge=1, le=200)] = 20
    auth_login_email_limit: Annotated[int, Field(ge=1, le=50)] = 5
    owner_invitation_email_enabled: bool = False
    owner_invitation_preview_enabled: bool = False
    owner_invitation_encryption_key: SecretStr | None = None
    owner_invitation_portal_origin: str = "http://localhost:4001"
    owner_invitation_sender: str = ""
    owner_invitation_resend_key: SecretStr | None = None
    database_url: SecretStr | None = None
    database_direct_url: SecretStr | None = None
    database_env: Literal["development", "production", "test"] | None = None
    database_expected_host: str = ""
    database_expected_name: str = ""
    database_ssl_mode: Literal["verify-full", "disable"] = "verify-full"
    database_pool_size: Annotated[int, Field(ge=1, le=100)] = 5
    database_max_overflow: Annotated[int, Field(ge=0, le=100)] = 5
    database_pool_timeout: Annotated[float, Field(gt=0, le=60)] = 5
    database_pool_recycle: Annotated[int, Field(ge=1)] = 300
    database_connect_timeout: Annotated[float, Field(gt=0, le=60)] = 5
    database_ready_timeout: Annotated[float, Field(gt=0, le=60)] = 2

    @property
    def environment(self) -> str:
        value = self.app_env.strip().lower()
        return "development" if value == "local" else value

    @property
    def expose_api_docs(self) -> bool:
        return self.api_docs_enabled and self.environment == "development"

    @field_validator("jwt_issuer", "jwt_audience")
    @classmethod
    def validate_jwt_label(cls, value: str) -> str:
        if not value.strip() or value != value.strip():
            raise ValueError(
                "JWT issuer and audience must be non-blank without surrounding whitespace."
            )
        return value

    @field_validator("auth_mfa_encryption_key")
    @classmethod
    def validate_mfa_key(cls, value: SecretStr | None) -> SecretStr | None:
        if not value:
            return None
        try:
            Fernet(value.get_secret_value())
        except ValueError:
            raise ValueError(
                "AUTH_MFA_ENCRYPTION_KEY must be a valid Fernet key."
            ) from None
        return value

    @model_validator(mode="after")
    def validate_auth_settings(self) -> Self:
        secret = self.jwt_secret.get_secret_value() if self.jwt_secret else ""
        if not secret:
            if self.environment == "production":
                raise ValueError("JWT_SECRET is required in production.")
        elif (
            len(secret.encode()) < 32
            or len(set(secret)) < 12
            or secret != secret.strip()
        ):
            raise ValueError(
                "JWT_SECRET must be a randomly generated value of at least 32 bytes."
            )
        if (
            self.auth_mfa_encryption_key
            and self.auth_mfa_encryption_key.get_secret_value() == secret
        ):
            raise ValueError(
                "Use separate keys for AUTH_MFA_ENCRYPTION_KEY and JWT_SECRET."
            )
        return self

    @field_validator("owner_invitation_encryption_key", "owner_invitation_resend_key")
    @classmethod
    def normalize_invitation_secret(cls, value: SecretStr | None) -> SecretStr | None:
        return value or None

    @model_validator(mode="after")
    def validate_invitation_settings(self) -> Self:
        key = self.owner_invitation_encryption_key
        if key is not None:
            try:
                Fernet(key.get_secret_value())
            except ValueError:
                raise ValueError(
                    "OWNER_INVITATION_ENCRYPTION_KEY must be a Fernet key."
                ) from None
            if key == self.auth_mfa_encryption_key or key == self.jwt_secret:
                raise ValueError("Use a separate key for owner invitations.")
        if self.owner_invitation_email_enabled and (
            key is None
            or not self.owner_invitation_sender
            or not self.owner_invitation_resend_key
        ):
            raise ValueError(
                "Owner invitation email requires an encryption key, sender and Resend key."
            )
        portal = urlsplit(self.owner_invitation_portal_origin)
        if (
            portal.scheme not in {"http", "https"}
            or not portal.hostname
            or portal.username
            or portal.password
            or portal.path not in {"", "/"}
            or portal.query
            or portal.fragment
            or (
                self.environment == "production"
                and self.owner_invitation_email_enabled
                and portal.scheme != "https"
            )
        ):
            raise ValueError("Configure an absolute owner invitation portal origin.")
        if self.owner_invitation_email_enabled:
            host = portal.hostname or ""
            local_host = host == "localhost" or host.endswith(".localhost")
            dns_host = len(host) <= 189 and fullmatch(
                r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,62}", host
            )
            if not (dns_host or local_host) or (
                self.environment == "production"
                and (local_host or portal.port is not None)
            ):
                raise ValueError(
                    "Configure the base DNS origin for organization subdomains."
                )
            # Evaluate the port now so a malformed origin fails before queue processing.
            if portal.port == 0:
                raise ValueError(
                    "The organization portal port must be greater than zero."
                )
        return self

    @model_validator(mode="after")
    def validate_database_target(self) -> Self:
        if self.database_env is not None and self.database_env != self.environment:
            raise ValueError("DATABASE_ENV must match APP_ENV.")
        runtime = self.database_connection_url()
        if self.database_direct_url:
            if runtime is None:
                raise ValueError("DATABASE_DIRECT_URL requires DATABASE_URL.")
            self.database_connection_url(direct=True)
        return self

    def database_connection_url(self, *, direct: bool = False) -> URL | None:
        secret = self.database_direct_url if direct else self.database_url
        if not secret:
            return None
        variable = "DATABASE_DIRECT_URL" if direct else "DATABASE_URL"
        url = _parse_database_url(secret, variable)
        assert url.host is not None and url.database is not None
        if self.database_env is None:
            raise ValueError("DATABASE_ENV is required for a database connection.")
        if (
            neon_endpoint(url.host) != neon_endpoint(self.database_expected_host)
            or url.database != self.database_expected_name
        ):
            raise ValueError(f"{variable} does not match the expected database target.")
        if direct and is_neon_pooler(url.host):
            raise ValueError("DATABASE_DIRECT_URL must use a direct endpoint.")
        if self.database_env == "test" and (
            not is_loopback(url.host) or not url.database.startswith("sautiva_test_")
        ):
            raise ValueError("Tests require a loopback database named sautiva_test_*.")
        if self.database_ssl_mode == "disable":
            if self.database_env == "production" or not is_loopback(url.host):
                raise ValueError(
                    "TLS can be disabled only for non-production loopback databases."
                )
            allowed_url_modes = {None, "disable"}
        else:
            allowed_url_modes = {None, "require", "verify-ca", "verify-full"}
        if url.query.get("sslmode") not in allowed_url_modes:
            raise ValueError(
                f"{variable} has an sslmode incompatible with DATABASE_SSL_MODE."
            )
        return url.difference_update_query(["sslmode"])
