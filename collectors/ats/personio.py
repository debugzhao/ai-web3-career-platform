"""Personio XML feed collector (public feed, one subdomain per company).

`ats_slug` is the Personio subdomain ("gnosis" -> gnosis.jobs.personio.de) or a full host
("acme.jobs.personio.com") for accounts on the .com domain.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any

from collectors.core.base import BaseCollector, FetchResult, NormalizedJob, SourceConfig, infer_work_mode, parse_datetime
from collectors.core.http_client import FetchError
from collectors.core.xmlfeed import child_text, parse_xml

# Personio `schedule` and `employmentType` values -> our employment type; schedule is checked last.
EMPLOYMENT_TYPES = {
    "intern": "Internship",
    "trainee": "Internship",
    "working_student": "Internship",
    "freelance": "Contract",
    "temporary": "Temporary",
}
SCHEDULES = {"full-time": "Full-time", "part-time": "Part-time"}


def feed_host(ats_slug: str) -> str:
    return ats_slug if "." in ats_slug else f"{ats_slug}.jobs.personio.de"


class PersonioCollector(BaseCollector):
    source = "personio"

    async def fetch_jobs(self, source_config: SourceConfig) -> FetchResult:
        host = feed_host(source_config.ats_slug)
        try:
            text = await self.client.get_text(f"https://{host}/xml", params={"language": "en"})
        except FetchError as exc:
            return FetchResult.failure(str(exc), exc.status_code)
        try:
            root = parse_xml(text)
        except ValueError as exc:
            return FetchResult.failure(f"unexpected Personio feed: {exc}")
        if root.tag != "workzag-jobs":
            return FetchResult.failure(f"unexpected Personio feed: root element <{root.tag}>")

        raw_jobs = [self._to_dict(position, host) for position in root.findall("position")]
        jobs, malformed = self.parse_all(raw_jobs)
        # The feed lists every published position; one we could not parse makes the sync partial.
        return FetchResult(jobs=jobs, succeeded=True, is_full_sync=malformed == 0)

    @staticmethod
    def _to_dict(position: ET.Element, host: str) -> dict[str, Any]:
        offices = [child_text(position, "office")]
        offices += [(o.text or "").strip() for o in position.findall("additionalOffices/office")]
        sections = []
        for section in position.findall("jobDescriptions/jobDescription"):
            name, value = child_text(section, "name"), child_text(section, "value")
            if value:
                sections.append(f"<h3>{name}</h3>{value}" if name else value)
        return {
            "host": host,
            "offices": [o for o in offices if o],
            "description": "\n".join(sections) or None,
            **{
                tag: child_text(position, tag)
                for tag in (
                    "id", "name", "department", "recruitingCategory", "employmentType", "seniority", "schedule",
                    "yearsOfExperience", "occupation", "occupationCategory", "createdAt", "applyUrl",
                )
            },
        }

    def parse_job(self, raw_data: dict[str, Any]) -> NormalizedJob | None:
        job_id, title = raw_data.get("id"), raw_data.get("name")
        if not job_id or not title:
            return None
        offices = raw_data.get("offices") or []
        location = "; ".join(offices) or None
        employment = EMPLOYMENT_TYPES.get(str(raw_data.get("employmentType") or "").lower()) or SCHEDULES.get(
            str(raw_data.get("schedule") or "").lower()
        )
        return NormalizedJob(
            source=self.source,
            external_job_id=str(job_id),
            title=title,
            apply_url=raw_data.get("applyUrl") or f"https://{raw_data['host']}/job/{job_id}",
            department=raw_data.get("department"),
            location_raw=location,
            work_mode=infer_work_mode(location, title),
            employment_type=employment,
            description=raw_data.get("description"),
            published_at=parse_datetime(raw_data.get("createdAt")),
            raw={k: v for k, v in raw_data.items() if k not in ("description", "host")},
        )
