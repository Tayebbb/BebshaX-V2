# Deploying BebshaX-V2 Backend to Render (Free Tier) + Neon Postgres

This guide deploys the single-service BebshaX-V2 backend (FastAPI `/healthz` + `/readyz` and the in-process Postgres job worker) on **Render's free tier** with **Neon's free Postgres**. No credit card and no LLM API keys are required when running in `FAKE` mode.

> **Truthfulness note:** `BEBSHAX_MODE=FAKE` runs the agent core with synthetic fixtures and fake tools. All claim provenance labels (`EVIDENCE`, `SYNTHETIC`, `ASSUMPTION`, `REPLAY`) stay intact — never present `FAKE` mode output as live market research.

---

## 1. Create a free Neon Postgres database

1. Sign up or log in at [https://neon.tech](https://neon.tech) (no credit card required for the free tier).
2. Click **New Project**:
   - **Project name:** `bebshax-staging` (or similar)
   - **Postgres version:** `16`
   - **Region:** pick the region closest to your Render service (e.g. Singapore or US East).
3. In the project dashboard, open **Connection Details** and copy the **Connection string** (standard PostgreSQL URI):
   ```text
   postgresql://<user>:<password>@<endpoint-host>/<dbname>?sslmode=require
   ```
   Keep this string private — never commit it to git.

---

## 2. Create the Render Web Service from `render.yaml`

1. Sign up or log in at [https://render.com](https://render.com) with your GitHub account (no credit card required for free web services).
2. Click **New +** -> **Blueprint**.
3. Connect your fork `md-sazid9089/BebshaX-V2` and select the branch containing `render.yaml` (once merged, `main`).
4. Render reads `render.yaml` automatically and configures:
   - **Service:** `bebshax-backend` (`type: web`, `plan: free`, `runtime: docker`)
   - **Dockerfile:** `./infra/Dockerfile.core` (context `.`)
   - **Port binding:** Uvicorn listens on `0.0.0.0:$PORT` (Render injects `PORT`, typically `10000`)
   - **Health check path:** `/healthz`
   - **Environment variables:** `BEBSHAX_MODE=FAKE`, `BEBSHAX_ENV=production`, `LOG_LEVEL=INFO`, and `DATABASE_URL` (prompted because `sync: false`).

---

## 3. Set `DATABASE_URL` and deploy

1. When prompted by the Blueprint wizard (or under **Environment** in the Render service dashboard), paste your Neon connection string into **`DATABASE_URL`**.
2. Leave **`BEBSHAX_MODE=FAKE`** (no `GEMINI_API_KEY` or other LLM secrets are needed).
3. Optional: if your Hostinger frontend domain is known, add `CORS_ORIGINS` (comma-separated, e.g. `https://your-domain.com`).
4. Click **Apply** / **Deploy**. On startup, the backend automatically:
   - Applies the `jobs` table SQL migration (`0001_jobs`) against Neon.
   - Starts the in-process `JobWorker` background task.
   - Starts serving HTTP on `$PORT`.

---

## 4. Verify `/healthz` and `/readyz`

Once the Render deploy status shows **Live**, replace `<your-service>` with your Render URL (`https://<your-service>.onrender.com`):

```bash
# 1. Process liveness + worker state
curl -sS https://<your-service>.onrender.com/healthz
```

Expected response (`200 OK`):

```json
{
  "status": "ok",
  "service": "bebshax-backend",
  "mode": "FAKE",
  "worker": "running",
  "ts": "2026-12-13T10:30:00+00:00"
}
```

```bash
# 2. Database connectivity + migrations applied
curl -sS https://<your-service>.onrender.com/readyz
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

If `/readyz` returns `503`:
- Check Render **Logs** for connection errors.
- Confirm `DATABASE_URL` includes `?sslmode=require` (required by Neon) and has no trailing spaces or quotes.

---

## Operational notes (Render Free Tier)

- **Cold starts:** Free Render web services spin down after ~15 minutes of inactivity. The first request after idle takes ~30–60 seconds while the container boots, re-verifies migrations, and restarts the in-process worker.
- **Graceful shutdown:** `infra/Dockerfile.core` uses `exec uvicorn ...` so `SIGTERM` goes directly to Uvicorn, allowing the FastAPI lifespan to stop the worker and close the Postgres pool cleanly.
- **Stale job recovery:** If a free-tier instance is restarted mid-job, any stale `running` job whose `locked_at` exceeds the stale threshold is automatically recovered on the next boot.
