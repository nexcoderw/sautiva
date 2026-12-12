"""Add organizations, owner invitations, enrollment, memberships and audit events."""

import sqlalchemy as sa

from alembic import op

revision = "20261212_01"
down_revision = "20261211_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "organizations",
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("slug", sa.String(length=63), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("suspended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organizations")),
        sa.UniqueConstraint("slug", name=op.f("uq_organizations_slug")),
    )
    op.create_index(
        "ix_organizations_directory",
        "organizations",
        [sa.literal_column("created_at DESC"), "id"],
        unique=False,
    )
    op.create_index(
        "ix_organizations_status_directory",
        "organizations",
        ["status", sa.literal_column("created_at DESC"), "id"],
        unique=False,
    )
    op.create_table(
        "organization_owner_invitations",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("invited_by", sa.Uuid(), nullable=False),
        sa.Column("display_name", sa.String(length=160), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("delivery_status", sa.String(length=16), nullable=True),
        sa.Column("delivery_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("token_hash", sa.String(length=64), nullable=True),
        sa.Column("token_envelope", sa.LargeBinary(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["invited_by"],
            ["users.id"],
            name=op.f("fk_organization_owner_invitations_invited_by_users"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f(
                "fk_organization_owner_invitations_organization_id_organizations"
            ),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organization_owner_invitations")),
        sa.UniqueConstraint(
            "token_hash", name=op.f("uq_organization_owner_invitations_token_hash")
        ),
    )
    op.create_index(
        "ix_owner_invitation_delivery_queue",
        "organization_owner_invitations",
        ["delivery_status", "delivery_updated_at"],
        unique=False,
        postgresql_where=sa.text("delivery_status IN ('QUEUED', 'PROCESSING')"),
    )
    op.create_index(
        "ix_owner_invitation_directory",
        "organization_owner_invitations",
        ["organization_id", sa.literal_column("created_at DESC"), "id"],
        unique=False,
    )
    op.create_index(
        "uq_owner_invitation_outstanding_email",
        "organization_owner_invitations",
        ["organization_id", "email"],
        unique=True,
        postgresql_where=sa.text("status IN ('PENDING_DELIVERY', 'SENT')"),
    )
    op.create_table(
        "organization_owner_memberships",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f(
                "fk_organization_owner_memberships_organization_id_organizations"
            ),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_organization_owner_memberships_user_id_users"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organization_owner_memberships")),
        sa.UniqueConstraint(
            "organization_id",
            "user_id",
            name=op.f("uq_organization_owner_memberships_organization_id_user_id"),
        ),
    )
    op.create_table(
        "organization_audit_events",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("invitation_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("previous_status", sa.String(length=16), nullable=True),
        sa.Column("resulting_status", sa.String(length=16), nullable=True),
        sa.Column("session_id", sa.Uuid(), nullable=True),
        sa.Column("changed_field", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_organization_audit_events_actor_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["invitation_id"],
            ["organization_owner_invitations.id"],
            name=op.f(
                "fk_organization_audit_events_invitation_id_organization_owner_invitations"
            ),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_organization_audit_events_organization_id_organizations"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organization_audit_events")),
    )
    op.create_index(
        "ix_organization_audit_history",
        "organization_audit_events",
        ["organization_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "organization_owner_enrollments",
        sa.Column("invitation_id", sa.Uuid(), nullable=False),
        sa.Column("challenge_hash", sa.String(length=64), nullable=False),
        sa.Column("credential_digest", sa.String(length=64), nullable=True),
        sa.Column("proposed_password_hash", sa.String(length=255), nullable=True),
        sa.Column("otp_hash", sa.String(length=64), nullable=True),
        sa.Column("otp_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("otp_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["invitation_id"],
            ["organization_owner_invitations.id"],
            name=op.f(
                "fk_organization_owner_enrollments_invitation_id_organization_owner_invitations"
            ),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organization_owner_enrollments")),
        sa.UniqueConstraint(
            "challenge_hash",
            name=op.f("uq_organization_owner_enrollments_challenge_hash"),
        ),
        sa.UniqueConstraint(
            "invitation_id",
            name=op.f("uq_organization_owner_enrollments_invitation_id"),
        ),
    )

    op.create_index(
        "ix_owner_enrollment_expiration",
        "organization_owner_enrollments",
        ["expires_at"],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("organization_owner_enrollments")
    op.drop_index(
        "ix_organization_audit_history", table_name="organization_audit_events"
    )
    op.drop_table("organization_audit_events")
    op.drop_table("organization_owner_memberships")
    op.drop_index(
        "uq_owner_invitation_outstanding_email",
        table_name="organization_owner_invitations",
        postgresql_where=sa.text("status IN ('PENDING_DELIVERY', 'SENT')"),
    )
    op.drop_index(
        "ix_owner_invitation_directory", table_name="organization_owner_invitations"
    )
    op.drop_index(
        "ix_owner_invitation_delivery_queue",
        table_name="organization_owner_invitations",
        postgresql_where=sa.text("delivery_status IN ('QUEUED', 'PROCESSING')"),
    )
    op.drop_table("organization_owner_invitations")
    op.drop_index("ix_organizations_status_directory", table_name="organizations")
    op.drop_index("ix_organizations_directory", table_name="organizations")
    op.drop_table("organizations")
