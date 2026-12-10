// Server-rendered chrome of the job terminal: header, hero, filter bar, result bar, pager.
// Layout "R1 留白终端" (design-demos/job-search/R1-留白终端.html): one centred column, filters as a row of
// dropdowns, secondary information (source health, every filter option) behind a click.
// Every filter is a plain link or GET form inside a native <details>, so the page works without client JavaScript.

import { formatNumber, formatUSD } from "@/lib/format";
import type { CompanyRef, Overview } from "@/lib/jobs";
import {
  DEFAULT_STATUSES,
  MAX_EXCLUDED,
  buildHref,
  filterParams,
  toggled,
  type JobStatus,
  type SearchFilters,
  type SortKey,
  type WorkMode,
} from "@/lib/search-params";
import { CATEGORIES, CATEGORY_KEYS, COUNTRIES, SENIORITIES, SENIORITY_KEYS, STATUS_LABELS, sourceLabel } from "@/lib/taxonomy";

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

const Caret = () => (
  <svg className="caret" width="10" height="10" viewBox="0 0 10 10" aria-hidden>
    <path d="M2 3.5 5 6.5 8 3.5" stroke="currentColor" fill="none" strokeWidth="1.4" />
  </svg>
);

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

/** Site header shared by every page; `children` go on the right. */
export function SiteHeader({ current, children }: { current: "jobs" | "skills"; children?: React.ReactNode }) {
  return (
    <header className="top">
      <div className="top-in">
        <a className="brand" href="/">
          <i />
          <span>AI×WEB3 / JOBS</span>
        </a>
        <Nav current={current} />
        {children}
      </div>
    </header>
  );
}

/** Last sync time; source health opens as a popover. */
export function SyncStatus({ o }: { o: Overview | null }) {
  if (!o?.lastSyncAt) return null;
  const last = new Date(o.lastSyncAt);
  const failing = o.sources.filter((s) => s.failed > 0).length;
  return (
    <details className="status menu-host">
      <summary data-testid="last-sync">
        <i className={`dot ${failing ? "warn" : ""}`} />
        <span>
          最近同步 {hhmm(last)} UTC{failing ? ` · ${failing} 个来源异常` : ""}
        </span>
      </summary>
      <div className="pop" role="group" aria-label="数据来源">
        <h6>
          数据来源 · 下次同步 {hhmm(new Date(last.getTime() + SYNC_INTERVAL_MS))} UTC
        </h6>
        {o.sources.map((s) => (
          <div key={s.source} className="src">
            <i className={`dot ${s.failed ? "warn" : ""}`} />
            <span>
              {sourceLabel(s.source)}
              {s.failed > 0 && (
                <em>
                  最近一次采集失败：{s.failedCompanies.join("、")}
                  {s.failed > 3 ? " 等" : ""}
                </em>
              )}
            </span>
            <small>{formatNumber(s.jobs)}</small>
          </div>
        ))}
      </div>
    </details>
  );
}

function SearchForm({ filters, big }: { filters: SearchFilters; big: boolean }) {
  return (
    <form className={`search ${big ? "big" : ""}`} action="/" method="get" role="search">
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
  );
}

/**
 * First screen. Without filters: a one-line summary, the search box and four numbers.
 * Once the user narrows the list, only the search box stays so results come first.
 */
