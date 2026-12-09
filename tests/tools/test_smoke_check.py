import httpx
import respx

from collectors.tools.smoke_check import (
    SampledJob,
    UrlResult,
    check_urls,
    check_website,
    evaluate,
    industry_mismatches,
    render_report,
)

FACTS_OK = {"open_jobs": 100, "duplicates": 0, "untraceable": 0, "last_success_age_hours": 1.5}


def _job(i: int, industry: str = "AI", host: str = "jobs.example.com") -> SampledJob:
    return SampledJob(f"id-{i}", f"Engineer {i}", f"co-{i}", f"Co {i}", industry, "greenhouse",
                      f"https://{host}/jobs/{i}")


def _results(ok: int, bad: int) -> list[UrlResult]:
    return [UrlResult(_job(i), 200) for i in range(ok)] + [UrlResult(_job(100 + i), 404) for i in range(bad)]


def _by_name(checks):
    return {c.name: c.passed for c in checks}


def test_reachability_threshold_is_90_percent():
    assert _by_name(evaluate(_results(45, 5), FACTS_OK, []))["申请链接可访问率"] is True
    assert _by_name(evaluate(_results(44, 6), FACTS_OK, []))["申请链接可访问率"] is False
    assert _by_name(evaluate([], FACTS_OK, []))["申请链接可访问率"] is False  # empty sample never passes


def test_network_error_counts_as_unreachable():
    results = _results(9, 0) + [UrlResult(_job(99), None, "ConnectTimeout: slow")]
    assert not results[-1].ok
    assert _by_name(evaluate(results, FACTS_OK, []))["申请链接可访问率"] is True  # 9 / 10


def test_duplicates_untraceable_and_mismatch_fail():
    checks = _by_name(evaluate(_results(10, 0), dict(FACTS_OK, duplicates=1, untraceable=2), [_job(1)]))
    assert checks == {"申请链接可访问率": True, "重复岗位": False, "来源可追溯": False, "行业与名录一致": False}


def test_industry_mismatches_compares_with_config():
    jobs = [_job(1, "AI"), _job(2, "Web3"), _job(3, "AI")]
    config = {"co-1": "AI", "co-2": "AI"}  # co-2 differs, co-3 missing from the list
    assert [j.company_slug for j in industry_mismatches(jobs, config)] == ["co-2", "co-3"]


def test_report_lists_failed_urls_and_known_issues():
    results = _results(1, 1)
    report = render_report(evaluate(results, FACTS_OK, []), results, FACTS_OK, [], "localhost", "## 已知问题\n\n- x")
    assert "❌ 存在未通过项" in report
    assert "https://jobs.example.com/jobs/100" in report and "| 404 |" in report
    assert report.rstrip().endswith("- x")


@respx.mock
async def test_check_urls_records_status_and_errors():
    respx.get("https://a.example.com/jobs/1").mock(return_value=httpx.Response(200))
    respx.get("https://a.example.com/jobs/2").mock(return_value=httpx.Response(404))
    respx.get("https://b.example.com/jobs/3").mock(side_effect=httpx.ConnectError("refused"))
    jobs = [_job(1, host="a.example.com"), _job(2, host="a.example.com"), _job(3, host="b.example.com")]

    results = await check_urls(jobs, per_host_interval=0)

    assert [(r.job.job_id, r.status, r.ok) for r in results] == [
        ("id-1", 200, True), ("id-2", 404, False), ("id-3", None, False)]
    assert "ConnectError" in results[2].error


@respx.mock
def test_check_website_requires_fresh_sync_and_no_db_error():
    respx.get("https://site.test/api/health").mock(return_value=httpx.Response(
        200, json={"ok": True, "open_jobs": 5, "last_success_age_hours": 7.2}))
    respx.get("https://site.test").mock(return_value=httpx.Response(200, text='<div data-testid="db-error">'))
    checks = _by_name(check_website("https://site.test/"))
    assert checks == {"网站健康检查": False, "首页搜索": False}  # stale sync, error banner despite HTTP 200


@respx.mock
def test_check_website_passes_when_healthy():
    respx.get("https://site.test/api/health").mock(return_value=httpx.Response(
        200, json={"ok": True, "open_jobs": 5, "last_success_age_hours": 0.4}))
    respx.get("https://site.test").mock(return_value=httpx.Response(200, text="<main>jobs</main>"))
    assert all(_by_name(check_website("https://site.test")).values())


@respx.mock
def test_check_website_503_fails():
    respx.get("https://site.test/api/health").mock(return_value=httpx.Response(503, json={"ok": False}))
    respx.get("https://site.test").mock(return_value=httpx.Response(200, text="<main/>"))
    assert _by_name(check_website("https://site.test"))["网站健康检查"] is False
