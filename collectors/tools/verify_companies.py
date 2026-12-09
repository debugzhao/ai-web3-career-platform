# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "httpx>=0.27",
#     "pyyaml>=6.0",
# ]
# ///
"""Validate configs/companies.yaml and probe each enabled company's public ATS job board.

Usage:
    uv run collectors/tools/verify_companies.py configs/companies.yaml --report /tmp/verify.md
    uv run collectors/tools/verify_companies.py configs/companies.yaml --report /tmp/gh.md --ats greenhouse

Exit codes:
    0  data is valid and every enabled company returned HTTP 200 with >= 1 job
    1  data is valid but at least one enabled company failed the live check
    2  invalid data (schema / enum / duplicate errors) or bad arguments; nothing is requested

Compliance (technical-design §5, harness §2.3): only public, unauthenticated job-board endpoints;
<= 1 request per second per host, <= 3 requests in flight overall, 20 s timeout, Retry-After is
honoured on 429, and a host is no longer requested after it answers 403.
"""

from __future__ import annotations

import os
import sys

try:
    import httpx
    import yaml
except ImportError:  # pragma: no cover - only hit when launched without the inline deps
    # `uv run python <script>` does not read PEP 723 metadata; re-launch through `uv run --script`
    # so the documented command works whether or not the project env has httpx / pyyaml.
    if os.environ.get("VERIFY_COMPANIES_REEXEC") != "1":
        os.environ["VERIFY_COMPANIES_REEXEC"] = "1"
        try:
            os.execvp("uv", ["uv", "run", "--quiet", "--script", os.path.abspath(__file__), *sys.argv[1:]])
        except OSError:
            pass
    sys.stderr.write("verify_companies: missing httpx/pyyaml; run with `uv run collectors/tools/verify_companies.py ...`\n")
    sys.exit(2)

import argparse
import asyncio
import re
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

INDUSTRIES = ("AI", "Web3")
SUB_INDUSTRIES = {
    "AI": ("基础模型", "Coding", "Agent", "应用", "基础设施", "其他"),
    "Web3": ("CEX", "公链", "DeFi", "钱包与托管", "支付与稳定币", "安全与数据", "其他"),
}
ATS_TYPES = ("greenhouse", "lever", "ashby", "recruitee", "workable", "personio", "teamtailor", "bamboohr", "workday")
REQUIRED_FIELDS = ("slug", "name", "industry", "sub_industry", "website", "ats", "ats_slug", "enabled")
OPTIONAL_FIELDS = ("note", "team_size", "stage", "discovered_via")
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
ATS_SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
# Workday boards are addressed as tenant/wdN/site.
WORKDAY_SLUG_RE = re.compile(r"^[a-z0-9_-]+/wd\d+/[A-Za-z0-9_-]+$")

ENDPOINTS = {
    "greenhouse": ["https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"],
    # Lever hosts EU customers on a separate deployment; fall back to it only on a US 404.
    "lever": [
        "https://api.lever.co/v0/postings/{slug}?mode=json",
        "https://api.eu.lever.co/v0/postings/{slug}?mode=json",
    ],
    "ashby": ["https://api.ashbyhq.com/posting-api/job-board/{slug}"],
    "recruitee": ["https://{slug}.recruitee.com/api/offers/"],
    "workable": ["https://apply.workable.com/api/v1/widget/accounts/{slug}"],
    "teamtailor": ["https://{slug}.teamtailor.com/jobs.rss"],
    "bamboohr": ["https://{slug}.bamboohr.com/careers/list"],
}
# Feeds that are XML, checked by counting their job elements.
XML_JOB_TAGS = {"personio": "<position>", "teamtailor": "<item>"}


def probe_urls(ats: str, ats_slug: str) -> list[str]:
    """Endpoints to try for one company, in order."""
    if ats == "personio":  # a bare subdomain lives on .de; a full host is used as given
        host = ats_slug if "." in ats_slug else f"{ats_slug}.jobs.personio.de"
        return [f"https://{host}/xml?language=en"]
    if ats == "workday":
        tenant, cluster, site = ats_slug.split("/")
        return [f"https://{tenant}.{cluster}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs"]
    return [u.format(slug=ats_slug) for u in ENDPOINTS[ats]]

