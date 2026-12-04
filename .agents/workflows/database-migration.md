# Database migration

1. Read [Database](../rules/database.md) and confirm model ownership, Alembic metadata wiring, revision ancestry, and application compatibility.
2. Author and review the operations. Check generated SQL when available and assess lock time, data loss, bounds, and idempotency. Sequence application changes, backfills, constraints, and cleanup.
3. Verify upgrade and supported rollback or recovery against a disposable database. Never apply a migration to a shared or production database on the user's behalf.
4. Record deployment order, verification queries, backup or recovery requirements, and stop conditions in the PR. Provide the human-run handoff required by [Git](../rules/git.md).
