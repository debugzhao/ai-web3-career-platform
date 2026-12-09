import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
import respx

from collectors.ats.lever import LeverCollector
from collectors.core.base import SourceConfig
from collectors.core.http_client import HttpClient

FIXTURE = json.loads((Path(__file__).parents[1] / "fixtures/lever/postings.json").read_text())
US_URL = "https://api.lever.co/v0/postings/acme"
EU_URL = "https://api.eu.lever.co/v0/postings/acme"
CONFIG = SourceConfig(company_slug="acme", ats="lever", ats_slug="acme")


async def _no_sleep(_: float) -> None:
    return None


def _collector() -> LeverCollector:
    return LeverCollector(HttpClient(sleep=_no_sleep))


def test_parse_job_maps_fields_from_fixture():
    raw = FIXTURE[0]
    job = _collector().parse_job(raw)

    assert job.source == "lever"
    assert job.external_job_id == raw["id"]
    assert job.title == raw["text"]
    assert job.apply_url == raw["hostedUrl"]
    assert job.location_raw == raw["categories"]["location"]
    assert job.work_mode == "hybrid"
    assert job.employment_type == raw["categories"]["commitment"]
    assert job.country == "US"
    assert (job.salary_min, job.salary_max, job.currency, job.salary_period) == (85000, 175000, "USD", "Year")


def test_created_at_millis_converted_to_aware_datetime():
    job = _collector().parse_job(FIXTURE[0])
    assert job.published_at == datetime.fromtimestamp(FIXTURE[0]["createdAt"] / 1000, tz=timezone.utc)
    assert job.published_at.tzinfo is not None


def test_missing_created_at_and_salary_stay_none():
    raw = {k: v for k, v in FIXTURE[1].items() if k not in ("createdAt", "salaryRange")}
    job = _collector().parse_job(raw)
    assert job.published_at is None
    assert (job.salary_min, job.salary_max, job.currency, job.salary_period) == (None, None, None, None)


@respx.mock
async def test_falls_back_to_eu_host_on_404():
    us = respx.get(US_URL).mock(return_value=httpx.Response(404, json={"ok": False}))
    eu = respx.get(EU_URL).mock(return_value=httpx.Response(200, json=FIXTURE))
    result = await _collector().fetch_jobs(CONFIG)

    assert us.call_count == 1 and eu.call_count == 1
    assert result.succeeded and result.is_full_sync and len(result.jobs) == 2


@respx.mock
async def test_both_hosts_404_is_failure():
    respx.get(US_URL).mock(return_value=httpx.Response(404))
    respx.get(EU_URL).mock(return_value=httpx.Response(404))
    result = await _collector().fetch_jobs(CONFIG)

    assert not result.succeeded and not result.is_full_sync and result.status_code == 404


@respx.mock
async def test_non_404_error_does_not_try_eu():
    respx.get(US_URL).mock(return_value=httpx.Response(403))
    eu = respx.get(EU_URL).mock(return_value=httpx.Response(200, json=FIXTURE))
    result = await _collector().fetch_jobs(CONFIG)

    assert not result.succeeded and result.status_code == 403 and eu.call_count == 0


@respx.mock
async def test_empty_list_is_successful_full_sync():
    respx.get(US_URL).mock(return_value=httpx.Response(200, json=[]))
    result = await _collector().fetch_jobs(CONFIG)

    assert result.succeeded and result.is_full_sync and result.jobs == []
