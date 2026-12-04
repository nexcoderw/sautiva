import base64
import hmac
import secrets
from datetime import datetime
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import Settings

_STEP_SECONDS = 30
_SECRET_BYTES = 20


def generate_secret() -> bytes:
    return secrets.token_bytes(_SECRET_BYTES)


def display_secret(secret: bytes) -> str:
    return base64.b32encode(secret).decode("ascii")


def time_step(now: datetime) -> int:
    return int(now.timestamp()) // _STEP_SECONDS


def code_at_step(secret: bytes, step: int) -> str:
    signature = hmac.digest(secret, step.to_bytes(8, "big"), "sha1")
    offset = signature[-1] & 15
    value = int.from_bytes(signature[offset : offset + 4], "big") & 0x7FFF_FFFF
    return f"{value % 1_000_000:06d}"


def matching_step(
    secret: bytes, code: str, now: datetime, *, after: int = -1
) -> int | None:
    if len(code) != 6 or not code.isascii() or not code.isdecimal():
        return None
    current = time_step(now)
    match = None
    for step in range(max(0, current - 1), current + 2):
        equal = hmac.compare_digest(code, code_at_step(secret, step))
        if equal and step > after:
            match = step
    return match


class TotpSecrets:
    def __init__(self, settings: Settings):
        if not settings.auth_mfa_encryption_key:
            raise ValueError("AUTH_MFA_ENCRYPTION_KEY is required for platform MFA.")
        self.cipher = Fernet(settings.auth_mfa_encryption_key.get_secret_value())

    def encrypt(self, user_id: UUID, secret: bytes) -> bytes:
        return self.cipher.encrypt(user_id.bytes + secret)

    def decrypt(self, user_id: UUID, encrypted: bytes) -> bytes:
        value = self.cipher.decrypt(encrypted)
        if len(value) != 16 + _SECRET_BYTES or not hmac.compare_digest(
            value[:16], user_id.bytes
        ):
            raise InvalidToken
        return value[16:]
