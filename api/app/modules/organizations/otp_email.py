from dataclasses import dataclass
from html import escape
from re import fullmatch
from typing import Literal


@dataclass(frozen=True)
class OtpEmail:
    subject: str
    text: str
    html: str


def render_otp_email(
    code: str,
    purpose: Literal["sign_in", "enrollment", "test"],
    *,
    organization: str | None = None,
) -> OtpEmail:
    if not fullmatch(r"[0-9]{6}", code):
        raise ValueError("An email code must contain six digits.")

    if purpose == "sign_in":
        subject = "Your Sautiva sign-in code"
        heading = "Verify your sign-in"
        instruction = (
            f"Enter this code to finish signing in to {organization or 'Sautiva'}."
        )
    elif purpose == "enrollment":
        subject = "Your Sautiva verification code"
        heading = "Verify your email address"
        instruction = f"Enter this code to complete your owner setup for {organization or 'Sautiva'}."
    else:
        subject = "Sautiva verification email test"
        heading = "Your test verification code"
        instruction = (
            "Use this sample to check how verification codes appear in your inbox."
        )

    if purpose == "test":
        note = "This is a development test. The code cannot be used to sign in."
        footer = "No action is required."
    else:
        note = "This code expires within 5 minutes."
        footer = "Keep this code private. If you did not request it, you can ignore this email."

    return OtpEmail(
        subject=subject,
        text=f"{heading}\n\n{instruction}\n\n{code}\n\n{note}\n\n{footer}",
        html=_render_html(heading, instruction, code, note, footer),
    )


def _render_html(
    heading: str, instruction: str, code: str, note: str, footer: str
) -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(heading)}</title>
</head>
<body style="margin:0;padding:0;background-color:#f5f4f7;color:#26242b;font-family:Arial,Helvetica,sans-serif;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#f5f4f7">
<tr><td align="center" style="padding:36px 12px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:520px;border-collapse:separate;">
<tr><td bgcolor="#37353e" style="padding:22px 26px;border-radius:16px 16px 0 0;color:#ffffff;">
    <table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>
        <td width="34" height="34" align="center" valign="middle" aria-hidden="true" bgcolor="#514e59"
            style="border-radius:9px;font-size:20px;line-height:34px;color:#ffffff;font-weight:700;">s</td>
        <td style="padding-left:10px;font-size:23px;letter-spacing:-0.8px;color:#ffffff;font-weight:700;">sautiva.</td>
    </tr></table>
</td></tr>
<tr><td bgcolor="#ffffff" style="padding:30px 26px 28px;border:1px solid #e6e3ea;border-top:0;border-radius:0 0 16px 16px;">
    <h1 style="margin:0 0 10px;color:#26242b;font-size:26px;line-height:1.25;letter-spacing:-0.6px;">{escape(heading)}</h1>
    <p style="margin:0 0 22px;color:#514e59;font-size:15px;line-height:1.6;overflow-wrap:anywhere;">{escape(instruction)}</p>
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
        <td align="center" bgcolor="#f5f4f7" style="padding:21px 10px;border:1px solid #e6e3ea;border-radius:12px;">
            <p style="margin:0 0 6px;color:#514e59;font-size:13px;font-weight:700;">Verification code</p>
            <p dir="ltr" style="margin:0;color:#37353e;font-family:Consolas,'Courier New',monospace;font-size:34px;line-height:1.2;font-weight:700;letter-spacing:5px;">{code}</p>
        </td>
    </tr></table>
    <p style="margin:15px 0 0;color:#514e59;font-size:13px;line-height:1.5;">{escape(note)}</p>
</td></tr>
<tr><td align="center" style="padding:18px 12px 0;color:#5c5864;font-size:12px;line-height:1.6;">{escape(footer)}</td></tr>
</table>
</td></tr>
</table>
</body>
</html>"""
