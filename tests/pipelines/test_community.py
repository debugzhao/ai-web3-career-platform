"""Merging community posts with official jobs (pipelines/community.py)."""

import uuid
from datetime import datetime, timedelta, timezone

import psycopg
import pytest

from collectors.community.hackernews import CommunityPost
from collectors.core.base import FetchResult, NormalizedJob
from pipelines.community import TITLE_MATCH_THRESHOLD, UNVERIFIED_TTL, load_posts, normalize_company, title_similarity
from pipelines.load import CompanyEntry, apply_result, upsert_companies

T0 = datetime(2026, 12, 9, tzinfo=timezone.utc)


def test_normalize_and_similarity():
    assert normalize_company("Acme Labs, Inc.") == normalize_company("acme")
    assert title_similarity("Sr. Backend Engineer", "Senior Backend Engineer") == 1.0
    assert title_similarity("Backend Engineer (Remote, US)", "Backend Engineer") == 1.0
    assert title_similarity("Designer", "Backend Engineer") == 0.0
    # Level words distinguish roles: a senior post is not the same job as a mid-level one.
    assert title_similarity("Senior Backend Engineer", "Backend Engineer") < TITLE_MATCH_THRESHOLD


@pytest.fixture
def conn(database_url):
    tag = uuid.uuid4().hex[:8]
    try:
        c = psycopg.connect(database_url, connect_timeout=3)
    except psycopg.OperationalError as exc:
        pytest.fail(f"database not reachable, run `make db-up && make migrate`: {exc}")
    c.tag = tag
    yield c
    c.rollback()
    like = f"%{tag}%"
    c.execute("DELETE FROM jobs WHERE company_id IN (SELECT id FROM companies WHERE slug LIKE %s)", (like,))
    c.execute("DELETE FROM companies WHERE slug LIKE %s", (like,))
    c.commit()
    c.close()


def _post(conn, ext, company, title, when=T0) -> CommunityPost:
    return CommunityPost(
        external_id=f"{conn.tag}-{ext}", company=company, title=title, industry="AI", posted_at=when,
        post_url=f"https://news.ycombinator.com/item?id={ext}", apply_url="https://example.com/jobs",
        website=None, location_raw="Remote (US)", work_mode="remote", employment_type="Full-time",
        salary_min=None, salary_max=None, currency=None, salary_period=None,
        description="<p>We build LLM tools in Python.</p>", thread_title="Ask HN: Who is hiring? (December 2026)",
    )


pytestmark = pytest.mark.db


def test_unknown_company_post_is_unverified_then_merged_when_official_appears(conn):
    company = f"Zeta {conn.tag}"
    post = _post(conn, "1", company, "Senior Backend Engineer")
    stats = load_posts(conn, [post], T0)
    assert (stats.unverified, stats.linked, stats.new_companies) == (1, 0, 1)
    status, ats, category = conn.execute(
        "SELECT j.status, c.ats, j.job_category FROM jobs j JOIN companies c ON c.id = j.company_id WHERE j.external_job_id = %s",
        (post.external_id,),
    ).fetchone()
    assert (status, ats, category) == ("unverified", None, "软件工程")

    # The same company now publishes the job on its official ATS.
    slug = f"hn-zeta-{conn.tag}"
    ids = upsert_companies(conn, [CompanyEntry(slug=slug, name=company, industry="AI", ats="ashby", ats_slug=slug)])
    official = NormalizedJob(source="ashby", external_job_id=f"{conn.tag}-off", title="Sr. Backend Engineer", apply_url="https://jobs.ashbyhq.com/z/1")
    apply_result(conn, ids[slug], "ashby", FetchResult(jobs=[official], succeeded=True, is_full_sync=True), T0)

    stats = load_posts(conn, [post], T0 + timedelta(hours=6))
    assert (stats.linked, stats.unverified) == (1, 0)
    assert conn.execute("SELECT count(*) FROM jobs WHERE external_job_id = %s", (post.external_id,)).fetchone()[0] == 0
    label, title = conn.execute(
        "SELECT s.label, j.title FROM job_sources s JOIN jobs j USING (job_id) WHERE s.external_id = %s", (post.external_id,)
    ).fetchone()
    assert label == "Hacker News · Who is hiring (December 2026)"
    assert title == "Sr. Backend Engineer"


def test_stale_unverified_posts_are_closed(conn):
    post = _post(conn, "2", f"Old {conn.tag}", "Designer")
    load_posts(conn, [post], T0)
    stats = load_posts(conn, [], T0 + UNVERIFIED_TTL + timedelta(days=1))
    assert stats.expired >= 1
    status = conn.execute("SELECT status FROM jobs WHERE external_job_id = %s", (post.external_id,)).fetchone()[0]
    assert status == "closed"
