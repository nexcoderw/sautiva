from typing import Annotated

from email_validator import EmailNotValidError, validate_email
from pydantic import AfterValidator, StringConstraints


def normalize_email(value: str) -> str:
    try:
        result = validate_email(
            value.strip(), check_deliverability=False, allow_smtputf8=False
        )
    except EmailNotValidError:
        raise ValueError("Enter a valid email address.") from None
    email = result.ascii_email
    if email is None or len(email) > 254:
        raise ValueError("Enter a valid email address.")
    return email.lower()


NormalizedEmail = Annotated[
    str,
    StringConstraints(min_length=1, max_length=254),
    AfterValidator(normalize_email),
]
PersonName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
