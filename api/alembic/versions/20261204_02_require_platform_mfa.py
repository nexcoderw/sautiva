"""Require authenticator-app MFA for platform sign-in."""

import sqlalchemy as sa

from alembic import op

revision = "20261204_02"
down_revision = "20261204_01"
branch_labels = None
depends_on = None

_AUDIT_ACTIONS = (
    "LOGIN_SUCCEEDED",
    "LOGIN_FAILED",
    "REFRESH_REUSE",
    "LOGOUT",
    "LOGOUT_ALL",
    "PASSWORD_CHANGED",
    "SUPERADMIN_CREATED",
)


def _set_audit_actions(actions: tuple[str, ...]) -> None:
    name = op.f("ck_platform_audit_logs_platform_audit_action")
    op.drop_constraint(name, "platform_audit_logs", type_="check")
    op.create_check_constraint(
        name, "platform_audit_logs", sa.column("action").in_(actions)
    )


def upgrade() -> None:
    op.add_column(
        "auth_sessions",
        sa.Column(
            "mfa_verified", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    op.create_table(
        "platform_totp",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("encrypted_secret", sa.LargeBinary(), nullable=False),
        sa.Column("last_used_step", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_platform_totp_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_platform_totp")),
    )
    _set_audit_actions((*_AUDIT_ACTIONS, "MFA_ENROLLED"))
    # Existing sessions were obtained without an authenticator code.
    op.execute(
        "UPDATE auth_sessions SET revoked_at = now(), updated_at = now() WHERE revoked_at IS NULL"
    )


def downgrade() -> None:
    # PostgreSQL refuses the old constraint if it would invalidate MFA audit records.
    _set_audit_actions(_AUDIT_ACTIONS)
    op.drop_table("platform_totp")
    op.drop_column("auth_sessions", "mfa_verified")
