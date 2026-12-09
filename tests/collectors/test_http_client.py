import httpx
import pytest
import respx

from collectors.core.http_client import FetchError, HttpClient

URL = "https://api.example.com/jobs"


class FakeSleep:
    def __init__(self) -> None:
        self.calls: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


def _client(sleep: FakeSleep) -> HttpClient:
    # rate_per_host=0 disables pacing so recorded sleeps are retry waits only.
    return HttpClient(sleep=sleep, rate_per_host=0)


@respx.mock
async def test_429_honours_retry_after_then_succeeds():
    sleep = FakeSleep()
    route = respx.get(URL).mock(
        side_effect=[httpx.Response(429, headers={"Retry-After": "1"}), httpx.Response(200, json={"ok": True})]
    )
    assert await _client(sleep).get_json(URL) == {"ok": True}
    assert route.call_count == 2
    assert sleep.calls == [1.0]


@respx.mock
async def test_503_four_times_gives_up_after_three_retries():
    sleep = FakeSleep()
    route = respx.get(URL).mock(return_value=httpx.Response(503))
    with pytest.raises(FetchError) as exc:
        await _client(sleep).get_json(URL)
    assert route.call_count == 4
    assert exc.value.status_code == 503
    assert sleep.calls == [2.0, 4.0, 8.0]  # exponential backoff


@respx.mock
async def test_timeout_is_retried():
    sleep = FakeSleep()
    route = respx.get(URL).mock(side_effect=[httpx.ReadTimeout("slow"), httpx.Response(200, json=[])])
    assert await _client(sleep).get_json(URL) == []
    assert route.call_count == 2


@respx.mock
async def test_403_is_not_retried():
    sleep = FakeSleep()
    route = respx.get(URL).mock(return_value=httpx.Response(403))
    with pytest.raises(FetchError) as exc:
        await _client(sleep).get_json(URL)
    assert route.call_count == 1 and exc.value.status_code == 403
    assert sleep.calls == []


@respx.mock
async def test_404_is_not_retried():
    sleep = FakeSleep()
    route = respx.get(URL).mock(return_value=httpx.Response(404))
    with pytest.raises(FetchError):
        await _client(sleep).get_json(URL)
    assert route.call_count == 1


@respx.mock
async def test_requests_to_same_host_are_paced():
    sleep = FakeSleep()
    respx.get(URL).mock(return_value=httpx.Response(200, json={}))
    client = HttpClient(sleep=sleep, rate_per_host=1.0)
    await client.get_json(URL)
    await client.get_json(URL)
    assert len(sleep.calls) == 1 and 0.9 < sleep.calls[0] <= 1.0


@respx.mock
async def test_redirect_loop_becomes_fetch_error():
    respx.get(URL).mock(return_value=httpx.Response(302, headers={"Location": URL}))
    with pytest.raises(FetchError):
        await _client(FakeSleep()).get_json(URL)
