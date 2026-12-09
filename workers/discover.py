"""Discover startups from directories and find their ATS boards: `python -m workers.discover`.

    uv run python -m workers.discover [--sources yc,defillama,hackernews] [--max-team-size 50]
        [--defillama-top 300] [--limit N] [--out configs/discovered/startups.yaml]

Candidates already in configs/companies.yaml or the output file (same website domain,
same normalised name, or same board) are skipped. Each new candidate is probed on the
supported ATS endpoints (collectors.discovery.probe); verified boards are written enabled,
doubtful ones disabled with a note. Probe outcomes are cached in .cache/discovery/ so a
re-run only probes new candidates. The hackernews source needs DATABASE_URL (read-only use).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import psycopg
import yaml

from collectors.ats.ashby import AshbyCollector
from collectors.ats.greenhouse import GreenhouseCollector
from collectors.ats.lever import LeverCollector
from collectors.ats.recruitee import RecruiteeCollector
from collectors.ats.workable import WorkableCollector
from collectors.core.http_client import USER_AGENT, HttpClient
from collectors.core.base import SourceConfig
from collectors.discovery.probe import ProbeResult, assess, probe, to_entry
from collectors.discovery.sources import (
    DEFILLAMA_URL,
    YC_HIRING_URL,
    Candidate,
    community_candidates,
    defillama_candidates,
    domain_of,
    yc_candidates,
)
from pipelines.community import normalize_company, slugify

KNOWN_CONFIG = Path("configs/companies.yaml")
DEFAULT_OUT = Path("configs/discovered/startups.yaml")
CACHE = Path(".cache/discovery/probes.json")
HEADER = """\
# Startups found automatically by `python -m workers.discover` (technical-design.md §2.4).
# Same fields as configs/companies.yaml, plus team_size / stage / discovered_via.
# Jobs always come from each company's own ATS board; directories are used only to find them.
# enabled: false entries could not be verified automatically — review the note before enabling.
"""


def _load_entries(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text()) or {}
    return list(data.get("companies") or [])


class Known:
    def __init__(self, entries: list[dict[str, Any]]) -> None:
        self.slugs = {e["slug"] for e in entries}
        self.boards = {(e.get("ats"), str(e.get("ats_slug") or "").lower()) for e in entries}
        self.names = {normalize_company(e["name"]) for e in entries}
        self.domains = {d for e in entries if (d := domain_of(e.get("website")))}

    def has(self, c: Candidate) -> bool:
        return normalize_company(c.name) in self.names or (domain_of(c.website) or "") in self.domains

    def add(self, entry: dict[str, Any]) -> None:
        self.slugs.add(entry["slug"])
        self.boards.add((entry["ats"], entry["ats_slug"].lower()))
        self.names.add(normalize_company(entry["name"]))
        if d := domain_of(entry.get("website")):
            self.domains.add(d)

    def unique_slug(self, base: str) -> str:
        slug, n = base, 2
        while slug in self.slugs:
            slug, n = f"{base}-{n}", n + 1
        return slug


async def _fetch_json(url: str) -> Any:
    async with httpx.AsyncClient(timeout=60, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as c:
        r = await c.get(url)
        r.raise_for_status()
        return r.json()


def _community_rows() -> list[tuple[str, str, str | None, str]]:
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("skip hackernews: DATABASE_URL not set", file=sys.stderr)
        return []
    with psycopg.connect(url) as conn:
        conn.read_only = True
        return conn.execute(
            "SELECT slug, name, website, industry FROM companies WHERE ats IS NULL AND slug LIKE 'hn-%' ORDER BY name"
        ).fetchall()


async def gather(sources: set[str], max_team_size: int, defillama_top: int) -> list[Candidate]:
    out: list[Candidate] = []
    # Community companies first: when the same company is also in a directory, its existing
    # `hn-` row is reused instead of creating a second company that posts can never merge with.
    if "hackernews" in sources:
        out += community_candidates(_community_rows())
    if "yc" in sources:
        out += yc_candidates(await _fetch_json(YC_HIRING_URL), max_team_size)
    if "defillama" in sources:
        out += defillama_candidates(await _fetch_json(DEFILLAMA_URL), top=defillama_top)
    return out


def _cache_key(c: Candidate) -> str:
    return domain_of(c.website) or normalize_company(c.name)


async def run(args: argparse.Namespace) -> int:
    out_path = Path(args.out)
    existing = _load_entries(out_path)
    known = Known(_load_entries(KNOWN_CONFIG) + existing)
    cache: dict[str, Any] = json.loads(CACHE.read_text()) if CACHE.exists() else {}

    candidates = await gather(set(args.sources.split(",")), args.max_team_size, args.defillama_top)
    seen: set[str] = set()
    todo: list[Candidate] = []
    for c in candidates:
        key = _cache_key(c)
        if not c.website or key in seen or known.has(c):
            continue
        seen.add(key)
        todo.append(c)
    if args.limit:
        todo = todo[: args.limit]
    print(f"candidates: {len(candidates)} total, {len(todo)} new to probe "
          f"({Counter(c.discovered_via for c in todo)})")

    # Probing tolerates misses: no retries on connection errors (unknown Recruitee subdomains).
    async with HttpClient(max_retries=1, timeout=15.0) as client:
        collectors = {
            "ashby": AshbyCollector(client), "greenhouse": GreenhouseCollector(client), "lever": LeverCollector(client),
            "workable": WorkableCollector(client), "recruitee": RecruiteeCollector(client),
        }
        gate = asyncio.Semaphore(args.concurrency)
        done = 0

        async def one(c: Candidate) -> tuple[Candidate, ProbeResult | None]:
            nonlocal done
            key = _cache_key(c)
            if key in cache:
                hit = cache[key]
                return c, ProbeResult(**hit) if hit else None
            async with gate:
                found = await probe(c, collectors)
            cache[key] = found.__dict__ if found else None
            done += 1
            if done % 25 == 0:
                CACHE.parent.mkdir(parents=True, exist_ok=True)
                CACHE.write_text(json.dumps(cache))
                print(f"  probed {done}/{len(todo)}", flush=True)
            return c, found

        results = await asyncio.gather(*(one(c) for c in todo))
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(cache))

    added: list[dict[str, Any]] = []
    for c, found in results:
        if found is None or (found.ats, found.ats_slug.lower()) in known.boards:
            continue
        slug = c.existing_slug or known.unique_slug(slugify(c.name))
        entry = to_entry(c, found, slug)
        known.add(entry)
        added.append(entry)

    entries = existing + added
    entries.sort(key=lambda e: (e["industry"], e["name"].lower()))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out_path.write_text(HEADER + f"# Last run: {stamp}\n\n" + yaml.safe_dump(
        {"companies": entries}, allow_unicode=True, sort_keys=False, width=120))

    by = Counter((e["discovered_via"], e["enabled"]) for e in added)
    print(f"added {len(added)} companies ({sum(e['enabled'] for e in added)} enabled): {dict(by)}")
    print(f"not found on supported ATS: {sum(1 for _, f in results if f is None)}")
    print(f"written {out_path} ({len(entries)} companies)")
    return 0


def _entry_candidate(e: dict[str, Any]) -> Candidate:
    return Candidate(name=e["name"], website=e.get("website"), industry=e["industry"],
                     sub_industry=e.get("sub_industry") or "其他", discovered_via=e.get("discovered_via") or "",
                     team_size=e.get("team_size"), stage=e.get("stage"))


async def reassess(args: argparse.Namespace) -> int:
    """Re-check every entry in the output file with the current identity rules (no new probing)."""
    out_path = Path(args.out)
    entries = _load_entries(out_path)
    community = {normalize_company(name): slug for slug, name, _w, _i in _community_rows()}
    async with HttpClient(max_retries=2, timeout=20.0) as client:
        collectors = {
            "ashby": AshbyCollector(client), "greenhouse": GreenhouseCollector(client), "lever": LeverCollector(client),
            "workable": WorkableCollector(client), "recruitee": RecruiteeCollector(client),
        }
        gate = asyncio.Semaphore(args.concurrency)

        async def one(e: dict[str, Any]) -> tuple[dict[str, Any], ProbeResult | None]:
            async with gate:
                result = await collectors[e["ats"]].fetch_jobs(SourceConfig(e["slug"], e["ats"], e["ats_slug"]))
            if not result.succeeded or not result.jobs:
                return e, None
            confidence, evidence = assess(_entry_candidate(e), e["ats_slug"], result.jobs)
            return e, ProbeResult(e["ats"], e["ats_slug"], len(result.jobs), confidence, evidence)

        results = await asyncio.gather(*(one(e) for e in entries))

    kept, changes = [], Counter()
    for e, found in results:
        c = _entry_candidate(e)
        if found is None:
            found = ProbeResult(e["ats"], e["ats_slug"], 0, "low", "board returned no jobs at re-check")
        slug = community.get(normalize_company(e["name"]), e["slug"])
        new = to_entry(c, found, slug)
        changes[(e["enabled"], new["enabled"])] += 1
        if slug != e["slug"]:
            changes["slug -> community row"] += 1
        kept.append(new)
    kept.sort(key=lambda e: (e["industry"], e["name"].lower()))
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out_path.write_text(HEADER + f"# Last run: {stamp} (re-assessed)\n\n" + yaml.safe_dump(
        {"companies": kept}, allow_unicode=True, sort_keys=False, width=120))
    print(f"re-assessed {len(kept)}: (was enabled, now enabled) -> {dict(changes)}")
    print(f"enabled now: {sum(e['enabled'] for e in kept)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--sources", default="yc,defillama,hackernews")
    p.add_argument("--max-team-size", type=int, default=50)
    p.add_argument("--defillama-top", type=int, default=300)
    p.add_argument("--limit", type=int, default=0, help="probe at most N new candidates (0 = all)")
    p.add_argument("--concurrency", type=int, default=6)
    p.add_argument("--out", default=str(DEFAULT_OUT))
    p.add_argument("--reassess", action="store_true", help="re-check existing entries with the current rules")
    args = p.parse_args(argv)
    return asyncio.run(reassess(args) if args.reassess else run(args))


if __name__ == "__main__":
    raise SystemExit(main())
