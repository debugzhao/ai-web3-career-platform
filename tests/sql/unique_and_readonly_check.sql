-- Verifies M0-BASE-01 acceptance 3 and 4. Raises an exception (non-zero exit) on any unexpected result.
-- Run: make sql FILE=tests/sql/unique_and_readonly_check.sql

-- Acceptance 3: (company_id, source, external_job_id) is unique.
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
        RAISE EXCEPTION 'expected unique_violation on (company_id, source, external_job_id)';
    END IF;
    RAISE NOTICE 'unique constraint check passed';
END
$$;

-- Acceptance 4: career_readonly can SELECT but not modify any table.
DO $$
DECLARE
    t text;
    priv text;
    ok boolean;
BEGIN
    FOREACH t IN ARRAY ARRAY['companies', 'jobs', 'crawl_runs'] LOOP
        IF NOT has_table_privilege('career_readonly', t, 'SELECT') THEN
            RAISE EXCEPTION 'career_readonly lacks SELECT on %', t;
        END IF;
        FOREACH priv IN ARRAY ARRAY['INSERT', 'UPDATE', 'DELETE', 'TRUNCATE'] LOOP
            IF has_table_privilege('career_readonly', t, priv) THEN
                RAISE EXCEPTION 'career_readonly has % on %', priv, t;
            END IF;
        END LOOP;
    END LOOP;
    IF has_schema_privilege('career_readonly', 'public', 'CREATE') THEN
        RAISE EXCEPTION 'career_readonly can CREATE in schema public';
    END IF;

    -- Exercise the role for real too, on the table the website reads. Managed databases
    -- (e.g. Neon) do not let the owner SET ROLE to a non-member role; there the privilege
    -- checks above still apply and a real login as career_readonly must be tested separately.
    IF pg_has_role(current_user, 'career_readonly', 'SET') THEN
        EXECUTE 'SET ROLE career_readonly';
        PERFORM count(*) FROM jobs;
        ok := false;
        BEGIN
            INSERT INTO jobs (company_id, source, external_job_id, title, apply_url)
            VALUES (gen_random_uuid(), '__ro__', '__ro__', 'RO', 'https://example.com');
        EXCEPTION WHEN insufficient_privilege THEN
            ok := true;
        END;
        EXECUTE 'RESET ROLE';
        IF NOT ok THEN
            RAISE EXCEPTION 'career_readonly was able to INSERT INTO jobs';
        END IF;
    ELSE
        RAISE NOTICE 'skipped SET ROLE test: % is not a member of career_readonly', current_user;
    END IF;
    RAISE NOTICE 'read-only role check passed';
END
$$;
