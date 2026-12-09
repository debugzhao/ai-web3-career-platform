import { buildHref, type SearchFilters } from "@/lib/search-params";

export function Pagination({ filters, totalPages }: { filters: SearchFilters; totalPages: number }) {
  if (totalPages <= 1) return null;
  const { page } = filters;
  const linkClass =
    "inline-flex h-10 items-center rounded-lg border border-slate-300 bg-white px-4 text-sm text-slate-700 hover:border-indigo-400 hover:text-indigo-700";
  const disabledClass =
    "inline-flex h-10 items-center rounded-lg border border-slate-200 bg-slate-100 px-4 text-sm text-slate-400";

  return (
    <nav aria-label="分页" className="mt-6 flex items-center justify-between gap-3">
      {page > 1 ? (
        <a data-testid="prev-page" rel="prev" className={linkClass} href={buildHref(filters, { page: page - 1 })}>
          ← 上一页
        </a>
      ) : (
        <span className={disabledClass} aria-disabled="true">
          ← 上一页
        </span>
      )}
      <span className="text-sm text-slate-500">
        {page} / {totalPages}
      </span>
      {page < totalPages ? (
        <a data-testid="next-page" rel="next" className={linkClass} href={buildHref(filters, { page: page + 1 })}>
          下一页 →
        </a>
      ) : (
        <span className={disabledClass} aria-disabled="true">
          下一页 →
        </span>
      )}
    </nav>
  );
}
