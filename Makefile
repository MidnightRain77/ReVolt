# ReVolt developer entry points (see CLAUDE.md §15).
#
#   make up     start the local stack (postgres, redis, redpanda) and wait for health
#   make test   run every Python test in the workspace
#   make lint   ruff + black --check + mypy
#
SHELL := /bin/bash

# uv's installer drops its binaries in ~/.local/bin, which is not on PATH in every
# shell (make's recipes included), so resolve them explicitly.
UV ?= $(or $(shell command -v uv 2>/dev/null),$(wildcard $(HOME)/.local/bin/uv),uv)

COMPOSE := docker compose -f infra/docker-compose.yml --env-file .env
N ?= 5000
SEED ?= 42

.DEFAULT_GOAL := help
.PHONY: help up down logs ps test lint fmt seed reset eval train

help: ## Show available targets
	@grep -hE '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  %-8s %s\n", $$1, $$2}'

.env:
	cp .env.example .env
	@echo "Created .env from .env.example — replace the placeholder secrets."

up: .env ## Start postgres, redis and redpanda and wait until healthy
	$(COMPOSE) up -d --wait --wait-timeout 180
	$(COMPOSE) ps

down: ## Stop the stack (keeps named volumes)
	$(COMPOSE) down

logs: ## Follow logs of the stack
	$(COMPOSE) logs -f --tail=100

ps: ## Show container status and health
	$(COMPOSE) ps

test: ## Run all Python tests (workspace members)
	$(UV) run pytest

lint: ## Lint, format-check and type-check Python
	$(UV) run ruff check .
	$(UV) run black --check .
	$(UV) run mypy

fmt: ## Auto-fix lint issues and format Python
	$(UV) run ruff check --fix .
	$(UV) run black .

seed: ## Generate the synthetic fleet (N, SEED) and the four demo cars
	$(UV) run python -m simulator.generate_fleet --n $(N) --seed $(SEED)
	$(UV) run python -m simulator.demo

train: ## Train the ML artefacts (residual + quantiles, cohort refs, k) into ml-service/artifacts/
	cd ml-service && $(UV) run --group train python -m training.pipeline

reset: ## TODO (Phase 1): wipe generated data and volumes, then re-create
	@echo "reset: not implemented yet — Phase 1 (drop volumes pgdata/redisdata/redpandadata)."

eval: ## TODO (Phase 6): run the evaluation report
	@echo "eval: not implemented yet — runs eval/run_eval.py in Phase 6."