export function Hero({ filters, o, full }: { filters: SearchFilters; o: Overview | null; full: boolean }) {
  if (!full || !o) {
    return (
      <section className="hero compact">
        <SearchForm filters={filters} big={false} />
      </section>
    );
  }
  const maxDay = Math.max(1, ...o.week.map((d) => d.count));
  return (
    <section className="hero">
      <h1>
        近 24 小时新发布 <b>{formatNumber(o.publishedLast24h)}</b> 个 AI 与 Web3 职位
      </h1>
      <p>
        汇集 {formatNumber(o.companies)} 家公司的官方招聘页，每 6 小时核对一次是否还在招，共 {formatNumber(o.open)} 个开放职位。
      </p>
      <SearchForm filters={filters} big />
      <div className="kpis">
        <div className="kpi">
          <div className="k">近 7 日发布</div>
          <div className="spark" aria-label={o.week.map((d) => `${d.day} ${d.count} 个`).join("，")}>
            {o.week.map((d) => (
              <i key={d.day} style={{ height: `${(d.count / maxDay) * 100}%` }} title={`${d.day} · ${d.count}`} />
            ))}
          </div>
        </div>
        <div className="kpi">
          <div className="k">公开薪资中位数</div>
          <div className="v">
            {o.medianPayUSD ? formatUSD(Math.round(o.medianPayUSD / 1000) * 1000) : "—"}
            <small>/ 年</small>
          </div>
        </div>
        <div className="kpi">
          <div className="k">远程职位</div>
          <div className="v">
            {pct(o.modes.remote, o.open)}
            <small>{formatNumber(o.modes.remote)} 个</small>
          </div>
        </div>
        <div className="kpi">
          <div className="k">公开了薪资</div>
          <div className="v">
            {pct(o.withSalary, o.open)}
            <small>{formatNumber(o.withSalary)} 个</small>
          </div>
        </div>
      </div>
    </section>
  );
}

interface Option {
  key: string;
  label: string;
  on: boolean;
  href: string;
  count?: number;
  testId: string;
}

/** One dropdown in the filter bar. Its button shows how many options are selected. */
function Menu({ label, options, clear, testId }: { label: string; options: Option[]; clear: string | null; testId: string }) {
  const selected = options.filter((o) => o.on).length;
  return (
    <details className="fmenu menu-host">
      <summary className={selected ? "on" : ""} data-testid={`menu-${testId}`}>
        {label}
        {selected > 0 && <b>{selected}</b>}
        <Caret />
      </summary>
      <div className="menu" role="group" aria-label={label}>
        {options.map((o) => (
          <a
            key={o.key}
            className={`opt ${o.on ? "on" : ""}`}
            href={o.href}
            aria-pressed={o.on}
            data-testid={o.testId}
          >
            <i className="box" aria-hidden />
            {o.label}
            {o.count !== undefined && <small>{kCount(o.count)}</small>}
          </a>
        ))}
        {clear && (
          <a className="clear" href={clear}>
            清除
          </a>
        )}
      </div>
    </details>
  );
}

/** Exclude companies: type a name (with suggestions) or remove one already excluded. */
function ExcludeMenu({
  filters,
  excluded,
  companyNames,
  miss,
}: {
  filters: SearchFilters;
  excluded: CompanyRef[];
  companyNames: string[];
  miss: string | null;
}) {
  const full = filters.excluded.length >= MAX_EXCLUDED;
  return (
    // Opened on load when a typed name was not found, so the message is seen where it was typed.
    <details className="fmenu menu-host" open={miss ? true : undefined}>
      <summary className={excluded.length ? "on" : ""} data-testid="menu-exclude">
        排除公司
        {excluded.length > 0 && <b>{excluded.length}</b>}
        <Caret />
      </summary>
      <div className="menu exclude-menu" role="group" aria-label="排除公司">
        {miss && (
          <p className="menu-note warn" data-testid="exclude-miss">
            没有找到名为「{miss}」的公司
          </p>
        )}
        {full ? (
          <p className="menu-note">最多排除 {MAX_EXCLUDED} 家公司，先移除一些再添加。</p>
        ) : (
          <form className="loc-form" action="/" method="get">
            <Hidden filters={filters} omit={[]} />
            <input
              name="exclude_name"
              list="company-names"
              placeholder="输入公司名，例如 Binance"
              aria-label="要排除的公司"
              autoComplete="off"
              maxLength={120}
              required
              data-testid="exclude-input"
            />
            <button type="submit" data-testid="exclude-submit">
              排除
            </button>
            <datalist id="company-names">
              {companyNames.map((n) => (
                <option key={n} value={n} />
              ))}
            </datalist>
          </form>
        )}
        {excluded.length > 0 ? (
          <ul className="excluded">
            {excluded.map((c) => (
              <li key={c.slug}>
                <span>{c.name}</span>
                <a
                  href={buildHref(filters, { excluded: filters.excluded.filter((s) => s !== c.slug) })}
                  aria-label={`不再排除 ${c.name}`}
                  title="不再排除"
                  data-testid={`exclude-remove-${c.slug}`}
                >
                  ×
                </a>
              </li>
            ))}
          </ul>
        ) : (
          <p className="menu-note">被排除公司的职位不会出现在结果里。也可以在职位详情里点「不看这家公司」。</p>
        )}
        {excluded.length > 1 && (
          <a className="clear" href={buildHref(filters, { excluded: [] })}>
            全部清除
          </a>
        )}
      </div>
    </details>
  );
}

