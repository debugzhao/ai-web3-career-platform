"""Load collector results into PostgreSQL and apply the M0 lifecycle rules.

Lifecycle rules (technical-design.md §9):
- A failed fetch changes nothing: "collection failure is not job closure".
- Only a successful *full* sync may count a job as missing; a job missing from two
  consecutive full syncs is closed.
- A closed job that reappears is reopened; first_seen_at never changes.
- When a company switches ATS, its jobs on the old ATS count as missing in every full
  sync of the new one, so they close after two syncs instead of staying open forever.

Functions here never commit; the caller owns the transaction (one per company).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from psycopg import Connection
from psycopg.types.json import Jsonb

from collectors.core.base import OFFICIAL_SOURCES, FetchResult, NormalizedJob
from pipelines.enrich import enrich

CLOSE_AFTER_MISSES = 2


@dataclass(frozen=True)
class CompanyEntry:
    slug: str
    name: str
    industry: str
    ats: str
    ats_slug: str
    sub_industry: str | None = None
    website: str | None = None
    enabled: bool = True
    team_size: int | None = None        # headcount from a startup directory, when known
    stage: str | None = None            # e.g. "YC W24 · Early"
    discovered_via: str | None = None   # 'yc', 'defillama', 'hackernews'; None for the curated list


@dataclass
class LoadStats:
    new: int = 0
    updated: int = 0
    reopened: int = 0
    closed: int = 0
    missing: int = 0


def upsert_companies(conn: Connection, companies: list[CompanyEntry]) -> dict[str, Any]:
    """Insert or update companies by slug; returns slug -> company id."""
    ids: dict[str, Any] = {}
    for c in companies:
        row = conn.execute(
            """
            INSERT INTO companies (slug, name, industry, sub_industry, website, ats, ats_slug, enabled,
                                   team_size, stage, discovered_via)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (slug) DO UPDATE SET
                name = EXCLUDED.name, industry = EXCLUDED.industry, sub_industry = EXCLUDED.sub_industry,
                website = EXCLUDED.website, ats = EXCLUDED.ats, ats_slug = EXCLUDED.ats_slug,
                enabled = EXCLUDED.enabled,
                team_size = COALESCE(EXCLUDED.team_size, companies.team_size),
                stage = COALESCE(EXCLUDED.stage, companies.stage),
                discovered_via = COALESCE(EXCLUDED.discovered_via, companies.discovered_via),
                updated_at = now()
            RETURNING id
            """,
            (c.slug, c.name, c.industry, c.sub_industry, c.website, c.ats, c.ats_slug, c.enabled,
             c.team_size, c.stage, c.discovered_via),
        ).fetchone()
        ids[c.slug] = row[0]
        if not c.enabled:
            # Disabled official boards no longer have a worker that could close their jobs.
            # Community-only companies are also disabled, so restrict this to official sources.
            conn.execute(
                "UPDATE jobs SET status = 'closed', updated_at = now() "
                "WHERE company_id = %s AND source = ANY(%s) AND status = 'open'",
                (row[0], list(OFFICIAL_SOURCES)),
            )
    return ids


def start_run(conn: Connection, company_id: Any, source: str) -> int:
    return conn.execute(
        "INSERT INTO crawl_runs (company_id, source) VALUES (%s, %s) RETURNING id", (company_id, source)
    ).fetchone()[0]


def finish_run(conn: Connection, run_id: int, result: FetchResult) -> None:
    conn.execute(
        """
        UPDATE crawl_runs SET finished_at = now(), status = %s, jobs_count = %s, error = %s, is_full_sync = %s
        WHERE id = %s
        """,
        (
            "succeeded" if result.succeeded else "failed",
            len(result.jobs) if result.succeeded else None,
            result.error,
            result.succeeded and result.is_full_sync,
            run_id,
        ),
    )


def _job_params(company_id: Any, job: NormalizedJob, now: datetime) -> dict[str, Any]:
    e = enrich(
        job.title, job.description, job.department, job.location_raw, job.work_mode, job.source, job.raw, job.country
    )
    return {
        "description_text": e.description_text,
        "job_category": e.job_category,
        "seniority": e.seniority,
        "visa_sponsorship": e.visa_sponsorship,
        "remote_scope": e.remote_scope,
        "skills": e.skills,
        "countries": e.countries,
        "company_id": company_id,
        "source": job.source,
        "external_job_id": job.external_job_id,
        "title": job.title,
        "department": job.department,
        "country": job.country,
        "city": job.city,
        "location_raw": job.location_raw,
        "work_mode": e.work_mode,
        "employment_type": job.employment_type,
        "salary_min": job.salary_min,
        "salary_max": job.salary_max,
        "currency": job.currency,
        "salary_period": job.salary_period,
        "description": job.description,
        "apply_url": job.apply_url,
        "published_at": job.published_at,
        "raw": Jsonb(job.raw),
        "now": now,
        "description_fetched": job.description_fetched,
    }


UPSERT_JOB = """
INSERT INTO jobs (
    company_id, source, external_job_id, title, department, country, city, location_raw, work_mode,
    employment_type, salary_min, salary_max, currency, salary_period, description, apply_url,
    published_at, raw, first_seen_at, last_seen_at, status, missing_count, updated_at,
    description_text, job_category, seniority, visa_sponsorship, remote_scope, skills, enriched_at, countries
) VALUES (
    %(company_id)s, %(source)s, %(external_job_id)s, %(title)s, %(department)s, %(country)s, %(city)s,
    %(location_raw)s, %(work_mode)s, %(employment_type)s, %(salary_min)s, %(salary_max)s, %(currency)s,
    %(salary_period)s, %(description)s, %(apply_url)s, %(published_at)s, %(raw)s,
    %(now)s, %(now)s, 'open', 0, %(now)s,
    %(description_text)s, %(job_category)s, %(seniority)s, %(visa_sponsorship)s, %(remote_scope)s, %(skills)s, %(now)s,
    %(countries)s
)
ON CONFLICT (company_id, source, external_job_id) DO UPDATE SET
    company_id = EXCLUDED.company_id, title = EXCLUDED.title, department = EXCLUDED.department,
    country = EXCLUDED.country, city = EXCLUDED.city, location_raw = EXCLUDED.location_raw,
    work_mode = CASE WHEN NOT %(description_fetched)s AND EXCLUDED.work_mode = 'unknown'
        THEN jobs.work_mode ELSE EXCLUDED.work_mode END,
    employment_type = EXCLUDED.employment_type,
    salary_min = EXCLUDED.salary_min, salary_max = EXCLUDED.salary_max, currency = EXCLUDED.currency,
    salary_period = EXCLUDED.salary_period,
    description = CASE WHEN %(description_fetched)s THEN EXCLUDED.description ELSE jobs.description END,
    apply_url = EXCLUDED.apply_url,
    published_at = COALESCE(EXCLUDED.published_at, jobs.published_at),
    raw = EXCLUDED.raw, last_seen_at = EXCLUDED.last_seen_at,
    status = 'open', missing_count = 0, updated_at = EXCLUDED.updated_at,
    description_text = CASE WHEN %(description_fetched)s THEN EXCLUDED.description_text ELSE jobs.description_text END,
    job_category = CASE WHEN %(description_fetched)s THEN EXCLUDED.job_category ELSE jobs.job_category END,
    seniority = CASE WHEN %(description_fetched)s THEN EXCLUDED.seniority ELSE jobs.seniority END,
    visa_sponsorship = CASE WHEN %(description_fetched)s THEN EXCLUDED.visa_sponsorship ELSE jobs.visa_sponsorship END,
    remote_scope = CASE WHEN %(description_fetched)s THEN EXCLUDED.remote_scope ELSE jobs.remote_scope END,
    skills = CASE WHEN %(description_fetched)s THEN EXCLUDED.skills ELSE jobs.skills END,
    enriched_at = CASE WHEN %(description_fetched)s THEN EXCLUDED.enriched_at ELSE jobs.enriched_at END,
    countries = CASE WHEN %(description_fetched)s THEN EXCLUDED.countries ELSE jobs.countries END
