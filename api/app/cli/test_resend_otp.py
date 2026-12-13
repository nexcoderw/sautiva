"""Send one inert development test code and record the provider outcome."""

import argparse
import asyncio
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from secrets import randbelow
from time import monotonic
from uuid import UUID, uuid4

import httpx

from app.core.config import Settings
from app.modules.organizations.delivery import Outcome, send_email_receipt
from app.modules.organizations.otp_email import render_otp_email
from app.modules.users.validation import normalize_email

AUDIT_PATH = Path(__file__).resolve().parents[2] / ".local-audit" / "resend.log"
DELIVERY_EVENTS = {
    "bounced",
    "complained",
    "delivery_delayed",
    "failed",
    "sent",
    "delivered",
}
TERMINAL_EVENTS = {"bounced", "complained", "failed", "delivered"}


def record(operation: UUID, action: str, **fields: object) -> None:
    entry = json.dumps(
        {
            "time": datetime.now(UTC).isoformat(),
            "operation_id": str(operation),
            "action": action,
            **fields,
        }
    )
    AUDIT_PATH.parent.mkdir(mode=0o700, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW
    with os.fdopen(os.open(AUDIT_PATH, flags, 0o600), "a", encoding="utf-8") as log:
        log.write(entry + "\n")
        log.flush()
        os.fsync(log.fileno())
    print(entry, flush=True)


async def observe_delivery(
    settings: Settings, operation: UUID, provider_id: UUID, started: float
) -> None:
    key = settings.owner_invitation_resend_key
    assert key is not None
    last = None
    try:
        async with (
            asyncio.timeout(30),
            httpx.AsyncClient(timeout=6, follow_redirects=False) as client,
        ):
            while True:
                response = await client.get(
                    f"https://api.resend.com/emails/{provider_id}",
                    headers={"Authorization": f"Bearer {key.get_secret_value()}"},
                )
                elapsed = round((monotonic() - started) * 1000)
                if not response.is_success:
                    record(
                        operation,
                        "otp.test.delivery_lookup_failed",
                        http_status=response.status_code,
                        elapsed_ms=elapsed,
                    )
                    return
                data = response.json()
                event = data.get("last_event") if isinstance(data, dict) else None
                if (
                    isinstance(event, str)
                    and event in DELIVERY_EVENTS
                    and event != last
                ):
                    record(
                        operation,
                        "otp.test.delivery_observed",
                        status=event,
                        elapsed_ms=elapsed,
                    )
                    last = event
                    if event in TERMINAL_EVENTS:
                        return
                await asyncio.sleep(3)
    except (TimeoutError, httpx.HTTPError, ValueError):
        record(
            operation,
            "otp.test.delivery_unconfirmed",
            status=last,
            elapsed_ms=round((monotonic() - started) * 1000),
        )


async def run(recipient: str) -> int:
    settings = Settings()
    if (
        settings.environment != "development"
        or not settings.owner_invitation_email_enabled
    ):
        raise SystemExit(
            "Enable owner email in the development environment to run this test."
        )
    operation = uuid4()
    record(operation, "otp.test.requested")
    started = monotonic()
    code = f"{randbelow(1_000_000):06d}"
    template = render_otp_email(code, "test")
    receipt = await send_email_receipt(
        settings,
        recipient,
        template.subject,
        template.text,
        f"otp-smoke/{operation}",
        html=template.html,
    )
    record(
        operation,
        "otp.test.provider_result",
        status=receipt.outcome,
        http_status=receipt.http_status,
        elapsed_ms=receipt.elapsed_ms,
        provider_id=str(receipt.provider_id) if receipt.provider_id else None,
        provider_error=receipt.provider_error,
    )
    if receipt.provider_id is not None:
        await observe_delivery(settings, operation, receipt.provider_id, started)
    return 0 if receipt.outcome == Outcome.CONFIRMED else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recipient", required=True, type=normalize_email)
    raise SystemExit(asyncio.run(run(parser.parse_args().recipient)))
