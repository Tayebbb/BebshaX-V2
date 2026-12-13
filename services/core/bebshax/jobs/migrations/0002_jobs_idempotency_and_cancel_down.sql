-- Rollback for 0002_jobs_idempotency_and_cancel.sql.

DROP INDEX IF EXISTS idx_jobs_idempotency_key;
DROP INDEX IF EXISTS idx_jobs_run_id;

DO $$
BEGIN
    IF to_regclass('public.jobs') IS NOT NULL THEN
        UPDATE jobs SET status = 'failed' WHERE status = 'cancelled';

        ALTER TABLE jobs DROP CONSTRAINT IF EXISTS jobs_status_check;
        ALTER TABLE jobs
            ADD CONSTRAINT jobs_status_check
            CHECK (status IN ('queued', 'running', 'succeeded', 'failed'));

        ALTER TABLE jobs
            DROP COLUMN IF EXISTS idempotency_key,
            DROP COLUMN IF EXISTS run_id,
            DROP COLUMN IF EXISTS cancel_requested;
    END IF;

    IF to_regclass('public.jobs_schema_migrations') IS NOT NULL THEN
        DELETE FROM jobs_schema_migrations
        WHERE version = '0002_jobs_idempotency_and_cancel';
    END IF;
END $$;
