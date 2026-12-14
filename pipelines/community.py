"""Load community posts (Hacker News) and merge them with official jobs (technical-design.md §8, §9).

For each post:
1. Find the company by normalised name; unknown companies are created as community-only
   (no ATS, disabled, so the ATS sync never touches them).
2. If the company has an open official job whose title matches, the post becomes an extra
   source of that job (`job_sources`), and any earlier unverified copy of the post is removed.
3. Otherwise the post is stored as its own job with status 'unverified'.
Unverified posts not seen for UNVERIFIED_TTL are closed ("社区长期未更新").

Functions never commit; the caller owns the transaction.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from psycopg import Connection
from psycopg.types.json import Jsonb

from collectors.community.hackernews import SOURCE, CommunityPost
from collectors.core.base import OFFICIAL_SOURCES
from pipelines.enrich import enrich

UNVERIFIED_TTL = timedelta(days=60)


@dataclass(frozen=True)
class Channel:
    """Where third-party posts come from and how they are stored (technical-design.md §2.1, §2.3)."""

    source: str                 # jobs.source / job_sources.source
    kind: str                   # job_sources.kind: 'community' or 'platform'
    slug_prefix: str            # prefix for companies created from these posts
    sub_industry: str           # sub_industry for companies created from these posts
    ttl: timedelta              # unverified posts not seen for this long are closed
    label: Callable[[CommunityPost], str]


def _hn_label(post: CommunityPost) -> str:
    month = re.search(r"\(([^)]+)\)", post.thread_title)
    return f"Hacker News · Who is hiring{f' ({month.group(1)})' if month else ''}"


HACKER_NEWS = Channel(SOURCE, "community", "hn-", "社区来源", UNVERIFIED_TTL, _hn_label)
# A post is merged into an official job only when the titles say the same thing. A false
# merge hides a real, different job, which is worse than keeping a duplicate.
TITLE_MATCH_THRESHOLD = 0.85

_COMPANY_SUFFIX = re.compile(r"\b(inc|llc|ltd|corp|corporation|co|gmbh|labs?|technologies|technology|hq|the)\b")
# Only filler and work-mode words are ignored: level words (senior, staff, ii, l2) and
# specialisations (payments, trading) distinguish different roles.
_STOPWORDS = {"the", "and", "of", "for", "a", "an", "to", "in", "at", "remote", "hybrid", "onsite"}
_ALIASES = {"sr": "senior", "jr": "junior", "eng": "engineer", "mgr": "manager"}
# Only asides about where/how you work are dropped; "(L1)" vs "(L2)" must stay different roles.
_WORK_MODE_ASIDE = re.compile(r"[(\[][^)\]]*\b(remote|hybrid|on-?site|anywhere|worldwide)\b[^)\]]*[)\]]", re.I)


def normalize_company(name: str) -> str:
    n = _COMPANY_SUFFIX.sub(" ", name.lower())
    return re.sub(r"[^a-z0-9]+", "", n)


def title_tokens(title: str) -> set[str]:
    text = _WORK_MODE_ASIDE.sub(" ", title.lower())  # e.g. "(100% REMOTE)"
    return {_ALIASES.get(t, t) for t in re.findall(r"[a-z0-9+#]+", text) if t not in _STOPWORDS}


def title_similarity(a: str, b: str) -> float:
    ta, tb = title_tokens(a), title_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "company"


@dataclass
class CommunityStats:
    linked: int = 0
    unverified: int = 0
    new_companies: int = 0
    expired: int = 0


def _company_index(conn: Connection) -> dict[str, tuple[Any, str]]:
    # Auto-discovered companies that failed the identity check are often namesakes, so posts never
    # attach to them. On a remaining name clash later rows win: enabled companies beat community or
    # platform-only rows, which beat other disabled companies.
    rows = conn.execute(
        """
        SELECT id, name, industry FROM companies
        WHERE NOT (discovered_via IS NOT NULL AND NOT enabled)
        ORDER BY CASE WHEN enabled THEN 2 WHEN ats IS NULL THEN 1 ELSE 0 END, created_at, id
        """
    ).fetchall()
    return {normalize_company(name): (cid, industry) for cid, name, industry in rows}


def _ensure_company(
    conn: Connection, post: CommunityPost, index: dict[str, tuple[Any, str]], stats: CommunityStats, channel: Channel
) -> Any:
    key = normalize_company(post.company)
    if key in index:
        return index[key][0]
    row = conn.execute(
        """
        INSERT INTO companies (slug, name, industry, sub_industry, website, ats, ats_slug, enabled)
        VALUES (%s, %s, %s, %s, %s, NULL, NULL, false)
        ON CONFLICT (slug) DO UPDATE SET website = COALESCE(companies.website, EXCLUDED.website), updated_at = now()
        RETURNING id
        """,
        (f"{channel.slug_prefix}{slugify(post.company)}", post.company, post.industry, channel.sub_industry, post.website),
    ).fetchone()
    stats.new_companies += 1
    index[key] = (row[0], post.industry)
    return row[0]


# Words that set the level of a role. Two titles with different level words are different jobs,
# however similar the rest is ("Senior Full Stack Engineer" vs "Full Stack Engineer").
_LEVEL_WORDS = {
    "intern", "junior", "associate", "senior", "staff", "principal", "lead", "head", "director", "vp", "chief",
    "i", "ii", "iii", "iv", "l1", "l2", "l3", "l4", "l5", "l6",
}


def titles_match(a: str, b: str) -> tuple[bool, float]:
    """(same role?, similarity). Same role needs equal level words and similarity ≥ the threshold."""
    ta, tb = title_tokens(a), title_tokens(b)
    if (ta & _LEVEL_WORDS) != (tb & _LEVEL_WORDS):
        return False, 0.0
    score = title_similarity(a, b)
    return score >= TITLE_MATCH_THRESHOLD, score


def _assign_matches(conn: Connection, items: list[tuple[CommunityPost, Any]], channel: Channel) -> dict[str, Any]:
    """post external_id -> official job_id for the whole batch.

    Every candidate pair is scored first and pairs are taken best-first (identical titles,
    then higher similarity), one post per official job, so the result does not depend on the
    order posts arrive in and a re-run reproduces it. Only posts with an identical title may
    share an official job (city reposts). Links held by posts outside this batch stay in place.
    """
    batch_ids = [post.external_id for post, _ in items]
    company_ids = list({cid for _, cid in items})
    if not company_ids:
        return {}
    rows = conn.execute(
        """
        SELECT j.company_id, j.job_id, j.title FROM jobs j
        WHERE j.company_id = ANY(%s) AND j.status = 'open' AND j.source = ANY(%s)
          AND NOT EXISTS (SELECT 1 FROM job_sources s
                          WHERE s.job_id = j.job_id AND s.source = %s AND NOT (s.external_id = ANY(%s)))
        """,
        (company_ids, list(OFFICIAL_SOURCES), channel.source, batch_ids),
    ).fetchall()
    by_company: dict[Any, list[tuple[Any, str]]] = {}
    for cid, job_id, title in rows:
        by_company.setdefault(cid, []).append((job_id, title))

    pairs: list[tuple[bool, float, str, str, Any]] = []
    for post, cid in items:
        for job_id, official_title in by_company.get(cid, []):
            ok, score = titles_match(post.title, official_title)
            if ok:
                exact = title_tokens(post.title) == title_tokens(official_title)
                # Ties broken by ids so the assignment is deterministic.
                pairs.append((exact, score, post.external_id, str(job_id), job_id))
    pairs.sort(key=lambda p: (not p[0], -p[1], p[2], p[3]))
    assigned: dict[str, Any] = {}
    taken: set[str] = set()
    for _exact, _score, ext_id, job_key, job_id in pairs:
        if ext_id in assigned or job_key in taken:
            continue
        assigned[ext_id] = job_id
        taken.add(job_key)
    # Platforms repost one job per city ("Executive Assistant" ×6 for one opening). Extra posts whose
    # title is identical to an official job are the same job, so they join it; near matches never do.
    for exact, _score, ext_id, _job_key, job_id in pairs:
        if exact and ext_id not in assigned:
            assigned[ext_id] = job_id
    return assigned


UPSERT_UNVERIFIED = """
INSERT INTO jobs (
    company_id, source, external_job_id, title, location_raw, work_mode, employment_type,
    salary_min, salary_max, currency, salary_period, description, apply_url, published_at, raw,
    first_seen_at, last_seen_at, status, missing_count, updated_at,
    description_text, job_category, seniority, visa_sponsorship, remote_scope, skills, enriched_at, countries
) VALUES (
    %(company_id)s, %(source)s, %(external_id)s, %(title)s, %(location_raw)s, %(work_mode)s, %(employment_type)s,
    %(salary_min)s, %(salary_max)s, %(currency)s, %(salary_period)s, %(description)s, %(apply_url)s,
    %(published_at)s, %(raw)s, %(now)s, %(now)s, 'unverified', 0, %(now)s,
    %(description_text)s, %(job_category)s, %(seniority)s, %(visa_sponsorship)s, %(remote_scope)s, %(skills)s, %(now)s,
    %(countries)s
)
ON CONFLICT (source, external_job_id) WHERE source IN ('hackernews', 'web3career') DO UPDATE SET
    company_id = EXCLUDED.company_id, title = EXCLUDED.title, location_raw = EXCLUDED.location_raw,
    work_mode = EXCLUDED.work_mode, employment_type = EXCLUDED.employment_type,
    salary_min = EXCLUDED.salary_min, salary_max = EXCLUDED.salary_max, currency = EXCLUDED.currency,
    salary_period = EXCLUDED.salary_period, description = EXCLUDED.description, apply_url = EXCLUDED.apply_url,
    published_at = COALESCE(EXCLUDED.published_at, jobs.published_at), raw = EXCLUDED.raw,
    last_seen_at = EXCLUDED.last_seen_at, status = 'unverified', updated_at = EXCLUDED.updated_at,
    description_text = EXCLUDED.description_text, job_category = EXCLUDED.job_category,
    seniority = EXCLUDED.seniority, visa_sponsorship = EXCLUDED.visa_sponsorship,
    remote_scope = EXCLUDED.remote_scope, skills = EXCLUDED.skills, enriched_at = EXCLUDED.enriched_at,
    countries = EXCLUDED.countries
