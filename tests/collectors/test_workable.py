import json
from pathlib import Path

import httpx
import respx

from collectors.ats.workable import WorkableCollector
from collectors.core.base import SourceConfig
from collectors.core.http_client import HttpClient

FIXTURE = json.loads((Path(__file__).parents[1] / "fixtures/workable/widget.json").read_text())
URL = "https://apply.workable.com/api/v1/widget/accounts/acme"
CONFIG = SourceConfig(company_slug="acme", ats="workable", ats_slug="acme")
REMOTE, OFFICE, BROKEN = FIXTURE["jobs"]


async def _no_sleep(_: float) -> None:
    return None


def _collector() -> WorkableCollector:
    return WorkableCollector(HttpClient(sleep=_no_sleep))


def test_parse_job_maps_fields_from_fixture():
    job = _collector().parse_job(REMOTE)

    assert job.source == "workable"
    assert job.external_job_id == "81B46579FE"
    assert job.title == REMOTE["title"]
    assert job.apply_url == REMOTE["url"]
    assert job.location_raw == "Paris, France"
    assert (job.city, job.country) == ("Paris", "FR")
    assert job.work_mode == "remote"
    assert job.employment_type == "Full-time"
    assert job.department == "Open Source"
    assert job.published_at.isoformat() == "2026-05-29T00:00:00+00:00"
    assert job.description == REMOTE["description"]
    assert "description" not in job.raw


def test_missing_values_stay_none():
    job = _collector().parse_job(OFFICE)

    assert job.work_mode == "unknown"
    assert (job.employment_type, job.department, job.country, job.published_at) == (None, None, None, None)
    assert job.location_raw == "New York, United States"


def test_posting_without_title_is_skipped():
    assert _collector().parse_job(BROKEN) is None


@respx.mock
async def test_fetch_jobs_requests_details():
    route = respx.get(URL).mock(return_value=httpx.Response(200, json=FIXTURE))
    result = await _collector().fetch_jobs(CONFIG)

    assert route.calls[0].request.url.params["details"] == "true"
    assert result.succeeded and result.is_full_sync
    assert {j.external_job_id for j in result.jobs} == {"81B46579FE", "AAAA111122"}


@respx.mock
async def test_fetch_jobs_fails_on_bad_payload():
    respx.get(URL).mock(return_value=httpx.Response(200, json={"name": "Acme"}))
    result = await _collector().fetch_jobs(CONFIG)
    assert not result.succeeded and "jobs" in result.error
