"""Workday collector, using the job search endpoint behind every public Workday career site.

`ats_slug` is "tenant/wdN/site", e.g. "nvidia/wd5/NVIDIAExternalCareerSite" for
https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite.

Three things shape this adapter:
- Search returns 20 postings per request and never more than RESULT_CAP in total. A larger board
  is fetched once per value of a single-valued facet (job category, job type) and merged.
- The description is only on the per-posting detail endpoint. Fetching it for every posting would
  mean thousands of requests per sync, so this adapter does not collect descriptions.
- The publish date is relative ("Posted 3 Days Ago"); it is kept to day precision and left
  unknown for "Posted 30+ Days Ago".
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

from collectors.core.base import BaseCollector, FetchResult, NormalizedJob, SourceConfig, infer_work_mode
from collectors.core.http_client import FetchError

PAGE_SIZE = 20
RESULT_CAP = 2000
# Facets where each posting has exactly one value, in order of preference for splitting a large board.
SPLIT_FACETS = ("jobFamilyGroup", "workerSubType", "timeType")
SLUG_RE = re.compile(r"^([a-z0-9_-]+)/(wd\d+)/([A-Za-z0-9_-]+)$")
_POSTED_RE = re.compile(r"posted\s+(today|yesterday|(\d+)(\+)?\s+days?\s+ago)", re.IGNORECASE)


def parse_posted(value: Any, now: datetime) -> datetime | None:
    """Day-precision publish time from "Posted Today" / "Posted 3 Days Ago"; None when open-ended."""
    m = _POSTED_RE.search(value) if isinstance(value, str) else None
    if not m:
        return None
    word = m.group(1).lower()
    if m.group(3):  # "30+ Days Ago": only a lower bound, so the date is unknown
        return None
    days = 0 if word == "today" else 1 if word == "yesterday" else int(m.group(2))
    return (now - timedelta(days=days)).replace(hour=0, minute=0, second=0, microsecond=0)


def _facet_values(facets: Any, parameter: str) -> list[tuple[str, int]]:
    """(id, count) for every value of one facet; nested value groups are flattened."""
    for facet in facets if isinstance(facets, list) else []:
        if isinstance(facet, dict) and facet.get("facetParameter") == parameter:
            out: list[tuple[str, int]] = []
            stack = list(facet.get("values") or [])
            while stack:
                value = stack.pop()
                if isinstance(value, dict) and isinstance(value.get("values"), list):
                    stack.extend(value["values"])
                elif isinstance(value, dict) and value.get("id"):
                    out.append((str(value["id"]), int(value.get("count") or 0)))
            return out
    return []


class WorkdayCollector(BaseCollector):
    source = "workday"

    def __init__(self, client, now=lambda: datetime.now(timezone.utc)) -> None:  # noqa: ANN001
        super().__init__(client)
        self._now = now

    async def fetch_jobs(self, source_config: SourceConfig) -> FetchResult:
        m = SLUG_RE.match(source_config.ats_slug)
        if not m:
            return FetchResult.failure(f"invalid Workday ats_slug {source_config.ats_slug!r}, expected tenant/wdN/site")
        tenant, cluster, site = m.groups()
        host = f"https://{tenant}.{cluster}.myworkdayjobs.com"
        search_url = f"{host}/wday/cxs/{tenant}/{site}/jobs"

        first, failure = await self._search(search_url, {}, 0)
        if failure:
            return failure
        total = first.get("total")
        if not isinstance(first.get("jobPostings"), list) or not isinstance(total, int):
            return FetchResult.failure("unexpected Workday payload: missing 'jobPostings' or 'total'")

        postings: dict[str, dict[str, Any]] = {}
        complete = True
        if total < RESULT_CAP:
            complete, failure = await self._collect(search_url, {}, first, postings)
            if failure:
                return failure
        else:
            # The reported total is capped: walk the board one facet value at a time.
            split = next(
                (
                    (param, values)
                    for param in SPLIT_FACETS
                    if (values := _facet_values(first.get("facets"), param)) and max(c for _, c in values) < RESULT_CAP
                ),
                None,
            )
            if split is None:
                return FetchResult.failure(f"Workday board has {RESULT_CAP}+ postings and no facet to split it by")
            param, values = split
            for value_id, _count in values:
                page, failure = await self._search(search_url, {param: [value_id]}, 0)
                if failure:
                    return failure
                ok, failure = await self._collect(search_url, {param: [value_id]}, page, postings)
                if failure:
                    return failure
                complete = complete and ok
            # Every posting must be accounted for, or absent ones could be closed by mistake.
            complete = complete and len(postings) >= sum(c for _, c in values)

        now = self._now()
        raw_jobs = [{**p, "siteUrl": f"{host}/{site}", "fetchedAt": now} for p in postings.values()]
        jobs, malformed = self.parse_all(raw_jobs)
        return FetchResult(jobs=jobs, succeeded=True, is_full_sync=complete and malformed == 0)

    async def _search(self, url: str, facets: dict[str, list[str]], offset: int):
        body = {"appliedFacets": facets, "limit": PAGE_SIZE, "offset": offset, "searchText": ""}
        try:
            data = await self.client.post_json(url, body)
        except FetchError as exc:
            return None, FetchResult.failure(str(exc), exc.status_code)
        if not isinstance(data, dict):
            return None, FetchResult.failure("unexpected Workday payload: not an object")
        return data, None

    async def _collect(self, url: str, facets: dict[str, list[str]], first: dict[str, Any], into: dict[str, dict[str, Any]]):
        """Add every page of one query to `into`; returns (complete, failure)."""
        total = first.get("total") if isinstance(first.get("total"), int) else 0
        page, offset, seen = first, 0, 0
        while True:
            items = page.get("jobPostings") if isinstance(page.get("jobPostings"), list) else []
            for item in items:
                if isinstance(item, dict) and item.get("externalPath"):
                    into[item["externalPath"]] = item
            seen += len(items)
            offset += PAGE_SIZE
            if not items or offset >= total or offset >= RESULT_CAP:
                break
            page, failure = await self._search(url, facets, offset)
            if failure:
                return False, failure
        return seen >= total and total < RESULT_CAP, None

    def parse_job(self, raw_data: dict[str, Any]) -> NormalizedJob | None:
        title = (raw_data.get("title") or "").strip()
        path = raw_data.get("externalPath")
        site_url = raw_data.get("siteUrl")
        if not title or not path or not site_url:
            return None
        # The requisition id closes the path: /job/Santa-Clara/Senior-Engineer_JR2031197
        job_id = path.rsplit("_", 1)[-1] if "_" in path else path
        location = raw_data.get("locationsText") or None
        return NormalizedJob(
            source=self.source,
            external_job_id=job_id,
            title=title,
            apply_url=f"{site_url}{path}",
            location_raw=location,
            work_mode=infer_work_mode(location, title),
            published_at=parse_posted(raw_data.get("postedOn"), raw_data["fetchedAt"]),
            raw={k: raw_data.get(k) for k in ("title", "externalPath", "locationsText", "postedOn", "bulletFields")},
        )
