import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.core.config import Settings


def test_disabled_invitation_email_accepts_blank_template_secrets(monkeypatch):
    monkeypatch.setenv("OWNER_INVITATION_EMAIL_ENABLED", "false")
    monkeypatch.setenv("OWNER_INVITATION_ENCRYPTION_KEY", "")
    monkeypatch.setenv("OWNER_INVITATION_RESEND_KEY", "")
    settings = Settings()
    assert not settings.owner_invitation_email_enabled
    assert settings.owner_invitation_encryption_key is None
    assert settings.owner_invitation_resend_key is None


@pytest.mark.parametrize(
    "owner_invitation_encryption_key", ["", Fernet.generate_key().decode()]
)
def test_enabled_invitation_email_requires_nonempty_secrets(
    owner_invitation_encryption_key,
):
    with pytest.raises(
        ValidationError, match="requires an encryption key, sender and Resend key"
    ):
        Settings(
            owner_invitation_email_enabled=True,
            owner_invitation_encryption_key=owner_invitation_encryption_key,
            owner_invitation_sender="sender@example.com",
            owner_invitation_resend_key="",
        )


def test_owner_invitation_encryption_key_still_rejects_invalid_values():
    with pytest.raises(ValidationError, match="must be a Fernet key"):
        Settings(owner_invitation_encryption_key="invalid")
