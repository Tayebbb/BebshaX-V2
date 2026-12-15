-- INF-05: Postgres job queue table and migration tracker.
-- Reversible via 0001_jobs_down.sql.

CREATE TABLE IF NOT EXISTS jobs_schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS jobs (
    id UUID PRIMARY KEY,
    kind TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'running', 'succeeded', 'failed')),
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    max_attempts INTEGER NOT NULL DEFAULT 3 CHECK (max_attempts >= 1),
    last_error TEXT,
    result JSONB,
    run_after TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    locked_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_jobs_claimable
    ON jobs (run_after ASC, created_at ASC)
    WHERE status = 'queued';

CREATE INDEX IF NOT EXISTS idx_jobs_stale_running
    ON jobs (locked_at ASC)
    WHERE status = 'running';

INSERT INTO jobs_schema_migrations (version)
VALUES ('0001_jobs')
ON CONFLICT (version) DO NOTHING;
