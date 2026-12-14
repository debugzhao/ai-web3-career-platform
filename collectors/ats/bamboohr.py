"""BambooHR collector, using the JSON endpoints behind every public careers page (no API key).

`ats_slug` is the BambooHR subdomain ("bitso" -> bitso.bamboohr.com). The list endpoint has no
description or publish date, so each opening's detail is fetched as well.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from collectors.core.base import BaseCollector, FetchResult, NormalizedJob, SourceConfig, infer_work_mode
from collectors.core.http_client import FetchError

LIST_URL = "https://{slug}.bamboohr.com/careers/list"
DETAIL_URL = "https://{slug}.bamboohr.com/careers/{id}/detail"
JOB_URL = "https://{slug}.bamboohr.com/careers/{id}"
# `locationType` codes used by the careers page.
LOCATION_TYPES = {"0": "onsite", "1": "remote", "2": "hybrid"}
EMPLOYMENT_TYPES = {
    "full-time": "Full-time",
    "part-time": "Part-time",
    "contractor": "Contract",
    "contract": "Contract",
    "intern": "Internship",
    "internship": "Internship",
    "temporary": "Temporary",
}


def _date(value: Any) -> datetime | None:
    """`datePosted` is a plain date: "2026-04-10"."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


class BambooHRCollector(BaseCollector):
    source = "bamboohr"

    async def fetch_jobs(self, source_config: SourceConfig) -> FetchResult:
        slug = source_config.ats_slug
        data, failure = await self._get(LIST_URL.format(slug=slug))
        if failure:
            return failure
        if not isinstance(data, dict) or not isinstance(data.get("result"), list):
            return FetchResult.failure("unexpected BambooHR payload: missing 'result' list")

        async def with_detail(opening: Any) -> Any:
            if not isinstance(opening, dict) or opening.get("id") is None:
                return opening
            try:
                detail = await self.client.get_json(DETAIL_URL.format(slug=slug, id=opening["id"]))
                job_opening = (detail.get("result") or {}).get("jobOpening") if isinstance(detail, dict) else None
            except FetchError:
                # Keep the opening with its list fields; a missing description is not a missing job.
                job_opening = None
            return {**opening, "slug": slug, "detail": job_opening if isinstance(job_opening, dict) else {}}

        raw_jobs = await asyncio.gather(*(with_detail(o) for o in data["result"]))
        jobs, malformed = self.parse_all(list(raw_jobs))
        # The list returns every open position; one we could not parse makes the sync partial.
        return FetchResult(jobs=jobs, succeeded=True, is_full_sync=malformed == 0)

    def parse_job(self, raw_data: dict[str, Any]) -> NormalizedJob | None:
        job_id = raw_data.get("id")
        title = (raw_data.get("jobOpeningName") or "").strip()
        slug = raw_data.get("slug")
        if job_id is None or not title or not slug:
            return None
        detail = raw_data.get("detail") or {}

        location = raw_data.get("location") or {}
        ats_location = raw_data.get("atsLocation") or {}
        city = location.get("city") or ats_location.get("city")
        state = location.get("state") or ats_location.get("state")
        country = ats_location.get("country")
        location_raw = ", ".join(p for p in (city, state, country) if p) or None

        work_mode = LOCATION_TYPES.get(str(raw_data.get("locationType")))
        if work_mode is None:
            work_mode = "remote" if raw_data.get("isRemote") else infer_work_mode(location_raw, title)
        employment = str(raw_data.get("employmentStatusLabel") or "").strip().lower()

        return NormalizedJob(
            source=self.source,
            external_job_id=str(job_id),
            title=title,
            apply_url=detail.get("jobOpeningShareUrl") or JOB_URL.format(slug=slug, id=job_id),
            department=raw_data.get("departmentLabel") or None,
            city=city or None,
            location_raw=location_raw,
            work_mode=work_mode,
            employment_type=EMPLOYMENT_TYPES.get(employment),
            description=detail.get("description") or None,
            description_fetched=bool(detail),
            published_at=_date(detail.get("datePosted")),
            raw={k: v for k, v in raw_data.items() if k not in ("detail", "slug")}
            | {k: detail.get(k) for k in ("datePosted", "minimumExperience", "compensation") if k in detail},
        )