MIN_INTERVAL_S = 1.0  # per host
MAX_CONCURRENCY = 3  # overall
TIMEOUT_S = 20.0
MAX_429_RETRIES = 3
MAX_RETRY_AFTER_S = 120.0
USER_AGENT = "ai-web3-career-platform/company-verifier (+public job board API check)"


# --------------------------------------------------------------------------- validation


def validate(data: object) -> tuple[list[dict], list[str]]:
    """Return (companies, errors). Any error means the file must not be used."""
    errors: list[str] = []
    if not isinstance(data, dict) or not isinstance(data.get("companies"), list):
        return [], ["top-level key `companies` must be a list"]
    companies = data["companies"]
    seen_slug: dict[str, int] = {}
    seen_ats: dict[tuple[str, str], int] = {}
    for i, c in enumerate(companies):
        where = f"companies[{i}]"
        if not isinstance(c, dict):
            errors.append(f"{where}: must be a mapping")
            continue
        where = f"companies[{i}] ({c.get('slug', '?')})"
        missing = [k for k in REQUIRED_FIELDS if k not in c]
        if missing:
            errors.append(f"{where}: missing fields {missing}")
        unknown = [k for k in c if k not in REQUIRED_FIELDS + OPTIONAL_FIELDS]
        if unknown:
            errors.append(f"{where}: unknown fields {unknown}")
        for k in ("slug", "name", "sub_industry", "website", "ats_slug"):
            if k in c and (not isinstance(c[k], str) or not c[k].strip()):
                errors.append(f"{where}: `{k}` must be a non-empty string")
        slug = c.get("slug")
        if isinstance(slug, str):
            if not SLUG_RE.match(slug):
                errors.append(f"{where}: slug must be lowercase kebab-case")
            if slug in seen_slug:
                errors.append(f"{where}: duplicate slug, first seen at companies[{seen_slug[slug]}]")
            seen_slug.setdefault(slug, i)
        industry = c.get("industry")
        if industry not in INDUSTRIES:
            errors.append(f"{where}: industry must be one of {list(INDUSTRIES)}, got {industry!r}")
        elif c.get("sub_industry") not in SUB_INDUSTRIES[industry]:
            errors.append(
                f"{where}: sub_industry for {industry} must be one of {list(SUB_INDUSTRIES[industry])},"
                f" got {c.get('sub_industry')!r}"
            )
        ats = c.get("ats")
        if ats not in ATS_TYPES:
            errors.append(f"{where}: ats must be one of {list(ATS_TYPES)}, got {ats!r}")
        ats_slug = c.get("ats_slug")
        if isinstance(ats_slug, str):
            if not (WORKDAY_SLUG_RE if ats == "workday" else ATS_SLUG_RE).match(ats_slug):
                errors.append(f"{where}: ats_slug contains unsupported characters")
            key = (str(ats), ats_slug.lower())
            if key in seen_ats:
                errors.append(f"{where}: duplicate (ats, ats_slug), first seen at companies[{seen_ats[key]}]")
            seen_ats.setdefault(key, i)
        website = c.get("website")
        if isinstance(website, str) and (urlsplit(website).scheme not in ("http", "https") or not urlsplit(website).netloc):
            errors.append(f"{where}: website must be an http(s) URL")
        if "enabled" in c and not isinstance(c["enabled"], bool):
            errors.append(f"{where}: enabled must be a boolean")
        if c.get("enabled") is False and not (isinstance(c.get("note"), str) and c["note"].strip()):
            errors.append(f"{where}: disabled companies need a `note` explaining why")
        if "note" in c and not isinstance(c["note"], str):
            errors.append(f"{where}: note must be a string")
    return companies, errors


# --------------------------------------------------------------------------- live check


