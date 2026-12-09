-- Verifies M0-BASE-01 acceptance 3 and 4. Raises an exception (non-zero exit) on any unexpected result.
-- Run: uv run python -m database.run_sql tests/sql/unique_and_readonly_check.sql

DO $$
DECLARE
    cid uuid;
    ok boolean := false;
BEGIN
    INSERT INTO companies (slug, name, industry, ats, ats_slug)
    VALUES ('__check__', 'Check Co', 'AI', 'greenhouse', '__check__')
    RETURNING id INTO cid;

    INSERT INTO jobs (company_id, source, external_job_id, title, apply_url)
    VALUES (cid, 'greenhouse', '__dup__', 'Dup', 'https://example.com/1');
    BEGIN
        INSERT INTO jobs (company_id, source, external_job_id, title, apply_url)
        VALUES (cid, 'greenhouse', '__dup__', 'Dup again', 'https://example.com/2');
    EXCEPTION WHEN unique_violation THEN
        ok := true;
    END;

    DELETE FROM jobs WHERE company_id = cid;
    DELETE FROM companies WHERE id = cid;

    IF NOT ok THEN
        RAISE EXCEPTION 'expected unique_violation on (source, external_job_id)';
    END IF;
    RAISE NOTICE 'unique constraint check passed';
END
$$;

DO $$
DECLARE
    ok boolean := false;
BEGIN
    EXECUTE 'SET ROLE career_readonly';
    PERFORM count(*) FROM jobs;   -- SELECT must succeed
    BEGIN
        INSERT INTO companies (slug, name, industry, ats, ats_slug)
        VALUES ('__ro__', 'RO', 'AI', 'greenhouse', '__ro__');
    EXCEPTION WHEN insufficient_privilege THEN
        ok := true;
    END;
    EXECUTE 'RESET ROLE';

    IF NOT ok THEN
        RAISE EXCEPTION 'career_readonly was able to INSERT';
    END IF;
    RAISE NOTICE 'read-only role check passed';
END
$$;
