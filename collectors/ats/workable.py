"""Workable public job widget collector (the endpoint behind apply.workable.com career pages)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from collectors.core.base import BaseCollector, FetchResult, NormalizedJob, SourceConfig, infer_work_mode

API_URL = "https://apply.workable.com/api/v1/widget/accounts/{slug}"


def _published(value: Any) -> datetime | None:
    """`published_on` is a date ("2026-05-29"); keep it as midnight UTC of that day."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value.strip()[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


class WorkableCollector(BaseCollector):
    source = "workable"

    async def fetch_jobs(self, source_config: SourceConfig) -> FetchResult:
        # details=true adds the JD body to each posting.
        data, failure = await self._get(API_URL.format(slug=source_config.ats_slug), params={"details": "true"})
        if failure:
            return failure
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            return FetchResult.failure("unexpected Workable payload: missing 'jobs' list")
        jobs, malformed = self.parse_all(data["jobs"])
        # The widget lists every published posting; a posting we could not parse makes the sync partial.
        return FetchResult(jobs=jobs, succeeded=True, is_full_sync=malformed == 0)

    def parse_job(self, raw_data: dict[str, Any]) -> NormalizedJob | None:
        job_id = raw_data.get("shortcode")
        title = (raw_data.get("title") or "").strip()
        url = raw_data.get("url") or raw_data.get("shortlink") or raw_data.get("application_url")
        if not job_id or not title or not url:
            return None

        city, country = raw_data.get("city"), raw_data.get("country")
        location = ", ".join(p for p in (city, country) if p) or None
        # `telecommuting` is Workable's remote flag; the title is the only other hint the widget gives.
        work_mode = "remote" if raw_data.get("telecommuting") else infer_work_mode(title)
        locations = [loc for loc in raw_data.get("locations") or [] if isinstance(loc, dict)]
        code = next((loc.get("countryCode") for loc in locations if loc.get("countryCode")), None)

        return NormalizedJob(
            source=self.source,
            external_job_id=str(job_id),
            title=title,
            apply_url=url,
            department=raw_data.get("department") or None,
            country=code,
            city=city or None,
            location_raw=location,
            work_mode=work_mode,
            employment_type=raw_data.get("employment_type") or None,
            description=raw_data.get("description") or None,
            published_at=_published(raw_data.get("published_on")),
            raw={k: v for k, v in raw_data.items() if k != "description"},
        )
