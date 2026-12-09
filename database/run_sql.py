"""Run a SQL file against $DATABASE_URL and exit non-zero on the first error.

Equivalent to `psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f <file>` for machines
without the psql client.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: python -m database.run_sql <file.sql>", file=sys.stderr)
        return 2
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 2
    try:
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute(Path(argv[1]).read_text())
    except psycopg.Error as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print("ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
