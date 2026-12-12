from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    desc,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, UpdatedAtMixin, UUIDPrimaryKeyMixin


class OrganizationStatus(StrEnum):
    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    ARCHIVED = "ARCHIVED"


class InvitationStatus(StrEnum):
    PENDING_DELIVERY = "PENDING_DELIVERY"
    SENT = "SENT"
    ACCEPTED = "ACCEPTED"
    REVOKED = "REVOKED"


class DeliveryStatus(StrEnum):
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    CONFIRMED = "CONFIRMED"
    FAILED = "FAILED"
    UNCERTAIN = "UNCERTAIN"


class Organization(UUIDPrimaryKeyMixin, CreatedAtMixin, UpdatedAtMixin, Base):
    __tablename__ = "organizations"
    __table_args__ = (
        Index("ix_organizations_directory", desc("created_at"), "id"),
        Index("ix_organizations_status_directory", "status", desc("created_at"), "id"),
    )

    name: Mapped[str] = mapped_column(String(160))
    slug: Mapped[str] = mapped_column(String(63), unique=True)
    status: Mapped[str] = mapped_column(String(16))
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OwnerInvitation(UUIDPrimaryKeyMixin, CreatedAtMixin, UpdatedAtMixin, Base):
    __tablename__ = "organization_owner_invitations"
    __table_args__ = (
        Index(
            "ix_owner_invitation_directory", "organization_id", desc("created_at"), "id"
        ),
        Index(
            "uq_owner_invitation_outstanding_email",
            "organization_id",
            "email",
            unique=True,
            postgresql_where=text("status IN ('PENDING_DELIVERY', 'SENT')"),
        ),
        Index(
            "ix_owner_invitation_delivery_queue",
            "delivery_status",
            "delivery_updated_at",
            postgresql_where=text("delivery_status IN ('QUEUED', 'PROCESSING')"),
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    invited_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    display_name: Mapped[str] = mapped_column(String(160))
    email: Mapped[str] = mapped_column(String(254))
    status: Mapped[str] = mapped_column(String(16))
    delivery_status: Mapped[str | None] = mapped_column(String(16))
    delivery_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    token_envelope: Mapped[bytes | None] = mapped_column(LargeBinary)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OrganizationAudit(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "organization_audit_events"
    __table_args__ = (
        Index("ix_organization_audit_history", "organization_id", "created_at"),
    )

    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    invitation_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("organization_owner_invitations.id")
    )
    action: Mapped[str] = mapped_column(String(32))
    previous_status: Mapped[str | None] = mapped_column(String(16))
    resulting_status: Mapped[str | None] = mapped_column(String(16))
    session_id: Mapped[UUID | None] = mapped_column()
    # Free-form user data does not belong in an audit record.
    changed_field: Mapped[str | None] = mapped_column(Text)


class OwnerMembership(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """The system owner role is represented by a verified owner membership."""

    __tablename__ = "organization_owner_memberships"
    __table_args__ = (UniqueConstraint("organization_id", "user_id"),)

    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))


class OwnerEnrollment(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "organization_owner_enrollments"
    __table_args__ = (Index("ix_owner_enrollment_expiration", "expires_at"),)

    invitation_id: Mapped[UUID] = mapped_column(
        ForeignKey("organization_owner_invitations.id"), unique=True
    )
    challenge_hash: Mapped[str] = mapped_column(String(64), unique=True)
    credential_digest: Mapped[str | None] = mapped_column(String(64))
    proposed_password_hash: Mapped[str | None] = mapped_column(String(255))
    otp_hash: Mapped[str | None] = mapped_column(String(64))
    otp_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    otp_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
