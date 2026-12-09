"""M0 launch smoke check (harness task M0-QA-01).

Samples open jobs, requests each apply_url politely, checks duplicates and
traceability in the database, compares industries with configs/companies.yaml,
optionally probes the website's /api/health, and writes a Markdown report.

    uv run python collectors/tools/smoke_check.py --sample 50 --report /tmp/smoke.md \
        [--web-url https://...] [--known-issues docs/reports/m0-known-issues.md]

Exit code 0 when every hard check passes, 1 otherwise, 2 on usage errors.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import psycopg
import yaml

MIN_REACHABLE_RATE = 0.9
MAX_SYNC_AGE_HOURS = 6.0
USER_AGENT = "career-platform-bot/0.1 (+smoke check of public job postings)"


@dataclass
class SampledJob:
    job_id: str
    title: str
    company_slug: str
    company_name: str
    industry: str
    source: str
    apply_url: str


@dataclass
class UrlResult:
    job: SampledJob
    status: int | None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.status is not None and self.status < 400


@dataclass
class Check:
    name: str
    passed: bool
    detail: str


# ---------- database ----------


def sample_jobs(conn: psycopg.Connection, size: int, seed: float) -> list[SampledJob]:
    conn.execute("SELECT setseed(%s)", (seed,))
    rows = conn.execute(
        """
        SELECT j.job_id::text, j.title, c.slug, c.name, c.industry, j.source, j.apply_url
        FROM jobs j JOIN companies c ON c.id = j.company_id
        WHERE j.status = 'open'
        ORDER BY random()
        LIMIT %s
        """,
        (size,),
    ).fetchall()
    return [SampledJob(*row) for row in rows]


def database_facts(conn: psycopg.Connection) -> dict[str, float | int | None]:
    row = conn.execute(
        """
        SELECT
            (SELECT count(*) FROM jobs WHERE status = 'open'),
            (SELECT count(*) FROM (
                SELECT 1 FROM jobs GROUP BY source, external_job_id HAVING count(*) > 1) d),
            (SELECT count(*) FROM jobs WHERE status = 'open'
                AND (apply_url IS NULL OR apply_url = '' OR source IS NULL OR company_id IS NULL)),
            (SELECT extract(epoch FROM now() - max(finished_at)) / 3600
                FROM crawl_runs WHERE status = 'succeeded')
        """
    ).fetchone()
    return {
        "open_jobs": row[0],
        "duplicates": row[1],
        "untraceable": row[2],
        "last_success_age_hours": float(row[3]) if row[3] is not None else None,
    }


# ---------- apply_url reachability ----------


async def check_urls(
    jobs: list[SampledJob], *, per_host_interval: float = 1.0, concurrency: int = 3, timeout: float = 20.0
) -> list[UrlResult]:
    """GET each URL (body not downloaded), ≤1 request/second per host and ≤3 in flight."""
    by_host: dict[str, list[SampledJob]] = defaultdict(list)
    for job in jobs:
        by_host[urlsplit(job.apply_url).netloc].append(job)
    semaphore = asyncio.Semaphore(concurrency)
    results: list[UrlResult] = []

    async with httpx.AsyncClient(
        timeout=timeout, follow_redirects=True, headers={"User-Agent": USER_AGENT}
    ) as client:

        async def run_host(host_jobs: list[SampledJob]) -> None:
            last = 0.0
            for job in host_jobs:
                async with semaphore:
                    wait = per_host_interval - (time.monotonic() - last)
                    if wait > 0:
                        await asyncio.sleep(wait)
                    last = time.monotonic()
                    try:
                        async with client.stream("GET", job.apply_url) as response:
                            results.append(UrlResult(job, response.status_code))
                    except httpx.HTTPError as exc:
                        results.append(UrlResult(job, None, f"{type(exc).__name__}: {exc}"))

        await asyncio.gather(*(run_host(h) for h in by_host.values()))
    order = {job.job_id: i for i, job in enumerate(jobs)}
    return sorted(results, key=lambda r: order[r.job.job_id])


# ---------- website ----------


def check_website(web_url: str, max_age_hours: float = MAX_SYNC_AGE_HOURS) -> list[Check]:
    base = web_url.rstrip("/")
    checks: list[Check] = []
    with httpx.Client(timeout=20, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        try:
            health = client.get(f"{base}/api/health")
            body = health.json() if health.headers.get("content-type", "").startswith("application/json") else {}
        except (httpx.HTTPError, ValueError) as exc:
            return [Check("网站健康检查", False, f"请求 /api/health 失败：{exc}")]
        age = body.get("last_success_age_hours")
        healthy = health.status_code == 200 and body.get("ok") is True
        fresh = age is not None and age <= max_age_hours
        checks.append(Check(
            "网站健康检查",
            healthy and fresh,
            f"/api/health 返回 {health.status_code}，open_jobs={body.get('open_jobs')}，"
            f"最近成功同步距今 {age} 小时（要求 ≤ {max_age_hours}）",
        ))
        try:
            home = client.get(base, params={"q": "engineer"})
            no_error = home.status_code == 200 and 'data-testid="db-error"' not in home.text
            detail = f"首页搜索 engineer 返回 {home.status_code}" + ("" if no_error else "，页面出现数据库错误提示")
        except httpx.HTTPError as exc:
            no_error, detail = False, f"请求首页失败：{exc}"
        checks.append(Check("首页搜索", no_error, detail))
    return checks


# ---------- evaluation and report ----------


def industry_mismatches(jobs: list[SampledJob], config_industry: dict[str, str]) -> list[SampledJob]:
    return [j for j in jobs if config_industry.get(j.company_slug) != j.industry]


def evaluate(
    url_results: list[UrlResult],
    facts: dict[str, float | int | None],
    mismatches: list[SampledJob],
    min_rate: float = MIN_REACHABLE_RATE,
) -> list[Check]:
    reachable = sum(r.ok for r in url_results)
    total = len(url_results)
    rate = reachable / total if total else 0.0
    return [
        Check("申请链接可访问率", total > 0 and rate >= min_rate,
              f"{reachable} / {total}（{rate:.0%}，要求 ≥ {min_rate:.0%}）"),
        Check("重复岗位", facts["duplicates"] == 0, f"(source, external_job_id) 重复 {facts['duplicates']} 组"),
        Check("来源可追溯", facts["untraceable"] == 0,
              f"open 岗位中缺少 apply_url / source / company_id 的有 {facts['untraceable']} 条"),
        Check("行业与名录一致", not mismatches, f"抽样中不一致 {len(mismatches)} 条"),
    ]


def render_report(
    checks: list[Check],
    url_results: list[UrlResult],
    facts: dict[str, float | int | None],
    mismatches: list[SampledJob],
    target: str,
    known_issues: str | None,
) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    passed = all(c.passed for c in checks)
    age = facts["last_success_age_hours"]
    lines = [
        "# M0 上线冒烟验收报告",
        "",
        f"> **结论：{'✅ 全部通过' if passed else '❌ 存在未通过项'}**。检查对象：{target}；生成时间：{now}。",
        "",
        "## 检查结果",
        "",
        "| 检查项 | 结果 | 说明 |",
        "|---|---|---|",
        *(f"| {c.name} | {'✅' if c.passed else '❌'} | {c.detail} |" for c in checks),
        "",
        f"开放岗位 {facts['open_jobs']} 条；最近一次成功同步距今 "
        f"{'—' if age is None else f'{age:.1f} 小时'}。",
    ]
    failed = [r for r in url_results if not r.ok]
    lines += ["", "## 不可访问的申请链接", ""]
    if failed:
        lines += ["| 企业 | 岗位 | 状态 | 链接 / 原因 |", "|---|---|---|---|"]
        lines += [
            f"| {r.job.company_name} | {r.job.title.replace('|', '/')} | {r.status or '—'} | "
            f"{r.job.apply_url}{'；' + r.error if r.error else ''} |"
            for r in failed
        ]
    else:
        lines.append("无。")
    if mismatches:
        lines += ["", "## 行业不一致的抽样岗位", ""]
        lines += [f"- {j.company_slug}：库中为 {j.industry}" for j in mismatches]
    hosts: dict[str, list[UrlResult]] = defaultdict(list)
    for r in url_results:
        hosts[urlsplit(r.job.apply_url).netloc].append(r)
    lines += ["", "## 抽样分布", "", "| 申请页域名 | 抽样数 | 可访问 |", "|---|---|---|"]
    lines += [f"| {h} | {len(rs)} | {sum(r.ok for r in rs)} |" for h, rs in sorted(hosts.items())]
    if known_issues:
        lines += ["", known_issues.strip()]
    return "\n".join(lines) + "\n"


def load_config_industries(path: Path) -> dict[str, str]:
    data = yaml.safe_load(path.read_text()) or {}
    return {c["slug"]: c["industry"] for c in data.get("companies", [])}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sample", type=int, default=50)
    parser.add_argument("--report", required=True)
    parser.add_argument("--seed", type=float, default=0.42, help="random seed in [-1, 1] for reproducible samples")
    parser.add_argument("--config", default="configs/companies.yaml")
    parser.add_argument("--web-url", help="also probe the website's /api/health and home page")
    parser.add_argument("--known-issues", help="Markdown file appended to the report")
    args = parser.parse_args(argv)

    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 2
    with psycopg.connect(url) as conn:
        jobs = sample_jobs(conn, args.sample, args.seed)
        facts = database_facts(conn)
    if not jobs:
        print("no open jobs to sample", file=sys.stderr)
        return 1

    url_results = asyncio.run(check_urls(jobs))
    mismatches = industry_mismatches(jobs, load_config_industries(Path(args.config)))
    checks = evaluate(url_results, facts, mismatches)
    if args.web_url:
        checks += check_website(args.web_url)

    target = args.web_url or urlsplit(url).hostname or "database"
    known = Path(args.known_issues).read_text() if args.known_issues else None
    report = render_report(checks, url_results, facts, mismatches, target, known)
    Path(args.report).write_text(report)
    for c in checks:
        print(f"{'PASS' if c.passed else 'FAIL'}  {c.name}: {c.detail}")
    print(f"report written to {args.report}")
    return 0 if all(c.passed for c in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
