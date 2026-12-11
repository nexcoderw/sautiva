"""Store short-lived platform MFA challenges."""

import sqlalchemy as sa

from alembic import op

revision = "20261211_01"
down_revision = "20261204_02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "platform_login_challenges",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_platform_login_challenges_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_platform_login_challenges")),
        sa.UniqueConstraint(
            "token_hash", name=op.f("uq_platform_login_challenges_token_hash")
        ),
    )


def downgrade() -> None:
    op.drop_table("platform_login_challenges")
