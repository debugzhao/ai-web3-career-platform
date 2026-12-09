"""Ashby Job Posting API collector (technical-design.md §4.1)."""

from __future__ import annotations

from typing import Any

from collectors.core.base import (
    BaseCollector,
    FetchResult,
    NormalizedJob,
    SourceConfig,
    infer_work_mode,
    parse_datetime,
)

API_URL = "https://api.ashbyhq.com/posting-api/job-board/{slug}"

WORKPLACE_TYPES = {"remote": "remote", "hybrid": "hybrid", "onsite": "onsite", "on-site": "onsite"}
EMPLOYMENT_TYPES = {
    "FullTime": "Full-time",
    "PartTime": "Part-time",
    "Contract": "Contract",
    "Intern": "Internship",
    "Temporary": "Temporary",
}
SALARY_PERIODS = {"1 YEAR": "Year", "1 MONTH": "Month", "1 WEEK": "Week", "1 DAY": "Day", "1 HOUR": "Hour"}


def _salary(compensation: dict[str, Any] | None) -> tuple[float | None, float | None, str | None, str | None]:
    """Take the structured Salary component only; never parse free text (M0-COL-03 constraint)."""
    for comp in (compensation or {}).get("summaryComponents") or []:
        if comp.get("compensationType") == "Salary" and comp.get("minValue") is not None:
            return (
                comp.get("minValue"),
                comp.get("maxValue"),
                comp.get("currencyCode"),
                SALARY_PERIODS.get(comp.get("interval")),
            )
    return None, None, None, None


class AshbyCollector(BaseCollector):
    source = "ashby"

    async def fetch_jobs(self, source_config: SourceConfig) -> FetchResult:
        data, failure = await self._get(
            API_URL.format(slug=source_config.ats_slug), params={"includeCompensation": "true"}
        )
        if failure:
            return failure
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            return FetchResult.failure("unexpected Ashby payload: missing 'jobs' list")
        jobs, malformed = self.parse_all(data["jobs"])
        # A posting we could not parse must not be treated as removed, so the sync is partial.
        return FetchResult(jobs=jobs, succeeded=True, is_full_sync=malformed == 0)

    def parse_job(self, raw_data: dict[str, Any]) -> NormalizedJob | None:
        if raw_data.get("isListed") is False:
            return None
        job_id = raw_data.get("id")
        title = (raw_data.get("title") or "").strip()
        url = raw_data.get("jobUrl") or raw_data.get("applyUrl")
        if not job_id or not title or not url:
            return None

        location = raw_data.get("location")
        workplace = str(raw_data.get("workplaceType") or "").lower()
        work_mode = WORKPLACE_TYPES.get(workplace)
        if work_mode is None:
            work_mode = "remote" if raw_data.get("isRemote") else infer_work_mode(location)
        salary_min, salary_max, currency, period = _salary(raw_data.get("compensation"))

        return NormalizedJob(
            source=self.source,
            external_job_id=str(job_id),
            title=title,
            apply_url=url,
            department=raw_data.get("department") or raw_data.get("team"),
            location_raw=location,
            work_mode=work_mode,
            employment_type=EMPLOYMENT_TYPES.get(raw_data.get("employmentType")),
            salary_min=salary_min,
            salary_max=salary_max,
            currency=currency,
            salary_period=period,
            description=raw_data.get("descriptionPlain") or raw_data.get("descriptionHtml"),
            published_at=parse_datetime(raw_data.get("publishedAt")),
            raw={k: v for k, v in raw_data.items() if k not in ("descriptionHtml", "descriptionPlain")},
        )
