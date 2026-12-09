# Values come from the environment; these defaults target the local Docker database.
# .env is deliberately NOT auto-loaded: it would silently override a DATABASE_URL
# passed on the command line (e.g. when migrating a hosted database).
# To use it: set -a; source .env; set +a
DATABASE_URL ?= postgresql://career:career@localhost:5432/career
DATABASE_URL_READONLY ?= postgresql://career_readonly:career_readonly@localhost:5432/career
export DATABASE_URL DATABASE_URL_READONLY

.PHONY: db-up db-down migrate test collect collect-community enrich sql seed-dev web-install web-dev web-build web-e2e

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

collect:  ## Full sync of all enabled companies in configs/companies.yaml
	uv run python -m workers.sync --all

collect-community:  ## Sync Hacker News "Who is hiring?" posts (unverified / extra sources)
	uv run python -m workers.community

enrich:  ## Derive category, seniority, visa, remote scope, skills for rows not yet enriched (ALL=1 for every row)
	uv run python -m pipelines.enrich $(if $(ALL),--all,)

seed-dev:  ## Load fake dev companies/jobs (idempotent, only touches `dev-` slugs)
	uv run python -m database.run_sql database/seed_dev.sql

web-install:  ## Install web dependencies
	pnpm --dir apps/web install --frozen-lockfile

web-dev:  ## Start the Next.js dev server on :3000 (reads DATABASE_URL_READONLY)
	@test -d apps/web/node_modules || pnpm --dir apps/web install --frozen-lockfile
	pnpm --dir apps/web dev

web-build:  ## Production build of the website
	pnpm --dir apps/web build

web-e2e:  ## Run Playwright e2e tests against $$WEB_URL (default http://localhost:3000)
	pnpm --dir apps/web exec playwright test
