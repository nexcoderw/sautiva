import argparse
import asyncio
import re
import socket
import ssl
import sys
import warnings
from datetime import UTC, datetime
from getpass import GetPassWarning, getpass

from asyncpg import InterfaceError, PostgresError  # type: ignore[import-untyped]
from pydantic import BaseModel, ConfigDict
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import hash_password
from app.db.models import User
from app.db.session import Database
from app.modules.audit.models import AuditAction
from app.modules.audit.service import record_platform_event
from app.modules.auth.schemas import NewPassword
from app.modules.users.models import PlatformRole, UserStatus
from app.modules.users.validation import NormalizedEmail, PersonName


class SuperadminInput(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    first_name: PersonName
    last_name: PersonName
    email: NormalizedEmail
    password: NewPassword


class DuplicateUserError(Exception):
    pass


def provisioning_error_message(error: Exception) -> str:
    cause = getattr(error, "orig", error)
    code = getattr(cause, "sqlstate", None)
    if isinstance(code, str) and re.fullmatch(r"[A-Z0-9]{5}", code):
        detail = {
            "42501": "The database role lacks permission to create the account or its audit entry.",
            "42P01": "An authentication table is missing. Check Alembic on the configured database.",
            "42703": "The authentication schema does not match the application. Check the Alembic revision.",
            "25006": "The database connection is read-only. Check that DATABASE_URL uses a writable endpoint.",
            "28P01": "PostgreSQL rejected the configured database password.",
            "28000": "PostgreSQL rejected the configured database role.",
        }.get(code, "PostgreSQL rejected the provisioning operation.")
        return f"Provisioning failed. {detail} (SQLSTATE {code})"
    if isinstance(cause, ssl.SSLCertVerificationError):
        return "Provisioning failed. Database TLS certificate verification failed."
    if isinstance(cause, socket.gaierror):
        return "Provisioning failed. The database hostname could not be resolved."
    if isinstance(cause, TimeoutError):
        return "Provisioning failed. The database operation timed out."
    if isinstance(cause, OSError):
        return "Provisioning failed. The database connection was interrupted."
    return "Provisioning failed. Check the selected database and schema."


async def create_superadmin(db: AsyncSession, details: SuperadminInput) -> None:
    from anyio.to_thread import run_sync

    encoded = await run_sync(hash_password, details.password.get_secret_value())
    async with db.begin():
        statement = (
            insert(User)
            .values(
                first_name=details.first_name,
                last_name=details.last_name,
                email=details.email,
                password_hash=encoded,
                password_changed_at=datetime.now(UTC),
                platform_role=PlatformRole.SUPER_ADMIN,
                status=UserStatus.ACTIVE,
            )
            .on_conflict_do_nothing(index_elements=[User.email])
            .returning(User.id)
        )
        user_id = await db.scalar(statement)
        if user_id is None:
            raise DuplicateUserError
        record_platform_event(db, AuditAction.SUPERADMIN_CREATED, actor_id=user_id)


async def provision(settings: Settings, details: SuperadminInput) -> None:
    database = Database.from_settings(settings)
    if database is None:
        raise ValueError("DATABASE_URL is required.")
    try:
        async with database.sessions() as db:
            await create_superadmin(db, details)
    finally:
        await database.engine.dispose()


def prompt(environment: str) -> SuperadminInput:
    first_name = input("First name: ")
    last_name = input("Last name: ")
    email = input("Email: ")
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        password = getpass("Password: ")
        confirmation = getpass("Confirm password: ")
    if password != confirmation:
        raise ValueError("Passwords do not match.")
    details = SuperadminInput.model_validate(
        {
            "first_name": first_name,
            "last_name": last_name,
            "email": email,
            "password": password,
        }
    )
    if environment == "production" and (
        input("Type CREATE SUPERADMIN IN PRODUCTION to confirm: ")
        != "CREATE SUPERADMIN IN PRODUCTION"
    ):
        raise ValueError("Production provisioning was not confirmed.")
    return details


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Provision a Sautiva platform superadmin."
    )
    parser.add_argument(
        "--environment", required=True, choices=("development", "production")
    )
    options = parser.parse_args()
    try:
        if not sys.stdin.isatty() or not sys.stderr.isatty():
            raise ValueError("Run this command in an interactive terminal.")
        settings = Settings()
        if (
            options.environment != settings.environment
            or options.environment != settings.database_env
        ):
            raise ValueError("Select the same environment as APP_ENV and DATABASE_ENV.")
        if settings.database_connection_url() is None:
            raise ValueError("DATABASE_URL is required.")
        asyncio.run(provision(settings, prompt(options.environment)))
    except DuplicateUserError:
        print("A user with that email already exists.", file=sys.stderr)
    except (KeyboardInterrupt, EOFError, GetPassWarning):
        print("Provisioning cancelled.", file=sys.stderr)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
    except (SQLAlchemyError, PostgresError, InterfaceError, OSError) as exc:
        print(provisioning_error_message(exc), file=sys.stderr)
    else:
        print("Platform superadmin created.")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
