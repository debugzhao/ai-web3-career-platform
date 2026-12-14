"""BambooHR careers JSON and Workday job search collectors."""

import json
from datetime import datetime, timezone

import httpx
import respx

from collectors.ats.bamboohr import DETAIL_URL, LIST_URL, BambooHRCollector
from collectors.ats.workday import PAGE_SIZE, RESULT_CAP, WorkdayCollector, parse_posted
from collectors.core.base import SourceConfig
from collectors.core.http_client import HttpClient

NOW = datetime(2026, 12, 9, 7, 30, tzinfo=timezone.utc)


async def _no_sleep(_: float) -> None:
    return None


def _client() -> HttpClient:
    return HttpClient(sleep=_no_sleep, rate_per_host=0, max_retries=0)


# ---------------------------------------------------------------------------
# BambooHR
# ---------------------------------------------------------------------------

BAMBOO_LIST = {
    "meta": {"totalCount": 3},
    "result": [
        {
            "id": "379", "jobOpeningName": "Platform Tech Lead ", "departmentLabel": "Engineering",
            "employmentStatusLabel": "Full-Time", "location": {"city": None, "state": None},
            "atsLocation": {"country": "South Africa", "state": None, "city": None}, "isRemote": None, "locationType": "1",
        },
        {
            "id": "1002", "jobOpeningName": "Growth Marketing Specialist", "departmentLabel": "Bitso Business",
            "employmentStatusLabel": "Contractor", "location": {"city": "Mexico City", "state": "Cuauhtémoc"},
            "atsLocation": {"country": "Mexico"}, "isRemote": None, "locationType": "2",
        },
        {"id": "7", "jobOpeningName": "Office Manager", "location": {"city": "Lagos"}, "locationType": "0"},
    ],
}
BAMBOO_DETAIL = {
    "result": {
        "jobOpening": {
            "jobOpeningShareUrl": "https://yellowcard.bamboohr.com/careers/379",
            "description": "<p>Who We Are</p>", "datePosted": "2026-04-10", "minimumExperience": "Manager/Supervisor",
        }
    }
}


@respx.mock
async def test_bamboohr_merges_list_and_detail():
    respx.get(LIST_URL.format(slug="yellowcard")).mock(return_value=httpx.Response(200, json=BAMBOO_LIST))
    respx.get(DETAIL_URL.format(slug="yellowcard", id="379")).mock(return_value=httpx.Response(200, json=BAMBOO_DETAIL))
    respx.get(DETAIL_URL.format(slug="yellowcard", id="1002")).mock(return_value=httpx.Response(200, json={"result": {}}))
    respx.get(DETAIL_URL.format(slug="yellowcard", id="7")).mock(return_value=httpx.Response(500))

    result = await BambooHRCollector(_client()).fetch_jobs(SourceConfig("yellow-card", "bamboohr", "yellowcard"))

    assert result.succeeded and result.is_full_sync
    lead, growth, office = result.jobs
    assert (lead.source, lead.external_job_id, lead.title) == ("bamboohr", "379", "Platform Tech Lead")
    assert lead.work_mode == "remote"
    assert lead.location_raw == "South Africa"
    assert lead.employment_type == "Full-time"
    assert lead.description == "<p>Who We Are</p>"
    assert lead.published_at.isoformat() == "2026-04-10T00:00:00+00:00"
    assert lead.apply_url == "https://yellowcard.bamboohr.com/careers/379"
    assert lead.raw["minimumExperience"] == "Manager/Supervisor" and "detail" not in lead.raw

    assert growth.work_mode == "hybrid"
    assert (growth.location_raw, growth.city) == ("Mexico City, Cuauhtémoc, Mexico", "Mexico City")
    assert growth.employment_type == "Contract"
    assert growth.description is None and growth.published_at is None

    # A failed detail request keeps the opening; it must not look removed.
    assert office.work_mode == "onsite" and office.description is None
    assert office.apply_url == "https://yellowcard.bamboohr.com/careers/7"


@respx.mock
async def test_bamboohr_rejects_unexpected_payload():
    respx.get(LIST_URL.format(slug="x")).mock(return_value=httpx.Response(200, json={"error": "nope"}))
    result = await BambooHRCollector(_client()).fetch_jobs(SourceConfig("x", "bamboohr", "x"))
    assert not result.succeeded and "result" in result.error


# ---------------------------------------------------------------------------
# Workday
# ---------------------------------------------------------------------------

SEARCH_URL = "https://acme.wd5.myworkdayjobs.com/wday/cxs/acme/Careers/jobs"
CONFIG = SourceConfig("acme", "workday", "acme/wd5/Careers")


def _posting(n: int, posted="Posted Today") -> dict:
    return {
        "title": f"Engineer {n}", "externalPath": f"/job/Santa-Clara/Engineer-{n}_JR{n}",
        "locationsText": "US, CA, Santa Clara", "postedOn": posted, "bulletFields": [f"JR{n}"],
    }


