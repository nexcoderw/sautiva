"""Store single-use owner login codes and organization-bound sessions."""

import sqlalchemy as sa

from alembic import op

revision = "20261213_01"
down_revision = "20261212_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "organization_owner_login_challenges",
        sa.Column("membership_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["membership_id"],
            ["organization_owner_memberships.id"],
            name=op.f(
                "fk_organization_owner_login_challenges_membership_id_organization_owner_memberships"
            ),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "id", name=op.f("pk_organization_owner_login_challenges")
        ),
        sa.UniqueConstraint(
            "membership_id",
            name=op.f("uq_organization_owner_login_challenges_membership_id"),
        ),
        sa.UniqueConstraint(
            "token_hash", name=op.f("uq_organization_owner_login_challenges_token_hash")
        ),
    )
    op.create_index(
        "ix_owner_login_challenge_expiration",
        "organization_owner_login_challenges",
        ["expires_at"],
        unique=False,
    )
    op.create_table(
        "organization_owner_sessions",
        sa.Column("membership_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["membership_id"],
            ["organization_owner_memberships.id"],
            name=op.f(
                "fk_organization_owner_sessions_membership_id_organization_owner_memberships"
            ),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organization_owner_sessions")),
        sa.UniqueConstraint(
            "token_hash", name=op.f("uq_organization_owner_sessions_token_hash")
        ),
    )
    op.create_index(
        "ix_owner_session_expiration",
        "organization_owner_sessions",
        ["expires_at"],
        unique=False,
    )
    op.create_index(
        "ix_owner_session_membership",
        "organization_owner_sessions",
        ["membership_id"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "ix_owner_session_membership", table_name="organization_owner_sessions"
    )
    op.drop_index(
        "ix_owner_session_expiration", table_name="organization_owner_sessions"
    )
    op.drop_table("organization_owner_sessions")
    op.drop_index(
        "ix_owner_login_challenge_expiration",
        table_name="organization_owner_login_challenges",
    )
    op.drop_table("organization_owner_login_challenges")
