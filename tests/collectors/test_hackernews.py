"""Hacker News "Who is hiring?" post parsing (collectors/community/hackernews.py)."""

import httpx
import respx

from collectors.community.hackernews import (
    ITEM_URL,
    SEARCH_URL,
    HackerNewsCollector,
    classify_industry,
    parse_post,
    parse_salary,
)
from collectors.core.http_client import HttpClient

THREAD = "Ask HN: Who is hiring? (December 2026)"


def _child(text, id_=1, author="someone"):
    return {"id": id_, "author": author, "text": text, "created_at": "2026-12-01T16:03:37.000Z"}


def test_parses_header_fields():
    post = parse_post(
        _child(
            "WireScreen (Series A) | Senior Machine Learning Engineer | NYC - hybrid | Full-time | $180k-$225k + equity"
            "<p>We use LLMs for supply-chain AI. Apply: <a href=\"https://jobs.ashbyhq.com/wirescreen/1\">https:&#x2F;&#x2F;jobs.ashbyhq.com&#x2F;wirescreen&#x2F;1</a>",
            id_=42,
        ),
        THREAD,
    )
    assert post is not None
    assert (post.company, post.title, post.industry) == ("WireScreen", "Senior Machine Learning Engineer", "AI")
    assert post.location_raw == "NYC - hybrid"
    assert post.work_mode == "hybrid"
    assert post.employment_type == "Full-time"
    assert (post.salary_min, post.salary_max, post.currency, post.salary_period) == (180000, 225000, "USD", "Year")
    assert post.apply_url == "https://jobs.ashbyhq.com/wirescreen/1"
    assert post.website is None  # a job board is not the company site
    assert post.post_url.endswith("id=42")
    assert post.posted_at is not None


def test_web3_post_and_remote_location():
    post = parse_post(_child("Acme Labs YC W24 | Smart Contract Engineer | REMOTE (US) | https://acme.xyz<p>DeFi protocol on Ethereum."), THREAD)
    assert post.company == "Acme Labs"
    assert post.industry == "Web3"
    assert post.work_mode == "remote"
    assert post.location_raw == "REMOTE (US)"
    assert post.website == "https://acme.xyz"


def test_skips_non_ai_web3_and_malformed_posts():
    assert parse_post(_child("Bakery Co | Baker | Paris<p>Bread every day."), THREAD) is None
    assert parse_post(_child("Just a comment about AI"), THREAD) is None
    assert parse_post(_child("X | AI Engineer", author="[deleted]"), THREAD) is None
    assert parse_post({"id": 3}, THREAD) is None


def test_title_falls_back_when_no_role():
    post = parse_post(_child("Shepherd | ONSITE | San Francisco<p>AI for insurance. LLM agents. ML."), THREAD)
    assert post.title == "多个职位（见原帖）"
    assert post.work_mode == "onsite"


def test_salary_variants():
    assert parse_salary("$150,000 - $200,000") == (150000, 200000, "USD", "Year")
    assert parse_salary("€100k–€140k") == (100000, 140000, "EUR", "Year")
    assert parse_salary("$80-120/hr") == (80, 120, "USD", "Hour")
    assert parse_salary("$150-200") == (150, 200, "USD", "Hour")
    assert parse_salary("no salary") == (None, None, None, None)


def test_industry_needs_clear_signal():
    assert classify_industry("Acme | Engineer", "We sell shoes. AI.") is None
    assert classify_industry("Acme | Engineer", "crypto exchange, bitcoin custody") == "Web3"
    assert classify_industry("Acme AI | Engineer", "") == "AI"


@respx.mock
async def test_fetch_reads_latest_threads():
    respx.get(SEARCH_URL).mock(return_value=httpx.Response(200, json={"hits": [
        {"objectID": "2", "title": "Ask HN: Who wants to be hired? (December 2026)"},
        {"objectID": "1", "title": THREAD},
    ]}))
    respx.get(ITEM_URL.format(id="1")).mock(return_value=httpx.Response(200, json={"children": [
        _child("Acme AI | ML Engineer | Remote", id_=10),
        _child("Bakery | Baker | Paris", id_=11),
    ]}))
    async with HttpClient(rate_per_host=0) as client:
        posts, error = await HackerNewsCollector(client).fetch(months=1)
    assert error is None
    assert [p.external_id for p in posts] == ["10"]


@respx.mock
async def test_fetch_returns_error_instead_of_raising():
    respx.get(SEARCH_URL).mock(return_value=httpx.Response(500))
    async with HttpClient(rate_per_host=0, max_retries=0) as client:
        posts, error = await HackerNewsCollector(client).fetch()
    assert posts == [] and error
