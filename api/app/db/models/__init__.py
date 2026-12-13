"""Central model registration.

Import mapped classes from their owning modules here as models are added.
Alembic consumes this metadata after those imports have registered the tables.
"""

from app.db.base import Base
from app.modules.audit.models import PlatformAuditLog
from app.modules.auth.models import (
    AuthSession,
    LoginRateBucket,
    PlatformLoginChallenge,
    PlatformTotp,
)
from app.modules.organizations.auth.models import (
    OwnerLoginChallenge,
    OwnerPortalSession,
)
from app.modules.organizations.models import (
    Organization,
    OrganizationAudit,
    OwnerEnrollment,
    OwnerInvitation,
    OwnerMembership,
)
from app.modules.users.models import User

target_metadata = Base.metadata

__all__ = [
    "AuthSession",
    "LoginRateBucket",
    "Organization",
    "OrganizationAudit",
    "OwnerEnrollment",
    "OwnerInvitation",
    "OwnerLoginChallenge",
    "OwnerMembership",
    "OwnerPortalSession",
    "PlatformAuditLog",
    "PlatformLoginChallenge",
    "PlatformTotp",
    "User",
    "target_metadata",
]