export function FilterBar({
  filters,
  o,
  excluded,
  companyNames,
  excludeMiss,
}: {
  filters: SearchFilters;
  o: Overview | null;
  excluded: CompanyRef[];
  companyNames: string[];
  excludeMiss: string | null;
}) {
  const status = (s: JobStatus, n: number | undefined): Option => {
    const next = toggled(filters.statuses, s);
    return {
      key: s,
      label: STATUS_LABELS[s],
      on: filters.statuses.includes(s),
      href: buildHref(filters, { statuses: next.length ? next : [...DEFAULT_STATUSES] }),
      count: n,
      testId: `status-${s}`,
    };
  };
  // Top countries by job count, plus any selected country that is not in the top list.
  const countryCounts = new Map((o?.countries ?? []).map((c) => [c.code, c.count]));
  const countryCodes = [...countryCounts.keys(), ...filters.countries.filter((c) => !countryCounts.has(c))];
  const statusChanged =
    filters.statuses.length !== DEFAULT_STATUSES.length || !DEFAULT_STATUSES.every((s) => filters.statuses.includes(s));

  return (
    <div className="filters" aria-label="筛选">
      <Menu
        label="招聘状态"
        testId="status"
        options={[status("open", o?.open), status("unverified", o?.unverified), status("closed", o?.closed)]}
        clear={statusChanged ? buildHref(filters, { statuses: [...DEFAULT_STATUSES] }) : null}
      />
      <Menu
        label="行业"
        testId="industry"
        options={(["AI", "Web3"] as const).map((ind) => ({
          key: ind,
          label: ind,
          on: filters.industry === ind,
          href: buildHref(filters, { industry: filters.industry === ind ? null : ind }),
          count: o?.industry[ind],
          testId: `industry-${ind}`,
        }))}
        clear={filters.industry ? buildHref(filters, { industry: null }) : null}
      />
      <Menu
        label="职能"
        testId="cat"
        options={CATEGORY_KEYS.map((k) => ({
          key: k,
          label: CATEGORIES[k],
          on: filters.categories.includes(k),
          href: buildHref(filters, { categories: toggled(filters.categories, k) }),
          count: o ? (o.categories[CATEGORIES[k]] ?? 0) : undefined,
          testId: `cat-${k}`,
        }))}
        clear={filters.categories.length ? buildHref(filters, { categories: [] }) : null}
      />
      <Menu
        label="职级"
        testId="level"
        options={SENIORITY_KEYS.map((k) => ({
          key: k,
          label: SENIORITIES[k],
          on: filters.seniorities.includes(k),
          href: buildHref(filters, { seniorities: toggled(filters.seniorities, k) }),
          count: o ? (o.seniorities[SENIORITIES[k]] ?? 0) : undefined,
          testId: `level-${k}`,
        }))}
        clear={filters.seniorities.length ? buildHref(filters, { seniorities: [] }) : null}
      />
      <Menu
        label="办公方式"
        testId="mode"
        options={(Object.keys(MODE_LABELS) as WorkMode[]).map((m) => ({
          key: m,
          label: MODE_LABELS[m],
          on: filters.modes.includes(m),
          href: buildHref(filters, { modes: toggled(filters.modes, m) }),
          count: o?.modes[m],
          testId: `mode-${m}`,
        }))}
        clear={filters.modes.length ? buildHref(filters, { modes: [] }) : null}
      />
      {countryCodes.length > 0 && (
        <Menu
          label="国家 / 地区"
          testId="country"
          options={countryCodes.map((code) => ({
            key: code,
            label: COUNTRIES[code] ?? code,
            on: filters.countries.includes(code),
            href: buildHref(filters, { countries: toggled(filters.countries, code) }),
            count: countryCounts.get(code),
            testId: `country-${code}`,
          }))}
          clear={filters.countries.length ? buildHref(filters, { countries: [] }) : null}
        />
      )}
      <details className="fmenu menu-host">
        <summary className={filters.location ? "on" : ""} data-testid="menu-location">
          {filters.location ? `地点：${filters.location}` : "地点"}
          <Caret />
        </summary>
        <div className="menu">
          <form className="loc-form" action="/" method="get">
            <Hidden filters={filters} omit={["location"]} />
            <input name="location" defaultValue={filters.location} placeholder="城市或国家" aria-label="地点" maxLength={200} />
            <button type="submit">应用</button>
          </form>
          {filters.location && (
            <a className="clear" href={buildHref(filters, { location: "" })}>
              清除
            </a>
          )}
        </div>
      </details>
      <ExcludeMenu filters={filters} excluded={excluded} companyNames={companyNames} miss={excludeMiss} />
      <span className="sep" aria-hidden />
      <a
        className={`toggle ${filters.salaryOnly ? "on" : ""}`}
        href={buildHref(filters, { salaryOnly: !filters.salaryOnly })}
        aria-pressed={filters.salaryOnly}
      >
        只看公开薪资
      </a>
      <a
        data-testid="visa-yes"
        className={`toggle ${filters.visaOnly ? "on" : ""}`}
        href={buildHref(filters, { visaOnly: !filters.visaOnly })}
        aria-pressed={filters.visaOnly}
      >
        支持签证
        {o && <small>{kCount(o.visaYes)}</small>}
      </a>
    </div>
  );
}

