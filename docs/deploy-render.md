# Deploying BebshaX-V2 Backend to Render (Free Tier) + Neon Postgres

This guide deploys the single-service BebshaX-V2 backend (FastAPI `/healthz` + `/readyz` and the in-process Postgres job worker) on **Render's free tier** with **Neon's free Postgres**. No credit card and no LLM API keys are required when running in `FAKE` mode.

> **Truthfulness note:** `BEBSHAX_MODE=FAKE` runs the agent core with synthetic fixtures and fake tools. All claim provenance labels (`EVIDENCE`, `SYNTHETIC`, `ASSUMPTION`, `REPLAY`) stay intact — never present `FAKE` mode output as live market research.

---

## Live Staging Deployment

- **Backend URL:** `https://bebshax-backend-staging.onrender.com`
- **Render service:** `bebshax-backend-staging` (Free tier `$0/month`, `0.1 CPU`, `512 MB RAM`, Docker runtime, Singapore region, branch `render-deploy`, Dockerfile `infra/Dockerfile.core`, health check `/healthz`)
- **Neon Postgres:** project `bebshax-staging` (Free plan, AWS Asia Pacific 1 — Singapore, Postgres 16, database `bebshax`, pooled connection string stored only in Render Environment settings)
- **Mode:** `BEBSHAX_MODE=FAKE`

---

## 1. Create a free Neon Postgres database

1. Sign up or log in at [https://neon.tech](https://neon.tech) (no credit card required for the free tier).
2. Click **New Project**:
   - **Project name:** `bebshax-staging`
   - **Postgres version:** `16`
   - **Region:** `AWS Asia Pacific 1 (Singapore)` (closest to Asia and co-located with the Singapore Render service).
3. In **Postgres database -> Databases**, create database `bebshax` (owned by `bebshax_owner`).
4. Click **Connect**, select database `bebshax` with **Connection pooling** enabled, and copy the pooled connection string (`sslmode=require`):
   ```text
   postgresql://<user>:<password>@<endpoint-host>-pooler.<region>.aws.neon.tech/bebshax?sslmode=require
   ```
   Keep this string private — store it only in Render's Environment settings and never commit it to git.

---

## 2. Create the Render Web Service (Web Service or `render.yaml` Blueprint)

You can deploy either directly as a **Web Service** (used for staging from the `render-deploy` branch) or via **New + -> Blueprint** using `render.yaml` once merged to `main`:

1. Log in at [https://render.com](https://render.com) with GitHub.
2. Click **+ New -> Web Service** and connect `md-sazid9089/BebshaX-V2`.
3. Configure the service:
   - **Name:** `bebshax-backend-staging`
   - **Language:** `Docker`
   - **Branch:** `render-deploy` (or `main` once merged)
   - **Region:** `Singapore (Southeast Asia)`
   - **Dockerfile Path:** `infra/Dockerfile.core` (build context `.`)
   - **Compute:** **`$0 / month` Free** (`0.1 CPU`, `512 MB RAM`)
4. Under **Environment Variables**, set:
   - `DATABASE_URL` = the Neon pooled connection string from Step 1
   - `BEBSHAX_MODE` = `FAKE`
   - Optional: `CORS_ORIGINS` = comma-separated frontend origin(s) once the Hostinger frontend is deployed.
5. Expand **Advanced** and set **Health Check Path** to `/healthz`.
6. Click **Deploy web service**. On startup, the backend automatically:
   - Applies the `jobs` table SQL migration (`0001_jobs`) against Neon.
   - Starts the in-process `JobWorker` background task.
   - Listens on `0.0.0.0:$PORT` (Render injects `PORT`, typically `10000`).

---

## 3. Verify `/healthz`, `/readyz`, and an end-to-end FAKE job

Once the Render deploy status shows **Live**, verify liveness and readiness:

```bash
# 1. Process liveness + worker state
curl -sS https://bebshax-backend-staging.onrender.com/healthz
```

Expected response (`200 OK`):

```json
{
  "status": "ok",
  "service": "bebshax-backend",
  "mode": "FAKE",
  "worker": "running",
  "ts": "2026-12-13T10:40:04.207756+00:00"
}
```

```bash
# 2. Database connectivity + migrations applied
curl -sS https://bebshax-backend-staging.onrender.com/readyz
```

Expected response (`200 OK`):

```json
{
  "status": "ready",
  "checks": {
    "database": { "ok": true },
    "migrations": { "ok": true, "version": "0001_jobs" }
  }
}
```

To verify the in-process worker end-to-end without exposing any unauthenticated job-creation endpoint, enqueue a `research.run` job directly in Neon's **SQL Editor** (database `bebshax`) and confirm the worker transitions it to `succeeded`:

```sql
INSERT INTO jobs (id, kind, payload, status, max_attempts)
VALUES (
  gen_random_uuid(),
  'research.run',
  '{"lang":"en","seed":42,"study":{"title":"Staging verification"}}'::jsonb,
  'queued',
  3
)
RETURNING id, status;
```

Wait 2–3 seconds, then check the row (replacing `<job-id>`):

```sql
SELECT id, kind, status, attempts, last_error,
       result->>'mode' AS mode,
       result->>'status' AS run_status,
       jsonb_array_length(result->'claims') AS claims_count
FROM jobs
WHERE id = '<job-id>';
```

Expected result: `status = succeeded`, `attempts = 1`, `last_error = NULL`, `mode = FAKE`, `run_status = PUBLISHED`, `claims_count = 5`.

If `/readyz` returns `503`:
- Check Render **Logs** for connection errors.
- Confirm `DATABASE_URL` includes `?sslmode=require` (required by Neon) and has no trailing spaces or quotes.

---

## Operational notes (Render Free Tier)

- **Cold starts:** Free Render web services spin down after ~15 minutes of inactivity. The first request after idle takes ~30–60 seconds while the container boots, re-verifies migrations, and restarts the in-process worker.
- **Graceful shutdown:** `infra/Dockerfile.core` uses `exec uvicorn ...` so `SIGTERM` goes directly to Uvicorn, allowing the FastAPI lifespan to stop the worker and close the Postgres pool cleanly.
- **Stale job recovery:** If a free-tier instance is restarted mid-job, any stale `running` job whose `locked_at` exceeds the stale threshold is automatically recovered on the next boot.
