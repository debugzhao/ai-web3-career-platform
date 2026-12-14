import pytest

pytestmark = pytest.mark.db


def test_database_reachable(db):
    assert db.execute("select 1").fetchone() == (1,)


def test_core_tables_exist(db):
    rows = db.execute(
        "select table_name from information_schema.tables where table_schema = 'public'"
    ).fetchall()
    assert {"companies", "jobs", "crawl_runs"} <= {r[0] for r in rows}


def test_legacy_migration_preserves_job_ids_and_source_links(db):
    import uuid
    from pathlib import Path
    from psycopg import sql

    schema = Path("database/schema.sql").read_text()
    legacy = schema.split("-- Company-local ATS ids")[0].replace(
        "CONSTRAINT jobs_company_source_external_uidx UNIQUE (company_id, source, external_job_id)",
        "UNIQUE (source, external_job_id)",
    )
    namespace = "migration_" + uuid.uuid4().hex[:10]
    with db.transaction():
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(namespace)))
        db.execute(sql.SQL("SET LOCAL search_path TO {}, public").format(sql.Identifier(namespace)))
        db.execute(legacy)
        first = db.execute("INSERT INTO companies (slug,name,industry) VALUES ('first','First','AI') RETURNING id").fetchone()[0]
        second = db.execute("INSERT INTO companies (slug,name,industry) VALUES ('second','Second','AI') RETURNING id").fetchone()[0]
        job_id = db.execute("INSERT INTO jobs (company_id,source,external_job_id,title,apply_url) VALUES (%s,'bamboohr','379','Engineer','https://example.com') RETURNING job_id", (first,)).fetchone()[0]
        db.execute("INSERT INTO job_sources (job_id,kind,source,external_id,label) VALUES (%s,'community','hackernews','migration-test','HN')", (job_id,))
        db.execute(schema)
        db.execute(schema)
        assert db.execute("SELECT job_id FROM jobs WHERE company_id = %s", (first,)).fetchone() == (job_id,)
        assert db.execute("SELECT job_id FROM job_sources WHERE external_id = 'migration-test'").fetchone() == (job_id,)
        db.execute("INSERT INTO jobs (company_id,source,external_job_id,title,apply_url) VALUES (%s,'bamboohr','379','Other','https://example.com')", (second,))
        assert db.execute("SELECT count(*) FROM jobs").fetchone()[0] == 2
        db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(namespace)))
