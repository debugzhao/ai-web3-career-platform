import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
import respx

from collectors.core.http_client import HttpClient
from collectors.job_boards.web3career import API_URL, Web3CareerCollector, extract_jobs, parse_job

PAYLOAD = json.loads((Path(__file__).parents[1] / "fixtures/web3career/api_v1.json").read_text())
JOBS = PAYLOAD[2]


async def _no_sleep(_: float) -> None:
    return None


def test_extract_jobs_from_titled_list():
    assert extract_jobs(PAYLOAD) == JOBS
    assert extract_jobs({"error": "bad token"}) is None
    assert extract_jobs(["title", "terms"]) is None


def test_parse_job_maps_fields():
    post = parse_job(JOBS[0])
    assert post.external_id == str(JOBS[0]["id"])
    assert post.industry == "Web3"
    assert post.apply_url == JOBS[0]["apply_url"] == post.post_url  # kept unchanged for attribution
    assert post.posted_at == datetime.fromtimestamp(JOBS[0]["date_epoch"], tz=timezone.utc)
    assert post.extra["tags"] == JOBS[0]["tags"]


def test_company_name_is_html_unescaped():
    assert parse_job(JOBS[1]).company == "The Depository Trust & Clearing Corporation (DTCC)"


def test_only_posted_salary_is_kept_not_estimates():
    no_salary = parse_job(JOBS[0])
    assert JOBS[0]["estimated_min_salary"] is not None
    assert (no_salary.salary_min, no_salary.salary_max, no_salary.currency, no_salary.salary_period) == (
        None, None, None, None)
    posted = parse_job(JOBS[2])
    assert (posted.salary_min, posted.salary_max, posted.currency, posted.salary_period) == (
        116000.0, 140000.0, "USD", "Year")


def test_remote_flag_sets_work_mode():
    assert parse_job(dict(JOBS[0], is_remote=True)).work_mode == "remote"


def test_incomplete_job_is_skipped():
    assert parse_job(dict(JOBS[0], apply_url=None)) is None


@respx.mock
async def test_fetch_dedupes_across_queries_and_sends_token():
    route = respx.get(API_URL).mock(return_value=httpx.Response(200, json=PAYLOAD))
    posts, error = await Web3CareerCollector(HttpClient(sleep=_no_sleep), "tok").fetch([{}, {"tag": "rust"}])

    assert error is None and len(posts) == len(JOBS)
    assert route.call_count == 2
    params = route.calls[1].request.url.params
    assert params["token"] == "tok" and params["tag"] == "rust" and params["limit"] == "100"


@respx.mock
async def test_any_failed_query_returns_nothing_and_hides_token():
    respx.get(API_URL).mock(side_effect=[httpx.Response(200, json=PAYLOAD), httpx.Response(403)])
    posts, error = await Web3CareerCollector(HttpClient(sleep=_no_sleep), "secret-token").fetch([{}, {"remote": "true"}])

    assert posts == [] and "403" in error and "secret-token" not in error


@respx.mock
async def test_unexpected_shape_is_failure():
    respx.get(API_URL).mock(return_value=httpx.Response(200, json={"message": "invalid token"}))
    posts, error = await Web3CareerCollector(HttpClient(sleep=_no_sleep), "t").fetch([{}])
    assert posts == [] and "unexpected" in error
