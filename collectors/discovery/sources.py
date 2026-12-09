"""Startup directories used to discover companies (technical-design.md §2.4).

Each source yields Candidate records: a company name, its website and what we know about
its size. Candidates are only leads — jobs are always collected from the company's own
ATS board after `collectors.discovery.probe` finds and verifies it.

Sources:
- YC directory via the yc-oss daily mirror (https://yc-oss.github.io/api). Decision
  (2026-12-09, project owner): used for internal discovery only; we keep name, website,
  team size, batch and stage, and never display YC content on the site.
- DefiLlama protocols (https://api.llama.fi/protocols): free public API of DeFi protocols.
- Companies first seen in community posts (Hacker News), read from our own database.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

YC_HIRING_URL = "https://yc-oss.github.io/api/companies/hiring.json"
DEFILLAMA_URL = "https://api.llama.fi/protocols"

_AI_TAG = re.compile(r"\b(ai|artificial intelligence|machine learning|generative|llm|deep learning|"
                     r"computer vision|nlp|conversational ai|aiops|agents?)\b", re.I)
_WEB3_TAG = re.compile(r"\b(crypto|web3|defi|cryptocurrency|blockchain|bitcoin|ethereum|stablecoins?|nft)\b", re.I)


@dataclass
class Candidate:
    name: str
    website: str | None
    industry: str                     # 'AI' or 'Web3'
    sub_industry: str
    discovered_via: str               # 'yc', 'defillama', 'hackernews'
    team_size: int | None = None
    stage: str | None = None          # e.g. 'YC W24 · Early'
    existing_slug: str | None = None  # reuse this company row (e.g. a community-only company)
    meta: dict[str, Any] = field(default_factory=dict)


def domain_of(url: str | None) -> str | None:
    if not url:
        return None
    host = urlsplit(url if "//" in url else f"https://{url}").hostname or ""
    host = host.lower().removeprefix("www.")
    return host or None


def _ai_sub_industry(tags: list[str]) -> str:
    t = " ".join(tags).lower()
    if "developer tools" in t or "devops" in t or "code" in t:
        return "Coding"
    if "agent" in t or "assistant" in t:
        return "Agent"
    if "infrastructure" in t or "ml ops" in t or "mlops" in t or "data engineering" in t:
        return "基础设施"
    return "应用"


def _web3_sub_industry(text: str) -> str:
    t = text.lower()
    if "defi" in t or "lending" in t or "dex" in t or "yield" in t or "derivatives" in t or "staking" in t:
        return "DeFi"
    if "stable" in t or "payment" in t or "rwa" in t or "reserve" in t:
        return "支付与稳定币"
    if "wallet" in t or "custody" in t:
        return "钱包与托管"
    if "security" in t or "analytics" in t or "data" in t:
        return "安全与数据"
    return "其他"


def yc_candidates(companies: list[dict[str, Any]], max_team_size: int = 50) -> list[Candidate]:
    """Hiring, active YC companies tagged AI or Web3 with a known team size ≤ max_team_size."""
    out: list[Candidate] = []
    for c in companies:
        size = c.get("team_size")
        if not isinstance(size, int) or size > max_team_size or c.get("status") != "Active":
            continue
        tags = [str(t) for t in (c.get("tags") or []) + (c.get("industries") or [])]
        joined = " | ".join(tags)
        if _WEB3_TAG.search(joined):
            industry, sub = "Web3", _web3_sub_industry(joined)
        elif _AI_TAG.search(joined):
            industry, sub = "AI", _ai_sub_industry(tags)
        else:
            continue
        if not c.get("name") or not c.get("website"):
            continue
        batch = c.get("batch") or ""
        out.append(Candidate(
            name=c["name"].strip(),
            website=c["website"],
            industry=industry,
            sub_industry=sub,
            discovered_via="yc",
            team_size=size,
            stage=" · ".join(x for x in (f"YC {batch}".strip() if batch else "", c.get("stage") or "") if x) or None,
            meta={"yc_slug": c.get("slug")},
        ))
    return out


# DefiLlama categories that are not companies we can hire for (e.g. whole chains, CEX listings).
_SKIP_LLAMA_CATEGORIES = {"CEX", "Chain", "Canonical Bridge"}


def defillama_candidates(protocols: list[dict[str, Any]], min_tvl: float = 1_000_000, top: int = 500) -> list[Candidate]:
    """Standalone protocols with a website and TVL ≥ min_tvl, largest first (team size unknown)."""
    rows = [
        p for p in protocols
        if p.get("url") and p.get("name") and not p.get("parentProtocol")
        and (p.get("tvl") or 0) >= min_tvl and p.get("category") not in _SKIP_LLAMA_CATEGORIES
    ]
    rows.sort(key=lambda p: -(p.get("tvl") or 0))
    return [
        Candidate(
            name=p["name"].strip(),
            website=p["url"],
            industry="Web3",
            sub_industry=_web3_sub_industry(str(p.get("category") or "")),
            discovered_via="defillama",
            meta={"defillama_slug": p.get("slug"), "category": p.get("category")},
        )
        for p in rows[:top]
    ]


def community_candidates(rows: list[tuple[str, str, str | None, str]]) -> list[Candidate]:
    """(slug, name, website, industry) of community-only companies; the row is reused when a board is found."""
    return [
        Candidate(name=name, website=website, industry=industry,
                  sub_industry="其他", discovered_via="hackernews", existing_slug=slug)
        for slug, name, website, industry in rows
        if industry in ("AI", "Web3")
    ]
