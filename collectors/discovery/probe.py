"""Find and verify a candidate company's own ATS job board.

For each candidate we try a few slug guesses (from its website domain and its name) on the
public ATS endpoints our collectors already support. A board only counts when it returns
at least one job, and we then check that it really belongs to this company — boards with
the same name owned by someone else are common (e.g. `circle` on Ashby is circle.so).

Confidence:
- high:   the company's website domain appears in a job's apply URL or description, or
          Greenhouse reports the same company name;
- medium: the slug came from the website domain and most jobs mention the company name;
- low:    anything else — kept disabled for human review.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from collectors.core.base import BaseCollector, NormalizedJob, SourceConfig
from collectors.discovery.sources import Candidate, domain_of
from pipelines.community import normalize_company

PROBE_ATS = ("ashby", "greenhouse", "lever", "workable", "recruitee")
_GENERIC_LABELS = {"app", "www", "web", "home", "jobs", "careers", "about", "try", "get", "go"}
_PREFIXES = ("get", "try", "use", "join", "hello", "with")
_SUFFIXES = ("hq", "app", "labs", "ai", "inc")


@dataclass
class ProbeResult:
    ats: str
    ats_slug: str
    jobs: int
    confidence: str      # 'high' | 'medium' | 'low'
    evidence: str


def slug_variants(c: Candidate, limit: int = 4) -> list[str]:
    out: list[str] = []

    def add(s: str | None) -> None:
        s = (s or "").strip("-").lower()
        if s and len(s) >= 2 and s not in out:
            out.append(s)

    domain = domain_of(c.website)
    if domain:
        labels = domain.split(".")
        label = labels[0] if labels[0] not in _GENERIC_LABELS or len(labels) < 3 else labels[1]
        add(label)
        for p in _PREFIXES:
            if label.startswith(p) and len(label) > len(p) + 2:
                add(label[len(p):])
    words = re.findall(r"[a-z0-9]+", c.name.lower())
    add("".join(words))
    add("-".join(words))
    if len(words) > 1 and words[-1] in _SUFFIXES:
        add("".join(words[:-1]))
    return out[:limit]


def _mentions(job: NormalizedJob, needle: str) -> bool:
    hay = f"{job.apply_url} {job.description or ''}".lower()
    return needle in hay


# Words that show a job belongs to an AI or Web3 company; same-name companies in other
# industries (a law firm, a photo-frame maker, an energy-storage startup) rarely use them.
_INDUSTRY_RX = {
    "AI": re.compile(r"\b(ai|artificial intelligence|machine learning|ml|llms?|large language models?|"
                     r"generative|agents?|deep learning|computer vision|nlp|inference|foundation models?)\b", re.I),
    "Web3": re.compile(r"\b(crypto|web3|blockchain|on-?chain|defi|ethereum|solana|bitcoin|stablecoins?|"
                       r"smart contracts?|tokens?|protocol|wallets?|zk|rollups?|validators?|staking)\b", re.I),
}
INDUSTRY_SHARE = 0.25
_DOMAIN_RX = re.compile(r"\b((?:[a-z0-9-]+\.)+(?:com|org|io|ai|co|net|health|bio|xyz|finance|app|dev|tech|so|gg))\b")
_ATS_HOSTS = ("greenhouse.io", "ashbyhq.com", "lever.co", "workable.com", "recruitee.com")


def _foreign_namesake_domain(c: Candidate, jobs: list[NormalizedJob]) -> str | None:
    """A domain in the jobs that carries the company's name but is not its website, e.g.
    `axleinfo.com` on the `axle` board of axle.insure: the board belongs to a namesake."""
    own = domain_of(c.website) or ""
    name = normalize_company(c.name)
    if len(name) < 3:
        return None
    for j in jobs:
        for d in _DOMAIN_RX.findall(f"{j.apply_url} {(j.description or '').lower()}"):
            if d.endswith(_ATS_HOSTS) or d == own or d.endswith("." + own) or own.endswith("." + d):
                continue
            if d.split(".")[-2].replace("-", "").startswith(name):
                return d
    return None


def _domain_slugs(domain: str | None) -> set[str]:
    """Board slugs that are clearly derived from the company's own website domain."""
    if not domain:
        return set()
    label = domain.split(".")[0]
    out = {label, label.replace("-", "")}
    for p in _PREFIXES:
        if label.startswith(p) and len(label) > len(p) + 2:
            out.add(label[len(p):])
    return out