@dataclass
class Result:
    company: dict
    status: int | None = None
    jobs: int | None = None
    url: str = ""
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.status == 200 and (self.jobs or 0) >= 1


@dataclass
class HostGate:
    """Spaces requests to one host by MIN_INTERVAL_S and remembers a 403 stop."""

    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    next_at: float = 0.0
    stopped: str = ""

    async def wait_turn(self) -> None:
        async with self.lock:
            now = time.monotonic()
            if self.next_at > now:
                await asyncio.sleep(self.next_at - now)
            self.next_at = time.monotonic() + MIN_INTERVAL_S

    def push_back(self, seconds: float) -> None:
        self.next_at = max(self.next_at, time.monotonic() + seconds)


def count_jobs(ats: str, payload: object) -> int:
    if ats == "lever":
        if not isinstance(payload, list):
            raise ValueError("expected a JSON array")
        return len(payload)
    if ats in XML_JOB_TAGS:
        if not isinstance(payload, str):
            raise ValueError("expected an XML feed")
        return payload.count(XML_JOB_TAGS[ats])
    if ats == "workday":
        if not isinstance(payload, dict) or not isinstance(payload.get("total"), int):
            raise ValueError("expected an object with a numeric `total`")
        return payload["total"]  # capped at 2000 by Workday
    key = {"recruitee": "offers", "bamboohr": "result"}.get(ats, "jobs")
    if not isinstance(payload, dict) or not isinstance(payload.get(key), list):
        raise ValueError(f"expected an object with a `{key}` array")
    return len(payload[key])


def parse_retry_after(value: str | None) -> float:
    if not value:
        return 30.0
    try:
        return min(max(float(value), 1.0), MAX_RETRY_AFTER_S)
    except ValueError:
        try:
            from email.utils import parsedate_to_datetime

            delta = (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()
            return min(max(delta, 1.0), MAX_RETRY_AFTER_S)
        except (TypeError, ValueError):
            return 30.0


async def fetch(
    client: httpx.AsyncClient, url: str, gates: dict[str, HostGate], sem: asyncio.Semaphore, ats: str = ""
) -> tuple[int | None, object, str]:
    """Request url under the rate limits. Returns (status, json_or_text_or_None, error)."""
    host = urlsplit(url).netloc
    gate = gates[host]
    for _ in range(MAX_429_RETRIES + 1):
        if gate.stopped:
            return None, None, f"skipped: {host} stopped after 403"
        await gate.wait_turn()
        async with sem:
            try:
                if ats == "workday":  # search endpoint: one posting is enough to read the total
                    resp = await client.post(url, json={"appliedFacets": {}, "limit": 1, "offset": 0, "searchText": ""})
                else:
                    resp = await client.get(url)
            except httpx.HTTPError as exc:
                return None, None, f"{type(exc).__name__}: {exc}".strip()
        if resp.status_code == 429:
            delay = parse_retry_after(resp.headers.get("retry-after"))
            gate.push_back(delay)
            continue
        if resp.status_code == 403:
            gate.stopped = "403"
            return 403, None, f"403 from {host}; host stopped for the rest of this run"
        if resp.status_code != 200:
            return resp.status_code, None, f"HTTP {resp.status_code}"
        if ats in XML_JOB_TAGS:
            return 200, resp.text, ""
        try:
            return 200, resp.json(), ""
        except ValueError:
            return 200, None, "response is not JSON"
    return 429, None, f"429 persisted after {MAX_429_RETRIES} retries"


async def check_company(client, company, gates, sem) -> Result:
    result = Result(company=company)
    urls = probe_urls(company["ats"], company["ats_slug"])
    for idx, url in enumerate(urls):
        status, payload, error = await fetch(client, url, gates, sem, company["ats"])
        result.status, result.url, result.error = status, url, error
        if status == 404 and idx + 1 < len(urls):
            continue  # Lever US 404 -> try EU
        break
    if result.status == 200 and not result.error:
        try:
            result.jobs = count_jobs(company["ats"], payload)
            if result.jobs == 0:
                result.error = "board is live but has 0 jobs"
        except ValueError as exc:
            result.error = f"unexpected payload: {exc}"
    return result


async def run_checks(companies: list[dict]) -> list[Result]:
    gates: dict[str, HostGate] = defaultdict(HostGate)
    sem = asyncio.Semaphore(MAX_CONCURRENCY)
    timeout = httpx.Timeout(TIMEOUT_S)
    async with httpx.AsyncClient(timeout=timeout, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}, follow_redirects=True) as client:
        # Small worker pool keeps memory/tasks bounded; gates enforce the real limits.
        queue: asyncio.Queue[tuple[int, dict]] = asyncio.Queue()
        for item in enumerate(companies):
            queue.put_nowait(item)
        results: list[Result | None] = [None] * len(companies)

        async def worker() -> None:
            while True:
                try:
                    i, company = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return
                results[i] = await check_company(client, company, gates, sem)
                r = results[i]
                mark = "OK " if r.ok else "ERR"
                print(f"{mark} {company['ats']:<10} {company['ats_slug']:<28} status={r.status} jobs={r.jobs} {r.error}", file=sys.stderr, flush=True)

        await asyncio.gather(*(worker() for _ in range(MAX_CONCURRENCY * 2)))
    return [r for r in results if r is not None]


