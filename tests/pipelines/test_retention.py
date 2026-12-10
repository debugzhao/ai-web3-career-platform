"""Retention rules for closed jobs (pipelines/retention.py).

apply_retention() works on the whole table, so every test runs in one transaction that the fixture rolls back:
real rows in the local database are never changed.
"""

from datetime import timedelta

import pytest

from collectors.core.base import FetchResult, NormalizedJob
from pipelines.enrich import backfill
from pipelines.load import apply_result, upsert_companies
from pipelines.retention import apply_retention
from tests.pipelines.test_load import T0, _company, conn  # noqa: F401  (conn is a fixture)

pytestmark = pytest.mark.db

DESCRIPTION = "<p>You write Go and Rust services on Kubernetes.</p>"


def _setup(conn):
    company = _company(conn)
    return upsert_companies(conn, [company])[company.slug]


def _job(ext_id: str) -> NormalizedJob:
    return NormalizedJob(
        source="greenhouse", external_job_id=ext_id, title="Backend Engineer", apply_url=f"https://x/{ext_id}",
        description=DESCRIPTION, raw={"id": ext_id},
    )


def _load(conn, cid, *ids, at):
    jobs = [_job(i) for i in ids]
    return apply_result(conn, cid, "greenhouse", FetchResult(jobs=jobs, succeeded=True, is_full_sync=True), at)


def _closed_at(conn, cid, ext_id, at):
    """Open the job, then make it miss two full syncs so it closes at `at`."""
    _load(conn, cid, ext_id, at=at - timedelta(hours=12))
    _load(conn, cid, at=at - timedelta(hours=6))
    _load(conn, cid, at=at)


def _row(conn, cid, ext_id):
    return conn.execute(
        """SELECT status, description, description_text, raw, archived_at, updated_at, title, skills, job_category
           FROM jobs WHERE company_id = %s AND external_job_id = %s""",
        (cid, ext_id),
    ).fetchone()


def test_closed_job_is_slimmed_after_30_days_and_keeps_its_summary(conn):
    cid = _setup(conn)
    _closed_at(conn, cid, "a", T0)
    before = _row(conn, cid, "a")
    assert before[0] == "closed" and before[1] and before[2] and before[3]

    now = T0 + timedelta(days=31)
    apply_retention(conn, now)

    status, description, text, raw, archived_at, updated_at, title, skills, category = _row(conn, cid, "a")
    assert (description, text, raw) == (None, None, None)
    assert archived_at == now
    # The closing time and the slim summary are kept.
    assert updated_at == before[5]
    assert (status, title, category) == ("closed", "Backend Engineer", before[8])
    assert skills == before[7] and "Go" in skills


def test_recently_closed_job_is_kept_whole(conn):
    cid = _setup(conn)
    _closed_at(conn, cid, "a", T0)
    apply_retention(conn, T0 + timedelta(days=29))
    assert _row(conn, cid, "a")[1] == DESCRIPTION


def test_open_and_unverified_jobs_are_never_touched_however_old(conn):
    cid = _setup(conn)
    _load(conn, cid, "open", "unv", at=T0)
    conn.execute(
        "UPDATE jobs SET status = 'unverified' WHERE company_id = %s AND external_job_id = 'unv'", (cid,)
    )
    apply_retention(conn, T0 + timedelta(days=800))
    for ext_id in ("open", "unv"):
        assert _row(conn, cid, ext_id)[1] == DESCRIPTION


def test_job_closed_over_a_year_is_deleted_with_its_sources(conn):
    cid = _setup(conn)
    _closed_at(conn, cid, "a", T0)
    job_id = conn.execute("SELECT job_id FROM jobs WHERE company_id = %s", (cid,)).fetchone()[0]
    conn.execute(
        "INSERT INTO job_sources (job_id, kind, source, external_id, label) VALUES (%s, 'community', 'hackernews', %s, 'HN')",
        (job_id, f"{conn.prefix}-hn"),
    )

    stats = apply_retention(conn, T0 + timedelta(days=366))

    assert stats.deleted >= 1
    assert _row(conn, cid, "a") is None
    assert conn.execute("SELECT count(*) FROM job_sources WHERE job_id = %s", (job_id,)).fetchone()[0] == 0


def test_retention_is_idempotent(conn):
    cid = _setup(conn)
    _closed_at(conn, cid, "a", T0)
    now = T0 + timedelta(days=31)
    apply_retention(conn, now)
    archived_at = _row(conn, cid, "a")[4]
    apply_retention(conn, now + timedelta(days=1))
    assert _row(conn, cid, "a")[4] == archived_at


def test_dry_run_counts_without_changing_anything(conn):
    cid = _setup(conn)
    _closed_at(conn, cid, "a", T0)
    stats = apply_retention(conn, T0 + timedelta(days=31), dry_run=True)
    assert stats.slimmed >= 1
    assert _row(conn, cid, "a")[1] == DESCRIPTION


def test_slimmed_job_that_reappears_is_restored_and_slimmed_again_after_closing_again(conn):
    cid = _setup(conn)
    _closed_at(conn, cid, "a", T0)
    apply_retention(conn, T0 + timedelta(days=31))

    # Reappears on the ATS: the upsert writes the JD back and reopens it.
    _load(conn, cid, "a", at=T0 + timedelta(days=40))
    status, description, text, raw, *_ = _row(conn, cid, "a")
    assert (status, description) == ("open", DESCRIPTION) and text and raw

    # Closes again, then ages past the slim window once more.
    second_close = T0 + timedelta(days=50)
    _load(conn, cid, at=second_close - timedelta(hours=6))
    _load(conn, cid, at=second_close)
    apply_retention(conn, second_close + timedelta(days=31))
    assert _row(conn, cid, "a")[1:4] == (None, None, None)


def test_enrich_backfill_skips_slimmed_jobs(conn):
    cid = _setup(conn)
    _closed_at(conn, cid, "a", T0)
    _load(conn, cid, "b", at=T0)
    skills = _row(conn, cid, "a")[7]
    # backfill() commits, so slim only this test's row by hand instead of running apply_retention on the
    # whole table: a global run here would be committed into the local database.
    conn.execute(
        """UPDATE jobs SET description = NULL, description_text = NULL, raw = NULL, archived_at = %s
           WHERE company_id = %s AND external_job_id = 'a'""",
        (T0 + timedelta(days=31), cid),
    )
    # Mark both as never enriched; only the job that still has its JD may be re-derived.
    conn.execute("UPDATE jobs SET enriched_at = NULL WHERE company_id = %s", (cid,))
    conn.execute("UPDATE jobs SET skills = '{}' WHERE company_id = %s AND external_job_id = 'b'", (cid,))

    backfill(conn, only_missing=True, log=lambda *_: None)

    assert _row(conn, cid, "a")[7] == skills
    assert "Go" in _row(conn, cid, "b")[7]
