"""Apply database/schema.sql to $DATABASE_URL.

Uses psycopg instead of the psql CLI so the same command works locally, in CI and
against a hosted database without installing PostgreSQL client tools.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg
from psycopg import sql

SCHEMA = Path(__file__).with_name("schema.sql")


def migrate(database_url: str, readonly_password: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute(SCHEMA.read_text())
        # Password is applied separately so it never lives in the repository's SQL.
        conn.execute(
            sql.SQL("ALTER ROLE career_readonly PASSWORD {}").format(sql.Literal(readonly_password))
        )


def main() -> int:
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 2
    migrate(url, os.environ.get("CAREER_READONLY_PASSWORD", "career_readonly"))
    print("schema applied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
