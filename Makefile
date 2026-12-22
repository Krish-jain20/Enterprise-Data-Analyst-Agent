# Everything runs in Docker, so the same commands work on Windows (WSL2), Mac and Linux.

RUN_TOOL = docker compose run --rm --build

.PHONY: help up down logs test lint seed eval eval-smoke redteam

help: ## Show this list
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "make %-12s %s\n", $$1, $$2}'

# Runs only when .env is missing, so it never overwrites your settings.
.env:
	cp .env.example .env

up: .env ## Start everything and wait until it is healthy
	docker compose up --detach --build --wait
	@echo "Web page:   http://$$(docker compose port frontend 3000)"
	@echo "API health: http://$$(docker compose port backend 8000)/health"

down: .env ## Stop everything (your data is kept)
	docker compose down

logs: .env ## Follow the logs. Press Ctrl+C to stop
	docker compose logs --follow

test: .env ## Run the tests against real databases
	$(RUN_TOOL) backend-test

lint: .env ## Check code style and types: ruff, mypy, eslint, tsc
	$(RUN_TOOL) --no-deps backend-test sh -c "ruff check . && ruff format --check . && mypy"
	$(RUN_TOOL) --no-deps frontend-lint sh -c "npm run lint && npm run typecheck"

# --user makes the files it writes in data/ belong to you, not to Docker's admin user.
seed: .env ## Load the Olist data and create the synthetic refunds and documents
	$(RUN_TOOL) --user "$$(id -u):$$(id -g)" seed

# These stop with an error on purpose, so nobody mistakes them for a passing run.

eval: ## Not built yet (milestone 2)
	@echo "make eval is not built yet. It arrives in milestone 2."; exit 1

eval-smoke: ## Not built yet (milestone 2)
	@echo "make eval-smoke is not built yet. It arrives in milestone 2."; exit 1

redteam: ## Not built yet (milestone 14)
	@echo "make redteam is not built yet. It arrives in milestone 14."; exit 1
