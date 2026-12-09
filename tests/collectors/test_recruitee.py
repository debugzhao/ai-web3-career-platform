import json
from pathlib import Path

import httpx
import respx

from collectors.ats.recruitee import RecruiteeCollector
from collectors.core.base import SourceConfig
from collectors.core.http_client import HttpClient

FIXTURE = json.loads((Path(__file__).parents[1] / "fixtures/recruitee/offers.json").read_text())
URL = "https://acme.recruitee.com/api/offers/"
CONFIG = SourceConfig(company_slug="acme", ats="recruitee", ats_slug="acme")
REMOTE, HYBRID, DRAFT = FIXTURE["offers"]


async def _no_sleep(_: float) -> None:
    return None


def _collector() -> RecruiteeCollector:
    return RecruiteeCollector(HttpClient(sleep=_no_sleep))


def test_parse_job_maps_fields_from_fixture():
    job = _collector().parse_job(REMOTE)

    assert job.source == "recruitee"
    assert job.external_job_id == "2859118"
    assert job.title == REMOTE["title"]
    assert job.apply_url == REMOTE["careers_url"]
    assert job.location_raw == "Tbilisi, Georgia"
    assert (job.city, job.country) == ("Tbilisi", "GE")
    assert job.work_mode == "remote"
    assert job.employment_type == "Full-time"
    assert (job.salary_min, job.salary_max, job.currency, job.salary_period) == (60000.0, 90000.0, "EUR", "Year")
    assert job.published_at.isoformat() == "2026-12-07T13:44:02+00:00"
    assert "Join the team." in job.description and "Fluent English" in job.description
    assert "description" not in job.raw and job.raw["locations"][0]["country_code"] == "GE"


def test_hybrid_flag_wins_and_missing_values_stay_none():
    job = _collector().parse_job(HYBRID)

    assert job.work_mode == "hybrid"
    assert job.employment_type == "Contract"
    assert (job.salary_min, job.salary_max, job.currency, job.salary_period) == (None, None, None, None)
    assert job.published_at is None


def test_unpublished_offer_is_skipped():
    assert _collector().parse_job(DRAFT) is None


@respx.mock
async def test_fetch_jobs_returns_published_offers():
    respx.get(URL).mock(return_value=httpx.Response(200, json=FIXTURE))
    result = await _collector().fetch_jobs(CONFIG)

    assert result.succeeded and result.is_full_sync
    assert {j.external_job_id for j in result.jobs} == {"2859118", "2859200"}


@respx.mock
async def test_fetch_jobs_fails_on_404_and_bad_payload():
    respx.get(URL).mock(return_value=httpx.Response(404))
    result = await _collector().fetch_jobs(CONFIG)
    assert not result.succeeded and result.status_code == 404

    respx.get(URL).mock(return_value=httpx.Response(200, json=[]))
    result = await _collector().fetch_jobs(CONFIG)
    assert not result.succeeded and "offers" in result.error
