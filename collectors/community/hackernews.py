"""Hacker News "Ask HN: Who is hiring?" collector (technical-design.md §2.3, community source).

Uses the HN search API run by Algolia (linked from news.ycombinator.com), which returns a
whole thread in one request. Posts conventionally start with a pipe-separated header:
    Company (Series B) | Senior Backend Engineer | NYC / Remote (US) | Full-time | $180k-$225k
Only posts that read as AI or Web3 companies are kept. Community posts are third-party,
unverified data: the loader links them to an official job when one matches, otherwise
stores them with status 'unverified'.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from collectors.core.base import infer_work_mode, parse_datetime
from collectors.core.http_client import FetchError, HttpClient
from pipelines.enrich import html_to_text

SOURCE = "hackernews"
SEARCH_URL = "https://hn.algolia.com/api/v1/search_by_date"
ITEM_URL = "https://hn.algolia.com/api/v1/items/{id}"
POST_URL = "https://news.ycombinator.com/item?id={id}"
THREAD_PREFIX = "Ask HN: Who is hiring?"

_WEB3_RX = re.compile(
    r"\b(web3|crypto|cryptocurrenc(y|ies)|blockchains?|defi|ethereum|solana|bitcoin|stablecoins?|on-?chain|"
    r"smart contracts?|zk|zero[- ]knowledge|rollups?|tokeni[sz]ation|digital assets?)\b",
    re.IGNORECASE,
)
_AI_RX = re.compile(
    r"\b(ai|llms?|machine learning|ml|generative|genai|foundation models?|ai agents?|agentic|agents|computer vision|"
    r"deep learning|nlp|inference|ai-native|ai-powered|pytorch|rag|gpus?|model training|ai/ml|ml/ai)\b",
    re.IGNORECASE,
)
_ROLE_RX = re.compile(
    r"engineer|developer|scientist|designer|manager|\blead\b|\bhead\b|director|founding|analyst|research|architect|"
    r"\bsre\b|devops|recruiter|marketer|writer|specialist|intern|\bcto\b|\bvp\b|roles?\b|positions?\b|openings?\b|"
    r"\bstaff\b|technical staff|programmer|associate|representative|operator|strategist|executive",
    re.IGNORECASE,
)
_MODE_RX = re.compile(r"remote|on-?site|hybrid|in[- ]office|in[- ]person", re.IGNORECASE)
_EMPLOYMENT_RX = re.compile(r"^(full[- ]?time|part[- ]?time|contract(or)?|freelance|internships?|interns|ft|pt|permanent)\b", re.IGNORECASE)
_URL_RX = re.compile(r"(https?://\S+|www\.\S+|\b[\w-]+\.(com|io|ai|xyz|co|dev|app|org|net|so|tech)(/\S*)?$)", re.IGNORECASE)
_SALARY_RX = re.compile(
    r"([$€£])\s?([\d][\d,.]*)\s?([kK])?\s*(?:-|–|—|to)\s*[$€£]?\s?([\d][\d,.]*)\s?([kK])?(\s*(?:/|per)\s*(hr|hour|h)\b)?"
)
_CURRENCY = {"$": "USD", "€": "EUR", "£": "GBP"}


@dataclass
class CommunityPost:
    external_id: str
    company: str
    title: str
    industry: str
    posted_at: datetime | None
    post_url: str
    apply_url: str
    website: str | None
    location_raw: str | None
    work_mode: str
    employment_type: str | None
    salary_min: float | None
    salary_max: float | None
    currency: str | None
    salary_period: str | None
    description: str
    thread_title: str
    # Source-specific fields kept in jobs.raw (e.g. platform ids and tags).
    extra: dict[str, Any] = field(default_factory=dict)


def classify_industry(header: str, text: str) -> str | None:
    """'Web3' or 'AI' when the post is clearly about one of them, else None."""
    web3_hits = len(_WEB3_RX.findall(text))
    if _WEB3_RX.search(header) or web3_hits >= 2:
        return "Web3"
    if _AI_RX.search(header) or len(_AI_RX.findall(text)) >= 3:
        return "AI"
    return None


def _amount(raw: str, k: str | None) -> float | None:
    try:
        n = float(raw.replace(",", ""))
    except ValueError:
        return None
    return n * 1000 if k else n


def parse_salary(text: str) -> tuple[float | None, float | None, str | None, str | None]:
    m = _SALARY_RX.search(text)
    if not m:
        return None, None, None, None
    sym, a, ka, b, kb, hourly, _ = m.groups()
    k = ka or kb
    lo, hi = _amount(a, k), _amount(b, kb or k)
    if lo is None or hi is None or lo > hi:
        return None, None, None, None
    period = "Hour" if hourly or hi < 1000 else "Year"
    if period == "Year" and hi < 10000:  # "$150-200" without k: ambiguous, skip
        return None, None, None, None
    return lo, hi, _CURRENCY[sym], period


# Job boards, profiles and code hosts are not the company's own site (used for its logo).
_NOT_COMPANY_SITES = ("github.com", "linkedin.com", "ashbyhq.com", "greenhouse.io", "grnh.se", "lever.co", "workable.com",
                      "deel.com", "docs.google.com", "notion.site", "wellfound.com", "ycombinator.com", "forms.gle", "calendly.com")


def _company_site(links: list[str]) -> str | None:
    for link in links:
        host = re.sub(r"^https?://", "", link).split("/")[0].lower()
        if host and not any(host == d or host.endswith("." + d) for d in _NOT_COMPANY_SITES):
            return f"https://{host}"
    return None


def _clean_url(value: str) -> str:
    url = value.rstrip(").,;")
    return url if url.startswith("http") else f"https://{url}"


def parse_post(child: dict[str, Any], thread_title: str) -> CommunityPost | None:
    """Map one top-level comment of a hiring thread; None when it is not an AI/Web3 job post."""
    post_id, html_text = child.get("id"), child.get("text")
    if not post_id or not html_text or child.get("author") in (None, "[deleted]"):
        return None
    text = html_to_text(html_text) or ""
    header = text.split("\n", 1)[0]
    parts = [p.strip() for p in header.split("|") if p.strip()]
    if len(parts) < 2:
        return None
    industry = classify_industry(header, text)
    if industry is None:
        return None

    company = re.sub(r"\s*[\(\[].*?[\)\]]\s*", " ", parts[0])
    company = re.sub(r"\bYC\s?['’]?[A-Z]?\d{2}\b", "", company).strip(" -–:,")
    if not company or len(company) > 60:
        return None

    roles: list[str] = []
    location = mode_text = employment = website = None
    for part in parts[1:]:
        if _URL_RX.search(part) and len(part.split()) <= 2:
            website = website or _clean_url(_URL_RX.search(part).group(0))
        elif _SALARY_RX.search(part):
            continue
        elif _EMPLOYMENT_RX.match(part):
            employment = employment or part
        elif _ROLE_RX.search(part) and not _MODE_RX.fullmatch(part.strip()):
            roles.append(part)
        elif _MODE_RX.search(part):
            mode_text = mode_text or part
            # "REMOTE (US)" / "NYC ONSITE" carry the location too.
            rest = re.sub(_MODE_RX, "", part).strip(" ()-,/;:")
            if rest and not location:
                location = part
        elif not location and re.search(r"[A-Za-z]", part) and len(part) <= 80:
            location = part

    title = " / ".join(roles)[:160] if roles else "多个职位（见原帖）"
    salary_min, salary_max, currency, period = parse_salary(text[:600])
    links = [_clean_url(u) for u in re.findall(r"https?://[^\s<>\"]+", text) if "ycombinator.com" not in u]
    post_url = POST_URL.format(id=post_id)

    return CommunityPost(
        external_id=str(post_id),
        company=company,
        title=title,
        industry=industry,
        posted_at=parse_datetime(child.get("created_at")),
        post_url=post_url,
        apply_url=links[0] if links else post_url,
        website=_company_site(([website] if website else []) + links),
        location_raw=location,
        work_mode=infer_work_mode(mode_text, location),
        employment_type=employment,
        salary_min=salary_min,
        salary_max=salary_max,
        currency=currency,
        salary_period=period,
        description=html_text,
        thread_title=thread_title,
    )


class HackerNewsCollector:
    source = SOURCE

    def __init__(self, client: HttpClient) -> None:
        self.client = client

    async def latest_threads(self, months: int = 2) -> list[tuple[str, str]]:
        """(story id, title) of the newest `months` hiring threads, newest first."""
        data = await self.client.get_json(SEARCH_URL, params={"tags": "story,author_whoishiring", "hitsPerPage": 12})
        hits = data.get("hits", []) if isinstance(data, dict) else []
        threads = [(str(h["objectID"]), h["title"]) for h in hits if str(h.get("title", "")).startswith(THREAD_PREFIX)]
        return threads[:months]

    async def fetch_thread(self, story_id: str, title: str) -> list[CommunityPost]:
        data = await self.client.get_json(ITEM_URL.format(id=story_id))
        posts: list[CommunityPost] = []
        for child in (data or {}).get("children") or []:
            try:
                post = parse_post(child, title)
            except (AttributeError, KeyError, TypeError, ValueError):
                post = None
            if post:
                posts.append(post)
        return posts

    async def fetch(self, months: int = 2) -> tuple[list[CommunityPost], str | None]:
        """All AI/Web3 posts from recent threads; never raises for HTTP errors (returns the error)."""
        try:
            posts: list[CommunityPost] = []
            for story_id, title in await self.latest_threads(months):
                posts.extend(await self.fetch_thread(story_id, title))
            return posts, None
        except FetchError as exc:
            return [], str(exc)