"""


def load_posts(
    conn: Connection, posts: list[CommunityPost], now: datetime, channel: Channel = HACKER_NEWS
) -> CommunityStats:
    stats = CommunityStats()
    index = _company_index(conn)
    items = [(post, _ensure_company(conn, post, index, stats, channel)) for post in {p.external_id: p for p in posts}.values()]
    matches = _assign_matches(conn, items, channel)
    for post, company_id in items:
        official = matches.get(post.external_id)
        if official is not None:
            # Move the link first so a post that switches to another official job never collides.
            conn.execute(
                "DELETE FROM job_sources WHERE source = %s AND external_id = %s AND job_id <> %s",
                (channel.source, post.external_id, official),
            )
            conn.execute(
                """
                INSERT INTO job_sources (job_id, kind, source, external_id, label, url, first_seen_at, last_seen_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (source, external_id) DO UPDATE SET
                    job_id = EXCLUDED.job_id, label = EXCLUDED.label, url = EXCLUDED.url, last_seen_at = EXCLUDED.last_seen_at
                """,
                (official, channel.kind, channel.source, post.external_id, channel.label(post), post.post_url, post.posted_at or now, now),
            )
            # The post was stored as unverified before the official posting appeared: merge it away.
            conn.execute("DELETE FROM jobs WHERE source = %s AND external_job_id = %s", (channel.source, post.external_id))
            stats.linked += 1
            continue

        e = enrich(post.title, post.description, None, post.location_raw, post.work_mode)
        conn.execute(
            UPSERT_UNVERIFIED,
            {
                "company_id": company_id, "source": channel.source, "external_id": post.external_id, "title": post.title,
                "location_raw": post.location_raw, "work_mode": e.work_mode, "employment_type": post.employment_type,
                "salary_min": post.salary_min, "salary_max": post.salary_max, "currency": post.currency,
                "salary_period": post.salary_period, "description": post.description, "apply_url": post.apply_url,
                "published_at": post.posted_at, "raw": Jsonb({"post_url": post.post_url, "thread": post.thread_title, **post.extra}),
                "now": now, "description_text": e.description_text, "job_category": e.job_category,
                "seniority": e.seniority, "visa_sponsorship": e.visa_sponsorship, "remote_scope": e.remote_scope,
                "skills": e.skills, "countries": e.countries,
            },
        )
        # The post no longer matches the official job it was linked to: drop that stale link.
        conn.execute("DELETE FROM job_sources WHERE source = %s AND external_id = %s", (channel.source, post.external_id))
        stats.unverified += 1

    stats.expired = conn.execute(
        "UPDATE jobs SET status = 'closed', updated_at = %s WHERE source = %s AND status = 'unverified' AND last_seen_at < %s",
        (now, channel.source, now - channel.ttl),
    ).rowcount
    return stats
