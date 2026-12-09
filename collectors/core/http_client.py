"""Polite async HTTP client for public job-board APIs (technical-design.md §5).

- At most `rate_per_host` requests per second to each host, `max_concurrency` overall.
- Retries 429, 5xx, timeouts and connection errors with exponential backoff;
  a 429 waits for `Retry-After` when the server sends one.
- Never retries other 4xx: 403 means access is restricted and the source must be
  paused, not worked around.
"""

from __future__ import annotations

import asyncio
import email.utils
import time
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urlsplit

import httpx

USER_AGENT = "career-platform-bot/0.1 (+job aggregation of public ATS postings)"
MAX_RETRY_AFTER = 300.0


class FetchError(Exception):
    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def _retry_after_seconds(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        when = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    return max(0.0, when.timestamp() - time.time())


class HttpClient:
    def __init__(
        self,
        *,
        rate_per_host: float = 1.0,
        max_concurrency: int = 3,
        timeout: float = 20.0,
        max_retries: int = 3,
        backoff_base: float = 2.0,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._min_interval = 1.0 / rate_per_host if rate_per_host > 0 else 0.0
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._host_locks: dict[str, asyncio.Lock] = {}
        self._host_last: dict[str, float] = {}
        self._max_retries = max_retries
        self._backoff_base = backoff_base
        self._sleep = sleep
        self._client = httpx.AsyncClient(
            timeout=timeout,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            follow_redirects=True,
            transport=transport,
        )

    async def __aenter__(self) -> HttpClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _wait_for_slot(self, host: str) -> None:
        lock = self._host_locks.setdefault(host, asyncio.Lock())
        async with lock:
            last = self._host_last.get(host)
            if last is not None:
                delay = self._min_interval - (time.monotonic() - last)
                if delay > 0:
                    await self._sleep(delay)
            self._host_last[host] = time.monotonic()

    async def get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        response = await self._request("GET", url, params=params)
        return self._json(response, url)

    async def post_json(self, url: str, json: Any) -> Any:
        """POST a JSON body and parse the JSON reply (search-style endpoints such as Workday)."""
        response = await self._request("POST", url, json=json)
        return self._json(response, url)

    async def get_text(self, url: str, params: dict[str, Any] | None = None) -> str:
        """GET a text body such as an XML or RSS feed."""
        response = await self._request("GET", url, params=params, accept="application/xml, text/xml, */*")
        return response.text

    @staticmethod
    def _json(response: httpx.Response, url: str) -> Any:
        try:
            return response.json()
        except ValueError as exc:
            raise FetchError(f"invalid JSON from {url}: {exc}", response.status_code) from exc

    async def _request(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        json: Any = None,
        accept: str | None = None,
    ) -> httpx.Response:
        """Rate-limited request with retries; returns the response for any status below 400."""
        host = urlsplit(url).netloc
        headers = {"Accept": accept} if accept else None
        last_error = "no attempt made"
        for attempt in range(self._max_retries + 1):
            wait: float | None = None
            try:
                # Pace inside the concurrency slot so queued requests cannot bunch up on one host.
                async with self._semaphore:
                    await self._wait_for_slot(host)
                    response = await self._client.request(method, url, params=params, json=json, headers=headers)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                status = None
            except httpx.HTTPError as exc:  # redirect loops, undecodable bodies: not worth retrying
                raise FetchError(f"{type(exc).__name__}: {exc}") from exc
            else:
                status = response.status_code
                if status < 400:
                    return response
                last_error = f"HTTP {status} from {url}"
                if status == 429:
                    wait = _retry_after_seconds(response.headers.get("Retry-After"))
                elif status < 500:
                    raise FetchError(last_error, status)

            if attempt == self._max_retries:
                raise FetchError(f"{last_error} (gave up after {self._max_retries} retries)", status)
            if wait is None:
                wait = self._backoff_base * (2**attempt)
            await self._sleep(min(wait, MAX_RETRY_AFTER))
        raise FetchError(last_error)  # pragma: no cover - loop always returns or raises