export interface SortLink {
  key: SortKey;
  label: string;
  on: boolean;
  dir: "asc" | "desc";
  href: string;
}

export function ResultBar({
  filters,
  total,
  postings,
  sorts,
  excluded,
}: {
  filters: SearchFilters;
  total: number;
  postings: number;
  sorts: SortLink[];
  excluded: CompanyRef[];
}) {
  const chips: { label: string; href: string }[] = [];
  if (filters.q) chips.push({ label: `“${filters.q}”`, href: buildHref(filters, { q: "" }) });
  if (filters.industry) chips.push({ label: filters.industry, href: buildHref(filters, { industry: null }) });
  for (const m of filters.modes) chips.push({ label: MODE_LABELS[m], href: buildHref(filters, { modes: toggled(filters.modes, m) }) });
  for (const k of filters.categories) chips.push({ label: CATEGORIES[k], href: buildHref(filters, { categories: toggled(filters.categories, k) }) });
  for (const k of filters.seniorities) chips.push({ label: SENIORITIES[k], href: buildHref(filters, { seniorities: toggled(filters.seniorities, k) }) });
  for (const c of filters.countries) chips.push({ label: COUNTRIES[c] ?? c, href: buildHref(filters, { countries: toggled(filters.countries, c) }) });
  if (filters.location) chips.push({ label: `地点：${filters.location}`, href: buildHref(filters, { location: "" }) });
  for (const c of excluded) chips.push({ label: `排除 ${c.name}`, href: buildHref(filters, { excluded: filters.excluded.filter((s) => s !== c.slug) }) });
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
      {chips.length > 0 && (
        <div className="chips">
          {chips.map((c) => (
            <a key={c.label} className="chip" href={c.href} title="移除这个条件">
              <span>{c.label}</span>
              <i>×</i>
            </a>
          ))}
        </div>
      )}
      <nav className="sort" aria-label="排序">
        <span>排序</span>
        {sorts.map((s) => (
          <a key={s.key} href={s.href} className={s.on ? "on" : ""} aria-current={s.on ? "true" : undefined} data-testid={`sort-${s.key}`}>
            {s.label}
            {s.on && <span className="arr">{s.dir === "desc" ? "↓" : "↑"}</span>}
          </a>
        ))}
      </nav>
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