def assess(c: Candidate, slug: str, jobs: list[NormalizedJob]) -> tuple[str, str]:
    """(confidence, evidence) that this board belongs to the candidate.

    - high:   the website domain appears in a job's URL or description;
    - medium: slug derived from the website domain, the company name in most jobs (or as the
              Greenhouse company_name), AND the jobs read like the candidate's industry;
    - low:    the jobs link to another domain carrying the same name (a namesake), or anything
              else. A matching name alone proves nothing: same-name companies are common.
    """
    domain = domain_of(c.website)
    if domain and any(_mentions(j, domain) for j in jobs):
        return "high", f"jobs mention {domain}"
    foreign = _foreign_namesake_domain(c, jobs)
    if foreign:
        return "low", f"jobs point to {foreign}, not {domain}: a namesake company"
    target = normalize_company(c.name)
    name_rx = re.compile(rf"\b{re.escape(c.name.lower())}\b")
    share = sum(bool(name_rx.search((j.description or "").lower())) for j in jobs) / len(jobs)
    gh_name = any(normalize_company(str(j.raw.get("company_name") or "")) == target for j in jobs)
    industry_rx = _INDUSTRY_RX.get(c.industry)
    industry_share = (
        sum(bool(industry_rx.search(f"{j.title} {j.description or ''}")) for j in jobs) / len(jobs)
        if industry_rx else 0.0
    )
    from_domain = slug.replace("-", "") in {s.replace("-", "") for s in _domain_slugs(domain)}
    named = (share >= 0.5 or gh_name) and len(target) >= 4
    evidence = (f"{share:.0%} of jobs mention the name{'; Greenhouse company_name matches' if gh_name else ''}; "
                f"{industry_share:.0%} read like {c.industry}")
    if from_domain and named and industry_share >= INDUSTRY_SHARE:
        return "medium", f"slug from domain; {evidence}"
    return "low", f"{evidence}; no domain evidence"


async def probe(c: Candidate, collectors: dict[str, BaseCollector], ats_order: tuple[str, ...] = PROBE_ATS) -> ProbeResult | None:
    """Best verified board for the candidate, or the first low-confidence one, or None."""
    fallback: ProbeResult | None = None
    for slug in slug_variants(c):
        for ats in ats_order:
            collector = collectors.get(ats)
            if collector is None:
                continue
            result = await collector.fetch_jobs(SourceConfig(company_slug=slug, ats=ats, ats_slug=slug))
            if not result.succeeded or not result.jobs:
                continue
            confidence, evidence = assess(c, slug, result.jobs)
            found = ProbeResult(ats, slug, len(result.jobs), confidence, evidence)
            if confidence != "low":
                return found
            fallback = fallback or found
    return fallback


def to_entry(c: Candidate, found: ProbeResult, slug: str) -> dict[str, Any]:
    """A configs/discovered/startups.yaml entry (same fields as configs/companies.yaml plus metadata)."""
    entry: dict[str, Any] = {
        "slug": slug,
        "name": c.name,
        "industry": c.industry,
        "sub_industry": c.sub_industry,
        "website": c.website,
        "ats": found.ats,
        "ats_slug": found.ats_slug,
        "enabled": found.confidence != "low",
        "discovered_via": c.discovered_via,
    }
    if c.team_size is not None:
        entry["team_size"] = c.team_size
    if c.stage:
        entry["stage"] = c.stage
    entry["note"] = f"auto-discovered ({found.confidence}): {found.evidence}; {found.jobs} jobs at probe time"
    if found.confidence == "low":
        entry["note"] += "；身份存疑，需人工复核后再启用"
    return entry
