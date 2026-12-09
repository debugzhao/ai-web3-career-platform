import json
from pathlib import Path

import httpx
import respx

from collectors.ats.ashby import AshbyCollector
from collectors.core.base import SourceConfig
from collectors.core.http_client import HttpClient

FIXTURE = json.loads((Path(__file__).parents[1] / "fixtures/ashby/job_board.json").read_text())
URL = "https://api.ashbyhq.com/posting-api/job-board/acme"
CONFIG = SourceConfig(company_slug="acme", ats="ashby", ats_slug="acme")
WITH_PAY, NO_PAY, UNLISTED = FIXTURE["jobs"]


async def _no_sleep(_: float) -> None:
    return None


def _collector() -> AshbyCollector:
    return AshbyCollector(HttpClient(sleep=_no_sleep))


def test_parse_job_maps_fields_from_fixture():
    job = _collector().parse_job(WITH_PAY)

    assert job.source == "ashby"
    assert job.external_job_id == WITH_PAY["id"]
    assert job.title == WITH_PAY["title"]
    assert job.apply_url == WITH_PAY["jobUrl"]
    assert job.location_raw == WITH_PAY["location"]
    assert job.work_mode == "remote"
    assert job.employment_type == "Full-time"
    assert job.published_at.isoformat().startswith("2024-03-04T14:29:08")


def test_structured_salary_is_used():
    job = _collector().parse_job(WITH_PAY)
    assert (job.salary_min, job.salary_max, job.currency, job.salary_period) == (150000, 250000, "EUR", "Year")


def test_missing_compensation_leaves_salary_none():
    job = _collector().parse_job(NO_PAY)
    assert (job.salary_min, job.salary_max, job.currency, job.salary_period) == (None, None, None, None)


def test_unlisted_posting_is_skipped():
    assert UNLISTED["isListed"] is False
    assert _collector().parse_job(UNLISTED) is None


@respx.mock
async def test_fetch_jobs_excludes_unlisted():
    route = respx.get(URL).mock(return_value=httpx.Response(200, json=FIXTURE))
    result = await _collector().fetch_jobs(CONFIG)

    assert route.calls[0].request.url.params["includeCompensation"] == "true"
    assert result.succeeded and result.is_full_sync
    assert {j.external_job_id for j in result.jobs} == {WITH_PAY["id"], NO_PAY["id"]}


@respx.mock
async def test_fetch_jobs_404_is_failure():
    respx.get(URL).mock(return_value=httpx.Response(404))
    result = await _collector().fetch_jobs(CONFIG)
    assert not result.succeeded and result.status_code == 404
