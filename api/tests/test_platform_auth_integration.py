import asyncio
import json
import os
import subprocess
import sys
from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic.config import Config
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import delete, inspect, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, IntegrityError

from alembic import command
from app.cli.create_superadmin import (
    DuplicateUserError,
    SuperadminInput,
    create_superadmin,
)
from app.cli.enroll_superadmin_mfa import (
    EnrollmentError,
    enroll_totp,
    verify_enrollment_candidate,
)
from app.core.config import Settings
from app.core.security import verify_password
from app.db.session import Database
from app.main import create_app
from app.modules.audit.models import AuditAction, PlatformAuditLog
from app.modules.auth import service as auth_service
from app.modules.auth import totp
from app.modules.auth.models import AuthSession, PlatformLoginChallenge, PlatformTotp
from app.modules.auth.tokens import digest_refresh_token, refresh_session_id
from app.modules.users.models import PlatformRole, User, UserStatus

PREFIX = "/api/v1/platform/auth"
EMAIL = "operator@example.com"
PASSWORD = "test-only operator password"
NEW_PASSWORD = "different test-only password"
ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


@pytest.fixture
def migration_target(signing_secret, monkeypatch):
    raw = os.getenv("SAUTIVA_TEST_DATABASE_URL")
    if not raw:
        pytest.skip(
            "Set SAUTIVA_TEST_DATABASE_URL to a disposable PostgreSQL database."
        )
    try:
        url = make_url(raw)
    except (ArgumentError, ValueError):
        pytest.fail(
            "SAUTIVA_TEST_DATABASE_URL must be a PostgreSQL URL.", pytrace=False
        )
    for key, value in {
        "APP_ENV": "test",
        "DATABASE_ENV": "test",
        "DATABASE_URL": raw,
        "DATABASE_EXPECTED_HOST": url.host or "",
        "DATABASE_EXPECTED_NAME": url.database or "",
        "DATABASE_SSL_MODE": "disable",
        "JWT_SECRET": signing_secret,
        "AUTH_MFA_ENCRYPTION_KEY": Fernet.generate_key().decode("ascii"),
    }.items():
        monkeypatch.setenv(key, value)
    settings = Settings()
    config = Config(ALEMBIC_INI, cmd_opts=Namespace(x=["environment=test"]))
    return settings, config


@pytest.fixture
def client(migration_target, monkeypatch):
    settings, config = migration_target
    command.upgrade(config, "head")
    try:
        with TestClient(
            create_app(settings), client=("127.0.0.2", 58000)
        ) as test_client:
            test_client.totp_step = totp.time_step(datetime.now(UTC))
            test_client.totp_secrets = {}
            monkeypatch.setattr(totp, "time_step", lambda _: test_client.totp_step)

            async def clear_test_audits():
                async with test_client.app.state.database.sessions.begin() as db:
                    await db.execute(
                        delete(PlatformAuditLog).where(
                            PlatformAuditLog.action == AuditAction.MFA_ENROLLED
                        )
                    )

            try:
                yield test_client
            finally:
                test_client.portal.call(clear_test_audits)
    finally:
        command.downgrade(config, "base")


def details(email=EMAIL, password=PASSWORD):
    return SuperadminInput(
        first_name="First", last_name="Last", email=email, password=SecretStr(password)
    )


def provision(client, email=EMAIL, password=PASSWORD, *, enrolled=True):
    async def create_user():
        async with client.app.state.database.sessions() as db:
            await create_superadmin(db, details(email, password))

    client.portal.call(create_user)
    if enrolled:
        enroll(client, email=email.lower(), password=password)


def enroll(client, email=EMAIL, password=PASSWORD):
    secret = totp.generate_secret()
    code = totp.code_at_step(secret, client.totp_step)

    async def enroll_user():
        async with client.app.state.database.sessions() as db:
            candidate = await verify_enrollment_candidate(db, email, password)
            await enroll_totp(
                db, candidate, client.app.state.platform_auth.totp, secret, code
            )

    client.portal.call(enroll_user)
    client.totp_secrets[email] = secret


def set_user(client, **changes):
    async def update_user():
        async with client.app.state.database.sessions.begin() as db:
            await db.execute(update(User).where(User.email == EMAIL).values(**changes))

    client.portal.call(update_user)


def audits(client):
    async def entries():
        async with client.app.state.database.sessions() as db:
            return list(await db.scalars(select(PlatformAuditLog)))

    return client.portal.call(entries)


def login(client, email=EMAIL, password=PASSWORD, *, code=None):
    if code is None:
        client.totp_step += 1
        secret = client.totp_secrets.get(email.lower())
        code = (
            totp.code_at_step(secret, client.totp_step)
            if secret is not None
            else "000000"
        )
    return client.post(
        f"{PREFIX}/login",
        json={"email": email, "password": password, "totp_code": code},
    )


