"""Sync community job posts: `python -m workers.community [--months 2]`.

Currently Hacker News "Who is hiring?" threads. One transaction per run; the run is
recorded in crawl_runs with company_id NULL and source 'hackernews'. A failed fetch
changes nothing (collection failure is not job closure). Exits 1 on failure.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from datetime import datetime, timezone

import psycopg

from collectors.community.hackernews import SOURCE, HackerNewsCollector
from collectors.core.base import FetchResult
from collectors.core.http_client import HttpClient
from pipelines.community import load_posts
from pipelines.load import finish_run, start_run


async def _run(months: int) -> int:
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 2
    async with HttpClient() as client:
        posts, error = await HackerNewsCollector(client).fetch(months)
    with psycopg.connect(url) as conn:
        run_id = start_run(conn, None, SOURCE)
        conn.commit()
        if error:
            finish_run(conn, run_id, FetchResult.failure(error))
            conn.commit()
            print(f"FAIL  hackernews {error}", file=sys.stderr)
            return 1
        try:
            stats = load_posts(conn, posts, datetime.now(timezone.utc))
            finish_run(conn, run_id, FetchResult(jobs=[], succeeded=True, is_full_sync=False))
            conn.execute("UPDATE crawl_runs SET jobs_count = %s WHERE id = %s", (len(posts), run_id))
            conn.commit()
        except Exception as exc:
            conn.rollback()
            finish_run(conn, run_id, FetchResult.failure(f"load failed: {type(exc).__name__}: {exc}"))
            conn.commit()
            raise
    print(
        f"hackernews: {len(posts)} AI/Web3 posts, {stats.linked} linked to official jobs, "
        f"{stats.unverified} unverified, {stats.new_companies} new companies, {stats.expired} expired"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--months", type=int, default=2, help="how many monthly threads to read (newest first)")
    return asyncio.run(_run(parser.parse_args(argv).months))


if __name__ == "__main__":
    raise SystemExit(main())
