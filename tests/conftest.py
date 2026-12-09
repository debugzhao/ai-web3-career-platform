import os

import psycopg
import pytest

DEFAULT_URL = "postgresql://career:career@localhost:5432/career"


@pytest.fixture
def database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_URL)


@pytest.fixture
def db(database_url):
    """Connection to the local database; fails loudly (not skips) when it is unreachable."""
    try:
        conn = psycopg.connect(database_url, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError as exc:
        pytest.fail(f"database not reachable at DATABASE_URL, run `make db-up && make migrate`: {exc}")
    with conn:
        yield conn
