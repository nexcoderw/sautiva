# Database and migrations

- Keep database infrastructure in `api/app/db/` and Alembic revisions in `api/alembic/versions/`. Review Alembic metadata wiring before using autogenerate. Treat generated revisions as drafts and review their operations.
- Scope tenant-owned rows and queries consistently. Use tenant-aware uniqueness and relationships where needed to prevent cross-organization references. Use database constraints for integrity under concurrent writes.
- Commit related changes atomically and roll back on errors. Design duplicate deliveries and retries around stable idempotency keys and database-backed uniqueness when relevant.
- Keep migrations compatible with the application versions that run during rollout. Prefer additive changes, bounded resumable backfills, and a separate cleanup revision for destructive changes.
- Keep applied revisions immutable. Document lock and runtime impact, deployment order, and rollback or recovery steps. Use the [Database migration workflow](../workflows/database-migration.md).
