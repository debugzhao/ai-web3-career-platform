// Display helpers. Dates are rendered in UTC so output does not depend on the server timezone.

const WORK_MODE_LABELS: Record<string, string> = {
  remote: "远程",
  hybrid: "混合办公",
  onsite: "现场办公",
  unknown: "办公方式未知",
};

const PERIOD_LABELS: Record<string, string> = {
  year: "年",
  yearly: "年",
  annual: "年",
  month: "月",
  monthly: "月",
  week: "周",
  weekly: "周",
  day: "天",
  daily: "天",
  hour: "小时",
  hourly: "小时",
};

export function workModeLabel(mode: string): string {
  return WORK_MODE_LABELS[mode] ?? WORK_MODE_LABELS.unknown;
}

export function formatLocation(job: {
  location_raw: string | null;
  city: string | null;
  country: string | null;
}): string {
  if (job.location_raw?.trim()) return job.location_raw.trim();
  const parts = [job.city, job.country].filter((p): p is string => Boolean(p?.trim()));
  return parts.length ? parts.join(", ") : "地点未注明";
}

function formatAmount(value: string | null): string | null {
  if (value === null || value === undefined) return null;
  const n = Number(value);
  if (!Number.isFinite(n) || n <= 0) return null;
  return new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 }).format(n);
}

/** Returns null when the job has no usable salary, so the caller can hide the field. */
export function formatSalary(job: {
  salary_min: string | null;
  salary_max: string | null;
  currency: string | null;
  salary_period: string | null;
}): string | null {
  const min = formatAmount(job.salary_min);
  const max = formatAmount(job.salary_max);
  if (!min && !max) return null;
  const range = min && max ? (min === max ? min : `${min} – ${max}`) : min ? `${min}+` : `≤ ${max}`;
  const currency = job.currency?.trim().toUpperCase();
  const period = job.salary_period ? PERIOD_LABELS[job.salary_period.trim().toLowerCase()] : undefined;
  return `${currency ? `${currency} ` : ""}${range}${period ? ` / ${period}` : ""}`;
}

function pad(n: number): string {
  return String(n).padStart(2, "0");
}

export function formatDate(value: Date | null): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "—";
  return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}`;
}

export function formatDateTime(value: Date | null): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "—";
  return `${formatDate(d)} ${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())} UTC`;
}

/** Only allow http(s) links out; anything else (javascript:, data:, garbage) is not rendered as a link. */
export function safeExternalUrl(value: string): string | null {
  try {
    const url = new URL(value);
    return url.protocol === "https:" || url.protocol === "http:" ? url.toString() : null;
  } catch {
    return null;
  }
}
