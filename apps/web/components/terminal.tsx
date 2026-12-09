// Server-rendered chrome of the job terminal: top bar, ticker tape, stats band, filter rail, result bar, pager.
// Every filter is a plain link or GET form, so the page works without client JavaScript.

import { formatNumber, formatUSD } from "@/lib/format";
import type { Overview } from "@/lib/jobs";
import {
  DEFAULT_STATUSES,
  buildHref,
  filterParams,
  toggled,
  type JobStatus,
  type SearchFilters,
  type WorkMode,
} from "@/lib/search-params";
import { CATEGORIES, CATEGORY_KEYS, COUNTRIES, SENIORITIES, SENIORITY_KEYS, STATUS_LABELS, sourceLabel } from "@/lib/taxonomy";

const MAX_PAY = 600000;
const MODE_LABELS: Record<WorkMode, string> = { remote: "远程", hybrid: "混合", onsite: "现场" };
const SYNC_INTERVAL_MS = 6 * 3600e3;

function hhmm(d: Date): string {
  return `${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")}`;
}

function kCount(n: number): string {
  return n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(n);
}

function pct(part: number, whole: number): string {
  return whole ? `${((part / whole) * 100).toFixed(1)}%` : "—";
}

/** Hidden inputs carrying every current filter except the ones a form edits itself. */
function Hidden({ filters, omit }: { filters: SearchFilters; omit: string[] }) {
  return (
    <>
      {filterParams({ ...filters, page: 1 })
        .filter(([k]) => !omit.includes(k))
        .map(([k, v]) => (
          <input key={k} type="hidden" name={k} value={v} />
        ))}
    </>
  );
}

/** Links between the site's pages; `current` is marked for assistive tech and styled as active. */
export function Nav({ current }: { current: "jobs" | "skills" }) {
  return (
    <nav className="nav" aria-label="页面">
      <a href="/" aria-current={current === "jobs" ? "page" : undefined}>
        职位
      </a>
      <a href="/skills" data-testid="nav-skills" aria-current={current === "skills" ? "page" : undefined}>
        技能画像
      </a>
    </nav>
  );
}

export function TopBar({ filters, lastSyncAt }: { filters: SearchFilters; lastSyncAt: Date | null }) {
  return (
    <header className="top">
      <a className="brand" href="/">
        <i />
        <span>AI×WEB3 / JOBS</span>
      </a>
      <Nav current="jobs" />
      <form className="cmd" action="/" method="get" role="search">
        <span aria-hidden>›</span>
        <input
          type="search"
          name="q"
          defaultValue={filters.q}
          placeholder="搜索职位或公司，例如 solidity"
          aria-label="搜索职位或公司"
          autoComplete="off"
          maxLength={500}
        />
        <Hidden filters={filters} omit={["q"]} />
        <button type="submit">搜索</button>
      </form>
      {lastSyncAt && (
        <div className="clock" data-testid="last-sync">
          <i className="pulse" />
          <span className="lbl">最近同步</span>
          <b>{hhmm(new Date(lastSyncAt))} UTC</b>
          <span className="lbl">· 下次 {hhmm(new Date(new Date(lastSyncAt).getTime() + SYNC_INTERVAL_MS))}</span>
        </div>
      )}
    </header>
  );
}

export function Tape({ o }: { o: Overview }) {
  return (
    <div className="tape" aria-label="数据概况">
      <div>
        <span className="k">开放</span>
        {formatNumber(o.open)}
        <span className="up" title="近 24 小时发布">▲{formatNumber(o.publishedLast24h)}</span>
      </div>
      <div>
        <span className="k">24h 关闭</span>
        <span className="down">▼{formatNumber(o.closedLast24h)}</span>
      </div>
      <div>
        <span className="k">未确认</span>
        <span className="warn">{formatNumber(o.unverified)}</span>
      </div>
      <div>
        <span className="k">覆盖公司</span>
        {formatNumber(o.companies)}
      </div>
      {o.sources.map((s) => (
        <div key={s.source} title={s.failed ? `最近一次采集失败：${s.failedCompanies.join("、")}${s.failed > 3 ? " 等" : ""}` : undefined}>
          <i className={`sdot ${s.failed ? "bad" : ""}`} />
          {sourceLabel(s.source)}
          {s.failed ? <span className="warn">{s.failed} 家失败</span> : <span>{formatNumber(s.jobs)}</span>}
        </div>
      ))}
    </div>
  );
}

