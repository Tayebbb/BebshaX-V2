SHELL := /usr/bin/env bash
.DEFAULT_GOAL := help

COMPOSE := docker compose
API_PORT ?= 8000

.PHONY: help env up up-local-llm down reset logs ps readyz test seed

help: ## Show available targets
	@grep -E '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-16s %s\n", $$1, $$2}'

env: ## Create .env from .env.example if missing
	@if [ ! -f .env ]; then cp .env.example .env && echo "Created .env from .env.example"; fi

up: env ## Build and start Postgres 16+pgvector, api, and worker, then wait for /readyz
	$(COMPOSE) up -d --build
	@$(MAKE) readyz

up-local-llm: env ## Start stack with the optional local Ollama profile
	$(COMPOSE) --profile local-llm up -d --build
	@$(MAKE) readyz

down: ## Stop all containers
	$(COMPOSE) --profile local-llm down

reset: ## Stop all containers and wipe local Postgres/Ollama volumes
	$(COMPOSE) --profile local-llm down -v

logs: ## Tail logs from all running services
	$(COMPOSE) logs -f

ps: ## Show container status
	$(COMPOSE) ps

readyz: ## Poll /readyz until the API reports ready (up to 60s)
	@echo "Waiting for http://localhost:$(API_PORT)/readyz ..."
	@for i in $$(seq 1 30); do \
		if curl -fsS http://localhost:$(API_PORT)/readyz >/dev/null 2>&1; then \
			echo ""; \
			curl -sS http://localhost:$(API_PORT)/readyz; \
			echo ""; \
			exit 0; \
		fi; \
		sleep 2; \
	done; \
	echo "Timed out waiting for /readyz"; \
	curl -sS http://localhost:$(API_PORT)/readyz || true; \
	echo ""; \
	exit 1

test: ## Run core unit tests inside the core container image
	$(COMPOSE) run --rm --no-deps -v "$(CURDIR):/app:ro" api pytest -o cache_dir=/tmp/pytest_cache services/core/tests/unit

seed: ## Verify DB connectivity (demo seed hook; full seed lands in INF-09)
	$(COMPOSE) exec -T postgres psql -U $${POSTGRES_USER:-bebshax} -d $${POSTGRES_DB:-bebshax} -c "SELECT current_database(), extversion AS pgvector FROM pg_extension WHERE extname = 'vector';"
