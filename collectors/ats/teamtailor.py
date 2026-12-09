"""Teamtailor collector, using the public RSS feed every career site exposes (no API key).

`ats_slug` is the Teamtailor subdomain ("bitrefill" -> bitrefill.teamtailor.com).
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Any

from collectors.core.base import BaseCollector, FetchResult, NormalizedJob, SourceConfig, infer_work_mode
from collectors.core.http_client import FetchError
from collectors.core.xmlfeed import child_text, parse_xml

FEED_URL = "https://{slug}.teamtailor.com/jobs.rss"
TT = "{https://teamtailor.com/locations}"
# <remoteStatus> values; "temporary" (remote for now) says nothing durable about the role.
REMOTE_STATUS = {"fully": "remote", "hybrid": "hybrid", "none": "onsite"}


def _published(value: str | None) -> datetime | None:
    """RSS pubDate is RFC 2822: "Wed, 02 Dec 2026 20:20:55 +0100"."""
    if not value:
        return None
    try:
        dt = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    return dt if dt.tzinfo else None


class TeamtailorCollector(BaseCollector):
    source = "teamtailor"

    async def fetch_jobs(self, source_config: SourceConfig) -> FetchResult:
        try:
            text = await self.client.get_text(FEED_URL.format(slug=source_config.ats_slug))
        except FetchError as exc:
            return FetchResult.failure(str(exc), exc.status_code)
        try:
            root = parse_xml(text)
        except ValueError as exc:
            return FetchResult.failure(f"unexpected Teamtailor feed: {exc}")
        channel = root.find("channel")
        if root.tag != "rss" or channel is None:
            return FetchResult.failure("unexpected Teamtailor feed: not an RSS channel")

        raw_jobs = [self._to_dict(item) for item in channel.findall("item")]
        jobs, malformed = self.parse_all(raw_jobs)
        # The feed lists every published job; one we could not parse makes the sync partial.
        return FetchResult(jobs=jobs, succeeded=True, is_full_sync=malformed == 0)

    @staticmethod
    def _to_dict(item: ET.Element) -> dict[str, Any]:
        locations = []
        for loc in item.findall(f"{TT}locations/{TT}location"):
            locations.append({k: child_text(loc, f"{TT}{k}") for k in ("name", "city", "country")})
        return {
            "title": child_text(item, "title"),
            "description": child_text(item, "description"),
            "pubDate": child_text(item, "pubDate"),
            "link": child_text(item, "link"),
            "remoteStatus": child_text(item, "remoteStatus"),
            "guid": child_text(item, "guid"),
            "department": child_text(item, f"{TT}department"),
            "role": child_text(item, f"{TT}role"),
            "locations": locations,
        }

    def parse_job(self, raw_data: dict[str, Any]) -> NormalizedJob | None:
        title, url = raw_data.get("title"), raw_data.get("link")
        job_id = raw_data.get("guid") or url
        if not title or not url or not job_id:
            return None

        locations = raw_data.get("locations") or []
        places = []
        for loc in locations:
            place = ", ".join(p for p in (loc.get("city"), loc.get("country")) if p) or loc.get("name")
            if place and place not in places:
                places.append(place)
        location = "; ".join(places) or None
        first = locations[0] if locations else {}
        work_mode = REMOTE_STATUS.get(str(raw_data.get("remoteStatus") or "").lower()) or infer_work_mode(
            *(loc.get("name") for loc in locations), title
        )

        return NormalizedJob(
            source=self.source,
            external_job_id=str(job_id),
            title=title,
            apply_url=url,
            department=raw_data.get("department"),
            city=first.get("city") if len(places) == 1 else None,
            location_raw=location,
            work_mode=work_mode,
            description=raw_data.get("description"),
            published_at=_published(raw_data.get("pubDate")),
            raw={k: v for k, v in raw_data.items() if k != "description"},
        )
