"""Central model registration.

Import mapped classes from their owning modules here as models are added.
Alembic consumes this metadata after those imports have registered the tables.
"""

from app.db.base import Base

target_metadata = Base.metadata
