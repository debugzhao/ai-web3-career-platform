"""Retention for closed jobs: slim them after a month, delete them after a year.

Open and unverified jobs are never touched here, however old: an official posting that is still on the
company's ATS is still hiring, and lifecycle closing (pipelines/load.py, pipelines/community.py) already
handles jobs that disappear. Only closed jobs age out:

- SLIM_AFTER days after closing, the heavy columns (description HTML, JD text, raw payload) are cleared and
  archived_at is set. Title, company, category, seniority, skills, salary, countries and dates stay, so trend
  analysis (technical-design.md §16) keeps working. updated_at is left alone: it is still the closing time.
- DELETE_AFTER days after closing, the row is deleted (job_sources rows go with it via ON DELETE CASCADE).

A slimmed job that reappears is reopened by the normal upsert, which writes the heavy columns back.
If it closes again, it is slimmed again once it has been closed for SLIM_AFTER days.

    python -m pipelines.retention            # apply
    python -m pipelines.retention --dry-run  # only count
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

SLIM_AFTER = timedelta(days=30)
DELETE_AFTER = timedelta(days=365)

# Closed long enough, and not slimmed since it last closed (a reopened-then-closed job has a newer updated_at).
_SLIM_WHERE = "status = 'closed' AND updated_at < %(slim_before)s AND (archived_at IS NULL OR archived_at < updated_at)"
_DELETE_WHERE = "status = 'closed' AND updated_at < %(delete_before)s"


@dataclass
class RetentionStats:
    slimmed: int = 0
    deleted: int = 0


def apply_retention(conn, now: datetime, dry_run: bool = False) -> RetentionStats:  # noqa: ANN001
    """Slim and delete closed jobs; the caller owns the transaction."""
    params = {"slim_before": now - SLIM_AFTER, "delete_before": now - DELETE_AFTER, "now": now}
    if dry_run:
        deleted = conn.execute(f"SELECT count(*) FROM jobs WHERE {_DELETE_WHERE}", params).fetchone()[0]
        slimmed = conn.execute(f"SELECT count(*) FROM jobs WHERE {_SLIM_WHERE} AND NOT ({_DELETE_WHERE})", params).fetchone()[0]
        return RetentionStats(slimmed=slimmed, deleted=deleted)
    # Delete first so rows about to go are not slimmed for nothing.
    deleted = conn.execute(f"DELETE FROM jobs WHERE {_DELETE_WHERE}", params).rowcount
    slimmed = conn.execute(
        f"""
        UPDATE jobs SET description = NULL, description_text = NULL, raw = NULL, archived_at = %(now)s
        WHERE {_SLIM_WHERE}
        """,
        params,
    ).rowcount
    return RetentionStats(slimmed=slimmed, deleted=deleted)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="only count what would be slimmed or deleted")
    args = parser.parse_args(argv)
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 2
    import psycopg

    with psycopg.connect(url) as conn:
        stats = apply_retention(conn, datetime.now(timezone.utc), dry_run=args.dry_run)
        conn.commit()
    verb = "would slim" if args.dry_run else "slimmed"
    print(f"retention: {verb} {stats.slimmed} closed jobs, {'would delete' if args.dry_run else 'deleted'} {stats.deleted}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
