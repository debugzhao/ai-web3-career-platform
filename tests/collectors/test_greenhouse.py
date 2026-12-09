import html
import json
from pathlib import Path

import httpx
import respx

from collectors.ats.greenhouse import GreenhouseCollector
from collectors.core.base import SourceConfig
from collectors.core.http_client import HttpClient

FIXTURE = json.loads((Path(__file__).parents[1] / "fixtures/greenhouse/jobs.json").read_text())
URL = "https://boards-api.greenhouse.io/v1/boards/acme/jobs"
CONFIG = SourceConfig(company_slug="acme", ats="greenhouse", ats_slug="acme")


async def _no_sleep(_: float) -> None:
    return None


def _collector() -> GreenhouseCollector:
    return GreenhouseCollector(HttpClient(sleep=_no_sleep))


def test_parse_job_maps_fields_from_fixture():
    raw = FIXTURE["jobs"][0]
    job = _collector().parse_job(raw)

    assert job.source == "greenhouse"
    assert job.external_job_id == str(raw["id"])
    assert job.title == raw["title"]
    assert job.apply_url == raw["absolute_url"]
    assert job.location_raw == raw["location"]["name"]
    assert job.description == html.unescape(raw["content"])
    assert job.department == raw["departments"][0]["name"]
    assert job.published_at is not None and job.published_at.isoformat().startswith("2026-10-19T11:17:24")
    assert "content" not in job.raw


def test_missing_first_published_stays_none():
    raw = FIXTURE["jobs"][2]
    assert raw["first_published"] is None
    assert _collector().parse_job(raw).published_at is None


def test_work_mode_explicit_metadata_wins_over_location_text():
    # Fixture job 2 lists "Remote-Friendly" in its locations but the employer's
    # "Location Type" field says On-Site; the explicit field is authoritative.
    raw = FIXTURE["jobs"][1]
    assert "remote" in raw["location"]["name"].lower()
    assert _collector().parse_job(raw).work_mode == "onsite"


def test_work_mode_falls_back_to_location_text():
    raw = dict(FIXTURE["jobs"][0], metadata=None, location={"name": "Remote - US"})
    assert _collector().parse_job(raw).work_mode == "remote"
    raw = dict(FIXTURE["jobs"][0], metadata=None, location={"name": "Singapore"})
    assert _collector().parse_job(raw).work_mode == "unknown"


def test_parse_job_skips_incomplete_posting():
    assert _collector().parse_job({"id": 1, "title": "", "absolute_url": "https://x"}) is None


@respx.mock
async def test_fetch_jobs_full_sync():
    respx.get(URL).mock(return_value=httpx.Response(200, json=FIXTURE))
    result = await _collector().fetch_jobs(CONFIG)

    assert result.succeeded and result.is_full_sync
    assert len(result.jobs) == len(FIXTURE["jobs"])


@respx.mock
async def test_fetch_jobs_partial_when_total_mismatch():
    payload = {"jobs": FIXTURE["jobs"][:1], "meta": {"total": 3}}
    respx.get(URL).mock(return_value=httpx.Response(200, json=payload))
    result = await _collector().fetch_jobs(CONFIG)

    assert result.succeeded and not result.is_full_sync


@respx.mock
async def test_fetch_jobs_404_reports_failure_without_retry():
    route = respx.get(URL).mock(return_value=httpx.Response(404, json={"status": 404}))
    result = await _collector().fetch_jobs(CONFIG)

    assert not result.succeeded and not result.is_full_sync
    assert result.status_code == 404 and "404" in result.error
    assert route.call_count == 1


@respx.mock
async def test_fetch_jobs_malformed_payload_is_failure():
    respx.get(URL).mock(return_value=httpx.Response(200, json={"unexpected": True}))
    result = await _collector().fetch_jobs(CONFIG)

    assert not result.succeeded


@respx.mock
async def test_malformed_posting_is_skipped_not_raised():
    bad = dict(FIXTURE["jobs"][0], id=999, location="not-an-object")
    payload = {"jobs": [bad, FIXTURE["jobs"][1]], "meta": {"total": 2}}
    respx.get(URL).mock(return_value=httpx.Response(200, json=payload))
    result = await _collector().fetch_jobs(CONFIG)
    assert result.succeeded and [j.external_job_id for j in result.jobs] == [str(FIXTURE["jobs"][1]["id"])]
    assert not result.is_full_sync  # an unparsed posting must not count as removed