def refresh(client, token):
    return client.post(f"{PREFIX}/refresh", json={"refresh_token": token})


def headers(pair):
    return {"Authorization": f"Bearer {pair['access_token']}"}


def test_standalone_provisioning_creates_user_and_audit_event(client):
    code = """
import asyncio
import sys

from app.cli.create_superadmin import SuperadminInput, provision
from app.core.config import Settings

asyncio.run(provision(Settings(), SuperadminInput.model_validate_json(sys.stdin.read())))
"""
    subprocess.run(
        [sys.executable, "-c", code],
        cwd=ALEMBIC_INI.parent,
        input=json.dumps(
            {
                "first_name": "First",
                "last_name": "Last",
                "email": EMAIL,
                "password": PASSWORD,
            }
        ),
        text=True,
        check=True,
        timeout=15,
    )
    (event,) = audits(client)
    assert event.action == AuditAction.SUPERADMIN_CREATED
    assert event.actor_id is not None
    assert login(client).status_code == 401
    enroll(client)
    assert login(client).status_code == 200


def test_provisioning_normalizes_email_rejects_duplicates_and_audits(client):
    provision(client, "OPERATOR@EXAMPLE.COM")
    with pytest.raises(DuplicateUserError):
        provision(client, password=NEW_PASSWORD)

    async def inspect_user():
        async with client.app.state.database.sessions() as db:
            user = await db.scalar(select(User))
            assert user.email == EMAIL
            assert user.platform_role == PlatformRole.SUPER_ADMIN
            assert user.status == UserStatus.ACTIVE
            assert user.email_verified_at is None
            assert user.password_hash.startswith("$argon2id$")
            assert verify_password(PASSWORD, user.password_hash)[0]
            assert not verify_password(NEW_PASSWORD, user.password_hash)[0]
            assert user.created_at.utcoffset() == timedelta(0)
            with pytest.raises(IntegrityError):
                db.add(
                    User(
                        first_name="Other",
                        last_name="User",
                        email="OPERATOR@EXAMPLE.COM",
                        password_hash=user.password_hash,
                        password_changed_at=datetime.now(UTC),
                    )
                )
                await db.flush()

    client.portal.call(inspect_user)
    (event,) = (
        event
        for event in audits(client)
        if event.action == AuditAction.SUPERADMIN_CREATED
    )
    assert event.action == AuditAction.SUPERADMIN_CREATED
    assert event.actor_id is not None


def test_mfa_enrollment_persists_only_ciphertext_and_rejects_replay(client):
    provision(client, enrolled=False)
    assert (
        client.post(
            f"{PREFIX}/login", json={"email": EMAIL, "password": PASSWORD}
        ).status_code
        == 422
    )
    assert login(client).status_code == 401
    with pytest.raises(EnrollmentError, match="current password"):
        enroll(client, password="wrong password")
    enroll(client)
    secret = client.totp_secrets[EMAIL]

    async def check_factor():
        async with client.app.state.database.sessions() as db:
            factor = await db.scalar(select(PlatformTotp))
            assert factor.encrypted_secret != secret
            assert (
                client.app.state.platform_auth.totp.decrypt(
                    factor.user_id, factor.encrypted_secret
                )
                == secret
            )

    client.portal.call(check_factor)
    assert (
        login(client, code=totp.code_at_step(secret, client.totp_step)).status_code
        == 401
    )
    client.totp_step += 1
    code = totp.code_at_step(secret, client.totp_step)
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = [workers.submit(login, client, code=code) for _ in range(2)]
        responses = [item.result() for item in results]
    assert sorted(response.status_code for response in responses) == [200, 401]
    pair = next(
        response.json() for response in responses if response.status_code == 200
    )

    async def clear_mfa_verification():
        async with client.app.state.database.sessions.begin() as db:
            session = await db.get(
                AuthSession, refresh_session_id(pair["refresh_token"])
            )
            assert session.mfa_verified
            session.mfa_verified = False

    client.portal.call(clear_mfa_verification)
    assert client.get(f"{PREFIX}/me", headers=headers(pair)).status_code == 401
    assert refresh(client, pair["refresh_token"]).status_code == 401
    with pytest.raises(EnrollmentError, match="already has an authenticator"):
        enroll(client)
    assert AuditAction.MFA_ENROLLED in {event.action for event in audits(client)}