export function Stats({ o }: { o: Overview }) {
  const maxDay = Math.max(1, ...o.week.map((d) => d.count));
  const median = o.medianPayUSD;
  return (
    <section className="stats">
      <div className="stat">
        <div className="k">近 7 日发布职位</div>
        <div className="v">
          {formatNumber(o.publishedLast24h)}
          <small>近 24 小时</small>
        </div>
        <div className="spark">
          {o.week.map((d) => (
            <i key={d.day} style={{ height: `${(d.count / maxDay) * 100}%` }} title={`${d.day} · ${d.count}`} />
          ))}
        </div>
        <div className="spark-x">
          <span>{o.week[0]?.day}</span>
          <span>今天</span>
        </div>
      </div>
      <div className="stat">
        <div className="k">公开薪资的中位数</div>
        <div className="v">
          {median ? formatUSD(Math.round(median / 1000) * 1000) : "—"}
          <small>/ 年 · 年化</small>
        </div>
        <div className="meter">
          <i style={{ width: `${median ? Math.min(100, (median / MAX_PAY) * 100) : 0}%` }} />
        </div>
      </div>
      <div className="stat">
        <div className="k">远程职位占比</div>
        <div className="v">
          {pct(o.modes.remote, o.open)}
          <small>{formatNumber(o.modes.remote)} 个</small>
        </div>
        <div className="meter">
          <i style={{ width: pct(o.modes.remote, o.open) }} />
        </div>
      </div>
      <div className="stat">
        <div className="k">公开了薪资的职位</div>
        <div className="v">
          {pct(o.withSalary, o.open)}
          <small>{formatNumber(o.withSalary)} 个</small>
        </div>
        <div className="meter">
          <i style={{ width: pct(o.withSalary, o.open) }} />
        </div>
      </div>
    </section>
  );
}

