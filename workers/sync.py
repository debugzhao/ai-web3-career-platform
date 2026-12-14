"""Full sync of company jobs: `python -m workers.sync --all` or `--company <slug>`.

Fetches every enabled company concurrently (the HTTP client enforces per-host
rate limits), then writes each company in its own transaction so one failure never
rolls back or blocks the others. Exits 1 when the company success rate is below 90%.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psycopg
import yaml

from collectors.ats.ashby import AshbyCollector
from collectors.ats.bamboohr import BambooHRCollector
from collectors.ats.greenhouse import GreenhouseCollector
from collectors.ats.lever import LeverCollector
from collectors.ats.personio import PersonioCollector
from collectors.ats.recruitee import RecruiteeCollector
from collectors.ats.teamtailor import TeamtailorCollector
from collectors.ats.workable import WorkableCollector
from collectors.ats.workday import WorkdayCollector
from collectors.core.base import BaseCollector, FetchResult, SourceConfig
from collectors.core.http_client import HttpClient
from pipelines.load import CompanyEntry, LoadStats, apply_result, finish_run, start_run, upsert_companies

DEFAULT_CONFIG = Path("configs/companies.yaml")
DISCOVERED_CONFIG = Path("configs/discovered/startups.yaml")
MIN_SUCCESS_RATE = 0.9
COLLECTORS: dict[str, type[BaseCollector]] = {
    "greenhouse": GreenhouseCollector,
    "lever": LeverCollector,
    "ashby": AshbyCollector,
    "recruitee": RecruiteeCollector,
    "workable": WorkableCollector,
    "personio": PersonioCollector,
    "teamtailor": TeamtailorCollector,
    "bamboohr": BambooHRCollector,
    "workday": WorkdayCollector,
}


@dataclass
class SyncSummary:
    succeeded: int = 0
    failed: int = 0
    partial: int = 0
    totals: LoadStats = field(default_factory=LoadStats)
    failures: list[tuple[str, str]] = field(default_factory=list)

    @property
    def success_rate(self) -> float:
        attempted = self.succeeded + self.failed
        return self.succeeded / attempted if attempted else 0.0


def load_companies(path: Path) -> list[CompanyEntry]:
    data = yaml.safe_load(path.read_text()) or {}
    entries = data.get("companies", data) if isinstance(data, dict) else data
    companies = []
    for item in entries or []:
        companies.append(
            CompanyEntry(
                slug=item["slug"],
                name=item["name"],
                industry=item["industry"],
                ats=item["ats"],
                ats_slug=item["ats_slug"],
                sub_industry=item.get("sub_industry"),
                website=item.get("website"),
                enabled=bool(item.get("enabled", True)),
                team_size=item.get("team_size"),
                stage=item.get("stage"),
                discovered_via=item.get("discovered_via"),
            )
        )
    return companies


async def sync_companies(
    conn: psycopg.Connection,
    companies: list[CompanyEntry],
    collectors: Mapping[str, BaseCollector],
    now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    log: Callable[[str], None] = print,
) -> SyncSummary:
    """Sync the given companies; `conn` must not be in autocommit mode."""
    ids = upsert_companies(conn, companies)
    conn.commit()
    summary = SyncSummary()
    targets = [c for c in companies if c.enabled and c.ats in collectors]

    async def fetch(company: CompanyEntry) -> tuple[CompanyEntry, FetchResult]:
        collector = collectors[company.ats]
        try:
            result = await collector.fetch_jobs(SourceConfig(company.slug, company.ats, company.ats_slug))
        except Exception as exc:  # a bug in one adapter must not abort the batch
            result = FetchResult.failure(f"{type(exc).__name__}: {exc}")
        return company, result

    run_ids = {}
    for company in targets:
        run_ids[company.slug] = start_run(conn, ids[company.slug], company.ats)
    conn.commit()

    for next_done in asyncio.as_completed([fetch(c) for c in targets]):
        company, result = await next_done
        try:
            stats = apply_result(conn, ids[company.slug], company.ats, result, now())
            finish_run(conn, run_ids[company.slug], result)
            conn.commit()
        except Exception as exc:
            conn.rollback()
            result = FetchResult.failure(f"load failed: {type(exc).__name__}: {exc}")
            finish_run(conn, run_ids[company.slug], result)
            conn.commit()
            stats = LoadStats()

        if result.succeeded:
            summary.succeeded += 1
            if not result.is_full_sync:
                summary.partial += 1
            for name in ("new", "updated", "reopened", "closed", "missing"):
                setattr(summary.totals, name, getattr(summary.totals, name) + getattr(stats, name))
            log(f"ok    {company.slug:<32} jobs={len(result.jobs):<5} new={stats.new} closed={stats.closed}")
        else:
            summary.failed += 1
            summary.failures.append((company.slug, result.error or "unknown error"))
            log(f"FAIL  {company.slug:<32} {result.error}")
    return summary


def load_all(paths: list[Path]) -> list[CompanyEntry]:
    """Companies from several config files; the first file wins on a duplicate slug or board."""
    out: list[CompanyEntry] = []
    slugs: set[str] = set()
    boards: set[tuple[str, str]] = set()
    for path in paths:
        for c in load_companies(path):
            board = (c.ats, c.ats_slug.lower())
            if c.slug in slugs or board in boards:
                print(f"skip {c.slug} from {path}: duplicate slug or board {board}", file=sys.stderr)
                continue
            slugs.add(c.slug)
            boards.add(board)
            out.append(c)
    return out


async def _run(args: argparse.Namespace) -> int:
    paths = [Path(p) for p in (args.config or [str(DEFAULT_CONFIG), *([str(DISCOVERED_CONFIG)] if DISCOVERED_CONFIG.exists() else [])])]
    companies = load_all(paths)
    if args.company:
        companies = [c for c in companies if c.slug == args.company]
        if not companies:
            print(f"company {args.company!r} not found in {', '.join(map(str, paths))}", file=sys.stderr)
            return 2
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 2

    async with HttpClient() as client:
        collectors = {ats: cls(client) for ats, cls in COLLECTORS.items()}
        with psycopg.connect(url) as conn:
            batch_id = None
            if args.all:
                expected = sum(c.enabled and c.ats in collectors for c in companies)
                batch_id = conn.execute(
                    "INSERT INTO sync_batches (expected) VALUES (%s) RETURNING id", (expected,)
                ).fetchone()[0]
                conn.commit()
            try:
                summary = await sync_companies(conn, companies, collectors)
            except BaseException:
                conn.rollback()
                if batch_id is not None:
                    conn.execute("UPDATE sync_batches SET status = 'failed', finished_at = now() WHERE id = %s", (batch_id,))
                    conn.commit()
                raise
            if batch_id is not None:
                healthy = summary.success_rate >= MIN_SUCCESS_RATE and summary.succeeded > 0
                conn.execute(
                    "UPDATE sync_batches SET status = %s, finished_at = now(), succeeded = %s, failed = %s, partial = %s WHERE id = %s",
                    ("succeeded" if healthy else "failed", summary.succeeded, summary.failed, summary.partial, batch_id),
                )
                conn.commit()

    t = summary.totals
    print(
        f"\ncompanies: {summary.succeeded} succeeded, {summary.failed} failed "
        f"(success rate {summary.success_rate:.1%})\n"
        f"jobs: {t.new} new, {t.updated} updated, {t.reopened} reopened, "
        f"{t.missing} missing, {t.closed} closed"
    )
    if summary.succeeded + summary.failed == 0:
        print("no enabled companies to sync", file=sys.stderr)
        return 1
    return 0 if summary.success_rate >= MIN_SUCCESS_RATE else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--all", action="store_true", help="sync every enabled company")
    group.add_argument("--company", help="sync a single company by slug")
    parser.add_argument(
        "--config", action="append",
        help=f"company list; repeatable (default: {DEFAULT_CONFIG} plus {DISCOVERED_CONFIG} when present)",
    )
    return asyncio.run(_run(parser.parse_args(argv)))


if __name__ == "__main__":
    raise SystemExit(main())
