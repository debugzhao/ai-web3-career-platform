# Load local overrides from .env when present (never committed).
-include .env
export

DATABASE_URL ?= postgresql://career:career@localhost:5432/career
DATABASE_URL_READONLY ?= postgresql://career_readonly:career_readonly@localhost:5432/career
export DATABASE_URL DATABASE_URL_READONLY

.PHONY: db-up db-down migrate test collect web-dev sql

db-up:  ## Start local PostgreSQL and wait until healthy
	docker compose up -d --wait db

db-down:
	docker compose down

migrate:  ## Apply database/schema.sql (idempotent)
	uv run python -m database.migrate

test:  ## Run all Python tests (needs `make db-up migrate` for db-marked tests)
	uv run pytest -q

sql:  ## Run a SQL file: make sql FILE=path/to/file.sql
	uv run python -m database.run_sql $(FILE)

collect:  ## Full sync of all enabled companies
	@echo "collect: not implemented yet (M0-ETL-01)"

web-dev:  ## Start the Next.js dev server
	@echo "web-dev: not implemented yet (M0-WEB-01)"
