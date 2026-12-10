import { JobBoard } from "@/components/job-board";
import { MenuCloser } from "@/components/menu-closer";
import { FilterBar, Hero, Pager, ResultBar, SiteHeader, SyncStatus, type SortLink } from "@/components/terminal";
import { getOverview, searchJobs, type JobSearchResult, type Overview } from "@/lib/jobs";
import {
  DEFAULT_DIR,
  PAGE_SIZE,
  buildHref,
  hasActiveFilters,
  parseSearchParams,
  type RawSearchParams,
  type SearchFilters,
  type SortKey,
} from "@/lib/search-params";

// Always query the database at request time; results depend on the query string and fresh syncs.
export const dynamic = "force-dynamic";

function logFailure(what: string, err: unknown) {
  // Log a short reason server-side only; never echo details (or connection info) to the page.
  const code = (err as { code?: unknown } | null)?.code;
  const reason = err instanceof Error ? `${err.name}${code ? ` [${String(code)}]` : ""}: ${err.message}` : String(err);
  console.error(`[home] ${what} failed: ${reason}`);
}

function sortLink(filters: SearchFilters, key: SortKey, label: string): SortLink {
  const on = filters.sort === key;
  const dir = on ? (filters.dir === "asc" ? "desc" : "asc") : DEFAULT_DIR[key];
  return { key, label, on, dir: on ? filters.dir : DEFAULT_DIR[key], href: buildHref(filters, { sort: key, dir }) };
}

export default async function HomePage({ searchParams }: { searchParams: Promise<RawSearchParams> }) {
  const filters = parseSearchParams(await searchParams);
  const now = new Date();

  // The overview (hero numbers, source health, counts) is decoration: if it fails, the job list still renders.
  const [result, overview] = await Promise.all([
    searchJobs(filters).catch((err): JobSearchResult | null => (logFailure("job search", err), null)),
    getOverview().catch((err): Overview | null => (logFailure("overview", err), null)),
  ]);

  const totalPages = result ? Math.max(1, Math.ceil(result.total / PAGE_SIZE)) : 1;
  // The full first screen is for arriving visitors; once they search or filter, results come first.
  const landing = !hasActiveFilters(filters) && filters.page === 1;

  return (
    <>
      <MenuCloser />
      <SiteHeader current="jobs">
        <SyncStatus o={overview} />
      </SiteHeader>
      <main className="wrap">
        <Hero filters={filters} o={overview} full={landing} />
        <FilterBar filters={filters} o={overview} />
        <section className="board">
          {result === null ? (
            <div role="alert" data-testid="db-error" className="notice err">
              <b>暂时无法加载职位数据</b>
              数据库暂不可用，请稍后刷新重试。
            </div>
          ) : (
            <>
              <ResultBar
                filters={filters}
                total={result.total}
                postings={result.postings}
                sorts={[
                  sortLink(filters, "published", "发布"),
                  sortLink(filters, "pay", "薪资"),
                  sortLink(filters, "company", "公司"),
                  sortLink(filters, "seen", "确认"),
                ]}
              />
              {result.jobs.length === 0 ? (
                <div data-testid="empty-state" className="notice">
                  {result.total > 0 ? (
                    <>
                      <b>这一页没有职位了</b>
                      共 {result.total} 个职位，<a href={buildHref(filters, { page: 1 })}>回到第 1 页</a>
                    </>
                  ) : (
                    <>
                      <b>没有符合条件的职位</b>
                      {hasActiveFilters(filters) ? (
                        <>
                          试试更短的关键词或放宽筛选条件，或 <a href="/">查看全部职位</a>。
                        </>
                      ) : (
                        "暂无在招职位，请稍后再来。"
                      )}
                    </>
                  )}
                </div>
              ) : (
                <JobBoard jobs={result.jobs} now={now.toISOString()} payBands={overview?.payBands ?? {}} />
              )}
              <Pager filters={filters} totalPages={totalPages} />
              <p className="foot">本站只展示职位的结构化信息，职位详情与申请请以企业官方页面为准。</p>
            </>
          )}
        </section>
      </main>
    </>
  );
}
