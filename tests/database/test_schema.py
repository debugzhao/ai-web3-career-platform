import pytest

pytestmark = pytest.mark.db


def test_database_reachable(db):
    assert db.execute("select 1").fetchone() == (1,)


def test_core_tables_exist(db):
    rows = db.execute(
        "select table_name from information_schema.tables where table_schema = 'public'"
    ).fetchall()
    assert {"companies", "jobs", "crawl_runs"} <= {r[0] for r in rows}
