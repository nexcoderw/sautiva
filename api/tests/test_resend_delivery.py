from uuid import UUID

import httpx
import pytest
from cryptography.fernet import Fernet

from app.core.config import Settings
from app.modules.organizations import delivery


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "payload", "outcome", "provider_id", "provider_error"),
    [
        (
            200,
            {"id": "00000000-0000-4000-8000-000000000001"},
            delivery.Outcome.CONFIRMED,
            UUID("00000000-0000-4000-8000-000000000001"),
            None,
        ),
        (
            403,
            {"name": "validation_error"},
            delivery.Outcome.FAILED,
            None,
            "validation_error",
        ),
        (500, {}, delivery.Outcome.UNCERTAIN, None, None),
    ],
)
async def test_resend_receipt_records_result_without_exposing_payload(
    monkeypatch, status, payload, outcome, provider_id, provider_error
):
    settings = Settings(
        owner_invitation_email_enabled=True,
        owner_invitation_encryption_key=Fernet.generate_key().decode(),
        owner_invitation_sender="sender@example.com",
        owner_invitation_resend_key="test-only",
    )
    real_client = httpx.AsyncClient

    def reply(request):
        assert request.method == "POST"
        assert request.headers["Idempotency-Key"] == "otp-smoke/test-only"
        return httpx.Response(status, json=payload)

    monkeypatch.setattr(
        delivery.httpx,
        "AsyncClient",
        lambda **kwargs: real_client(transport=httpx.MockTransport(reply), **kwargs),
    )
    receipt = await delivery.send_email_receipt(
        settings,
        "recipient@example.com",
        "Verification code",
        "Fixture code",
        "otp-smoke/test-only",
    )
    assert receipt.outcome == outcome
    assert receipt.http_status == status
    assert receipt.provider_id == provider_id
    assert receipt.provider_error == provider_error
    assert receipt.elapsed_ms >= 0
