import type { SearchFilters } from "@/lib/search-params";
import { hasActiveFilters } from "@/lib/search-params";

// Plain GET form: filters live in the URL, so refresh and shared links keep them, and it works without JS.
// Submitting drops `page`, which resets pagination to page 1 for new criteria.
export function SearchForm({ filters }: { filters: SearchFilters }) {
  return (
    <form
      action="/"
      method="get"
      role="search"
      aria-label="搜索岗位"
      className="grid grid-cols-1 gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:grid-cols-2 lg:grid-cols-[minmax(0,2fr)_minmax(0,1.2fr)_minmax(0,0.9fr)_auto_auto] lg:items-end"
    >
      <label className="flex min-w-0 flex-col gap-1 sm:col-span-2 lg:col-span-1">
        <span className="text-xs font-medium text-slate-500">关键词</span>
        <input
          type="search"
          name="q"
          defaultValue={filters.q}
          maxLength={500}
          placeholder="岗位名称或企业名，如 engineer"
          className="h-10 w-full min-w-0 rounded-lg border border-slate-300 bg-white px-3 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-200"
        />
      </label>
      <label className="flex min-w-0 flex-col gap-1">
        <span className="text-xs font-medium text-slate-500">地点</span>
        <input
          type="text"
          name="location"
          defaultValue={filters.location}
          maxLength={200}
          placeholder="城市或国家，如 London"
          className="h-10 w-full min-w-0 rounded-lg border border-slate-300 bg-white px-3 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-200"
        />
      </label>
      <label className="flex min-w-0 flex-col gap-1">
        <span className="text-xs font-medium text-slate-500">行业</span>
        <select
          name="industry"
          defaultValue={filters.industry ?? ""}
          className="h-10 w-full min-w-0 rounded-lg border border-slate-300 bg-white px-3 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-200"
        >
          <option value="">全部</option>
          <option value="AI">AI</option>
          <option value="Web3">Web3</option>
        </select>
      </label>
      <label className="flex h-10 cursor-pointer items-center gap-2 text-sm text-slate-700 select-none">
        <input
          type="checkbox"
          name="remote"
          value="1"
          defaultChecked={filters.remote}
          className="h-4 w-4 rounded border-slate-300 accent-indigo-600"
        />
        仅远程
      </label>
      <div className="flex items-center gap-2 sm:col-span-2 lg:col-span-1">
        <button
          type="submit"
          className="h-10 flex-1 rounded-lg bg-indigo-600 px-5 text-sm font-medium text-white hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-300 lg:flex-none"
        >
          搜索
        </button>
        {hasActiveFilters(filters) ? (
          <a
            href="/"
            className="flex h-10 items-center rounded-lg px-3 text-sm text-slate-500 hover:bg-slate-100 hover:text-slate-700"
          >
            清除
          </a>
        ) : null}
      </div>
    </form>
  );
}