def test_login_verifies_totp_at_request_receipt(client, monkeypatch):
    provision(client)
    client.totp_step += 1
    received_at = datetime.fromtimestamp(client.totp_step * 30, tz=UTC)
    later = received_at + timedelta(seconds=60)
    code = totp.code_at_step(client.totp_secrets[EMAIL], client.totp_step)
    current_time = received_at

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return current_time.astimezone(tz)

    def delayed_password_verification(password, hashed):
        nonlocal current_time
        current_time = later
        return verify_password(password, hashed)

    monkeypatch.setattr(auth_service, "datetime", Clock)
    monkeypatch.setattr(auth_service, "verify_password", delayed_password_verification)
    monkeypatch.setattr(
        totp, "time_step", lambda instant: int(instant.timestamp()) // 30
    )

    assert login(client, code=code).status_code == 200
    current_time = received_at
    assert login(client, code=code).status_code == 401


def start_login(client, password=PASSWORD):
    return client.post(
        f"{PREFIX}/login/start", json={"email": EMAIL, "password": password}
    )


def verify_login(client, challenge, code):
    return client.post(
        f"{PREFIX}/login/verify", json={"challenge": challenge, "totp_code": code}
    )


def wrong_authenticator_code(client):
    valid_codes = {
        totp.code_at_step(client.totp_secrets[EMAIL], step)
        for step in range(client.totp_step - 1, client.totp_step + 2)
    }
    return next(f"{code:06d}" for code in range(4) if f"{code:06d}" not in valid_codes)


def test_split_login_issues_session_only_after_mfa(client):
    provision(client)
    assert start_login(client, "wrong password").status_code == 401
    started = start_login(client)
    assert started.status_code == 200
    assert set(started.json()) == {"challenge", "expires_in"}
    assert started.headers["Cache-Control"] == "no-store"
    challenge = started.json()["challenge"]
    assert (
        client.get(
            f"{PREFIX}/me", headers={"Authorization": f"Bearer {challenge}"}
        ).status_code
        == 401
    )
    assert (
        verify_login(client, challenge, wrong_authenticator_code(client)).status_code
        == 401
    )
    client.totp_step += 1
    code = totp.code_at_step(client.totp_secrets[EMAIL], client.totp_step)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(lambda _: verify_login(client, challenge, code), range(2))
        )
    assert sorted(result.status_code for result in results) == [200, 410]
    session = next(result.json() for result in results if result.status_code == 200)
    assert client.get(f"{PREFIX}/me", headers=headers(session)).status_code == 200
    assert verify_login(client, challenge, code).status_code == 410


def test_split_login_rejects_old_challenges_and_limits_guesses(client):
    provision(client)
    first = start_login(client).json()["challenge"]
    second = start_login(client).json()["challenge"]
    code = wrong_authenticator_code(client)
    assert verify_login(client, first, code).status_code == 410
    for _ in range(client.app.state.platform_auth.settings.auth_login_email_limit):
        assert verify_login(client, second, code).status_code == 401
    current = start_login(client).json()["challenge"]
    assert verify_login(client, current, code).status_code == 429

    async def expire_challenge():
        async with client.app.state.database.sessions.begin() as db:
            await db.execute(
                update(PlatformLoginChallenge).values(
                    expires_at=datetime.now(UTC) - timedelta(seconds=1)
                )
            )

    client.portal.call(expire_challenge)
    assert verify_login(client, current, code).status_code == 410


def test_split_login_requires_existing_mfa_enrollment(client):
    provision(client, enrolled=False)
    assert start_login(client).status_code == 403


def test_login_profile_and_token_storage(client):
    provision(client)
    assert client.get(f"{PREFIX}/me").status_code == 401
    response = login(client, "OPERATOR@EXAMPLE.COM")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    pair = response.json()
    assert pair["expires_in"] == 900
    profile = client.get(f"{PREFIX}/me", headers=headers(pair)).json()
    assert profile["email"] == EMAIL
    assert profile["platform_role"] == "SUPER_ADMIN"
    assert profile["last_login_at"]
    assert "password_hash" not in profile

    async def check_hash():
        async with client.app.state.database.sessions() as db:
            session = await db.get(
                AuthSession, refresh_session_id(pair["refresh_token"])
            )
            assert session.refresh_token_hash == digest_refresh_token(
                pair["refresh_token"]
            )
            assert session.ip_address is not None

    client.portal.call(check_hash)
    assert AuditAction.LOGIN_SUCCEEDED in {event.action for event in audits(client)}
    set_user(client, platform_role=PlatformRole.ADMIN)
    assert client.get(f"{PREFIX}/me", headers=headers(pair)).status_code == 403
    set_user(client, status=UserStatus.SUSPENDED)
    assert client.get(f"{PREFIX}/me", headers=headers(pair)).status_code == 401


