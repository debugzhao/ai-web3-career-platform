"""Collector interface shared by every source adapter (technical-design.md §12)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from collectors.core.http_client import FetchError, HttpClient

WORK_MODES = ("remote", "hybrid", "onsite", "unknown")
# Official company ATS sources, as opposed to community or platform sources.
OFFICIAL_SOURCES = ("greenhouse", "lever", "ashby", "recruitee", "workable", "personio", "teamtailor", "bamboohr", "workday")


@dataclass(frozen=True)
class SourceConfig:
    """Where to fetch one company's jobs from."""

    company_slug: str
    ats: str
    ats_slug: str


@dataclass
class NormalizedJob:
    """One posting mapped to the unified job structure (§7.1). Unknown values stay None."""

    source: str
    external_job_id: str
    title: str
    apply_url: str
    department: str | None = None
    country: str | None = None
    city: str | None = None
    location_raw: str | None = None
    work_mode: str = "unknown"
    employment_type: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    currency: str | None = None
    salary_period: str | None = None
    description: str | None = None
    # Source publish time only; never filled with first_seen_at (§7.1).
    published_at: datetime | None = None
    raw: dict[str, Any] = field(default_factory=dict)
    # False when a detail request failed. Existing description-derived fields must survive.
    description_fetched: bool = True


@dataclass
class FetchResult:
    """Outcome of one fetch, carrying the metadata the lifecycle rules depend on (§9, §12)."""

    jobs: list[NormalizedJob]
    succeeded: bool
    # True only when the source returned its complete list; jobs absent from a
    # partial result must not be treated as removed.
    is_full_sync: bool
    error: str | None = None
    status_code: int | None = None

    @classmethod
    def failure(cls, error: str, status_code: int | None = None) -> FetchResult:
        return cls(jobs=[], succeeded=False, is_full_sync=False, error=error, status_code=status_code)


class BaseCollector(ABC):
    source: str

    def __init__(self, client: HttpClient) -> None:
        self.client = client

    @abstractmethod
    async def fetch_jobs(self, source_config: SourceConfig) -> FetchResult:
        """Fetch and parse every posting; never raise for HTTP or network errors."""

    @abstractmethod
    def parse_job(self, raw_data: dict[str, Any]) -> NormalizedJob | None:
        """Map one raw posting to NormalizedJob; return None to skip it (e.g. unlisted)."""

    async def verify_job(self, job: NormalizedJob) -> str:
        # Per-job verification arrives with the MVP lifecycle work (MVP-ETL-08).
        return "unknown"

    def parse_all(self, raw_jobs: list[Any]) -> tuple[list[NormalizedJob], int]:
        """Parse every posting, skipping (and counting) ones whose shape is unexpected."""
        jobs: list[NormalizedJob] = []
        malformed = 0
        for raw in raw_jobs:
            try:
                job = self.parse_job(raw) if isinstance(raw, dict) else None
            except (AttributeError, KeyError, TypeError, ValueError):
                job = None
                malformed += 1
            if job is not None:
                jobs.append(job)
        return jobs, malformed

    async def _get(self, url: str, params: dict[str, Any] | None = None) -> tuple[Any, None] | tuple[None, FetchResult]:
        """GET JSON, turning client failures into a FetchResult so callers can return it directly."""
        try:
            return await self.client.get_json(url, params=params), None
        except FetchError as exc:
            return None, FetchResult.failure(str(exc), exc.status_code)


def infer_work_mode(*texts: str | None) -> str:
    """Best-effort work mode from explicit workplace fields or location text."""
    joined = " ".join(t for t in texts if t).lower()
    if not joined:
        return "unknown"
    if "hybrid" in joined:
        return "hybrid"
    if "remote" in joined:
        return "remote"
    if "on-site" in joined or "onsite" in joined or "in office" in joined or "in-office" in joined:
        return "onsite"
    return "unknown"


def parse_datetime(value: Any) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else None
