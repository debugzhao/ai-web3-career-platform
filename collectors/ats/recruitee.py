"""Recruitee Careers Site API collector (public offers endpoint, one subdomain per company)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from collectors.core.base import BaseCollector, FetchResult, NormalizedJob, SourceConfig, infer_work_mode

API_URL = "https://{slug}.recruitee.com/api/offers/"

EMPLOYMENT_TYPES = {
    "fulltime": "Full-time",
    "parttime": "Part-time",
    "contract": "Contract",
    "freelance": "Contract",
    "internship": "Internship",
    "traineeship": "Internship",
    "temporary": "Temporary",
}
SALARY_PERIODS = {"year": "Year", "month": "Month", "week": "Week", "day": "Day", "hour": "Hour"}


def _published(value: Any) -> datetime | None:
    """Recruitee timestamps look like "2026-12-07 13:44:02 UTC"."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d %H:%M:%S UTC").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _number(value: Any) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


class RecruiteeCollector(BaseCollector):
    source = "recruitee"

    async def fetch_jobs(self, source_config: SourceConfig) -> FetchResult:
        data, failure = await self._get(API_URL.format(slug=source_config.ats_slug))
        if failure:
            return failure
        if not isinstance(data, dict) or not isinstance(data.get("offers"), list):
            return FetchResult.failure("unexpected Recruitee payload: missing 'offers' list")
        jobs, malformed = self.parse_all(data["offers"])
        # The endpoint returns every published offer; a posting we could not parse makes the sync partial.
        return FetchResult(jobs=jobs, succeeded=True, is_full_sync=malformed == 0)

    def parse_job(self, raw_data: dict[str, Any]) -> NormalizedJob | None:
        if raw_data.get("status") not in (None, "published"):
            return None
        job_id = raw_data.get("id")
        title = (raw_data.get("title") or "").strip()
        url = raw_data.get("careers_url") or raw_data.get("careers_apply_url")
        if job_id is None or not title or not url:
            return None

        city, country = raw_data.get("city"), raw_data.get("country")
        location = ", ".join(p for p in (city, country) if p) or raw_data.get("location")
        # Explicit booleans win; "hybrid" before "remote" because hybrid offers often set both.
        if raw_data.get("hybrid"):
            work_mode = "hybrid"
        elif raw_data.get("remote"):
            work_mode = "remote"
        elif raw_data.get("on_site"):
            work_mode = "onsite"
        else:
            work_mode = infer_work_mode(raw_data.get("location"), title)

        salary = raw_data.get("salary") or {}
        salary_min, salary_max = _number(salary.get("min")), _number(salary.get("max"))
        has_salary = salary_min is not None or salary_max is not None
        employment = str(raw_data.get("employment_type_code") or "").split("_")[0]
        description = "\n".join(p for p in (raw_data.get("description"), raw_data.get("requirements")) if p)

        return NormalizedJob(
            source=self.source,
            external_job_id=str(job_id),
            title=title,
            apply_url=url,
            department=raw_data.get("department") or None,
            country=raw_data.get("country_code") or None,
            city=city or None,
            location_raw=location,
            work_mode=work_mode,
            employment_type=EMPLOYMENT_TYPES.get(employment),
            salary_min=salary_min,
            salary_max=salary_max,
            currency=salary.get("currency") if has_salary else None,
            salary_period=SALARY_PERIODS.get(str(salary.get("period") or "").lower()) if has_salary else None,
            description=description or None,
            published_at=_published(raw_data.get("published_at")),
            raw={
                k: raw_data.get(k)
                for k in (
                    "id", "slug", "title", "status", "department", "location", "city", "country", "country_code",
                    "state_name", "remote", "hybrid", "on_site", "employment_type_code", "experience_code",
                    "category_code", "salary", "tags", "published_at", "created_at", "updated_at", "careers_url",
                )
                if k in raw_data
            }
            | {
                "locations": [
                    {k: loc.get(k) for k in ("name", "city", "state", "country", "country_code")}
                    for loc in raw_data.get("locations") or []
                    if isinstance(loc, dict)
                ]
            },
        )
