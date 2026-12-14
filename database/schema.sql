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
    CONSTRAINT jobs_company_source_external_uidx UNIQUE (company_id, source, external_job_id)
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

-- ---------------------------------------------------------------------------
-- Enrichment and community sources (§7.1, §7.2, §8, §9). All changes are additive.
-- ---------------------------------------------------------------------------

-- Community-only companies (seen on Hacker News etc., not in configs/companies.yaml) have no ATS.
ALTER TABLE companies ALTER COLUMN ats DROP NOT NULL;
ALTER TABLE companies ALTER COLUMN ats_slug DROP NOT NULL;

-- Rule-based fields derived by pipelines/enrich.py from title, location and JD.
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS description_text text;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS job_category text;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS seniority text;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS visa_sponsorship text NOT NULL DEFAULT 'unknown';
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS remote_scope text;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS skills text[] NOT NULL DEFAULT '{}';
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS enriched_at timestamptz;

ALTER TABLE jobs DROP CONSTRAINT IF EXISTS jobs_visa_sponsorship_check;
ALTER TABLE jobs ADD CONSTRAINT jobs_visa_sponsorship_check CHECK (visa_sponsorship IN ('yes', 'no', 'unknown'));

-- 'unverified': only seen on a third-party source, no official posting found yet (§9).
ALTER TABLE jobs DROP CONSTRAINT IF EXISTS jobs_status_check;
ALTER TABLE jobs ADD CONSTRAINT jobs_status_check CHECK (status IN ('open', 'closed', 'unverified'));

CREATE INDEX IF NOT EXISTS jobs_category_idx ON jobs (job_category);
CREATE INDEX IF NOT EXISTS jobs_seniority_idx ON jobs (seniority);

-- Extra sightings of a job beyond its own source (dedupe keeps every source, §8).
-- A community post that matches an official job is linked here instead of creating a duplicate.
CREATE TABLE IF NOT EXISTS job_sources (
    id             bigserial PRIMARY KEY,
    job_id         uuid NOT NULL REFERENCES jobs (job_id) ON DELETE CASCADE,
    kind           text NOT NULL CHECK (kind IN ('official', 'platform', 'community')),
    source         text NOT NULL,
    external_id    text NOT NULL,
    label          text NOT NULL,
    url            text,
    first_seen_at  timestamptz NOT NULL DEFAULT now(),
    last_seen_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (source, external_id)
);

CREATE INDEX IF NOT EXISTS job_sources_job_idx ON job_sources (job_id);

-- ---------------------------------------------------------------------------
-- More ATS sources and country filtering. All changes are additive.
-- ---------------------------------------------------------------------------

ALTER TABLE companies DROP CONSTRAINT IF EXISTS companies_ats_check;
ALTER TABLE companies ADD CONSTRAINT companies_ats_check
    CHECK (ats IN ('greenhouse', 'lever', 'ashby', 'recruitee', 'workable', 'personio', 'teamtailor', 'bamboohr', 'workday'));

-- ISO 3166-1 alpha-2 codes of every place a posting names (pipelines/geo.py); empty when unknown.
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS countries text[] NOT NULL DEFAULT '{}';
CREATE INDEX IF NOT EXISTS jobs_countries_idx ON jobs USING gin (countries);

-- ---------------------------------------------------------------------------
-- Startup discovery (workers/discover.py) and platform sources. All changes are additive.
-- ---------------------------------------------------------------------------

-- Headcount and stage from startup directories; how the company was found. NULL for the curated list.
ALTER TABLE companies ADD COLUMN IF NOT EXISTS team_size integer;
ALTER TABLE companies ADD COLUMN IF NOT EXISTS stage text;
ALTER TABLE companies ADD COLUMN IF NOT EXISTS discovered_via text;
CREATE INDEX IF NOT EXISTS companies_team_size_idx ON companies (team_size);

-- ---------------------------------------------------------------------------
-- Retention (pipelines/retention.py). All changes are additive.
-- ---------------------------------------------------------------------------

-- When a closed job's heavy columns (description, description_text, raw) were cleared. The row keeps title,
-- company, category, skills, salary and dates for trend analysis. Cleared again if the job closes again later.
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS archived_at timestamptz;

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
GRANT SELECT ON companies, jobs, crawl_runs, job_sources TO career_readonly;

-- Company-local ATS ids must never transfer a posting to another company.
-- Existing job UUIDs and job_sources links are preserved by this migration.
ALTER TABLE jobs DROP CONSTRAINT IF EXISTS jobs_source_external_job_id_key;
CREATE UNIQUE INDEX IF NOT EXISTS jobs_company_source_external_uidx
    ON jobs (company_id, source, external_job_id);
-- Platform/community ids are global and can move between company name resolutions.
CREATE UNIQUE INDEX IF NOT EXISTS jobs_third_party_external_uidx
    ON jobs (source, external_job_id) WHERE source IN ('hackernews', 'web3career');

ALTER TABLE crawl_runs ADD COLUMN IF NOT EXISTS is_full_sync boolean NOT NULL DEFAULT false;
CREATE INDEX IF NOT EXISTS crawl_runs_company_latest_idx ON crawl_runs (company_id, started_at DESC);
CREATE INDEX IF NOT EXISTS crawl_runs_company_success_idx ON crawl_runs (company_id, finished_at DESC)
    WHERE status = 'succeeded' AND is_full_sync;
CREATE INDEX IF NOT EXISTS jobs_company_open_idx ON jobs (company_id) WHERE status = 'open';

CREATE TABLE IF NOT EXISTS sync_batches (
    id bigserial PRIMARY KEY,
    started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    status text NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'succeeded', 'failed')),
    expected integer NOT NULL,
    succeeded integer NOT NULL DEFAULT 0,
    failed integer NOT NULL DEFAULT 0,
    partial integer NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS sync_batches_started_idx ON sync_batches (started_at DESC);
GRANT SELECT ON sync_batches TO career_readonly;
