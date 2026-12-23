# Everything runs in Docker, so the same commands work on Windows (WSL2), Mac and Linux.

RUN_TOOL = docker compose run --rm --build

.PHONY: help up down logs test lint seed eval eval-smoke eval-retrieval rescore redteam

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

# The results file records the exact code version. "-dirty" means uncommitted changes.
EVAL = GIT_SHA=$$(git describe --always --dirty --exclude '*') $(RUN_TOOL) --user "$$(id -u):$$(id -g)" eval
# Or baseline, better-search, better-search-rerank: make eval SYSTEM=baseline
SYSTEM = agent
# Or conversation_v1 (follow-ups and multi-part questions), calculation_v1 or refusal_v1
DATASET = golden_v1

eval: .env ## Run every dev question and save the scores (about 20 minutes, uses your AI key)
	$(EVAL) run --system $(SYSTEM) --dataset $(DATASET)

eval-smoke: .env ## Run a small, fast subset of the questions
	$(EVAL) run --system $(SYSTEM) --smoke

eval-retrieval: .env ## Measure document search alone, one improvement at a time
	$(EVAL) retrieval $(ARGS)

rescore: .env ## Grade saved answers again, with no AI calls: make rescore FILE=<results file name>
	$(EVAL) run --rescore $(FILE)

# This stops with an error on purpose, so nobody mistakes it for a passing run.

redteam: ## Not built yet (milestone 14)
	@echo "make redteam is not built yet. It arrives in milestone 14."; exit 1
