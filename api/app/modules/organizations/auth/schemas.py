from typing import Annotated, Literal
from uuid import UUID

from pydantic import StringConstraints

from app.core.security import MAX_PASSWORD_LENGTH
from app.modules.organizations.schemas import RequestBody, ResponseBody, WireDate
from app.modules.users.validation import NormalizedEmail

OwnerToken = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{43}$")]
OwnerSlug = Annotated[
    str,
    StringConstraints(
        min_length=3, max_length=63, pattern=r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$"
    ),
]


class Login(RequestBody):
    email: NormalizedEmail
    password: Annotated[
        str, StringConstraints(min_length=1, max_length=MAX_PASSWORD_LENGTH)
    ]
    organization_slug: OwnerSlug | None = None


class Verify(RequestBody):
    token: OwnerToken
    code: Annotated[str, StringConstraints(pattern=r"^[0-9]{6}$")]


class LoginChallenge(ResponseBody):
    status: Literal["email_otp_required"] = "email_otp_required"
    token: OwnerToken
    expires_at: WireDate


class IssuedSession(ResponseBody):
    status: Literal["authenticated"] = "authenticated"
    token: OwnerToken
    expires_at: WireDate


class OrganizationAccess(ResponseBody):
    organization_id: UUID
    name: str
    slug: str
    status: Literal["ACTIVE"] = "ACTIVE"
    membership_id: UUID
    roles: tuple[Literal["owner"], ...] = ("owner",)


class SessionView(ResponseBody):
    user_id: UUID
    display_name: str
    email: str
    assurance: Literal["password_email_otp"] = "password_email_otp"
    expires_at: WireDate
    organizations: tuple[OrganizationAccess]
