import { JobCard } from "@/components/job-card";
import { Pagination } from "@/components/pagination";
import { SearchForm } from "@/components/search-form";
import { searchJobs, type JobSearchResult } from "@/lib/jobs";
import {
  PAGE_SIZE,
  buildHref,
  hasActiveFilters,
  parseSearchParams,
  type RawSearchParams,
} from "@/lib/search-params";

// Always query the database at request time; results depend on the query string and fresh syncs.
export const dynamic = "force-dynamic";

export default async function HomePage({ searchParams }: { searchParams: Promise<RawSearchParams> }) {
  const filters = parseSearchParams(await searchParams);

  let result: JobSearchResult | null = null;
  try {
    result = await searchJobs(filters);
  } catch (err) {
    // Log a short reason server-side only; never echo details (or connection info) to the page.
    const code = (err as { code?: unknown } | null)?.code;
    const reason = err instanceof Error ? `${err.name}${code ? ` [${String(code)}]` : ""}: ${err.message}` : String(err);
    console.error(`[home] job search failed: ${reason}`);
  }

  const totalPages = result ? Math.max(1, Math.ceil(result.total / PAGE_SIZE)) : 1;

  return (
    <div className="mx-auto w-full max-w-5xl px-4 py-6 sm:px-6 sm:py-10">
      <header className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">
          <a href="/" className="hover:text-indigo-700">
            AI × Web3 岗位检索
          </a>
        </h1>
        <p className="mt-2 text-sm text-slate-600">
          岗位来自 AI 与 Web3 企业的官方招聘系统，点击岗位直达企业官方申请页。
        </p>
      </header>

      <SearchForm filters={filters} />

      <main className="mt-6">
        {result === null ? (
          <div
            role="alert"
            data-testid="db-error"
            className="rounded-2xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800"
          >
            <p className="font-medium">暂时无法加载岗位数据</p>
            <p className="mt-1">数据库暂不可用，请稍后刷新重试。</p>
          </div>
        ) : result.jobs.length === 0 ? (
          <div
            data-testid="empty-state"
            className="rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-600"
          >
            {result.total > 0 ? (
              <>
                <p className="font-medium text-slate-800">这一页没有岗位了</p>
                <p className="mt-2">
                  共 {result.total} 个岗位，{" "}
                  <a className="text-indigo-700 underline" href={buildHref(filters, { page: 1 })}>
                    回到第 1 页
                  </a>
                </p>
              </>
            ) : (
              <>
                <p className="font-medium text-slate-800">没有找到符合条件的岗位</p>
                <p className="mt-2">
                  {hasActiveFilters(filters) ? (
                    <>
                      试试更短的关键词或放宽筛选条件，或{" "}
                      <a className="text-indigo-700 underline" href="/">
                        查看全部岗位
                      </a>
                      。
                    </>
                  ) : (
                    "暂无在招岗位，请稍后再来。"
                  )}
                </p>
              </>
            )}
          </div>
        ) : (
          <>
            <p data-testid="result-count" data-total={result.total} className="mb-3 text-sm text-slate-600">
              共 <span className="font-semibold text-slate-900">{result.total}</span> 个在招岗位 · 第{" "}
              {filters.page} / {totalPages} 页
            </p>
            <ul data-testid="job-list" className="flex flex-col gap-3">
              {result.jobs.map((job) => (
                <JobCard key={job.job_id} job={job} />
              ))}
            </ul>
            <Pagination filters={filters} totalPages={totalPages} />
          </>
        )}
      </main>

      <footer className="mt-10 border-t border-slate-200 pt-4 text-xs text-slate-400">
        本站只展示岗位的结构化信息，岗位详情与申请请以企业官方页面为准。
      </footer>
    </div>
  );
}