@pytest.mark.parametrize(
    ("changes", "email", "password"),
    [
        ({}, EMAIL, "wrong password"),
        ({}, "nobody@example.com", PASSWORD),
        ({"status": UserStatus.INACTIVE}, EMAIL, PASSWORD),
        ({"status": UserStatus.SUSPENDED}, EMAIL, PASSWORD),
        ({"platform_role": None}, EMAIL, PASSWORD),
        ({"platform_role": PlatformRole.ADMIN}, EMAIL, PASSWORD),
        ({"platform_role": PlatformRole.SUPPORT}, EMAIL, PASSWORD),
    ],
)
def test_login_failures_are_generic(client, changes, email, password):
    provision(client)
    if changes:
        set_user(client, **changes)
    response = login(client, email, password)
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid credentials."}
    (failed,) = (
        event for event in audits(client) if event.action == AuditAction.LOGIN_FAILED
    )
    assert failed.actor_id is None


def test_rotate_and_detect_reuse_without_revoking_other_families(client):
    provision(client)
    first = login(client).json()
    other_family = login(client).json()
    session_prefix, secret = first["refresh_token"].split(".")
    wrong_prefix = "B" if secret[0] == "A" else "A"
    forged = f"{session_prefix}.{wrong_prefix}{secret[1:]}"
    assert refresh(client, forged).status_code == 401
    assert client.get(f"{PREFIX}/me", headers=headers(first)).status_code == 200
    rotated = refresh(client, first["refresh_token"])
    assert rotated.status_code == 200
    replacement = rotated.json()
    assert replacement["refresh_token"] != first["refresh_token"]
    assert client.get(f"{PREFIX}/me", headers=headers(first)).status_code == 401
    assert client.get(f"{PREFIX}/me", headers=headers(replacement)).status_code == 200
    assert refresh(client, first["refresh_token"]).status_code == 401
    assert client.get(f"{PREFIX}/me", headers=headers(replacement)).status_code == 401
    assert refresh(client, replacement["refresh_token"]).status_code == 401
    assert client.get(f"{PREFIX}/me", headers=headers(other_family)).status_code == 200
    assert AuditAction.REFRESH_REUSE in {event.action for event in audits(client)}


def test_concurrent_refresh_can_rotate_only_once(client):
    provision(client)
    original = login(client).json()
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = [
            workers.submit(refresh, client, original["refresh_token"]) for _ in range(2)
        ]
        responses = [future.result() for future in results]
    assert sorted(response.status_code for response in responses) == [200, 401]
    issued = next(
        response.json() for response in responses if response.status_code == 200
    )
    assert refresh(client, issued["refresh_token"]).status_code == 401
    assert [event.action for event in audits(client)].count(
        AuditAction.REFRESH_REUSE
    ) == 1


def test_expired_sessions_and_logout_scopes(client):
    provision(client)
    expired = login(client).json()
    first = login(client).json()
    other = login(client).json()

    async def expire():
        async with client.app.state.database.sessions.begin() as db:
            await db.execute(
                update(AuthSession)
                .where(AuthSession.id == refresh_session_id(expired["refresh_token"]))
                .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
            )

    client.portal.call(expire)
    assert refresh(client, expired["refresh_token"]).status_code == 401
    assert client.get(f"{PREFIX}/me", headers=headers(expired)).status_code == 401
    assert client.post(f"{PREFIX}/logout", headers=headers(first)).status_code == 204
    assert refresh(client, first["refresh_token"]).status_code == 401
    assert client.get(f"{PREFIX}/me", headers=headers(other)).status_code == 200
    assert (
        client.post(f"{PREFIX}/logout-all", headers=headers(other)).status_code == 204
    )
    assert refresh(client, other["refresh_token"]).status_code == 401
    assert {AuditAction.LOGOUT, AuditAction.LOGOUT_ALL} <= {
        entry.action for entry in audits(client)
    }


def test_password_change_checks_current_password_and_revokes_all_sessions(client):
    provision(client)
    first = login(client).json()
    other = login(client).json()
    route = f"{PREFIX}/change-password"
    payload = {
        "current_password": PASSWORD,
        "new_password": NEW_PASSWORD,
        "confirm_password": NEW_PASSWORD,
    }
    assert client.post(route, json=payload).status_code == 401
    set_user(client, platform_role=PlatformRole.ADMIN)
    assert client.post(route, headers=headers(first), json=payload).status_code == 403
    set_user(client, platform_role=PlatformRole.SUPER_ADMIN)
    rejected = client.post(
        route,
        headers=headers(first),
        json=payload | {"confirm_password": "mismatched test-only password"},
    )
    assert rejected.status_code == 422
    assert rejected.json() == {"detail": "New passwords must match."}
    assert (
        client.post(
            route,
            headers=headers(first),
            json={
                "current_password": "wrong",
                "new_password": NEW_PASSWORD,
                "confirm_password": NEW_PASSWORD,
            },
        ).status_code
        == 401
    )
    assert client.get(f"{PREFIX}/me", headers=headers(other)).status_code == 200
    assert (
        client.post(
            route,
            headers=headers(first),
            json={
                "current_password": PASSWORD,
                "new_password": NEW_PASSWORD,
                "confirm_password": NEW_PASSWORD,
            },
        ).status_code
        == 204
    )
    assert client.get(f"{PREFIX}/me", headers=headers(other)).status_code == 401
    assert refresh(client, first["refresh_token"]).status_code == 401
    assert login(client).status_code == 401
    assert login(client, password=NEW_PASSWORD).status_code == 200
    assert AuditAction.PASSWORD_CHANGED in {event.action for event in audits(client)}


