from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin


class OwnerLoginChallenge(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "organization_owner_login_challenges"
    __table_args__ = (Index("ix_owner_login_challenge_expiration", "expires_at"),)

    membership_id: Mapped[UUID] = mapped_column(
        ForeignKey("organization_owner_memberships.id", ondelete="CASCADE"), unique=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    password_changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(default=0)


class OwnerPortalSession(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "organization_owner_sessions"
    __table_args__ = (
        Index("ix_owner_session_membership", "membership_id"),
        Index("ix_owner_session_expiration", "expires_at"),
    )

    membership_id: Mapped[UUID] = mapped_column(
        ForeignKey("organization_owner_memberships.id", ondelete="CASCADE")
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    password_changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
