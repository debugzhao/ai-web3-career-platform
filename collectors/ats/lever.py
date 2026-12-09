"""Lever Postings API collector (technical-design.md §4.1).

Lever hosts accounts in a US and an EU region; an account that lives in the EU
returns 404 from the US host, so we fall back to the EU host on 404.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from collectors.core.base import BaseCollector, FetchResult, NormalizedJob, SourceConfig, infer_work_mode

API_HOSTS = ("https://api.lever.co", "https://api.eu.lever.co")
PATH = "/v0/postings/{slug}"

WORKPLACE_TYPES = {"remote": "remote", "hybrid": "hybrid", "onsite": "onsite", "on-site": "onsite"}
SALARY_PERIODS = {
    "per-year-salary": "Year",
    "per-month-salary": "Month",
    "per-week-salary": "Week",
    "per-day-wage": "Day",
    "per-hour-wage": "Hour",
}


class LeverCollector(BaseCollector):
    source = "lever"

    async def fetch_jobs(self, source_config: SourceConfig) -> FetchResult:
        failure: FetchResult | None = None
        for host in API_HOSTS:
            data, failure = await self._get(host + PATH.format(slug=source_config.ats_slug), params={"mode": "json"})
            if failure is None:
                break
            if failure.status_code != 404:
                return failure
        if failure is not None:
            return failure
        if not isinstance(data, list):
            return FetchResult.failure("unexpected Lever payload: expected a list")
        # Without skip/limit the endpoint returns every posting.
        jobs, malformed = self.parse_all(data)
        # A posting we could not parse must not be treated as removed, so the sync is partial.
        return FetchResult(jobs=jobs, succeeded=True, is_full_sync=malformed == 0)

    def parse_job(self, raw_data: dict[str, Any]) -> NormalizedJob | None:
        job_id = raw_data.get("id")
        title = (raw_data.get("text") or "").strip()
        url = raw_data.get("hostedUrl") or raw_data.get("applyUrl")
        if not job_id or not title or not url:
            return None

        categories = raw_data.get("categories") or {}
        location = categories.get("location")
        workplace = str(raw_data.get("workplaceType") or "").lower()
        work_mode = WORKPLACE_TYPES.get(workplace) or infer_work_mode(location)

        salary = raw_data.get("salaryRange") or {}
        created = raw_data.get("createdAt")
        published = (
            datetime.fromtimestamp(created / 1000, tz=timezone.utc) if isinstance(created, (int, float)) else None
        )

        return NormalizedJob(
            source=self.source,
            external_job_id=str(job_id),
            title=title,
            apply_url=url,
            department=categories.get("department") or categories.get("team"),
            country=raw_data.get("country") or None,
            location_raw=location,
            work_mode=work_mode,
            employment_type=categories.get("commitment"),
            salary_min=salary.get("min"),
            salary_max=salary.get("max"),
            currency=salary.get("currency") if salary.get("min") is not None else None,
            salary_period=SALARY_PERIODS.get(salary.get("interval")) if salary.get("min") is not None else None,
            description=raw_data.get("descriptionPlain") or raw_data.get("description"),
            published_at=published,
            raw={k: v for k, v in raw_data.items() if k not in ("description", "descriptionPlain", "lists", "additional")},
        )
