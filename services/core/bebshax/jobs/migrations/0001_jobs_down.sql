-- INF-05 rollback for 0001_jobs.sql.

DROP INDEX IF EXISTS idx_jobs_stale_running;
DROP INDEX IF EXISTS idx_jobs_claimable;
DROP TABLE IF EXISTS jobs;
DROP TABLE IF EXISTS jobs_schema_migrations;
