from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    ValidationInfo,
    field_validator,
)
from pydantic_core import PydanticCustomError

from app.core.security import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH
from app.modules.users.models import PlatformRole, UserStatus
from app.modules.users.validation import NormalizedEmail

PasswordInput = Annotated[
    SecretStr, Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)
]
NewPassword = Annotated[
    SecretStr, Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)
]


class AuthInput(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


TotpCode = Annotated[str, Field(min_length=6, max_length=6, pattern=r"^[0-9]{6}$")]


class LoginCredentials(AuthInput):
    email: NormalizedEmail
    password: PasswordInput


class LoginRequest(LoginCredentials):
    totp_code: TotpCode


class VerifyLoginRequest(AuthInput):
    challenge: Annotated[SecretStr, Field(min_length=43, max_length=43)]
    totp_code: TotpCode


class LoginChallengeResponse(BaseModel):
    challenge: str
    expires_in: int


class RefreshRequest(AuthInput):
    refresh_token: Annotated[SecretStr, Field(min_length=80, max_length=80)]


class ChangePasswordRequest(AuthInput):
    current_password: PasswordInput
    new_password: NewPassword
    confirm_password: NewPassword

    @field_validator("confirm_password")
    @classmethod
    def validate_confirmation(
        cls, confirmation: SecretStr, info: ValidationInfo
    ) -> SecretStr:
        new_password = info.data.get("new_password")
        if new_password is not None and confirmation != new_password:
            raise PydanticCustomError(
                "password_confirmation_mismatch", "New passwords must match."
            )
        return confirmation


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class PlatformProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    first_name: str
    last_name: str
    email: str
    platform_role: PlatformRole
    status: UserStatus
    email_verified_at: datetime | None
    password_changed_at: datetime
    last_login_at: datetime | None


class AuthErrorResponse(BaseModel):
    detail: str