"""


def apply_result(
    conn: Connection, company_id: Any, source: str, result: FetchResult, now: datetime
) -> LoadStats:
    stats = LoadStats()
    if not result.succeeded:
        return stats

    previous = dict(
        conn.execute(
            "SELECT external_job_id, status FROM jobs WHERE company_id = %s AND source = %s",
            (company_id, source),
        ).fetchall()
    )
    # A source can list the same posting twice; keep the last occurrence.
    unique = {job.external_job_id: job for job in result.jobs}
    for job_id in unique:
        state = previous.get(job_id)
        if state is None:
            stats.new += 1
        elif state == "closed":
            stats.reopened += 1
        else:
            stats.updated += 1
    with conn.cursor() as cur:
        cur.executemany(UPSERT_JOB, [_job_params(company_id, job, now) for job in unique.values()])

    if result.is_full_sync:
        rows = conn.execute(
            """
            UPDATE jobs SET
                missing_count = missing_count + 1,
                status = CASE WHEN missing_count + 1 >= %s THEN 'closed' ELSE status END,
                updated_at = %s
            WHERE company_id = %s AND status = 'open'
              AND (
                (source = %s AND NOT (external_job_id = ANY(%s)))
                -- The company moved to another ATS: its jobs on the old one are leftovers that no
                -- sync can see any more, so they age out like any other missing job.
                OR (source <> %s AND source = ANY(%s))
              )
            RETURNING status
            """,
            (CLOSE_AFTER_MISSES, now, company_id, source, list(unique), source, list(OFFICIAL_SOURCES)),
        ).fetchall()
        stats.missing = len(rows)
        stats.closed = sum(1 for (status,) in rows if status == "closed")
    return stats
