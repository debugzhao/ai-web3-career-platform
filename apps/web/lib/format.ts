// Display helpers. Dates are rendered in UTC so output does not depend on the server timezone.

const WORK_MODE_LABELS: Record<string, string> = {
  remote: "远程",
  hybrid: "混合",
  onsite: "现场",
  unknown: "办公方式未标注",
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

type SalaryFields = {
  salary_min: string | null;
  salary_max: string | null;
  currency: string | null;
  salary_period: string | null;
};

// Keep in sync with annualFactor() in jobs.ts.
const ANNUAL_FACTOR: Record<string, number> = {
  year: 1, yearly: 1, annual: 1, month: 12, monthly: 12, week: 52, weekly: 52, day: 260, daily: 260, hour: 2080, hourly: 2080,
};

function positive(value: string | null): number | null {
  if (value === null || value === undefined) return null;
  const n = Number(value);
  return Number.isFinite(n) && n > 0 ? n : null;
}

/** Annualised USD [min, max]; null for other currencies, unknown periods or no salary. */
export function annualUSD(job: SalaryFields): [number, number] | null {
  if (job.currency?.trim().toUpperCase() !== "USD") return null;
  const factor = job.salary_period ? ANNUAL_FACTOR[job.salary_period.trim().toLowerCase()] : undefined;
  const min = positive(job.salary_min);
  const max = positive(job.salary_max);
  if (!factor || (!min && !max)) return null;
  return [(min ?? max!) * factor, (max ?? min!) * factor];
}

const SYMBOLS: Record<string, string> = { USD: "$", GBP: "£", EUR: "€" };

function compact(n: number): string {
  if (n < 1000) return String(Math.round(n));
  const k = n / 1000;
  if (k >= 100 || Number.isInteger(k)) return `${Math.round(k)}k`;
  return `${k.toFixed(1).replace(/\.0$/, "")}k`;
}

/** Compact salary like "$378k–420k / 年"; null when the job has no usable salary. */
export function formatSalaryCompact(job: SalaryFields): string | null {
  const min = positive(job.salary_min);
  const max = positive(job.salary_max);
  if (!min && !max) return null;
  const cur = job.currency?.trim().toUpperCase() ?? "";
  const prefix = SYMBOLS[cur] ?? (cur ? `${cur} ` : "");
  const range =
    min && max ? (min === max ? compact(min) : `${compact(min)}–${compact(max)}`) : min ? `${compact(min)}+` : `≤${compact(max!)}`;
  const period = job.salary_period ? PERIOD_LABELS[job.salary_period.trim().toLowerCase()] : undefined;
  return `${prefix}${range}${period ? ` / ${period}` : ""}`;
}

/** "$250k" style for a plain USD amount. */
export function formatUSD(n: number): string {
  return `$${compact(n)}`;
}

/** Short relative age against a fixed `now` (passed from the server so client renders match): 12m, 6h, 3d. */
export function ageShort(value: Date | string | null, now: Date | string): string {
  if (!value) return "—";
  const ms = new Date(now).getTime() - new Date(value).getTime();
  if (!Number.isFinite(ms)) return "—";
  const min = Math.max(0, ms / 60000);
  if (min < 60) return `${Math.max(1, Math.round(min))}m`;
  const hr = min / 60;
  if (hr < 24) return `${Math.round(hr)}h`;
  const d = hr / 24;
  return d < 365 ? `${Math.round(d)}d` : `${Math.round(d / 365)}y`;
}

const AGE_UNITS: Record<string, string> = { m: "分钟", h: "小时", d: "天", y: "年" };

/** Longer relative age: "6 小时前". */
export function ago(value: Date | string | null, now: Date | string): string {
  const s = ageShort(value, now);
  if (s === "—") return s;
  return `${s.slice(0, -1)} ${AGE_UNITS[s.slice(-1)]}前`;
}

export function formatNumber(n: number): string {
  return new Intl.NumberFormat("en-US").format(n);
}

/** Company logo via its website favicon; null when the website is unusable. */
export function logoUrl(website: string | null): string | null {
  if (!website) return null;
  try {
    const host = new URL(website).hostname.replace(/^www\./, "");
    return `https://www.google.com/s2/favicons?domain=${encodeURIComponent(host)}&sz=64`;
  } catch {
    return null;
  }
}