export function Rail({ filters, o }: { filters: SearchFilters; o: Overview | null }) {
  const statusPill = (s: JobStatus, n: number | undefined) => {
    const next = toggled(filters.statuses, s);
    const on = filters.statuses.includes(s);
    return (
      <a
        key={s}
        data-testid={`status-${s}`}
        className={`pill ${s === "unverified" ? "stat-pill" : ""} ${on ? "on" : ""}`}
        href={buildHref(filters, { statuses: next.length ? next : [...DEFAULT_STATUSES] })}
        aria-pressed={on}
      >
        {STATUS_LABELS[s]}
        {n !== undefined && <small>{kCount(n)}</small>}
      </a>
    );
  };
  // Top countries by job count, plus any selected country that is not in the top list.
  const countryCounts = new Map((o?.countries ?? []).map((c) => [c.code, c.count]));
  const countryCodes = [...countryCounts.keys(), ...filters.countries.filter((c) => !countryCounts.has(c))];
  return (
    <aside className="rail" aria-label="筛选">
      <div className="rg">
        <h4>招聘状态</h4>
        <div className="pills">
          {statusPill("open", o?.open)}
          {statusPill("unverified", o?.unverified)}
          {statusPill("closed", o?.closed)}
        </div>
      </div>
      <div className="rg">
        <h4>
          行业
          {filters.industry && <a href={buildHref(filters, { industry: null })}>清除</a>}
        </h4>
        <div className="pills">
          {(["AI", "Web3"] as const).map((ind) => (
            <a
              key={ind}
              data-testid={`industry-${ind}`}
              className={`pill ${filters.industry === ind ? "on" : ""}`}
              href={buildHref(filters, { industry: filters.industry === ind ? null : ind })}
              aria-pressed={filters.industry === ind}
            >
              {ind}
              {o && <small>{kCount(o.industry[ind])}</small>}
            </a>
          ))}
        </div>
      </div>
      <div className="rg">
        <h4>薪资</h4>
        <div className="pills">
          <a
            className={`pill ${filters.salaryOnly ? "on" : ""}`}
            href={buildHref(filters, { salaryOnly: !filters.salaryOnly })}
            aria-pressed={filters.salaryOnly}
          >
            只看公开薪资
          </a>
        </div>
      </div>
      <div className="rg">
        <h4>签证</h4>
        <div className="pills">
          <a
            data-testid="visa-yes"
            className={`pill ${filters.visaOnly ? "on" : ""}`}
            href={buildHref(filters, { visaOnly: !filters.visaOnly })}
            aria-pressed={filters.visaOnly}
          >
            支持签证
            {o && <small>{kCount(o.visaYes)}</small>}
          </a>
        </div>
      </div>
      <div className="rg">
        <h4>
          办公方式
          {filters.modes.length > 0 && <a href={buildHref(filters, { modes: [] })}>清除</a>}
        </h4>
        <div className="pills">
          {(Object.keys(MODE_LABELS) as WorkMode[]).map((m) => (
            <a
              key={m}
              data-testid={`mode-${m}`}
              className={`pill ${filters.modes.includes(m) ? "on" : ""}`}
              href={buildHref(filters, { modes: toggled(filters.modes, m) })}
              aria-pressed={filters.modes.includes(m)}
            >
              {MODE_LABELS[m]}
              {o && <small>{kCount(o.modes[m])}</small>}
            </a>
          ))}
        </div>
      </div>
      <div className="rg">
        <h4>
          职能
          {filters.categories.length > 0 && <a href={buildHref(filters, { categories: [] })}>清除</a>}
        </h4>
        <div className="pills">
          {CATEGORY_KEYS.map((k) => (
            <a
              key={k}
              data-testid={`cat-${k}`}
              className={`pill ${filters.categories.includes(k) ? "on" : ""}`}
              href={buildHref(filters, { categories: toggled(filters.categories, k) })}
              aria-pressed={filters.categories.includes(k)}
            >
              {CATEGORIES[k]}
              {o && <small>{kCount(o.categories[CATEGORIES[k]] ?? 0)}</small>}
            </a>
          ))}
        </div>
      </div>
      <div className="rg">
        <h4>
          职级
          {filters.seniorities.length > 0 && <a href={buildHref(filters, { seniorities: [] })}>清除</a>}
        </h4>
        <div className="pills">
          {SENIORITY_KEYS.map((k) => (
            <a
              key={k}
              data-testid={`level-${k}`}
              className={`pill ${filters.seniorities.includes(k) ? "on" : ""}`}
              href={buildHref(filters, { seniorities: toggled(filters.seniorities, k) })}
              aria-pressed={filters.seniorities.includes(k)}
            >
              {SENIORITIES[k]}
              {o && <small>{kCount(o.seniorities[SENIORITIES[k]] ?? 0)}</small>}
            </a>
          ))}
        </div>
      </div>
      {countryCodes.length > 0 && (
        <div className="rg">
          <h4>
            国家 / 地区
            {filters.countries.length > 0 && <a href={buildHref(filters, { countries: [] })}>清除</a>}
          </h4>
          <div className="pills">
            {countryCodes.map((code) => (
              <a
                key={code}
                data-testid={`country-${code}`}
                className={`pill ${filters.countries.includes(code) ? "on" : ""}`}
                href={buildHref(filters, { countries: toggled(filters.countries, code) })}
                aria-pressed={filters.countries.includes(code)}
              >
                {COUNTRIES[code] ?? code}
                {countryCounts.has(code) && <small>{kCount(countryCounts.get(code) ?? 0)}</small>}
              </a>
            ))}
          </div>
        </div>
      )}
      <div className="rg">
        <h4>
          地点
          {filters.location && <a href={buildHref(filters, { location: "" })}>清除</a>}
        </h4>
        <form className="loc-form" action="/" method="get">
          <Hidden filters={filters} omit={["location"]} />
          <input
            name="location"
            defaultValue={filters.location}
            placeholder="城市或国家"
            aria-label="地点"
            maxLength={200}
          />
          <button type="submit">应用</button>
        </form>
      </div>
    </aside>
  );
}

