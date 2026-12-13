# BebshaX V2

Bangla/English synthetic-research copilot for Bangladeshi founders. A founder asks a business question; an agent plans a study, gathers cited evidence, polls simulated personas, and writes a decision brief where every claim is labelled `EVIDENCE`, `SYNTHETIC`, or `ASSUMPTION`.

See [`planning/HANDOFF.md`](planning/HANDOFF.md) for the full team brief, architecture, and roadmap.

## Local Setup (`INF-04`)

### Prerequisites

- Docker Desktop or Docker Engine with Compose v2 (`docker compose`)
- `make` and `curl`

### One-command start

```bash
make up
```

This copies `.env.example` to `.env` (if not present), builds the shared Python 3.12 `bebshax-core:local` image, starts:

- **`postgres`** — Postgres 16 with `pgvector` enabled (`localhost:5432`)
- **`api`** — FastAPI health/readiness service (`http://localhost:8000/healthz`, `/readyz`)
- **`worker`** — background worker process writing heartbeats to Postgres

and waits until `GET /readyz` returns `200` (verifying Postgres connectivity, the `vector` extension, and a fresh worker heartbeat).

### Common commands

| Command | Purpose |
|---|---|
| `make up` | Start Postgres, API, and worker in `FAKE` mode (no API keys needed) |
| `make up-local-llm` | Start the stack with the optional local Ollama container (`--profile local-llm`) |
| `make readyz` | Check `/readyz` status |
| `make test` | Run the core unit test suite inside the container |
| `make seed` | Verify Postgres + `pgvector` readiness (demo seed hook for INF-09) |
| `make logs` | Tail service logs |
| `make down` | Stop containers (keeps data volume) |
| `make reset` | Stop containers and delete local volumes |

### Modes

- **`FAKE` (default):** deterministic fixture responses, zero external keys.
- **`LIVE`:** set `BEBSHAX_LLM_MODE=LIVE`, `GEMINI_API_KEY`, and `BEBSHAX_GEMINI_{REASONING,FAST,EMBED}_MODEL` in `.env`.
- **`LOCAL`:** run `make up-local-llm`, set `BEBSHAX_LLM_MODE=LOCAL` and `BEBSHAX_OLLAMA_*_MODEL` in `.env`.
