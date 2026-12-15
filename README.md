# BebshaX V2

Bangla/English synthetic-research copilot for Bangladeshi founders. A founder asks a business question; an agent plans a study, gathers cited evidence, polls simulated personas, and writes a decision brief where every claim is labelled `EVIDENCE`, `SYNTHETIC`, or `ASSUMPTION`.

See [`planning/HANDOFF.md`](planning/HANDOFF.md) for the full team brief, architecture, and roadmap.

## Local setup

### Prerequisites

- Docker Engine / Docker Desktop with Compose v2 (`docker compose`)
- `make` and `curl`

### Start the stack

```bash
make up
```

This creates `.env` from `.env.example` (if missing), builds the Python 3.12 backend image, starts Postgres 16 with pgvector binaries (`pgvector/pgvector:pg16`, with a named volume `pgdata`) and `backend` in `FAKE` mode (no LLM API keys required), and waits until `/readyz` returns `200` for database connectivity and the jobs migrations.

### Verify

```bash
curl http://localhost:8000/healthz
curl http://localhost:8000/readyz
```

### Common commands

| Command | Purpose |
|---|---|
| `make up` | Build and start Postgres 16 + backend and wait for `/readyz` |
| `make down` | Stop containers (preserves `pgdata` volume) |
| `make logs` | Tail container logs |
| `make test` | Run the core unit test suite (`pytest`) inside the container |
| `make test-integration` | Run the Postgres integration suite against the dedicated local `bebshax_test` database |
| `make reset-db` | Drop the local Postgres volume and start a fresh database |

### Application database migrations

Run Alembic explicitly against the backend's `DATABASE_URL`. The PostgreSQL
URL used by the queue also works here.

```bash
docker compose run --rm backend alembic -c services/core/bebshax/data/alembic.ini upgrade head
docker compose run --rm backend alembic -c services/core/bebshax/data/alembic.ini current
docker compose run --rm backend alembic -c services/core/bebshax/data/alembic.ini heads
docker compose run --rm backend alembic -c services/core/bebshax/data/alembic.ini check
```

Compare `current` with `heads` to verify the database revision. Both should show
`0002_source_chunk_embedding`. `check` verifies that autogenerate sees no pending
application schema changes. Run `downgrade base` in place of
`upgrade head` only when `DATABASE_URL` points to a disposable database.
Downgrading drops the application tables and their data. The queue manages its
schema through its own SQL migrations.

The vector revision stores nullable 768-dimensional embeddings for
`gemini-embedding-2` and builds a cosine HNSW index. PostgreSQL must provide
pgvector with HNSW support, and the migration role needs permission to enable
`vector` if it is absent. Local Compose already provides pgvector. Downgrading
to `0001_baseline` removes the embeddings and their index, keeps Source Chunks,
and leaves the shared `vector` extension installed.

`make test-integration` runs the application and queue suites. The application
tests create and drop temporary databases, so the test role needs `CREATEDB`.
