"""Web3.career platform posts through the shared community loader (pipelines/community.py)."""

import uuid
from datetime import datetime, timedelta, timezone

import psycopg
import pytest

from collectors.community.hackernews import CommunityPost
from collectors.core.base import FetchResult, NormalizedJob
from pipelines.community import load_posts
from pipelines.load import CompanyEntry, apply_result, upsert_companies
from workers.web3career import PLATFORM_TTL, WEB3_CAREER

pytestmark = pytest.mark.db
T0 = datetime(2026, 12, 9, tzinfo=timezone.utc)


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
    c.execute("DELETE FROM job_sources WHERE external_id LIKE %s", (like,))
    c.execute("DELETE FROM jobs WHERE company_id IN (SELECT id FROM companies WHERE slug LIKE %s)", (like,))
    c.execute("DELETE FROM companies WHERE slug LIKE %s", (like,))
    c.commit()
    c.close()


def _post(conn, ext: str, company: str, title: str) -> CommunityPost:
    return CommunityPost(
        external_id=f"{conn.tag}-{ext}", company=company, title=title, industry="Web3", posted_at=T0,
        post_url=f"https://web3.career/r/{ext}", apply_url=f"https://web3.career/r/{ext}", website=None,
        location_raw="Remote", work_mode="remote", employment_type=None, salary_min=None, salary_max=None,
        currency=None, salary_period=None, description="<p>Solidity and Rust.</p>", thread_title="Web3.career",
        extra={"web3career_id": ext, "tags": ["solidity"]},
    )


def test_unknown_company_is_platform_only_and_unverified(conn):
    post = _post(conn, "1", f"Kappa {conn.tag}", "Smart Contract Engineer")
    stats = load_posts(conn, [post], T0, WEB3_CAREER)
    assert (stats.unverified, stats.new_companies) == (1, 1)
    row = conn.execute(
        "SELECT j.source, j.status, j.apply_url, j.raw->'tags', c.slug, c.ats, c.enabled, c.sub_industry "
        "FROM jobs j JOIN companies c ON c.id = j.company_id WHERE j.external_job_id = %s",
        (post.external_id,),
    ).fetchone()
    source, status, apply_url, tags, slug, ats, enabled, sub = row
    assert (source, status, apply_url, tags) == ("web3career", "unverified", post.apply_url, ["solidity"])
    assert slug.startswith("w3c-") and ats is None and enabled is False and sub == "平台来源"


def test_matching_official_job_gets_platform_source(conn):
    company = CompanyEntry(slug=f"lam-{conn.tag}", name=f"Lambda {conn.tag}", industry="Web3",
                           ats="ashby", ats_slug=f"lam-{conn.tag}")
    cid = upsert_companies(conn, [company])[company.slug]
    official = NormalizedJob(source="ashby", external_job_id=f"{conn.tag}-off", title="Senior Solidity Engineer",
                             apply_url="https://jobs.ashbyhq.com/x/1")
    apply_result(conn, cid, "ashby", FetchResult(jobs=[official], succeeded=True, is_full_sync=True), T0)

    stats = load_posts(conn, [_post(conn, "2", company.name, "Sr. Solidity Engineer (100% Remote)")], T0, WEB3_CAREER)
    assert (stats.linked, stats.unverified, stats.new_companies) == (1, 0, 0)
    kind, label, url = conn.execute(
        "SELECT kind, label, url FROM job_sources WHERE source = 'web3career' AND external_id = %s",
        (f"{conn.tag}-2",),
    ).fetchone()
    assert (kind, label, url) == ("platform", "Web3.career", f"https://web3.career/r/2")
    assert conn.execute("SELECT count(*) FROM jobs WHERE source = 'web3career' AND external_job_id = %s",
                        (f"{conn.tag}-2",)).fetchone()[0] == 0


def test_platform_posts_expire_after_ttl_without_touching_other_sources(conn):
    post = _post(conn, "3", f"Mu {conn.tag}", "DeFi Researcher")
    load_posts(conn, [post], T0, WEB3_CAREER)
    stats = load_posts(conn, [], T0 + PLATFORM_TTL + timedelta(days=1), WEB3_CAREER)
    assert stats.expired >= 1
    assert conn.execute("SELECT status FROM jobs WHERE source = 'web3career' AND external_job_id = %s",
                        (post.external_id,)).fetchone()[0] == "closed"


def _official(conn, cid, ext, title):
    job = NormalizedJob(source="ashby", external_job_id=f"{conn.tag}-{ext}", title=title,
                        apply_url=f"https://jobs.ashbyhq.com/x/{ext}")
    return job


def test_different_roles_are_never_merged(conn):
    """Counterexamples found in review (2026-12-09): each post is a different job from the official one."""
    company = CompanyEntry(slug=f"nu-{conn.tag}", name=f"Nu {conn.tag}", industry="Web3",
                           ats="ashby", ats_slug=f"nu-{conn.tag}")
    cid = upsert_companies(conn, [company])[company.slug]
    officials = ["Senior Devops Engineer", "Product Marketing Manager", "Inside Sales Representative (L2)",
                 "Backend Engineer (Java) - Trading", "Research Data Analyst", "Staff Backend Engineer"]
    jobs = [_official(conn, cid, f"o{i}", t) for i, t in enumerate(officials)]
    apply_result(conn, cid, "ashby", FetchResult(jobs=jobs, succeeded=True, is_full_sync=True), T0)
    posts = ["Senior Fullstack Engineer", "Senior Product Manager", "Inside Sales Representative (L1)",
             "Backend Engineer - Payment (Java)", "Research Data Scientist", "Senior Backend Engineer, Markets"]
    stats = load_posts(conn, [_post(conn, f"p{i}", company.name, t) for i, t in enumerate(posts)], T0, WEB3_CAREER)
    assert (stats.linked, stats.unverified) == (0, len(posts))


def test_one_post_per_official_job(conn):
    """Several posts with the same title only claim one official job; the rest stay visible."""
    company = CompanyEntry(slug=f"xi-{conn.tag}", name=f"Xi {conn.tag}", industry="Web3",
                           ats="ashby", ats_slug=f"xi-{conn.tag}")
    cid = upsert_companies(conn, [company])[company.slug]
    apply_result(conn, cid, "ashby", FetchResult(jobs=[_official(conn, cid, "o", "Staff Backend Engineer")],
                                                 succeeded=True, is_full_sync=True), T0)
    posts = [_post(conn, f"q{i}", company.name, "Staff Backend Engineer") for i in range(3)]
    stats = load_posts(conn, posts, T0, WEB3_CAREER)
    assert (stats.linked, stats.unverified) == (1, 2)
    # Re-running keeps the same single link instead of moving it between posts.
    again = load_posts(conn, posts, T0, WEB3_CAREER)
    assert (again.linked, again.unverified) == (1, 2)
