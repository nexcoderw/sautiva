from datetime import UTC, datetime
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.modules.auth.totp import TotpSecrets, code_at_step, matching_step


def test_rfc6238_vector_and_replay_watermark():
    secret = b"12345678901234567890"
    now = datetime.fromtimestamp(59, tz=UTC)
    # Six-digit truncation of the first RFC 6238 SHA-1 test vector.
    assert code_at_step(secret, 1) == "287082"
    assert matching_step(secret, "287082", now) == 1
    assert matching_step(secret, "287082", now, after=1) is None
    assert matching_step(secret, "287082", datetime.fromtimestamp(119, tz=UTC)) is None
    assert matching_step(secret, "x87082", now) is None


def test_encrypted_seeds_are_bound_to_their_account():
    key = SecretStr(Fernet.generate_key().decode("ascii"))
    codec = TotpSecrets(Settings(auth_mfa_encryption_key=key))
    user_id = uuid4()
    secret = b"12345678901234567890"
    encrypted = codec.encrypt(user_id, secret)
    assert codec.decrypt(user_id, encrypted) == secret
    with pytest.raises(InvalidToken):
        codec.decrypt(uuid4(), encrypted)
    with pytest.raises(ValidationError, match="separate keys"):
        Settings(jwt_secret=key, auth_mfa_encryption_key=key)
