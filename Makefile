SHELL := /usr/bin/env bash
.DEFAULT_GOAL := help

COMPOSE := docker compose
PORT ?= 8000

.PHONY: help env up down logs ps readyz test test-integration reset-db lint fmt typecheck imports contracts suites check e2e evals-smoke evals load demo-seed demo-replay

help: ## Show available targets
	@grep -E '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-16s %s\n", $$1, $$2}'

env: ## Create .env from .env.example if missing
	@if [ ! -f .env ]; then cp .env.example .env && echo "Created .env from .env.example"; fi

up: env ## Build and start Postgres 16 + backend, then wait for /readyz
	$(COMPOSE) up -d --build
	@$(MAKE) readyz

down: ## Stop all containers
	$(COMPOSE) down

logs: ## Tail logs from all running services
	$(COMPOSE) logs -f

ps: ## Show container status
	$(COMPOSE) ps

readyz: ## Poll /readyz until the backend reports ready (up to 60s)
	@port="$(PORT)"; \
	if [ -f .env ]; then \
		env_port=$$(grep -E '^PORT=' .env | tail -n 1 | cut -d= -f2- | tr -d '[:space:]"'\'''); \
		if [ -n "$$env_port" ]; then port="$$env_port"; fi; \
	fi; \
	echo "Waiting for http://localhost:$$port/readyz ..."; \
	for i in $$(seq 1 30); do \
		if curl -fsS "http://localhost:$$port/readyz" >/dev/null 2>&1; then \
			echo ""; \
			curl -sS "http://localhost:$$port/readyz"; \
			echo ""; \
			exit 0; \
		fi; \
		sleep 2; \
	done; \
	echo "Timed out waiting for /readyz"; \
	curl -sS "http://localhost:$$port/readyz" || true; \
	echo ""; \
	exit 1

test: ## Run core unit tests inside the backend container image
	$(COMPOSE) run --rm --no-deps -v "$(CURDIR):/app:ro" backend pytest -o cache_dir=/tmp/pytest_cache services/core/tests/unit

test-integration: env ## Run application and queue PostgreSQL integration tests against Compose Postgres (isolated bebshax_test DB)
	$(COMPOSE) up -d --wait postgres
	$(COMPOSE) exec -T postgres sh -c 'psql -U "$${POSTGRES_USER:-bebshax}" -d postgres -tc "SELECT 1 FROM pg_database WHERE datname = '\''bebshax_test'\''" | grep -q 1 || psql -U "$${POSTGRES_USER:-bebshax}" -d postgres -c "CREATE DATABASE bebshax_test"'
	@u="bebshax"; p="bebshax_dev"; \
	if [ -f .env ]; then \
		eu=$$(grep -E '^POSTGRES_USER=' .env | tail -n 1 | cut -d= -f2- | tr -d '[:space:]"'\'''); \
		ep=$$(grep -E '^POSTGRES_PASSWORD=' .env | tail -n 1 | cut -d= -f2- | tr -d '[:space:]"'\'''); \
		if [ -n "$$eu" ]; then u="$$eu"; fi; \
		if [ -n "$$ep" ]; then p="$$ep"; fi; \
	fi; \
	$(COMPOSE) run --rm --no-deps -e "DATABASE_URL=postgresql://$$u:$$p@postgres:5432/bebshax_test" -v "$(CURDIR):/app:ro" backend pytest -o cache_dir=/tmp/pytest_cache services/core/tests/integration

reset-db: ## Wipe the local Postgres volume and restart the database cleanly
	$(COMPOSE) down -v
	$(COMPOSE) up -d postgres

# ---- CI checks you can run locally (INF-02/03); need `pip install -r infra/requirements.ci.txt` ----
PY ?= python
FMT_PATHS := services/core/bebshax/demo services/core/bebshax/jobs services/core/bebshax/obs e2e evals/harness \
	services/core/tests/unit/demo services/core/tests/unit/jobs services/core/tests/unit/obs services/core/tests/integration/test_job_queue.py infra
E2E_BASE_URL ?= http://localhost:$(PORT)
E2E_DATABASE_URL ?= postgresql://bebshax:bebshax_dev@localhost:5432/bebshax
EVAL_MODE ?= FAKE

lint: ## ruff lint (whole repo) + format check (Sazid-owned paths)
	ruff check .
	ruff format --check $(FMT_PATHS)

fmt: ## Apply ruff format to Sazid-owned paths
	ruff format $(FMT_PATHS)

typecheck: ## mypy on jobs/obs/demo (blocking in CI)
	cd services/core && mypy --config-file ../../mypy.ini -p bebshax.jobs -p bebshax.obs -p bebshax.demo

imports: ## import-linter module boundaries (04 §2)
	PYTHONPATH=services/core lint-imports

contracts: ## Contract checks: fixture schema + semantic validation (INF-03)
	$(PY) contracts/validate.py

suites: ## EV-04 edge, EV-06 chaos, EV-07 security suites (in-process, FAKE)
	$(PY) -m pytest -c e2e/pytest.ini e2e/edge e2e/chaos e2e/security

check: lint typecheck imports contracts suites ## Everything CI runs without Docker
	PYTHONPATH=services/core $(PY) -m pytest -q services/core/tests/unit

e2e: ## INF-08 backend E2E against the running stack (make up first)
	E2E_BASE_URL=$(E2E_BASE_URL) E2E_DATABASE_URL=$(E2E_DATABASE_URL) $(PY) -m pytest -c e2e/pytest.ini e2e/api

evals-smoke: ## EV-01 eval smoke: 3 golden studies in FAKE, report in evals/reports
	$(PY) evals/harness/run_evals.py --suite smoke

evals: ## EV-01 all golden studies (EVAL_MODE=LIVE needs provider keys)
	$(PY) evals/harness/run_evals.py --suite golden --mode $(EVAL_MODE)

load: ## EV-05: 3 concurrent demo-size FAKE runs (add API_BASE=url for API read p95)
	$(PY) e2e/load/run_load.py $(if $(API_BASE),--api-base $(API_BASE),)

demo-seed: ## INF-09: record the Bangla demo study (FAKE) and build its labelled REPLAY under .demo/
	$(PY) infra/scripts/demo_seed.py

demo-replay: ## INF-09: REPLAY copy of a recording: make demo-replay SOURCE=path.jsonl RUN_ID=run_X
	PYTHONPATH=services/core $(PY) -m bebshax.demo.replay $(SOURCE) --run-id $(RUN_ID) --out .demo/replays/$(RUN_ID).events.jsonl --badge .demo/replays/$(RUN_ID).badge.json
