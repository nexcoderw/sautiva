import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
from uuid import UUID

import jwt

from app.core.config import Settings

_ACCESS_TYPE = "sautiva-platform+jwt"
_REFRESH_PATTERN = re.compile(r"([0-9a-f-]{36})\.([A-Za-z0-9_-]{43})")


@dataclass(frozen=True)
class AccessIdentity:
    user_id: UUID
    session_id: UUID


def digest_refresh_token(token: str) -> str:
    return sha256(token.encode("ascii")).hexdigest()


def create_refresh_token(session_id: UUID) -> str:
    return f"{session_id}.{secrets.token_urlsafe(32)}"


def refresh_session_id(token: str) -> UUID | None:
    match = _REFRESH_PATTERN.fullmatch(token)
    if match:
        try:
            return UUID(match[1])
        except ValueError:
            pass
    return None


class PlatformTokens:
    def __init__(self, settings: Settings):
        if not settings.jwt_secret:
            raise ValueError("JWT_SECRET is required for platform authentication.")
        self.secret = settings.jwt_secret.get_secret_value()
        self.algorithm = settings.jwt_algorithm
        self.issuer = settings.jwt_issuer
        self.audience = settings.jwt_audience
        self.access_lifetime = timedelta(minutes=settings.access_token_expire_minutes)

    def issue(
        self, user_id: UUID, session_id: UUID, now: datetime, session_expiry: datetime
    ) -> str:
        return jwt.encode(
            {
                "sub": str(user_id),
                "sid": str(session_id),
                "typ": "access",
                "iss": self.issuer,
                "aud": self.audience,
                "iat": now,
                "exp": min(now + self.access_lifetime, session_expiry),
            },
            self.secret,
            algorithm=self.algorithm,
            headers={"typ": _ACCESS_TYPE},
        )

    def decode(self, token: str) -> AccessIdentity | None:
        if len(token) > 2048:
            return None
        try:
            claims = jwt.decode(
                token,
                self.secret,
                algorithms=[self.algorithm],
                issuer=self.issuer,
                audience=self.audience,
                options={
                    "require": ["sub", "sid", "typ", "iss", "aud", "iat", "exp"],
                    "strict_aud": True,
                },
            )
            if (
                claims["typ"] != "access"
                or jwt.get_unverified_header(token).get("typ") != _ACCESS_TYPE
                or type(claims["iat"]) is not int
                or type(claims["exp"]) is not int
                or claims["iat"] >= claims["exp"]
                or claims["exp"] - claims["iat"] > self.access_lifetime.total_seconds()
            ):
                return None
            return AccessIdentity(UUID(claims["sub"]), UUID(claims["sid"]))
        except (
            jwt.InvalidTokenError,
            ValueError,
            TypeError,
            AttributeError,
            OverflowError,
        ):
            return None
