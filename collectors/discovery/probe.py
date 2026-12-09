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


def assess(c: Candidate, slug: str, jobs: list[NormalizedJob]) -> tuple[str, str]:
    """(confidence, evidence) that this board belongs to the candidate."""
    domain = domain_of(c.website)
    if domain and any(_mentions(j, domain) for j in jobs):
        return "high", f"jobs mention {domain}"
    target = normalize_company(c.name)
    gh_names = {normalize_company(str(j.raw.get("company_name") or "")) for j in jobs if j.raw.get("company_name")}
    if target and target in gh_names:
        return "high", "Greenhouse company_name matches"
    name_rx = re.compile(rf"\b{re.escape(c.name.lower())}\b")
    share = sum(bool(name_rx.search((j.description or "").lower())) for j in jobs) / len(jobs)
    label = (domain or "").split(".")[0]
    if share >= 0.5 and len(target) >= 4 and slug.replace("-", "") in {label, label.replace("-", "")}:
        return "medium", f"slug from domain; {share:.0%} of jobs mention the name"
    return "low", f"{share:.0%} of jobs mention the name; no domain evidence"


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
