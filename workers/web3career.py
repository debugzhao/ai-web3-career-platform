"""Sync Web3.career jobs through its official API: `python -m workers.web3career`.

Needs WEB3_CAREER_TOKEN (and DATABASE_URL). Posts are third-party platform data: one that
matches an open official job becomes an extra source of that job, otherwise it is stored
as 'unverified'. Postings not returned for PLATFORM_TTL are closed, because the API has no
pagination and cannot confirm removals. A failed fetch changes nothing. Exits 1 on failure.
"""

from __future__ import annotations

import asyncio
import os
import sys
from datetime import datetime, timedelta, timezone

import psycopg

from collectors.core.base import FetchResult
from collectors.core.http_client import HttpClient
from collectors.job_boards.web3career import SOURCE, Web3CareerCollector
from pipelines.community import Channel, load_posts
from pipelines.load import finish_run, start_run

PLATFORM_TTL = timedelta(days=30)
WEB3_CAREER = Channel(SOURCE, "platform", "w3c-", "平台来源", PLATFORM_TTL, lambda _post: "Web3.career")


async def _run() -> int:
    url, token = os.environ.get("DATABASE_URL"), os.environ.get("WEB3_CAREER_TOKEN")
    if not token:
        print(f"skip {SOURCE}: WEB3_CAREER_TOKEN is not set")
        return 0
    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 2
    async with HttpClient() as client:
        posts, error = await Web3CareerCollector(client, token).fetch()
    with psycopg.connect(url) as conn:
        run_id = start_run(conn, None, SOURCE)
        conn.commit()
        if error:
            finish_run(conn, run_id, FetchResult.failure(error))
            conn.commit()
            print(f"FAIL  {SOURCE} {error}", file=sys.stderr)
            return 1
        try:
            stats = load_posts(conn, posts, datetime.now(timezone.utc), WEB3_CAREER)
            finish_run(conn, run_id, FetchResult(jobs=[], succeeded=True, is_full_sync=False))
            conn.execute("UPDATE crawl_runs SET jobs_count = %s WHERE id = %s", (len(posts), run_id))
            conn.commit()
        except Exception as exc:
            conn.rollback()
            finish_run(conn, run_id, FetchResult.failure(f"load failed: {type(exc).__name__}: {exc}"))
            conn.commit()
            raise
    print(
        f"{SOURCE}: {len(posts)} posts, {stats.linked} linked to official jobs, {stats.unverified} unverified, "
        f"{stats.new_companies} new companies, {stats.expired} expired"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    return asyncio.run(_run())


if __name__ == "__main__":
    raise SystemExit(main())
