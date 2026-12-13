SHELL := /usr/bin/env bash
.DEFAULT_GOAL := help

COMPOSE := docker compose
PORT ?= 8000

.PHONY: help env up down logs ps readyz test test-integration reset-db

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
