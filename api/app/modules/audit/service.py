from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditAction, PlatformAuditLog


def record_platform_event(
    db: AsyncSession,
    action: AuditAction,
    *,
    actor_id: UUID | None = None,
    session_id: UUID | None = None,
) -> None:
    """Record an event inside the caller's transaction."""
    db.add(PlatformAuditLog(action=action, actor_id=actor_id, session_id=session_id))