export function ResultBar({ filters, total, postings }: { filters: SearchFilters; total: number; postings: number }) {
  const chips: { label: string; href: string }[] = [];
  if (filters.q) chips.push({ label: `“${filters.q}”`, href: buildHref(filters, { q: "" }) });
  if (filters.industry) chips.push({ label: filters.industry, href: buildHref(filters, { industry: null }) });
  for (const m of filters.modes) chips.push({ label: MODE_LABELS[m], href: buildHref(filters, { modes: toggled(filters.modes, m) }) });
  for (const k of filters.categories) chips.push({ label: CATEGORIES[k], href: buildHref(filters, { categories: toggled(filters.categories, k) }) });
  for (const k of filters.seniorities) chips.push({ label: SENIORITIES[k], href: buildHref(filters, { seniorities: toggled(filters.seniorities, k) }) });
  for (const c of filters.countries) chips.push({ label: COUNTRIES[c] ?? c, href: buildHref(filters, { countries: toggled(filters.countries, c) }) });
  if (filters.location) chips.push({ label: `地点：${filters.location}`, href: buildHref(filters, { location: "" }) });
  if (filters.visaOnly) chips.push({ label: "支持签证", href: buildHref(filters, { visaOnly: false }) });
  if (filters.salaryOnly) chips.push({ label: "公开薪资", href: buildHref(filters, { salaryOnly: false }) });
  const statusChanged = filters.statuses.length !== DEFAULT_STATUSES.length || !DEFAULT_STATUSES.every((s) => filters.statuses.includes(s));
  if (statusChanged) chips.push({ label: `状态：${filters.statuses.map((s) => STATUS_LABELS[s]).join(" / ")}`, href: buildHref(filters, { statuses: [...DEFAULT_STATUSES] }) });
  return (
    <div className="bar">
      <div
        className="n"
        data-testid="result-count"
        data-total={total}
        data-postings={postings}
        title={postings > total ? "同一家公司用同一个标题发布的多条招聘已合并成一行" : undefined}
      >
        {formatNumber(total)}
        <small>个职位{postings > total ? ` · 合并自 ${formatNumber(postings)} 条招聘` : ""}</small>
      </div>
      <div className="chips">
        {chips.map((c) => (
          <a key={c.label} className="chip" href={c.href} title="移除这个条件">
            <span>{c.label}</span>
            <i>×</i>
          </a>
        ))}
      </div>
      <div className="legend">
        <span>
          <i className="st open" />
          开放
        </span>
        <span>
          <i className="st unverified" />
          未确认
        </span>
        <span>
          <i className="st closed" />
          已关闭
        </span>
      </div>
    </div>
  );
}

export function Pager({ filters, totalPages }: { filters: SearchFilters; totalPages: number }) {
  if (totalPages <= 1) return null;
  const prev = filters.page > 1 ? buildHref(filters, { page: filters.page - 1 }) : null;
  const next = filters.page < totalPages ? buildHref(filters, { page: filters.page + 1 }) : null;
  return (
    <nav className="pager" aria-label="分页">
      {prev ? (
        <a data-testid="prev-page" href={prev}>
          ← 上一页
        </a>
      ) : (
        <span className="off">← 上一页</span>
      )}
      <span>
        {filters.page} / {totalPages}
      </span>
      {next ? (
        <a data-testid="next-page" href={next}>
          下一页 →
        </a>
      ) : (
        <span className="off">下一页 →</span>
      )}
    </nav>
  );
}
