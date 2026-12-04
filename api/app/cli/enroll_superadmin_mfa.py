import argparse
import asyncio
import sys
import warnings
from datetime import UTC, datetime
from getpass import GetPassWarning, getpass

from anyio.to_thread import run_sync
from asyncpg import InterfaceError, PostgresError  # type: ignore[import-untyped]
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.cli.create_superadmin import provisioning_error_message
from app.core.config import Settings
from app.core.security import verify_password
from app.db.models import PlatformTotp, User
from app.db.session import Database
from app.modules.audit.models import AuditAction
from app.modules.audit.service import record_platform_event
from app.modules.auth.sessions import is_authorized, lock_user, revoke_all
from app.modules.auth.totp import (
    TotpSecrets,
    display_secret,
    generate_secret,
    matching_step,
)
from app.modules.users.validation import normalize_email


class EnrollmentError(ValueError):
    pass


async def verify_enrollment_candidate(
    db: AsyncSession, email: str, password: str
) -> User:
    async with db.begin():
        user = await db.scalar(select(User).where(User.email == email))
        if user is None or not is_authorized(user):
            raise EnrollmentError(
                "An active superadmin and their current password are required."
            )
        stored_hash = user.password_hash
        if await db.get(PlatformTotp, user.id) is not None:
            raise EnrollmentError(
                "This superadmin already has an authenticator enrolled."
            )
    valid, _ = await run_sync(verify_password, password, stored_hash)
    if not valid:
        raise EnrollmentError(
            "An active superadmin and their current password are required."
        )
    return user


async def enroll_totp(
    db: AsyncSession, candidate: User, cipher: TotpSecrets, secret: bytes, code: str
) -> None:
    password_hash = candidate.password_hash
    async with db.begin():
        user = await lock_user(db, candidate.id)
        if (
            user is None
            or not is_authorized(user)
            or user.password_hash != password_hash
        ):
            raise EnrollmentError("The account changed. Start enrollment again.")
        if await db.get(PlatformTotp, user.id) is not None:
            raise EnrollmentError(
                "This superadmin already has an authenticator enrolled."
            )
        now = datetime.now(UTC)
        step = matching_step(secret, code, now)
        if step is None:
            raise EnrollmentError(
                "The authenticator code is invalid or expired. Start enrollment again."
            )
        db.add(
            PlatformTotp(
                user_id=user.id,
                encrypted_secret=cipher.encrypt(user.id, secret),
                last_used_step=step,
            )
        )
        await revoke_all(db, user.id, now)
        record_platform_event(db, AuditAction.MFA_ENROLLED, actor_id=user.id)


async def enroll_interactively(settings: Settings, environment: str) -> None:
    cipher = TotpSecrets(settings)
    database = Database.from_settings(settings)
    if database is None:
        raise EnrollmentError("DATABASE_URL is required.")
    try:
        email = normalize_email(input("Superadmin email: "))
        async with database.sessions() as db:
            # No transaction is held while entering or confirming the enrollment key.
            candidate = await verify_enrollment_candidate(
                db, email, getpass("Current password: ")
            )
            if environment == "production" and (
                input("Type ENROLL PRODUCTION MFA to confirm: ")
                != "ENROLL PRODUCTION MFA"
            ):
                raise EnrollmentError("Production enrollment was not confirmed.")
            secret = generate_secret()
            print("Add a time-based entry to your authenticator app.")
            print(f"Account: Sautiva Platform ({email})")
            print(f"Setup key: {display_secret(secret)}")
            code = getpass("Enter the six-digit code: ")
            await enroll_totp(db, candidate, cipher, secret, code)
    finally:
        await database.engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Enroll a platform superadmin's authenticator app."
    )
    parser.add_argument(
        "--environment", required=True, choices=("development", "production")
    )
    options = parser.parse_args()
    try:
        if not all(stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr)):
            raise EnrollmentError("Run this command in an interactive terminal.")
        settings = Settings()
        if (
            options.environment != settings.environment
            or options.environment != settings.database_env
        ):
            raise EnrollmentError(
                "Select the same environment as APP_ENV and DATABASE_ENV."
            )
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            asyncio.run(enroll_interactively(settings, options.environment))
    except (EOFError, KeyboardInterrupt, GetPassWarning):
        print("MFA enrollment cancelled.", file=sys.stderr)
    except ValueError as exc:
        print(exc, file=sys.stderr)
    except (SQLAlchemyError, PostgresError, InterfaceError, OSError) as exc:
        print(provisioning_error_message(exc), file=sys.stderr)
    else:
        print("Authenticator enrolled. Wait for the next code before signing in.")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
