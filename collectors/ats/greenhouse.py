"""Greenhouse Job Board API collector (technical-design.md §4.1)."""

from __future__ import annotations

import html
from typing import Any

from collectors.core.base import (
    BaseCollector,
    FetchResult,
    NormalizedJob,
    SourceConfig,
    infer_work_mode,
    parse_datetime,
)

API_URL = "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"
# Custom fields boards use to state the workplace type explicitly.
WORKPLACE_FIELDS = {"location type", "workplace type", "work type", "remote", "workplace"}


class GreenhouseCollector(BaseCollector):
    source = "greenhouse"

    async def fetch_jobs(self, source_config: SourceConfig) -> FetchResult:
        data, failure = await self._get(API_URL.format(slug=source_config.ats_slug), params={"content": "true"})
        if failure:
            return failure
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            return FetchResult.failure("unexpected Greenhouse payload: missing 'jobs' list")

        raw_jobs = data["jobs"]
        jobs, malformed = self.parse_all(raw_jobs)
        # The endpoint returns every posting in one response; meta.total confirms nothing was cut off.
        total = (data.get("meta") or {}).get("total")
        # A posting we could not parse must not be treated as removed, so the sync is partial.
        is_full = (total is None or total == len(raw_jobs)) and malformed == 0
        return FetchResult(jobs=jobs, succeeded=True, is_full_sync=is_full)

    def parse_job(self, raw_data: dict[str, Any]) -> NormalizedJob | None:
        job_id = raw_data.get("id")
        title = (raw_data.get("title") or "").strip()
        url = raw_data.get("absolute_url")
        if job_id is None or not title or not url:
            return None

        location = (raw_data.get("location") or {}).get("name")
        departments = raw_data.get("departments") or []
        content = raw_data.get("content")
        workplace = [
            str(m.get("value"))
            for m in raw_data.get("metadata") or []
            if isinstance(m, dict) and str(m.get("name", "")).strip().lower() in WORKPLACE_FIELDS and m.get("value")
        ]
        # Explicit workplace metadata wins; fall back to the location text.
        work_mode = infer_work_mode(*workplace)
        if work_mode == "unknown":
            work_mode = infer_work_mode(location)

        return NormalizedJob(
            source=self.source,
            external_job_id=str(job_id),
            title=title,
            apply_url=url,
            department=departments[0].get("name") if departments else None,
            location_raw=location,
            work_mode=work_mode,
            # Greenhouse HTML-escapes the description body.
            description=html.unescape(content) if content else None,
            published_at=parse_datetime(raw_data.get("first_published")),
            raw={k: v for k, v in raw_data.items() if k != "content"},
        )
