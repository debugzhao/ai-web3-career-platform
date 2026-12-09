-- M0 schema: a subset of technical-design.md §10, column names follow §7.1.
-- Idempotent: safe to run repeatedly. MVP replaces this with Alembic migrations.

CREATE TABLE IF NOT EXISTS companies (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug          text NOT NULL UNIQUE,
    name          text NOT NULL,
    industry      text NOT NULL CHECK (industry IN ('AI', 'Web3')),
    sub_industry  text,
    website       text,
    ats           text NOT NULL CHECK (ats IN ('greenhouse', 'lever', 'ashby')),
    ats_slug      text NOT NULL,
    enabled       boolean NOT NULL DEFAULT true,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (ats, ats_slug)
);

CREATE TABLE IF NOT EXISTS jobs (
    job_id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id       uuid NOT NULL REFERENCES companies (id),
    source           text NOT NULL,
    external_job_id  text NOT NULL,
    title            text NOT NULL,
    department       text,
    country          text,
    city             text,
    location_raw     text,
    work_mode        text NOT NULL DEFAULT 'unknown'
                     CHECK (work_mode IN ('remote', 'hybrid', 'onsite', 'unknown')),
    employment_type  text,
    salary_min       numeric,
    salary_max       numeric,
    currency         text,
    salary_period    text,
    description      text,
    apply_url        text NOT NULL,
    -- Original publish time from the source; NULL when unknown. Never backfilled with first_seen_at (§7.1).
    published_at     timestamptz,
    first_seen_at    timestamptz NOT NULL DEFAULT now(),
    last_seen_at     timestamptz NOT NULL DEFAULT now(),
    status           text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
    -- Consecutive successful full syncs in which the job was absent; closed at 2 (§9).
    missing_count    integer NOT NULL DEFAULT 0,
    raw              jsonb,
    updated_at       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (source, external_job_id)
);

CREATE INDEX IF NOT EXISTS jobs_status_published_idx ON jobs (status, published_at DESC NULLS LAST);
CREATE INDEX IF NOT EXISTS jobs_company_idx ON jobs (company_id);

CREATE TABLE IF NOT EXISTS crawl_runs (
    id           bigserial PRIMARY KEY,
    company_id   uuid REFERENCES companies (id),
    source       text NOT NULL,
    started_at   timestamptz NOT NULL DEFAULT now(),
    finished_at  timestamptz,
    status       text NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'succeeded', 'failed')),
    jobs_count   integer,
    error        text
);

CREATE INDEX IF NOT EXISTS crawl_runs_started_idx ON crawl_runs (started_at DESC);

-- Read-only role for the website. The password is set by database/migrate.py.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'career_readonly') THEN
        CREATE ROLE career_readonly LOGIN;
    END IF;
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO career_readonly', current_database());
END
$$;

GRANT USAGE ON SCHEMA public TO career_readonly;
GRANT SELECT ON companies, jobs, crawl_runs TO career_readonly;