def test_parse_posted():
    assert parse_posted("Posted Today", NOW).isoformat() == "2026-12-09T00:00:00+00:00"
    assert parse_posted("Posted Yesterday", NOW).isoformat() == "2026-12-08T00:00:00+00:00"
    assert parse_posted("Posted 5 Days Ago", NOW).isoformat() == "2026-12-04T00:00:00+00:00"
    assert parse_posted("Posted 30+ Days Ago", NOW) is None  # only a lower bound: unknown
    assert parse_posted(None, NOW) is None


@respx.mock
async def test_workday_paginates_a_small_board():
    def reply(request: httpx.Request) -> httpx.Response:
        offset = json.loads(request.content)["offset"]
        items = [_posting(n) for n in range(offset, min(offset + PAGE_SIZE, 45))]
        return httpx.Response(200, json={"total": 45, "jobPostings": items, "facets": []})

    route = respx.post(SEARCH_URL).mock(side_effect=reply)
    result = await WorkdayCollector(_client(), now=lambda: NOW).fetch_jobs(CONFIG)

    assert route.call_count == 3
    assert result.succeeded and result.is_full_sync and len(result.jobs) == 45
    job = result.jobs[0]
    assert (job.source, job.external_job_id, job.title) == ("workday", "JR0", "Engineer 0")
    assert job.apply_url == "https://acme.wd5.myworkdayjobs.com/Careers/job/Santa-Clara/Engineer-0_JR0"
    assert job.location_raw == "US, CA, Santa Clara"
    assert job.description is None
    assert job.published_at.isoformat() == "2026-12-09T00:00:00+00:00"


@respx.mock
async def test_workday_splits_a_capped_board_by_facet():
    groups = {"eng": 30, "sales": 5}
    facets = [{"facetParameter": "jobFamilyGroup", "values": [{"id": k, "count": v} for k, v in groups.items()]}]

    def reply(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        applied = body["appliedFacets"].get("jobFamilyGroup")
        if not applied:  # the unfiltered query reports the capped total
            return httpx.Response(200, json={"total": RESULT_CAP, "jobPostings": [_posting(1)], "facets": facets})
        group, offset = applied[0], body["offset"]
        base = 0 if group == "eng" else 1000
        items = [_posting(base + n) for n in range(offset, min(offset + PAGE_SIZE, groups[group]))]
        return httpx.Response(200, json={"total": groups[group], "jobPostings": items, "facets": facets})

    respx.post(SEARCH_URL).mock(side_effect=reply)
    result = await WorkdayCollector(_client(), now=lambda: NOW).fetch_jobs(CONFIG)

    assert result.succeeded and len(result.jobs) == 35
    assert result.is_full_sync  # every facet value fully walked and counts add up


@respx.mock
async def test_workday_capped_board_without_usable_facet_fails_safely():
    respx.post(SEARCH_URL).mock(return_value=httpx.Response(200, json={"total": RESULT_CAP, "jobPostings": [_posting(1)], "facets": []}))
    result = await WorkdayCollector(_client(), now=lambda: NOW).fetch_jobs(CONFIG)
    assert not result.succeeded and "facet" in result.error


@respx.mock
async def test_workday_incomplete_walk_is_a_partial_sync():
    # The board says 45 postings but the second page comes back empty.
    def reply(request: httpx.Request) -> httpx.Response:
        offset = json.loads(request.content)["offset"]
        items = [_posting(n) for n in range(PAGE_SIZE)] if offset == 0 else []
        return httpx.Response(200, json={"total": 45, "jobPostings": items, "facets": []})

    respx.post(SEARCH_URL).mock(side_effect=reply)
    result = await WorkdayCollector(_client(), now=lambda: NOW).fetch_jobs(CONFIG)
    assert result.succeeded and len(result.jobs) == PAGE_SIZE and not result.is_full_sync


async def test_workday_rejects_bad_slug_and_http_errors():
    result = await WorkdayCollector(_client()).fetch_jobs(SourceConfig("x", "workday", "just-a-name"))
    assert not result.succeeded and "tenant/wdN/site" in result.error
    with respx.mock:
        respx.post(SEARCH_URL).mock(return_value=httpx.Response(403))
        result = await WorkdayCollector(_client()).fetch_jobs(CONFIG)
    assert not result.succeeded and result.status_code == 403


async def test_bamboohr_detail_failure_marks_description_as_unavailable():
    with respx.mock:
        respx.get(LIST_URL.format(slug="test")).mock(return_value=httpx.Response(200, json={"result": [BAMBOO_LIST["result"][0]]}))
        respx.get(DETAIL_URL.format(slug="test", id="379")).mock(return_value=httpx.Response(503))
        async with _client() as client:
            result = await BambooHRCollector(client).fetch_jobs(SourceConfig("test", "bamboohr", "test"))
    assert result.succeeded and result.is_full_sync
    assert result.jobs[0].description is None
    assert result.jobs[0].description_fetched is False