# --------------------------------------------------------------------------- report


def md_escape(text: object) -> str:
    return str(text if text is not None else "-").replace("|", "\\|").replace("\n", " ")


def build_report(config_path: str, ats_filter: str | None, started: datetime, elapsed: float, results: list[Result], disabled: list[dict]) -> str:
    lines: list[str] = []
    lines.append("# 种子企业名录实测报告（M0）")
    lines.append("")
    lines.append(f"- 实测时间（UTC）：{started.strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"- 名录文件：`{config_path}`")
    lines.append(f"- ATS 过滤：{ats_filter or '全部'}")
    lines.append(f"- 耗时：{elapsed:.0f} 秒；限速：每个域名 ≤ 1 次/秒，总并发 ≤ {MAX_CONCURRENCY}，超时 {TIMEOUT_S:.0f} 秒")
    lines.append("- 判定口径：HTTP 200 且岗位数 ≥ 1 视为通过；只统计 `enabled: true` 的企业")
    lines.append("- 生成命令：`uv run collectors/tools/verify_companies.py <名录> --report <报告路径>`（报告由脚本生成，请勿手改数字）")
    lines.append("")

    lines.append("## 汇总")
    lines.append("")
    lines.append("| 范围 | 启用企业数 | 实测通过 | 实测失败 | 岗位总数 |")
    lines.append("|---|---|---|---|---|")
    for label, subset in (("合计", results), ("AI", [r for r in results if r.company["industry"] == "AI"]), ("Web3", [r for r in results if r.company["industry"] == "Web3"])):
        ok = sum(r.ok for r in subset)
        jobs = sum(r.jobs or 0 for r in subset if r.ok)
        lines.append(f"| {label} | {len(subset)} | {ok} | {len(subset) - ok} | {jobs} |")
    lines.append("")

    lines.append("### 按 ATS")
    lines.append("")
    lines.append("| ATS | 启用企业数 | 实测通过 | 岗位总数 |")
    lines.append("|---|---|---|---|")
    for ats in ATS_TYPES:
        subset = [r for r in results if r.company["ats"] == ats]
        if subset:
            lines.append(f"| {ats} | {len(subset)} | {sum(r.ok for r in subset)} | {sum(r.jobs or 0 for r in subset if r.ok)} |")
    lines.append("")

    lines.append("### 按赛道")
    lines.append("")
    lines.append("| 赛道（行业） | 启用企业数 | 岗位总数 |")
    lines.append("|---|---|---|")
    tracks: dict[tuple[str, str], list[Result]] = defaultdict(list)
    for r in results:
        tracks[(r.company["industry"], r.company["sub_industry"])].append(r)
    for industry in INDUSTRIES:
        for sub in SUB_INDUSTRIES[industry]:
            subset = tracks.get((industry, sub))
            if subset:
                # Track name first so only the summary rows start with `| 合计 / AI / Web3 ` (acceptance diff greps them).
                lines.append(f"| {sub}（{industry}） | {len(subset)} | {sum(r.jobs or 0 for r in subset if r.ok)} |")
    lines.append("")

    failed = [r for r in results if not r.ok]
    lines.append("## 实测失败的启用企业")
    lines.append("")
    if failed:
        lines.append("以下企业仍为 `enabled: true` 但本次实测未通过，需要设为 `enabled: false` 并写明原因：")
        lines.append("")
        lines.append("| slug | 名称 | ATS | ats_slug | HTTP | 错误 |")
        lines.append("|---|---|---|---|---|---|")
        for r in failed:
            c = r.company
            lines.append(f"| {c['slug']} | {md_escape(c['name'])} | {c['ats']} | {c['ats_slug']} | {md_escape(r.status)} | {md_escape(r.error)} |")
    else:
        lines.append("无。")
    lines.append("")

    lines.append("## 启用企业明细")
    lines.append("")
    lines.append("| # | slug | 名称 | 行业 | 赛道 | ATS | ats_slug | HTTP | 岗位数 | 结果 |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|")
    order = sorted(results, key=lambda r: (INDUSTRIES.index(r.company["industry"]), r.company["sub_industry"], r.company["slug"]))
    for n, r in enumerate(order, 1):
        c = r.company
        verdict = "通过" if r.ok else f"失败：{md_escape(r.error)}"
        if "api.eu.lever.co" in r.url:
            verdict += "（Lever EU 节点）"
        lines.append(
            f"| {n} | {c['slug']} | {md_escape(c['name'])} | {c['industry']} | {c['sub_industry']} | {c['ats']} | {c['ats_slug']}"
            f" | {md_escape(r.status)} | {md_escape(r.jobs)} | {verdict} |"
        )
    lines.append("")

    lines.append("## 已禁用企业及原因")
    lines.append("")
    if disabled:
        lines.append("`enabled: false` 的企业本次不请求接口，原因取自名录的 `note` 字段：")
        lines.append("")
        lines.append("| slug | 名称 | 行业 | ATS | ats_slug | 原因 |")
        lines.append("|---|---|---|---|---|---|")
        for c in sorted(disabled, key=lambda c: c["slug"]):
            lines.append(f"| {c['slug']} | {md_escape(c['name'])} | {c['industry']} | {c['ats']} | {c['ats_slug']} | {md_escape(c.get('note'))} |")
    else:
        lines.append("无。")
    lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("config", help="path to configs/companies.yaml")
    parser.add_argument("--report", help="write the Markdown report here (default: stdout)")
    parser.add_argument("--ats", choices=ATS_TYPES, help="only check companies on this ATS")
    args = parser.parse_args(argv)

    try:
        data = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        print(f"cannot read {args.config}: {exc}", file=sys.stderr)
        return 2
    companies, errors = validate(data)
    if errors:
        print(f"{args.config}: {len(errors)} validation error(s)", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 2

    selected = [c for c in companies if args.ats in (None, c["ats"])]
    enabled = [c for c in selected if c["enabled"]]
    disabled = [c for c in selected if not c["enabled"]]

    started = datetime.now(timezone.utc)
    t0 = time.monotonic()
    results = asyncio.run(run_checks(enabled))
    report = build_report(args.config, args.ats, started, time.monotonic() - t0, results, disabled)

    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(report, encoding="utf-8")
    else:
        sys.stdout.write(report)

    ok = sum(r.ok for r in results)
    for label, ind in (("合计", None), ("AI", "AI"), ("Web3", "Web3")):
        subset = [r for r in results if ind in (None, r.company["industry"])]
        print(f"{label}: enabled={len(subset)} ok={sum(r.ok for r in subset)} jobs={sum(r.jobs or 0 for r in subset if r.ok)}", file=sys.stderr)
    print(f"disabled={len(disabled)} failed_enabled={len(results) - ok}", file=sys.stderr)
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