def test_login_limit_is_shared_by_independent_workers(client):
    settings = client.app.state.platform_auth.settings
    with TestClient(create_app(settings), client=("127.0.0.3", 58001)) as other_worker:
        for _ in range(settings.auth_login_email_limit):
            assert login(client).status_code == 401
        blocked = login(other_worker, "OPERATOR@example.com", code="000000")
        assert blocked.status_code == 429
        assert int(blocked.headers["Retry-After"]) == settings.auth_login_window_seconds


def test_password_change_throttle_is_separate_from_login(client):
    provision(client)
    settings = client.app.state.platform_auth.settings
    pair = login(client).json()
    route = f"{PREFIX}/change-password"
    for _ in range(settings.auth_login_email_limit):
        failed = client.post(
            route,
            headers=headers(pair),
            json={
                "current_password": "wrong",
                "new_password": NEW_PASSWORD,
                "confirm_password": NEW_PASSWORD,
            },
        )
        assert failed.status_code == 401
    blocked = client.post(
        route,
        headers=headers(pair),
        json={
            "current_password": PASSWORD,
            "new_password": NEW_PASSWORD,
            "confirm_password": NEW_PASSWORD,
        },
    )
    assert blocked.status_code == 429
    assert login(client).status_code == 200


def test_readiness_requires_the_platform_auth_schema(migration_target):
    settings, config = migration_target
    with TestClient(create_app(settings)) as test_client:
        assert test_client.get("/ready").status_code == 503
        command.upgrade(config, "head")
        try:
            assert test_client.get("/ready").json() == {"status": "ready"}
        finally:
            command.downgrade(config, "base")


def test_migration_upgrade_downgrade_and_metadata_parity(migration_target):
    settings, config = migration_target

    def tables():
        async def names():
            database = Database.from_settings(settings)
            try:
                async with database.engine.connect() as connection:
                    return await connection.run_sync(
                        lambda sync: set(inspect(sync).get_table_names())
                    )
            finally:
                await database.engine.dispose()

        return asyncio.run(names())

    expected = {
        "platform_totp",
        "platform_login_challenges",
        "users",
        "auth_sessions",
        "platform_audit_logs",
        "auth_login_rate_buckets",
    }
    command.upgrade(config, "head")
    try:
        assert expected <= tables()
        command.check(config)
    finally:
        command.downgrade(config, "base")
    assert not expected & tables()


def test_mfa_migration_revokes_password_only_sessions(migration_target):
    settings, config = migration_target
    session_id = uuid4()

    async def store_legacy_session():
        database = Database.from_settings(settings)
        try:
            async with database.sessions() as db:
                await create_superadmin(db, details())
                async with db.begin():
                    user_id = await db.scalar(select(User.id))
                    await db.execute(
                        text(
                            "INSERT INTO auth_sessions "
                            "(id, user_id, family_id, refresh_token_hash, expires_at, last_used_at) "
                            "VALUES (:id, :user_id, :family_id, :token, now() + interval '1 day', now())"
                        ),
                        {
                            "id": session_id,
                            "user_id": user_id,
                            "family_id": uuid4(),
                            "token": "0" * 64,
                        },
                    )
        finally:
            await database.engine.dispose()

    async def assert_revoked():
        database = Database.from_settings(settings)
        try:
            async with database.sessions() as db:
                session = await db.get(AuthSession, session_id)
                assert session.revoked_at is not None
                assert not session.mfa_verified
        finally:
            await database.engine.dispose()

    command.upgrade(config, "20261204_01")
    try:
        asyncio.run(store_legacy_session())
        command.upgrade(config, "head")
        asyncio.run(assert_revoked())
    finally:
        command.downgrade(config, "base")


