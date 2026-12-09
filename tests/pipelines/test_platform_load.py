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


def test_identical_city_reposts_join_one_official_job(conn):
    """Platforms repost one opening per city; identical titles are the same job and all merge."""
    company = CompanyEntry(slug=f"xi-{conn.tag}", name=f"Xi {conn.tag}", industry="Web3",
                           ats="ashby", ats_slug=f"xi-{conn.tag}")
    cid = upsert_companies(conn, [company])[company.slug]
    apply_result(conn, cid, "ashby", FetchResult(jobs=[_official(conn, cid, "o", "Staff Backend Engineer")],
                                                 succeeded=True, is_full_sync=True), T0)
    posts = [_post(conn, f"q{i}", company.name, "Staff Backend Engineer") for i in range(3)]
    stats = load_posts(conn, posts, T0, WEB3_CAREER)
    assert (stats.linked, stats.unverified) == (3, 0)
    again = load_posts(conn, posts, T0, WEB3_CAREER)
    assert (again.linked, again.unverified) == (3, 0)


def test_near_matches_never_share_an_official_job(conn):
    """Only identical titles may share; a second, merely similar post stays visible on its own."""
    company = CompanyEntry(slug=f"rho-{conn.tag}", name=f"Rho {conn.tag}", industry="Web3",
                           ats="ashby", ats_slug=f"rho-{conn.tag}")
    cid = upsert_companies(conn, [company])[company.slug]
    apply_result(conn, cid, "ashby", FetchResult(
        jobs=[_official(conn, cid, "o", "Smart Contract Engineer, Lending Protocol Team")],
        succeeded=True, is_full_sync=True), T0)
    posts = [_post(conn, "a", company.name, "Smart Contract Engineer, Lending Protocol Team"),
             _post(conn, "b", company.name, "Smart Contract Engineer - Lending Protocol Team (Remote)"),
             _post(conn, "c", company.name, "Smart Contract Engineer, Lending Protocol")]
    stats = load_posts(conn, posts, T0, WEB3_CAREER)
    assert (stats.linked, stats.unverified) == (2, 1)  # a and b are identical once punctuation/remote is ignored


def test_identical_title_wins_regardless_of_order_and_rerun_is_stable(conn):
    """Review case (Kraken, 2026-12-09): a near match listed first must not take the official job."""
    company = CompanyEntry(slug=f"om-{conn.tag}", name=f"Omicron {conn.tag}", industry="Web3",
                           ats="ashby", ats_slug=f"om-{conn.tag}")
    cid = upsert_companies(conn, [company])[company.slug]
    official = _official(conn, cid, "o", "Full Stack Engineer - Growth & Experimentation")
    apply_result(conn, cid, "ashby", FetchResult(jobs=[official], succeeded=True, is_full_sync=True), T0)
    near = _post(conn, "near", company.name, "Senior Full Stack Engineer, Growth & Experimentation")
    exact = _post(conn, "exact", company.name, "Full Stack Engineer - Growth & Experimentation")

    for batch in ([near, exact], [exact, near], [near, exact]):
        stats = load_posts(conn, batch, T0, WEB3_CAREER)
        assert (stats.linked, stats.unverified) == (1, 1)
        linked = conn.execute("SELECT external_id FROM job_sources WHERE source = 'web3career' AND job_id = "
                              "(SELECT job_id FROM jobs WHERE external_job_id = %s)", (official.external_job_id,)
                              ).fetchall()
        assert linked == [(exact.external_id,)]
        assert conn.execute("SELECT status FROM jobs WHERE source = 'web3career' AND external_job_id = %s",
                            (near.external_id,)).fetchone()[0] == "unverified"


def test_stale_link_from_an_earlier_run_is_replaced_by_a_better_post(conn):
    """A link left by the old greedy rule is corrected on the next run, not kept forever."""
    company = CompanyEntry(slug=f"pi-{conn.tag}", name=f"Pi {conn.tag}", industry="Web3",
                           ats="ashby", ats_slug=f"pi-{conn.tag}")
    cid = upsert_companies(conn, [company])[company.slug]
    official = _official(conn, cid, "o", "Protocol Engineer")
    apply_result(conn, cid, "ashby", FetchResult(jobs=[official], succeeded=True, is_full_sync=True), T0)
    job_id = conn.execute("SELECT job_id FROM jobs WHERE external_job_id = %s", (official.external_job_id,)).fetchone()[0]
    old = _post(conn, "old", company.name, "Protocol Engineer, Rollups")
    conn.execute("INSERT INTO job_sources (job_id, kind, source, external_id, label, url, first_seen_at, last_seen_at) "
                 "VALUES (%s, 'platform', 'web3career', %s, 'Web3.career', 'https://web3.career/r/old', %s, %s)",
                 (job_id, old.external_id, T0, T0))
    exact = _post(conn, "exact", company.name, "Protocol Engineer")
    stats = load_posts(conn, [old, exact], T0, WEB3_CAREER)
    assert (stats.linked, stats.unverified) == (1, 1)
    assert conn.execute("SELECT external_id FROM job_sources WHERE source = 'web3career' AND job_id = %s",
                        (job_id,)).fetchall() == [(exact.external_id,)]


def test_level_words_must_agree():
    from pipelines.community import titles_match
    assert titles_match("Senior Full Stack Engineer, Growth & Experimentation",
                        "Full Stack Engineer - Growth & Experimentation")[0] is False
    assert titles_match("Sr. Data Engineer (Remote)", "Senior Data Engineer")[0] is True
    assert titles_match("Engineer II", "Engineer III")[0] is False


def test_posts_never_attach_to_disabled_discovered_namesake(conn):
    """Review case (Haven Labs vs a disabled YC 'Haven' board, 2026-12-09)."""
    namesake = CompanyEntry(slug=f"haven-{conn.tag}", name=f"Haven {conn.tag}", industry="AI", ats="ashby",
                            ats_slug=f"haven-{conn.tag}", enabled=False, discovered_via="yc")
    upsert_companies(conn, [namesake])
    stats = load_posts(conn, [_post(conn, "h", f"Haven {conn.tag} Labs", "Protocol Engineer")], T0, WEB3_CAREER)
    assert stats.new_companies == 1
    slug = conn.execute("SELECT c.slug FROM jobs j JOIN companies c ON c.id = j.company_id WHERE j.external_job_id = %s",
                        (f"{conn.tag}-h",)).fetchone()[0]
    assert slug.startswith("w3c-")
