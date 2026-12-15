# 01: Persist a Study in an isolated Workspace

**Status:** resolved

**Blocked by:** None (can start immediately)

**What to build:** Start the BE-01 Alembic baseline with Users, Workspaces, Studies, and Scenarios. A caller can save a Study and its Scenarios together and read them through a repository bound to its Workspace. See the [BE-01 spec](../spec.md).

- [x] Apply the first application schema with an explicit `0001_baseline` upgrade using the existing `DATABASE_URL` and psycopg 3. Document how to inspect the revision and downgrade a disposable database.
- [x] Store the identity, Study, and Scenario fields required by the contracts. Enforce unique Firebase identities, one personal Workspace per owner, and Scenario position and case-insensitive label uniqueness within a Study. Allow ownerless DEMO Workspaces.
- [x] Bind the async repository to one Workspace. The caller owns the transaction, and the public interface exposes scoped operations with no raw session or arbitrary-SQL access.
- [x] Verify Study and Scenario round trips, commit and rollback, cross-Workspace read and mutation rejection, and rejection of a mismatched parent in PostgreSQL.
- [x] Keep the queue tables outside application metadata and Alembic autogenerate. Preserve the existing startup and readiness behavior.
