# AI & Web3 Career Platform

Aggregates AI and Web3 job postings from official company ATS job boards (Greenhouse, Lever, Ashby, Recruitee, Workable, Personio, Teamtailor, BambooHR, Workday) into one searchable site.

- **Live site**: https://ai-web3-career-platform.vercel.app/ (health: `/api/health`)
- **Hosting**: website on Vercel, database on Neon Postgres, job sync every 6 hours on GitHub Actions — see [docs/deploy-m0.md](docs/deploy-m0.md)

- Design: [technical-design.md](technical-design.md)
- Execution plans: [M0 one-day launch](docs/harness/m0-one-day-launch.md) · [4-week MVP](docs/harness/mvp-4-weeks.md)

## Local setup

Requirements: Docker, [uv](https://docs.astral.sh/uv/), Node.js 20+ and pnpm.

```bash
make db-up                  # start PostgreSQL 16 in Docker
make migrate                # apply database/schema.sql (idempotent)
make test                   # run Python tests
```

| Command | What it does |
|---|---|
| `make db-up` / `make db-down` | Start / stop the local database |
| `make migrate` | Create tables and the `career_readonly` role |
| `make test` | Run all Python tests |
| `make sql FILE=<file>` | Run a SQL file against `DATABASE_URL` |
| `make collect` | Sync jobs for every enabled company |
| `make collect-community` | Sync Hacker News "Who is hiring?" posts (unverified jobs and extra sources) |
| `make enrich` | Derive category, seniority, visa, remote scope and skills for new rows (`ALL=1` re-runs every row) |
| `make web-dev` | Start the website on http://localhost:3000 |

The Makefile defaults to the local Docker database. To target another database, pass `DATABASE_URL=... make migrate` or load a file with `set -a; source .env; set +a`; `.env` is never auto-loaded.

No local `psql`? Use `scripts/dev/psql "$DATABASE_URL" -c '...'`, which falls back to the client inside the database container.
