"""Lifecycle and idempotency tests for pipelines.load and workers.sync (M0-ETL-01)."""

import uuid
from datetime import datetime, timedelta, timezone

import psycopg
import pytest

from collectors.core.base import FetchResult, NormalizedJob, SourceConfig
from pipelines.load import CompanyEntry, apply_result, upsert_companies
from workers.sync import load_companies, sync_companies

pytestmark = pytest.mark.db

T0 = datetime(2026, 12, 9, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def conn(database_url):
    """Non-autocommit connection; every row created by a test is removed afterwards."""
    prefix = f"t-{uuid.uuid4().hex[:8]}"
    try:
        c = psycopg.connect(database_url, connect_timeout=3)
    except psycopg.OperationalError as exc:
        pytest.fail(f"database not reachable, run `make db-up && make migrate`: {exc}")
    c.prefix = prefix
    yield c
    c.rollback()
    c.execute(
        "DELETE FROM crawl_runs WHERE company_id IN (SELECT id FROM companies WHERE slug LIKE %s)", (prefix + "%",)
    )
    c.execute("DELETE FROM jobs WHERE company_id IN (SELECT id FROM companies WHERE slug LIKE %s)", (prefix + "%",))
    c.execute("DELETE FROM companies WHERE slug LIKE %s", (prefix + "%",))
    c.commit()
    c.close()


def _company(conn, name="acme", industry="Web3", ats="greenhouse", enabled=True) -> CompanyEntry:
    slug = f"{conn.prefix}-{name}"
    return CompanyEntry(slug=slug, name=name.title(), industry=industry, ats=ats, ats_slug=slug,
                        sub_industry="DeFi", enabled=enabled)


def _job(ext_id: str, title: str = "Engineer", source: str = "greenhouse") -> NormalizedJob:
    return NormalizedJob(source=source, external_job_id=ext_id, title=title, apply_url=f"https://x/{ext_id}")


def _full(*ids: str, source: str = "greenhouse") -> FetchResult:
    return FetchResult(jobs=[_job(i, source=source) for i in ids], succeeded=True, is_full_sync=True)


def _state(conn, company_id, ext_id):
    return conn.execute(
        "SELECT status, missing_count, first_seen_at, last_seen_at FROM jobs "
        "WHERE company_id = %s AND external_job_id = %s",
        (company_id, ext_id),
    ).fetchone()


def _count(conn, company_id):
    return conn.execute("SELECT count(*) FROM jobs WHERE company_id = %s", (company_id,)).fetchone()[0]


def _setup(conn, **kw):
    company = _company(conn, **kw)
    cid = upsert_companies(conn, [company])[company.slug]
    return company, cid


def test_loading_same_batch_twice_is_idempotent(conn):
    _, cid = _setup(conn)
    s1 = apply_result(conn, cid, "greenhouse", _full("a", "b"), T0)
    s2 = apply_result(conn, cid, "greenhouse", _full("a", "b"), T0 + timedelta(hours=6))

    assert (s1.new, s2.new, s2.updated) == (2, 0, 2)
    assert _count(conn, cid) == 2
    status, missing, first_seen, last_seen = _state(conn, cid, "a")
    assert first_seen == T0 and last_seen == T0 + timedelta(hours=6)


def test_job_closes_after_two_consecutive_full_sync_misses(conn):
    _, cid = _setup(conn)
    apply_result(conn, cid, "greenhouse", _full("a", "b"), T0)

    apply_result(conn, cid, "greenhouse", _full("b"), T0 + timedelta(hours=6))
    assert _state(conn, cid, "a")[:2] == ("open", 1)

    stats = apply_result(conn, cid, "greenhouse", _full("b"), T0 + timedelta(hours=12))
    assert _state(conn, cid, "a")[:2] == ("closed", 2)
    assert stats.closed == 1


def test_seen_again_resets_missing_count(conn):
    _, cid = _setup(conn)
    apply_result(conn, cid, "greenhouse", _full("a"), T0)
    apply_result(conn, cid, "greenhouse", _full(), T0 + timedelta(hours=6))
    apply_result(conn, cid, "greenhouse", _full("a"), T0 + timedelta(hours=12))
    apply_result(conn, cid, "greenhouse", _full(), T0 + timedelta(hours=18))
    # Misses were not consecutive, so the job stays open.
    assert _state(conn, cid, "a")[:2] == ("open", 1)


def test_closed_job_reopens_and_keeps_first_seen(conn):
    _, cid = _setup(conn)
    apply_result(conn, cid, "greenhouse", _full("a"), T0)
    apply_result(conn, cid, "greenhouse", _full(), T0 + timedelta(hours=6))
    apply_result(conn, cid, "greenhouse", _full(), T0 + timedelta(hours=12))
    assert _state(conn, cid, "a")[0] == "closed"

    stats = apply_result(conn, cid, "greenhouse", _full("a"), T0 + timedelta(hours=18))
    status, missing, first_seen, _ = _state(conn, cid, "a")
    assert (status, missing, first_seen, stats.reopened) == ("open", 0, T0, 1)


def test_jobs_left_on_the_old_ats_close_after_the_company_switches(conn):
    _, cid = _setup(conn)
    apply_result(conn, cid, "greenhouse", _full("old-1", "old-2"), T0)

    # The directory now points at Ashby: the Greenhouse board is never fetched again.
    apply_result(conn, cid, "ashby", _full("new-1", source="ashby"), T0 + timedelta(hours=6))
    assert _state(conn, cid, "old-1")[:2] == ("open", 1)

    stats = apply_result(conn, cid, "ashby", _full("new-1", source="ashby"), T0 + timedelta(hours=12))
    assert _state(conn, cid, "old-1")[:2] == ("closed", 2)
    assert _state(conn, cid, "old-2")[:2] == ("closed", 2)
    assert _state(conn, cid, "new-1")[:2] == ("open", 0)
    assert stats.closed == 2


def test_switch_does_not_touch_community_jobs_or_other_companies(conn):
    _, cid = _setup(conn)
    _, other = _setup(conn, name="other")
    apply_result(conn, other, "greenhouse", _full("theirs"), T0)
    conn.execute(
        "INSERT INTO jobs (company_id, source, external_job_id, title, apply_url, status) "
        "VALUES (%s, 'hackernews', %s, 'Engineer', 'https://x/hn', 'open')",
        (cid, f"{conn.prefix}-hn"),
    )

    for hours in (0, 6, 12):
        apply_result(conn, cid, "ashby", _full("new-1", source="ashby"), T0 + timedelta(hours=hours))

    assert _state(conn, cid, f"{conn.prefix}-hn")[:2] == ("open", 0)
    assert _state(conn, other, "theirs")[:2] == ("open", 0)


def test_partial_or_failed_sync_on_the_new_ats_keeps_old_jobs_open(conn):
    _, cid = _setup(conn)
    apply_result(conn, cid, "greenhouse", _full("old-1"), T0)
    partial = FetchResult(jobs=[_job("new-1", source="ashby")], succeeded=True, is_full_sync=False)

    for hours in (6, 12):
        apply_result(conn, cid, "ashby", partial, T0 + timedelta(hours=hours))
        apply_result(conn, cid, "ashby", FetchResult.failure("HTTP 503", 503), T0 + timedelta(hours=hours))

    assert _state(conn, cid, "old-1")[:2] == ("open", 0)


def test_loader_stores_countries_and_refined_work_mode(conn):
    _, cid = _setup(conn)
    job = NormalizedJob(
        source="greenhouse", external_job_id="geo-1", title="Engineer", apply_url="https://x/geo-1",
        location_raw="San Francisco, CA; London", raw={"offices": [{"name": "Remote - US"}]},
    )
    apply_result(conn, cid, "greenhouse", FetchResult(jobs=[job], succeeded=True, is_full_sync=True), T0)

    row = conn.execute(
        "SELECT work_mode, countries FROM jobs WHERE company_id = %s AND external_job_id = 'geo-1'", (cid,)
    ).fetchone()
    assert row == ("remote", ["US", "GB"])


def test_failed_fetch_changes_nothing(conn):
    _, cid = _setup(conn)
    apply_result(conn, cid, "greenhouse", _full("a", "b"), T0)
    apply_result(conn, cid, "greenhouse", _full("b"), T0 + timedelta(hours=6))
    before = conn.execute("SELECT external_job_id, status, missing_count, last_seen_at FROM jobs "
                          "WHERE company_id = %s ORDER BY 1", (cid,)).fetchall()

    apply_result(conn, cid, "greenhouse", FetchResult.failure("HTTP 503", 503), T0 + timedelta(hours=12))
    after = conn.execute("SELECT external_job_id, status, missing_count, last_seen_at FROM jobs "
                         "WHERE company_id = %s ORDER BY 1", (cid,)).fetchall()
    assert before == after


def test_partial_sync_does_not_count_missing(conn):
    _, cid = _setup(conn)
    apply_result(conn, cid, "greenhouse", _full("a", "b"), T0)
    partial = FetchResult(jobs=[_job("b")], succeeded=True, is_full_sync=False)
    apply_result(conn, cid, "greenhouse", partial, T0 + timedelta(hours=6))
    assert _state(conn, cid, "a")[:2] == ("open", 0)


def test_published_at_never_backfilled(conn):
    _, cid = _setup(conn)
    apply_result(conn, cid, "greenhouse", _full("a"), T0)
    assert conn.execute("SELECT published_at FROM jobs WHERE company_id = %s", (cid,)).fetchone()[0] is None


class FakeCollector:
    def __init__(self, results):
        self.results = results

    async def fetch_jobs(self, config: SourceConfig) -> FetchResult:
        outcome = self.results[config.ats_slug]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


async def test_sync_isolates_failures_and_records_runs(conn):
    ok, bad, broken = _company(conn, "ok", "AI"), _company(conn, "bad"), _company(conn, "broken")
    off = _company(conn, "off", enabled=False)
    collector = FakeCollector({
        ok.ats_slug: _full("1", "2"),
        bad.ats_slug: FetchResult.failure("HTTP 503 from x", 503),
        broken.ats_slug: RuntimeError("adapter bug"),
    })
    summary = await sync_companies(conn, [ok, bad, broken, off], {"greenhouse": collector}, now=lambda: T0,
                                   log=lambda _: None)

    assert (summary.succeeded, summary.failed) == (1, 2)
    runs = dict(conn.execute(
        "SELECT c.slug, r.status FROM crawl_runs r JOIN companies c ON c.id = r.company_id WHERE c.slug LIKE %s",
        (conn.prefix + "%",),
    ).fetchall())
    assert runs == {ok.slug: "succeeded", bad.slug: "failed", broken.slug: "failed"}
    err = conn.execute(
        "SELECT r.error FROM crawl_runs r JOIN companies c ON c.id = r.company_id WHERE c.slug = %s", (bad.slug,)
    ).fetchone()[0]
    assert "503" in err
    industry = conn.execute("SELECT industry, sub_industry FROM companies WHERE slug = %s", (ok.slug,)).fetchone()
    assert industry == ("AI", "DeFi")
    assert conn.execute(
        "SELECT count(*) FROM jobs j JOIN companies c ON c.id = j.company_id WHERE c.slug = %s", (ok.slug,)
    ).fetchone()[0] == 2


def test_load_companies_reads_yaml(tmp_path):
    path = tmp_path / "companies.yaml"
    path.write_text(
        "companies:\n"
        "  - {slug: a, name: A, industry: AI, sub_industry: Coding, website: https://a.dev,"
        " ats: ashby, ats_slug: a, enabled: true}\n"
        "  - {slug: b, name: B, industry: Web3, ats: lever, ats_slug: b, enabled: false}\n"
    )
    companies = load_companies(path)
    assert [(c.slug, c.industry, c.enabled) for c in companies] == [("a", "AI", True), ("b", "Web3", False)]
