from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError

MIN_PASSWORD_LENGTH = 15
MAX_PASSWORD_LENGTH = 128
_password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    if (
        not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH
        or not password.strip()
    ):
        raise ValueError(
            f"Use a password with {MIN_PASSWORD_LENGTH}–{MAX_PASSWORD_LENGTH} characters."
        )
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> tuple[bool, str | None]:
    if not 1 <= len(password) <= MAX_PASSWORD_LENGTH:
        return False, None
    try:
        return _password_hasher.verify_and_update(password, password_hash)
    except (UnknownHashError, ValueError):
        return False, None