def test_organization_registration_owner_delivery_and_activation(client, monkeypatch):
    from urllib.parse import parse_qs, urlsplit

    from app.modules.organizations import delivery, enrollment
    from app.modules.organizations.models import OrganizationAudit, OwnerMembership

    settings = client.app.state.settings.model_copy(
        update={
            "owner_invitation_email_enabled": True,
            "owner_invitation_preview_enabled": True,
            "owner_invitation_encryption_key": SecretStr(
                Fernet.generate_key().decode()
            ),
            "owner_invitation_resend_key": SecretStr("test-only"),
            "owner_invitation_sender": "test@example.com",
        }
    )
    client.app.state.settings = settings
    sent = []

    async def capture_email(_settings, recipient, subject, message, _key, *, html=None):
        if "code" in subject:
            assert html and "Verify your email address" in html
        sent.append((recipient, subject, message))
        return delivery.Outcome.CONFIRMED

    monkeypatch.setattr(delivery, "send_email", capture_email)
    monkeypatch.setattr(enrollment, "send_email", capture_email)
    monkeypatch.setattr(enrollment, "randbelow", lambda _: 123456)

    directory = "/api/v1/platform/organizations"
    assert client.get(directory).status_code == 401
    provision(client)
    tokens = login(client).json()
    authorized = {"Authorization": f"Bearer {tokens['access_token']}"}
    record = {"name": "Fixture Organization", "slug": "fixture-organization"}
    created = client.post(directory, json=record, headers=authorized)
    assert created.status_code == 201, created.text
    organization = created.json()
    org_path = f"{directory}/{organization['id']}"
    invitations = f"{org_path}/owner-invitations"
    assert organization["status"] == "PENDING"
    assert client.post(directory, json=record, headers=authorized).status_code == 409
    assert (
        client.post(
            directory, json={**record, "slug": "admin"}, headers=authorized
        ).status_code
        == 422
    )
    other = client.post(
        directory,
        json={"name": "Other", "slug": "other-organization"},
        headers=authorized,
    ).json()
    first = client.get(directory, params={"limit": 1}, headers=authorized).json()
    assert first["nextCursor"] == other["id"]
    second = client.get(
        directory,
        params={"limit": 1, "cursor": first["nextCursor"]},
        headers=authorized,
    ).json()
    assert [item["id"] for item in second["items"]] == [organization["id"]]

    stale = client.patch(
        org_path,
        json={"name": "Updated"},
        headers={**authorized, "If-Match": '"2000-01-01T00:00:00.000Z"'},
    )
    assert stale.status_code == 412
    updated = client.patch(
        org_path,
        json={"name": "Updated"},
        headers={**authorized, "If-Match": f'"{organization["updatedAt"]}"'},
    )
    assert updated.status_code == 200, updated.text
    precondition = {"expectedUpdatedAt": updated.json()["updatedAt"]}
    assert (
        client.post(
            f"{org_path}/activation", json=precondition, headers=authorized
        ).json()["detail"]["code"]
        == "ORGANIZATION_OWNER_ONBOARDING_REQUIRED"
    )

    invitee = {"displayName": "Fixture Owner", "email": "owner@example.com"}
    client.app.state.settings = settings.model_copy(
        update={"owner_invitation_email_enabled": False}
    )
    invited = client.post(invitations, json=invitee, headers=authorized)
    assert invited.status_code == 201, invited.text
    invitation = invited.json()
    assert invitation["deliveryStatus"] is None
    invitation_path = f"{invitations}/{invitation['id']}"
    assert (
        client.post(
            f"{invitation_path}/delivery", json={}, headers=authorized
        ).status_code
        == 503
    )
    client.app.state.settings = settings
    assert client.post(invitations, json=invitee, headers=authorized).status_code == 409
    wrong_scope = (
        f"{directory}/{other['id']}/owner-invitations/{invitation['id']}/revocation"
    )
    assert client.post(wrong_scope, json={}, headers=authorized).status_code == 404

    assert client.post(
        f"{invitation_path}/delivery", json={}, headers=authorized
    ).json() == {"status": "QUEUED"}
    assert client.post(
        f"{invitation_path}/delivery", json={}, headers=authorized
    ).json() == {"status": "QUEUED"}

    async def process_invitation(invitation_id):
        return await delivery.process_next(
            client.app.state.database, settings, invitation_id=invitation_id
        )

    assert not client.portal.call(process_invitation, uuid4())
    assert not sent
    assert client.portal.call(process_invitation, UUID(invitation["id"]))
    assert not client.portal.call(
        delivery.process_next, client.app.state.database, settings
    )
    assert len(sent) == 1 and sent[0][0] == invitee["email"]
    link = next(line for line in sent[0][2].splitlines() if line.startswith("http"))
    assert urlsplit(link).netloc == "fixture-organization.localhost:4001"
    token = parse_qs(urlsplit(link).fragment)["token"][0]
    preview_path = "/api/v1/owner-invitations/preview"
    preview = client.post(preview_path, json={"token": token})
    assert preview.json() == {"organizationName": "Updated", "valid": True}
    assert preview.headers["cache-control"] == "no-store"
    enrollment_path = "/api/v1/owner-enrollment"
    opened = client.post(
        f"{enrollment_path}/challenges", json={"invitationToken": token}
    )
    assert opened.status_code == 201, opened.text
    assert opened.json()["nextStep"] == "register"
    step = {"challengeToken": opened.json()["challengeToken"]}
    assert client.post(f"{enrollment_path}/email-otp", json=step).status_code == 401
    credentials = client.post(
        f"{enrollment_path}/credentials",
        json={**step, "password": "test only owner password"},
    )
    assert credentials.status_code == 200, credentials.text
    assert client.post(f"{enrollment_path}/email-otp", json=step).status_code == 401
    accept = {"challengeToken": credentials.json()["challengeToken"]}
    assert client.post(f"{enrollment_path}/email-otp", json=accept).status_code == 200
    assert len(sent) == 2 and "123456" in sent[1][2]
    assert (
        client.post(
            f"{enrollment_path}/acceptances", json={**accept, "code": "000000"}
        ).status_code
        == 401
    )
    accepted = client.post(
        f"{enrollment_path}/acceptances", json={**accept, "code": "123456"}
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["organizationId"] == organization["id"]
    assert client.post(preview_path, json={"token": token}).status_code == 401
    assert (
        client.post(
            f"{enrollment_path}/acceptances", json={**accept, "code": "123456"}
        ).status_code
        == 401
    )
    completed = client.get(invitations, headers=authorized).json()["items"][0]
    assert completed["status"] == "ACCEPTED"
    assert "tokenHash" not in completed
    result = client.post(
        f"{org_path}/activation", json=precondition, headers=authorized
    )
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "ACTIVE"

    revoke = client.post(
        invitations, json={**invitee, "email": "other@example.com"}, headers=authorized
    ).json()
    revoked = client.post(
        f"{invitations}/{revoke['id']}/revocation", json={}, headers=authorized
    )
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()["status"] == "REVOKED"

    async def evidence():
        async with client.app.state.database.sessions() as db:
            memberships = list(await db.scalars(select(OwnerMembership)))
            events = list(await db.scalars(select(OrganizationAudit.action)))
            return memberships, events

    memberships, events = client.portal.call(evidence)
    assert (
        len(memberships) == 1
        and str(memberships[0].organization_id) == organization["id"]
    )
    assert {
        "invitation.accepted",
        "owner.enroll.email.requested",
        "owner.enroll.email.result",
        "owner.enroll.code.rejected",
        "organization.lifecycle",
        "invitation.revoked",
    } <= set(events)


def test_owner_session_requires_live_scoped_membership_and_single_use_email_code(
    client, monkeypatch
):
    from app.core.security import hash_password
    from app.modules.organizations.auth import login as owner_login
    from app.modules.organizations.delivery import Outcome
    from app.modules.organizations.models import (
        Organization,
        OrganizationAudit,
        OrganizationStatus,
        OwnerMembership,
    )

    owner_email = "workspace-owner@example.com"
    owner_password = "fixture organization password"
    sent = []

    async def deliver(_settings, recipient, subject, message, _key, *, html=None):
        assert html and "Verify your sign-in" in html
        sent.append((recipient, subject, message))
        return Outcome.CONFIRMED

    monkeypatch.setattr(owner_login, "send_email", deliver)
    monkeypatch.setattr(owner_login, "randbelow", lambda _: 123456)
    service = owner_login.OwnerLogin(client.app.state.settings)
    client.portal.call(service.initialize)
    client.app.state.owner_login = service

    async def seed():
        now = datetime.now(UTC)
        password = hash_password(owner_password)
        async with client.app.state.database.sessions.begin() as db:
            organization = Organization(
                name="Fixture Workspace",
                slug="fixture-workspace",
                status=OrganizationStatus.PENDING,
            )
            other = Organization(
                name="Other Workspace",
                slug="other-workspace",
                status=OrganizationStatus.ACTIVE,
                activated_at=now,
            )
            user = User(
                email=owner_email,
                first_name="Fixture",
                last_name="Owner",
                password_hash=password,
                password_changed_at=now,
                email_verified_at=now,
                status=UserStatus.ACTIVE,
            )
            db.add_all((organization, other, user))
            await db.flush()
            db.add(OwnerMembership(organization_id=organization.id, user_id=user.id))
        return organization.id, other.id, user.id

    organization_id, other_id, user_id = client.portal.call(seed)
    auth = "/api/v1/owner/auth"
    data = {"email": owner_email, "password": owner_password}
    tenant = {"X-Sautiva-Organization": "fixture-workspace"}
    other_tenant = {"X-Sautiva-Organization": "other-workspace"}
    assert client.get("/api/v1/owner/portal/fixture-workspace").status_code == 404
    assert client.get(f"{auth}/session").status_code == 401
    assert (
        client.post(
            f"{auth}/login", json={**data, "password": "incorrect value"}
        ).status_code
        == 401
    )
    pending = client.post(f"{auth}/login", json=data)
    assert pending.status_code == 409
    assert pending.json()["detail"]["code"] == "OWNER_ORGANIZATION_PENDING"
    assert not sent

    async def activate():
        async with client.app.state.database.sessions.begin() as db:
            await db.execute(
                update(Organization)
                .where(Organization.id == organization_id)
                .values(
                    status=OrganizationStatus.ACTIVE,
                    activated_at=datetime.now(UTC),
                )
            )

    client.portal.call(activate)
    assert client.get("/api/v1/owner/portal/fixture-workspace").json() == {
        "name": "Fixture Workspace",
        "slug": "fixture-workspace",
    }
    assert (
        client.post(f"{auth}/login", json=data, headers=other_tenant).status_code == 401
    )
    first = client.post(f"{auth}/login", json=data, headers=tenant)
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "email_otp_required"
    assert first.headers["cache-control"] == "no-store"
    assert len(sent) == 1 and sent[0][0] == owner_email and "123456" in sent[0][2]
    proof = {"token": first.json()["token"], "code": "123456"}
    verification = f"{auth}/email-otp/verify"
    assert (
        client.post(verification, json={**proof, "code": "000000"}).status_code == 401
    )
    assert (
        client.post(verification, json=proof, headers=other_tenant).status_code == 401
    )
    authenticated = client.post(verification, json=proof, headers=tenant)
    assert authenticated.status_code == 200, authenticated.text
    assert client.post(verification, json=proof).status_code == 401
    headers = {"Authorization": f"Bearer {authenticated.json()['token']}"}
    assert (
        client.get(f"{auth}/session", headers={**headers, **other_tenant}).status_code
        == 401
    )
    assert (
        client.post(f"{auth}/logout", headers={**headers, **other_tenant}).status_code
        == 204
    )
    session = client.get(f"{auth}/session", headers={**headers, **tenant}).json()
    assert session["assurance"] == "password_email_otp"
    assert [item["organizationId"] for item in session["organizations"]] == [
        str(organization_id)
    ]
    assert (
        client.get(
            f"/api/v1/owner/organizations/{other_id}/dashboard", headers=headers
        ).status_code
        == 401
    )
    assert (
        client.get(
            f"/api/v1/owner/organizations/{organization_id}/dashboard", headers=headers
        ).status_code
        == 200
    )
    assert client.get(f"{PREFIX}/me", headers=headers).status_code == 401
    assert client.post(f"{auth}/logout", headers=headers).status_code == 204
    assert client.get(f"{auth}/session", headers=headers).status_code == 401

    async def second_membership():
        async with client.app.state.database.sessions.begin() as db:
            db.add(OwnerMembership(organization_id=other_id, user_id=user_id))

    client.portal.call(second_membership)
    selected = client.post(f"{auth}/login", json=data, headers=tenant)
    assert selected.status_code == 200, selected.text
    issued = client.post(
        verification, json={**proof, "token": selected.json()["token"]}
    )
    assert issued.status_code == 200, issued.text
    headers = {"Authorization": f"Bearer {issued.json()['token']}"}

    async def suspend():
        async with client.app.state.database.sessions.begin() as db:
            await db.execute(
                update(Organization)
                .where(Organization.id == organization_id)
                .values(
                    status=OrganizationStatus.SUSPENDED,
                )
            )

    client.portal.call(suspend)
    assert client.get("/api/v1/owner/portal/fixture-workspace").status_code == 404
    assert client.get(f"{auth}/session", headers=headers).status_code == 401
    assert (
        client.get(
            f"/api/v1/owner/organizations/{organization_id}/dashboard", headers=headers
        ).status_code
        == 401
    )

    async def read_audit():
        async with client.app.state.database.sessions() as db:
            return set(
                (
                    await db.execute(
                        select(
                            OrganizationAudit.action, OrganizationAudit.resulting_status
                        ).where(
                            OrganizationAudit.organization_id == organization_id,
                            OrganizationAudit.actor_id == user_id,
                        )
                    )
                ).all()
            )

    assert {
        ("owner.login.email.requested", None),
        ("owner.login.email.result", "CONFIRMED"),
        ("owner.login.code.rejected", None),
        ("owner.session.created", None),
    } <= client.portal.call(read_audit)
