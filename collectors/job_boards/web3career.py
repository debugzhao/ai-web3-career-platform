"""Web3.career jobs API collector (technical-design.md §2.1, authorised platform).

Official API: GET https://web3.career/api/v1?token=...&limit=100[&tag=..][&remote=true].
The response is a list: [title, terms text, [jobs...]]. There is no pagination, so the
collector issues several queries (latest, remote, a set of tags) and de-duplicates by id.

API terms (returned by the API itself): link back using apply_url unchanged and with a
followed link, and mention web3.career as the source. We therefore store apply_url as-is
and label the source "Web3.career". Only salaries the employer posted are kept; the
API's estimated_* salaries are guesses and are ignored.
"""

from __future__ import annotations

import html
from collections.abc import Iterable
from datetime import datetime, timezone
from typing import Any

from collectors.community.hackernews import CommunityPost
from collectors.core.base import infer_work_mode
from collectors.core.http_client import FetchError, HttpClient

SOURCE = "web3career"
API_URL = "https://web3.career/api/v1"
LIMIT = 100
# Latest jobs overall plus slices that reach older postings, since each query returns at most 100.
DEFAULT_QUERIES: tuple[dict[str, str], ...] = (
    {},
    {"remote": "true"},
    *({"tag": t} for t in (
        "solidity", "rust", "smart-contract", "defi", "ai", "backend", "frontend", "full-stack",
        "devops", "security", "research", "product", "design", "marketing", "sales", "zero-knowledge",
    )),
)
SALARY_UNITS = {"YEAR": "Year", "MONTH": "Month", "WEEK": "Week", "DAY": "Day", "HOUR": "Hour"}


def _num(value: Any) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def parse_job(raw: dict[str, Any]) -> CommunityPost | None:
    job_id = raw.get("id")
    title = html.unescape(str(raw.get("title") or "")).strip()
    company = html.unescape(str(raw.get("company") or "")).strip()
    apply_url = raw.get("apply_url")
    if job_id is None or not title or not company or not apply_url:
        return None
    epoch = raw.get("date_epoch")
    posted = datetime.fromtimestamp(epoch, tz=timezone.utc) if isinstance(epoch, (int, float)) else None
    location = (raw.get("location") or "").strip() or None
    work_mode = "remote" if raw.get("is_remote") else infer_work_mode(location)
    salary_min, salary_max = _num(raw.get("salary_min_value")), _num(raw.get("salary_max_value"))
    has_salary = salary_min is not None or salary_max is not None
    return CommunityPost(
        external_id=str(job_id),
        company=company,
        title=title,
        industry="Web3",
        posted_at=posted,
        # Attribution: the platform link is both the "post" and the apply link, kept unchanged.
        post_url=apply_url,
        apply_url=apply_url,
        website=None,
        location_raw=location,
        work_mode=work_mode,
        employment_type=None,
        salary_min=salary_min,
        salary_max=salary_max,
        currency=raw.get("salary_currency") if has_salary else None,
        salary_period=SALARY_UNITS.get(str(raw.get("salary_unit") or "").upper()) if has_salary else None,
        description=raw.get("description") or "",
        thread_title="Web3.career",
        extra={
            "web3career_id": job_id,
            "tags": raw.get("tags") or [],
            "country": raw.get("country"),
            "city": raw.get("city"),
        },
    )


def extract_jobs(payload: Any) -> list[dict[str, Any]] | None:
    """The jobs list from an API response, or None when the shape is unexpected."""
    if isinstance(payload, list):
        for part in payload:
            if isinstance(part, list) and all(isinstance(x, dict) for x in part):
                return part
    return None


class Web3CareerCollector:
    def __init__(self, client: HttpClient, token: str) -> None:
        self.client = client
        self.token = token

    async def fetch(self, queries: Iterable[dict[str, str]] = DEFAULT_QUERIES) -> tuple[list[CommunityPost], str | None]:
        """All posts across the queries; on any failed query returns ([], error) so nothing is half-loaded."""
        posts: dict[str, CommunityPost] = {}
        for query in queries:
            params = {"token": self.token, "limit": str(LIMIT), **query}
            try:
                payload = await self.client.get_json(API_URL, params=params)
            except FetchError as exc:
                # FetchError messages carry the URL without query parameters, so the token is never logged.
                return [], f"query {query or 'latest'}: {exc}"
            jobs = extract_jobs(payload)
            if jobs is None:
                return [], f"query {query or 'latest'}: unexpected response shape"
            for raw in jobs:
                post = parse_job(raw)
                if post is not None:
                    posts[post.external_id] = post
        return list(posts.values()), None
