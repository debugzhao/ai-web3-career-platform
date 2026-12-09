import type { JobListItem } from "@/lib/jobs";
import {
  formatDate,
  formatDateTime,
  formatLocation,
  formatSalary,
  safeExternalUrl,
  workModeLabel,
} from "@/lib/format";

const INDUSTRY_STYLES: Record<string, string> = {
  AI: "bg-indigo-50 text-indigo-700 ring-indigo-200",
  Web3: "bg-amber-50 text-amber-800 ring-amber-200",
};

export function JobCard({ job }: { job: JobListItem }) {
  const href = safeExternalUrl(job.apply_url);
  const salary = formatSalary(job);
  const location = formatLocation(job);

  const body = (
    <>
      <div className="flex min-w-0 items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 data-testid="job-title" className="text-base font-semibold text-slate-900 group-hover:text-indigo-700">
            {job.title}
          </h2>
          <p className="mt-1 flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 text-sm text-slate-600">
            <span data-testid="job-company" className="font-medium text-slate-700">
              {job.company_name}
            </span>
            <span
              data-testid="job-industry"
              className={`rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${INDUSTRY_STYLES[job.industry] ?? "bg-slate-100 text-slate-700 ring-slate-200"}`}
            >
              {job.industry}
            </span>
            {job.sub_industry ? (
              <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">{job.sub_industry}</span>
            ) : null}
          </p>
        </div>
        {href ? (
          <span className="hidden shrink-0 rounded-lg border border-indigo-200 px-3 py-1 text-xs font-medium text-indigo-700 group-hover:bg-indigo-600 group-hover:text-white sm:inline-block">
            官方申请 ↗
          </span>
        ) : null}
      </div>

      <dl className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-sm text-slate-600">
        <div className="flex min-w-0 gap-1">
          <dt className="sr-only">地点</dt>
          <dd data-testid="job-location">{location}</dd>
        </div>
        <div className="flex gap-1">
          <dt className="sr-only">办公方式</dt>
          <dd data-testid="job-work-mode">{workModeLabel(job.work_mode)}</dd>
        </div>
        {salary ? (
          <div className="flex gap-1">
            <dt className="sr-only">薪资</dt>
            <dd data-testid="job-salary" className="font-medium text-emerald-700">
              {salary}
            </dd>
          </div>
        ) : null}
      </dl>

      <dl className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-400">
        <div className="flex gap-1">
          <dt>发布</dt>
          <dd data-testid="job-published">{formatDate(job.published_at)}</dd>
        </div>
        <div className="flex gap-1">
          <dt>最近同步</dt>
          <dd data-testid="job-last-seen">{formatDateTime(job.last_seen_at)}</dd>
        </div>
        <div className="flex gap-1">
          <dt>来源</dt>
          <dd data-testid="job-source">{job.source}</dd>
        </div>
      </dl>
    </>
  );

  const cardClass =
    "group block rounded-2xl border border-slate-200 bg-white p-4 shadow-sm transition sm:p-5";

  return (
    <li
      data-testid="job-item"
      data-job-id={job.job_id}
      data-industry={job.industry}
      data-work-mode={job.work_mode}
      className="min-w-0"
    >
      {href ? (
        <a
          data-testid="apply-link"
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          title="在新标签页打开企业官方申请页"
          className={`${cardClass} hover:border-indigo-300 hover:shadow-md focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400`}
        >
          {body}
        </a>
      ) : (
        <div className={cardClass}>{body}</div>
      )}
    </li>
  );
}
